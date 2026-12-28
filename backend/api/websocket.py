"""
Streaming voice/chat WebSocket (ADDITIVE — frozen engine untouched).

`/ws/chat` gives the avatar frontend DESKTOP-SPEED talking: it streams Bluye's
reply sentence-by-sentence as Gemini produces it (exactly like the voice
pipeline), so the avatar can start its Talking animation + TTS on sentence 1
instead of waiting for the whole reply. It reuses:
  * GeminiClient.stream()  — the same single streaming Gemini call
  * GeminiAudioSTT         — Bluye's own Telugu/Hindi-capable audio STT
  * api.bridge / api.runtime — emotion/language/mode + shared beast state

NO new Gemini call is added (audio STT is the existing HYBRID path; conversation
is the existing stream). Beast mode is shared with /chat via api.runtime.

Client -> server messages (JSON):
  {"type":"text","message":"hello"}
  {"type":"audio_pcm16","sample_rate":16000,"data":"<base64 float32 mono PCM>"}
  {"type":"audio_pcm16","sample_rate":16000,"encoding":"int16","data":"<base64 int16 LE mono PCM>"}

Server -> client messages (JSON), in order:
  {"type":"transcript","text":"..."}            # only for audio input
  {"type":"command","command":"beast_activation","mode":"beast"}   # beast toggles
  {"type":"sentence","index":0,"text":"..."}    # one per sentence, streamed
  {"type":"done","reply":"...","emotion":"...","language":"...","mode":"..."}
  {"type":"error","message":"..."}
"""
from __future__ import annotations

import asyncio
import base64
from collections import deque
from difflib import SequenceMatcher
import re
import time

from fastapi import WebSocket, WebSocketDisconnect

from api import bridge, runtime, trace
from api.dashboard import dashboard, reaction_avatar_emotion
from api.mobile_gps import mobile_gps
from assistant.stt.recognizer import _has_real_speech
from navigation.route_manager import route_manager
from api.speech_bridge import speech_bridge
from api.phone_bridge import phone_bridge
from assistant.events import publish_conversation_finished
from assistant.understanding.engine import ConversationTurn, InputUnderstandingEngine
from assistant.emotion.controller import EmotionalController


async def _supervised_route_start(destination: str, turn: str | None) -> None:
    """Drive the REAL route engine off the turn path, surfacing failures.

    This handles the handoff to route_manager. Launched via asyncio.create_task,
    so without this wrapper a False result or a raised exception would be
    silently swallowed — which is exactly why the real route "never activated"
    Every outcome is now traced.
    """
    try:
        activated = await route_manager.start(destination)
        if activated:
            _nav_log.info("ROUTE_CREATED destination=%s", destination)
        else:
            # route_manager / route_engine already logged the SPECIFIC reason
            # (no_gps / geocode_miss / no_ors_key / ors_http_error / …). This is
            # the voice-flow boundary confirmation (Step 5).
            trace.log("ROUTE_FAILED", turn, destination=destination,
                      reason="start_returned_false")
            _nav_log.warning("ROUTE_FAILED reason=start_returned_false destination=%s "
                             "(see the preceding ROUTE_FAILED reason=… for the exact cause)",
                             destination)
    except Exception as exc:
        trace.failure("ROUTE", exc, turn)
        trace.log("ROUTE_FAILED", turn, destination=destination,
                  reason="exception", type=type(exc).__name__)
        _nav_log.warning("ROUTE_FAILED reason=exception type=%s destination=%s",
                         type(exc).__name__, destination)

# Gemini audio STT hallucinates on non-speech (silence/room noise): it emits
# timestamp strings ("00:00:00.677 - 00:01:21.000"), bracketed tags ("[music]"),
# or a stray junk word. Reject those BEFORE they reach the brain so the bot never
# replies to phantom input.
_TIMESTAMP_RE = re.compile(r"\d{1,2}:\d{2}")
_BRACKET_RE = re.compile(r"^[\[\(\<].*[\]\)\>]$")
_ECHO_WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)
_SELF_ECHO_WINDOW_S = 12.0

# Model labels for the trace layer ONLY (read-only; not used for any call).
from assistant import config as _cfg  # noqa: E402
from assistant.core.log import get as _get_log  # noqa: E402
_STT_MODEL = _cfg.HYBRID_STT_MODEL
_LLM_MODEL = _cfg.GEMINI_MODEL

# Always-on voice/navigation diagnostics (independent of the BLUYE_TRACE gate).
_nav_log = _get_log("navigation.voice")
_audit_log = _get_log("reaction_audit")


def _is_noise_transcript(text: str) -> bool:
    t = (text or "").strip()
    if len(t) < 2:
        return True                                  # empty / single char
    if _TIMESTAMP_RE.search(t):
        return True                                  # timestamp hallucination
    if _BRACKET_RE.match(t):
        return True                                  # "[music]", "(silence)", etc.
    letters = sum(ch.isalpha() for ch in t)          # counts Telugu/Hindi/English letters
    if letters < 2:
        return True                                  # mostly digits/symbols
    return False


def _normalize_echo_text(text: str) -> str:
    return " ".join(_ECHO_WORD_RE.findall((text or "").casefold()))


def _is_self_echo_transcript(transcript: str, spoken_text: str) -> bool:
    """Reject Bluye's own recent TTS when it leaks back through the mic."""
    heard = _normalize_echo_text(transcript)
    spoken = _normalize_echo_text(spoken_text)
    if len(heard) < 6 or len(spoken) < 6:
        return False

    heard_words = heard.split()
    if len(heard) >= 10 and heard in spoken:
        return True
    if len(heard_words) >= 2 and f" {heard} " in f" {spoken} ":
        return True
    if len(heard_words) >= 4:
        spoken_words = set(spoken.split())
        overlap = sum(1 for word in heard_words if word in spoken_words) / len(heard_words)
        if overlap >= 0.8:
            return True
    return SequenceMatcher(None, heard, spoken).ratio() >= 0.82


# Beast-mode spoken lines, EN/HI/TE. The toggle is deterministic (no Gemini), so
# the line is canned per the spec; we pick the script matching the user's input.
_BEAST_LINES = {
    "activate": {
        "en": "Alright. Tighten in. I'm going full speed.",
        "hi": "ठीक है। अब पूरी रफ्तार पर चलते हैं।",
        "te": "సరే. ఇప్పుడు పూర్తి వేగంతో వెళ్దాం.",
    },
    "deactivate": {
        "en": "Deactivating beast mode. Back to normal.",
        "hi": "बीस्ट मोड बंद कर रहा हूँ। अब सामान्य उड़ान।",
        "te": "బీస్ట్ మోడ్ ఆపుతున్నాను. మళ్లీ సాధారణ స్థితికి వస్తున్నాను.",
    },
}


def _beast_line(user_text: str, activating: bool) -> str:
    """Canned beast on/off line in the user's language (en|hi|te)."""
    lang = bridge.detect_language(user_text)
    return _BEAST_LINES["activate" if activating else "deactivate"].get(lang, _BEAST_LINES["activate" if activating else "deactivate"]["en"])


_PHONE_ACKS = {
    "music.play": "Playing.",
    "music.pause": "Paused.",
    "music.resume": "Resuming.",
    "music.stop": "Stopped the music.",
    "music.next": "Skipping ahead.",
    "music.previous": "Going back a track.",
    "music.volume_up": "Turned it up.",
    "music.volume_down": "Turned it down.",
    "call.answer": "Answered.",
    "call.reject": "Rejected.",
    "call.end": "Call ended.",
}


def _phone_command_reply(action: str, params: dict, result: dict) -> str:
    """Build the spoken line for a phone command from its structured result."""
    status = (result or {}).get("status")
    if status == "not_connected":
        return "Your phone isn't connected right now."
    if status == "timeout":
        return "Your phone didn't respond in time."
    if status == "permission_denied":
        return "I don't have permission for that on your phone yet."
    if status == "not_available":
        return "That isn't available on your phone right now."
    if status != "success":
        return "I couldn't do that on your phone."
    # success — action-specific phrasing
    if action == "battery.status":
        pct = result.get("battery")
        charging = " and it's charging" if result.get("charging") else ""
        saver = " Power saver is on." if result.get("power_save") else ""
        return f"Your phone battery is {pct} percent{charging}.{saver}".strip()
    if action == "call.dial":
        who = result.get("name") or params.get("target") or "them"
        if result.get("matched") is False:
            return f"I couldn't find {params.get('target', 'that name')} in your contacts."
        return f"Calling {who}."
    if action == "contacts.search":
        if result.get("matched") is False:
            return f"I couldn't find {params.get('query', 'that name')} in your contacts."
        name = result.get("name") or params.get("query")
        number = result.get("number")
        return f"{name}'s number is {number}." if number else f"I found {name}."
    return _PHONE_ACKS.get(action, "Done.")


def _decode_pcm(data_b64: str, sample_rate: int, encoding: str = "float32"):
    """base64 mono PCM (float32 default, or int16) -> float32 ndarray at 16 kHz."""
    import numpy as np

    raw = base64.b64decode(data_b64)
    if (encoding or "").lower() in ("int16", "pcm16", "s16le"):
        audio = (np.frombuffer(raw, dtype="<i2").astype("float32") / 32768.0).astype("float32")
    else:
        audio = np.frombuffer(raw, dtype="<f4").astype("float32")
    target = 16000
    if sample_rate and sample_rate != target and audio.size:
        # Simple linear resample to the rate Bluye's STT expects.
        n_out = int(round(audio.size * target / sample_rate))
        if n_out > 0:
            x_old = np.linspace(0.0, 1.0, num=audio.size, endpoint=False)
            x_new = np.linspace(0.0, 1.0, num=n_out, endpoint=False)
            audio = np.interp(x_new, x_old, audio).astype("float32")
    return audio


async def ws_chat(websocket: WebSocket) -> None:
    await websocket.accept()
    turn: str | None = None  # READ-ONLY trace: current voice turn id
    pending_navigation_destination: str | None = None
    pending_navigation_cancel = False
    last_spoken_text = ""
    last_spoken_at = 0.0
    owner_id = f"ws-{id(websocket)}"
    send_lock = asyncio.Lock()
    # Per-connection, bounded context for Stage 1 understanding only.  This is
    # intentionally not persistent memory and is never sent to the client.
    understanding = InputUnderstandingEngine()
    emotional_controller = EmotionalController()
    recent_context: deque[ConversationTurn] = deque(maxlen=6)

    async def send_json(payload: dict) -> None:
        # Simulator guidance and client pings can land on the same clock tick.
        # Serialize ASGI sends so navigation never races the normal chat stream.
        async with send_lock:
            await websocket.send_json(payload)

    async def send_navigation_guidance(text: str) -> None:
        """Push navigation speech through the existing browser /tts playback path.

        Navigation updates happen outside normal Gemini turns. Always claim a
        fresh NAV-* turn after the dashboard is idle so guidance never reuses or
        preempts a conversation turn.
        """
        nonlocal turn, last_spoken_text, last_spoken_at
        while True:
            # A user turn wins over background guidance. Wait until its real
            # playback ends, then claim a fresh navigation-only turn.
            while dashboard.snapshot().get("turn_id") is not None:
                await asyncio.sleep(0.1)
            guidance_turn = f"NAV-{time.monotonic_ns()}"
            if dashboard.begin_turn(
                guidance_turn,
                owner_id,
                reply=text,
                assistant_text=text,
            ) is None:
                await asyncio.sleep(0.1)
                continue
            trace.log("NAV CLAIM", guidance_turn, guidance=text)
            dashboard.transition(guidance_turn, "thinking", "thinking")
            turn = guidance_turn
            last_spoken_text = text
            last_spoken_at = time.monotonic()
            break
        await send_json({
            "type": "navigation_guidance",
            "say": text,
            "turn_id": guidance_turn,
        })

    # Expose this connection's speaker to background tasks (Reminder Worker) so
    # they can speak through the existing TTS path without a new notification
    # system. Unregistered on disconnect in the finally below.
    speech_bridge.register(send_navigation_guidance)
    try:
        while True:
            msg = await websocket.receive_json()
            mtype = msg.get("type")

            # ---- keepalive: client heartbeat for long idle gaps ---------------
            if mtype == "ping":
                await send_json({"type": "pong", "turn_id": turn})
                continue

            # ---- passive dashboard signals (no Gemini / no reply) -------------
            if mtype in ("listening", "listening_start"):
                # voice client detected the user started speaking (VAD onset)
                requested_turn = (msg.get("turn_id") or "").strip()
                turn = requested_turn or trace.new_turn()
                if requested_turn:
                    trace.register_turn()
                if dashboard.begin_turn(turn, owner_id) is None:
                    await send_json({"type": "ignored", "turn_id": turn,
                                               "reason": "dashboard busy with a newer turn"})
                    turn = None
                    continue
                trace.log("LISTENING START", turn)
                trace.log("VAD START", turn)  # READ-ONLY
                await send_json({"type": "listening_start", "turn_id": turn})
                continue
            if mtype == "listening_end":
                msg_turn = (msg.get("turn_id") or "").strip()
                if msg_turn == turn:
                    trace.log("LISTENING END", turn, result="audio_sent")
                continue
            if mtype == "listening_cancel":
                # VAD onset fired but the utterance was rejected (too quiet/short)
                # → clear the listening state so the avatar doesn't stay stuck.
                msg_turn = (msg.get("turn_id") or "").strip()
                if msg_turn and msg_turn == turn:
                    trace.log("LISTENING END", turn, result="cancel")
                    trace.log("VAD END", turn, result="cancel")  # READ-ONLY
                    dashboard.transition(turn, "idle", "idle-default")
                    turn = None
                continue
            if mtype == "audio_start":
                msg_turn = (msg.get("turn_id") or "").strip()
                avatar_emotion = (msg.get("emotion") or "Talking").strip()
                if msg_turn == turn and dashboard.transition(turn, "speaking", avatar_emotion) is not None:
                    if turn.startswith("NAV-"):
                        trace.log("NAV AUDIO START", turn)
                    trace.log("AUDIO ONPLAY", turn)
                    trace.log("TALKING START", turn)
                continue
            if mtype == "playback_heartbeat":
                dashboard.playback_heartbeat((msg.get("turn_id") or "").strip())
                continue
            if mtype in ("audio_end", "playback_done"):
                # Actual browser playback ended/paused/failed → back to idle.
                msg_turn = (msg.get("turn_id") or "").strip()
                if msg_turn == turn and dashboard.transition(turn, "idle", "idle-default") is not None:
                    if turn.startswith("NAV-"):
                        trace.log("NAV AUDIO END", turn, reason=msg.get("reason", "ended"))
                    trace.log("AUDIO ONENDED", turn, reason=msg.get("reason", "ended"))
                    trace.log("IDLE", turn)
                    if turn.startswith("NAV-"):
                        trace.log("NAV RELEASE", turn, reason=msg.get("reason", "ended"))
                    turn = None
                    if pending_navigation_cancel:
                        pending_navigation_cancel = False
                        pending_navigation_destination = None
                    elif pending_navigation_destination:
                        pending_navigation_destination = None
                continue
            if mtype == "avatar":
                # frontend-driven avatar (e.g. the auto-start pickup line) — set
                # the dashboard state directly, no Gemini.
                requested_turn = (msg.get("turn_id") or "").strip()
                turn = requested_turn or trace.new_turn()
                startup_emotion = (msg.get("emotion") or "thinking").strip()
                startup_reply = msg.get("reply")
                if startup_reply:
                    last_spoken_text = str(startup_reply)
                    last_spoken_at = time.monotonic()
                dashboard.begin_turn(
                    turn,
                    owner_id,
                    emotion=startup_emotion,
                    reply=startup_reply,
                    assistant_text=startup_reply,
                )
                dashboard.transition(turn, "thinking", startup_emotion)
                continue

            # ---- resolve the user's text (typed, or transcribed audio) --------
            if mtype == "text":
                user_text = (msg.get("message") or "").strip()
            elif mtype == "audio_pcm16":
                msg_turn = (msg.get("turn_id") or "").strip()
                if msg_turn:
                    if turn != msg_turn:
                        await send_json({"type": "ignored", "turn_id": msg_turn,
                                                   "reason": "stale audio turn"})
                        continue
                else:
                    # Compatibility for older clients: claim a server-generated turn.
                    turn = trace.new_turn()
                    if dashboard.begin_turn(turn, owner_id) is None:
                        await send_json({"type": "ignored", "turn_id": turn,
                                                   "reason": "dashboard busy"})
                        turn = None
                        continue
                stt = runtime.get_audio_stt()
                text = None
                if stt is not None:
                    try:
                        audio = _decode_pcm(msg.get("data", ""), int(msg.get("sample_rate", 16000)),
                                            str(msg.get("encoding", "float32")))
                        trace.log("VAD END", turn, bytes=audio.nbytes)  # READ-ONLY
                        trace.log("AUDIO RECEIVED", turn, bytes=audio.nbytes)
                        has_real_speech = (
                            not _cfg.STT_VAD_PREFILTER
                            or await asyncio.to_thread(_has_real_speech, audio)
                        )
                        if not has_real_speech:
                            trace.log("STT SKIP", turn, reason="vad_prefilter_no_speech")
                        else:
                            trace.log("STT START", turn, model=_STT_MODEL, endpoint="generateContent")
                        _t = time.perf_counter()
                        # STT is a blocking call — run it off the event loop so the
                        # WebSocket keepalive isn't starved (prevents mid-convo drops).
                        text = await asyncio.to_thread(stt.transcribe, audio) if has_real_speech else None
                        _dt = time.perf_counter() - _t
                        if has_real_speech:
                            trace.record_latency("stt", _dt)
                            trace.gemini("STT", _STT_MODEL, "generateContent",
                                         "200" if text else "empty/429", _dt, turn)
                            trace.log("STT RESULT", turn, transcript=repr((text or "")[:60]),
                                      latency=f"{_dt:.2f}s")
                    except Exception as e:
                        trace.failure("STT", e, turn)
                        text = None
                user_text = (text or "").strip()
                # Drop STT hallucinations from noise/silence — do NOT reply to them,
                # and clear the listening state so the avatar returns to idle.
                if _is_noise_transcript(user_text):
                    # Still surface the RAW transcript + NAV_DEBUG: if a real nav
                    # command was mis-heard into "noise", this is the only place it
                    # is visible before it's discarded.
                    _nav_log.info("VOICE_TEXT=%s", user_text)
                    _nav_log.info("NAV_INTENT_DETECTED=false (transcript dropped: non-speech/hallucination)")
                    trace.mark_turn(False)  # READ-ONLY: turn ended with no usable transcript
                    ignored_turn = turn
                    dashboard.transition(ignored_turn, "idle", "idle-default")
                    await send_json({
                        "type": "nav_debug",
                        "transcript": user_text,
                        "nav_intent": False,
                        "action": None,
                        "destination": None,
                        "gps_connected": bool(mobile_gps.snapshot().get("connected")),
                        "reason": "noise_filtered",
                        "turn_id": ignored_turn,
                    })
                    await send_json({"type": "ignored", "text": user_text,
                                               "reason": "non-speech / STT hallucination",
                                               "turn_id": ignored_turn})
                    trace.log("LISTENING END", ignored_turn, result="ignored")
                    turn = None
                    continue
                if (
                    time.monotonic() - last_spoken_at <= _SELF_ECHO_WINDOW_S
                    and _is_self_echo_transcript(user_text, last_spoken_text)
                ):
                    _nav_log.info("VOICE_TEXT=%s", user_text)
                    _nav_log.info("NAV_INTENT_DETECTED=false (transcript dropped: self-echo)")
                    trace.mark_turn(False)
                    ignored_turn = turn
                    dashboard.transition(ignored_turn, "idle", "idle-default")
                    await send_json({
                        "type": "nav_debug",
                        "transcript": user_text,
                        "nav_intent": False,
                        "action": None,
                        "destination": None,
                        "gps_connected": bool(mobile_gps.snapshot().get("connected")),
                        "reason": "self_echo_filtered",
                        "turn_id": ignored_turn,
                    })
                    await send_json({"type": "ignored", "text": user_text,
                                               "reason": "self-echo filtered",
                                               "turn_id": ignored_turn})
                    trace.log("LISTENING END", ignored_turn, result="self_echo_filtered")
                    turn = None
                    continue
                dashboard.transition(turn, "thinking", "thinking", user_text=user_text)
                trace.log("THINKING START", turn)
                await send_json({"type": "transcript", "text": user_text,
                                           "turn_id": turn})
            else:
                await send_json({"type": "error", "message": f"unknown type: {mtype!r}",
                                           "turn_id": turn})
                continue

            if mtype == "text":
                requested_turn = (msg.get("turn_id") or "").strip()
                turn = requested_turn or trace.new_turn()
                if requested_turn:
                    trace.register_turn()
                if dashboard.begin_turn(turn, owner_id) is None:
                    await send_json({"type": "ignored", "turn_id": turn,
                                               "reason": "dashboard busy"})
                    turn = None
                    continue
                dashboard.transition(turn, "thinking", "thinking", user_text=user_text)
                trace.log("THINKING START", turn)

            if not user_text:
                await send_json({"type": "error", "message": "empty message",
                                           "turn_id": turn})
                continue

            # Stage 1: cheap local interpretation before command routing/Gemini.
            # It is observational in this stage: existing command and response
            # behaviour remains unchanged until the later controller integration.
            interpretation = understanding.interpret(user_text, tuple(recent_context))
            trace.log("INPUT UNDERSTANDING", turn,
                      intent=interpretation.intent,
                      affect=interpretation.user_affect.primary,
                      confidence=f"{interpretation.confidence:.2f}",
                      context=interpretation.context_used)
            trace.log("REACTION DIAG LOCAL", turn, input=repr(user_text),
                      language=interpretation.language, intent=interpretation.intent,
                      affect=interpretation.user_affect.primary,
                      humour=interpretation.signals.humour,
                      playful=interpretation.signals.playful_teasing,
                      confidence=f"{interpretation.confidence:.2f}")
            recent_context.append(ConversationTurn("user", user_text))

            # ---- voice-navigation trace (Steps 1-4, 7) -----------------------
            _nav_log.info("VOICE_TEXT=%s", user_text)

            # ---- real navigation: store start intent; Gemini/TTS still win ----
            nav_intent = bridge.detect_navigation_intent(user_text)
            _nav_log.info("NAV_INTENT_DETECTED=%s", "true" if nav_intent else "false")
            nav_destination = nav_intent.get("destination") if nav_intent else None
            gps_connected = bool(mobile_gps.snapshot().get("connected"))
            # Step 7: mirror the decision to the client so the whole path is
            # visible in the browser without reading server logs. Temporary.
            await send_json({
                "type": "nav_debug",
                "transcript": user_text,
                "nav_intent": bool(nav_intent),
                "action": nav_intent["action"] if nav_intent else None,
                "destination": nav_destination,
                "gps_connected": gps_connected,
                "turn_id": turn,
            })
            if nav_intent:
                if nav_intent["action"] == "stop":
                    pending_navigation_cancel = True
                    pending_navigation_destination = None
                    trace.log("NAV CANCEL PENDING", turn)
                    # Phase 4B: drop the real route immediately (map clears).
                    route_manager.stop()
                else:
                    pending_navigation_destination = nav_intent["destination"]
                    pending_navigation_cancel = False
                    _nav_log.info("PARSED_DESTINATION=%s", pending_navigation_destination)
                    # Step 4: log at the voice-flow boundary, right before the
                    # real route engine is invoked (route_manager.start).
                    _nav_log.info("ROUTE_START_REQUEST DESTINATION=%s",
                                  pending_navigation_destination)
                    trace.log("NAV PENDING", turn, destination=pending_navigation_destination)
                    # Phase 4B: compute the REAL route now (in the background) so
                    # the live map has a polyline by the time Bluye finishes the
                    # spoken line. The supervisor wrapper makes a silent
                    # GPS/geocode/route failure visible instead of dying inside
                    # a discarded task.
                    asyncio.create_task(
                        _supervised_route_start(pending_navigation_destination, turn)
                    )

            # ---- beast mode: deterministic, no Gemini call --------------------
            cmd = bridge.detect_beast_command(user_text)
            if cmd == "activate":
                runtime.beast.set(True)
                line = _beast_line(user_text, True)
                dashboard.set(mode="beast_activation", user_text=user_text, reply=line, assistant_text=line)
                last_spoken_text = line
                last_spoken_at = time.monotonic()
                await send_json({"type": "command", "command": "beast_activation", "mode": "beast", "say": line, "turn_id": turn})
                dashboard.set(mode="beast")
                continue
            if cmd == "deactivate":
                runtime.beast.set(False)
                line = _beast_line(user_text, False)
                dashboard.set(mode="beast_deactivation", user_text=user_text, reply=line, assistant_text=line)
                last_spoken_text = line
                last_spoken_at = time.monotonic()
                await send_json({"type": "command", "command": "beast_deactivation", "mode": "normal", "say": line, "turn_id": turn})
                dashboard.set(mode="normal")
                continue

            # ---- Android companion command (music/call/battery/contacts) ------
            # Deterministic, like beast: send the command to the phone, speak the
            # structured result, and skip Gemini entirely (no LLM, no memory write).
            phone_cmd = bridge.detect_phone_command(user_text)
            if phone_cmd:
                trace.log("PHONE_COMMAND_DETECTED", turn, action=phone_cmd["action"])
                if phone_cmd["action"] == "call.dial":
                    trace.log("CALL_DIAL_SENT", turn)
                result = await phone_bridge.send_command(
                    phone_cmd["action"], phone_cmd.get("params"))
                line = _phone_command_reply(
                    phone_cmd["action"], phone_cmd.get("params", {}), result)
                dashboard.transition(turn, "thinking", "thinking",
                                     reply=line, assistant_text=line)
                last_spoken_text = line
                last_spoken_at = time.monotonic()
                await send_json({"type": "sentence", "index": 0, "text": line,
                                           "turn_id": turn})
                await send_json({
                    "type": "done", "turn_id": turn, "reply": line,
                    "emotion": "playful", "avatar_emotion": "Talking",
                    "language": bridge.detect_language(line),
                    "mode": runtime.beast.mode,
                })
                trace.log("PHONE COMMAND", turn, action=phone_cmd["action"],
                          status=result.get("status"))
                trace.mark_turn(True)
                continue

            # ---- music / maps: show those panels ONLY when asked in voice -----
            ui = {} if nav_intent else bridge.detect_ui_intent(user_text)
            if ui:
                dashboard.set(**ui)

            # ---- generate the reply (same single Gemini call) ----------------
            # GeminiClient.stream is a BLOCKING generator. Run the whole generation
            # off the event loop (asyncio.to_thread) so WebSocket pings keep flowing
            # and the connection never drops mid-conversation. We then forward the
            # collected sentences (fast, non-blocking).
            client = runtime.get_gemini_client()
            trace.log("LLM START", turn, model=_LLM_MODEL, endpoint="streamGenerateContent")  # READ-ONLY
            _t = time.perf_counter()
            generation = None
            try:
                # Bound the generation so a stalled/rate-limited Gemini call can
                # NEVER hang the socket forever (the cause of "Bluye suddenly
                # stopped speaking"). The loop always recovers to a spoken reply.
                generation = await asyncio.wait_for(
                    asyncio.to_thread(client.stream_with_interpretation, user_text, interpretation),
                    timeout=30,
                )
                parts: list[str] = [generation.reply]
                stage2_interpretation = generation.interpretation.to_dict()
            except (asyncio.TimeoutError, Exception) as e:
                trace.failure("GEMINI", e, turn)  # READ-ONLY
                parts = []
                stage2_interpretation = None
            emotional_decision = emotional_controller.decide(
                generation.interpretation if generation is not None else None,
                interpretation,
                user_text,
            )
            trace.log("REACTION DIAG STAGE3", turn,
                      reaction=emotional_decision.reaction,
                      reason=emotional_decision.reaction_reason,
                      confidence=f"{emotional_decision.confidence:.2f}",
                      previous_reaction=getattr(emotional_controller, "_last_reaction", "UNKNOWN"))
            _audit_log.info(
                "[REACTION_AUDIT] decision_created turn_id=%s stage1_affect=%s stage1_intent=%s stage2_reaction=%s final_reaction=%s confidence=%.2f avatar_emotion=%s",
                turn,
                interpretation.user_affect.primary,
                interpretation.intent,
                generation.interpretation.reaction_candidate if generation is not None else "NONE",
                emotional_decision.reaction,
                emotional_decision.confidence,
                reaction_avatar_emotion(emotional_decision.reaction),
            )
            trace.log("REACTION_AUDIT decision_created", turn,
                      stage1_affect=interpretation.user_affect,
                      stage1_intent=interpretation.intent,
                      stage2_reaction=(generation.interpretation.reaction_candidate if generation is not None else "NONE"),
                      final_reaction=emotional_decision.reaction,
                      confidence=f"{emotional_decision.confidence:.2f}",
                      avatar_emotion=reaction_avatar_emotion(emotional_decision.reaction))
            for idx, sentence in enumerate(parts):
                await send_json({"type": "sentence", "index": idx, "text": sentence,
                                           "turn_id": turn})

            reply = " ".join(parts).strip()
            # Boundary guard: never speak/display Gemini's structured protocol
            # even if an upstream parser received a malformed delimiter.
            # Accept both protocol spellings. Older Gemini responses sometimes
            # emit single brackets, which otherwise leak into the UI/TTS.
            reply = re.sub(r"\[{1,2}/?BLUYE_REPLY\]{1,2}", "", reply, flags=re.I)
            reply = re.sub(r"\[\[BLUYE_META\]\].*?(?:\[\[/BLUYE_META\]\]|$)", "", reply, flags=re.I | re.S).strip()
            _dt = time.perf_counter() - _t
            trace.record_latency("llm", _dt)
            trace.gemini("LLM", _LLM_MODEL, "streamGenerateContent",  # READ-ONLY
                         "200" if reply else "empty/429", _dt, turn)
            trace.log("LLM RESPONSE", turn, tokens=f"~{len(reply.split())}",  # word-approx
                      latency=f"{_dt:.2f}s", reply=repr(reply[:60]))
            if not reply:
                # Graceful fallback so the avatar returns to talking→idle instead
                # of freezing mid-conversation on a thinking/blank state.
                reply = "Sorry, I lost that for a second — say it again?"
            # Reply text is ready, but the avatar remains THINKING through browser
            # TTS generation. Only the client's audio.onplay may enter speaking.
            dashboard.transition(
                turn,
                "thinking",
                "thinking",
                reply=reply,
                assistant_text=reply,
            )
            last_spoken_text = reply
            last_spoken_at = time.monotonic()
            trace.log("REPLY READY", turn)
            final_avatar_emotion = reaction_avatar_emotion(emotional_decision.reaction)
            trace.log("REACTION DIAG WS", turn,
                      avatar_emotion=final_avatar_emotion,
                      reaction=emotional_decision.reaction)
            await send_json({
                "type": "done",
                "turn_id": turn,
                "reply": reply,
                "emotion": bridge.derive_emotion(user_text, reply),
                "avatar_emotion": final_avatar_emotion,
                "interpretation": stage2_interpretation,
                "response_guard": {
                    "original_reply": getattr(generation, "original_reply", "") if generation is not None else "",
                    "intervened": bool(getattr(generation, "guard_intervened", False)) if generation is not None else False,
                    "reasons": list(getattr(generation, "guard_reasons", ())) if generation is not None else [],
                },
                "emotional_decision": emotional_decision.to_dict(),
                "language": bridge.detect_language(reply),
                "mode": runtime.beast.mode,
            })
            _audit_log.info(
                "[REACTION_AUDIT] websocket_payload_sent turn_id=%s type=done reaction=%s avatar_emotion=%s",
                turn,
                emotional_decision.reaction,
                final_avatar_emotion,
            )
            trace.log("REACTION_AUDIT websocket_payload_sent", turn,
                      type="done",
                      reaction=emotional_decision.reaction,
                      avatar_emotion=final_avatar_emotion)
            trace.log("FRONTEND SENT REPLY", turn)  # READ-ONLY
            # ---- background intelligence (Bluye V2) --------------------------
            # The reply is already flushed to the frontend above. This is a
            # non-blocking, fire-and-forget enqueue (microseconds) that hands the
            # turn to background workers — it NEVER blocks, awaits, or raises into
            # the conversation path. Zero added latency.
            publish_conversation_finished(
                user_text=user_text,
                assistant_reply=reply,
                turn_id=turn,
                timestamp=time.time(),
                gps=mobile_gps.snapshot(),
                language=bridge.detect_language(reply),
            )
            recent_context.append(ConversationTurn("assistant", reply))
            trace.mark_turn(True)                   # READ-ONLY: turn completed
    except WebSocketDisconnect:
        return
    except Exception as e:  # never let one bad frame kill the socket silently
        trace.failure("WEBSOCKET", e, turn)  # READ-ONLY
        try:
            await send_json({"type": "error", "message": str(e),
                                       "turn_id": turn})
        except Exception:
            pass
    finally:
        speech_bridge.unregister(send_navigation_guidance)
        dashboard.owner_disconnected(owner_id)
