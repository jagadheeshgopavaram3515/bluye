"""
FastAPI surface for Bluye v1.0 (ADDITIVE Ã¢â‚¬â€ the voice engine is frozen).

This HTTP layer sits IN FRONT of the same, unchanged brain:
  * /chat       reuses GeminiClient.stream() Ã¢â‚¬â€ the exact single Gemini generation
                the CLI/voice turn makes (text in -> reply/emotion/language/mode).
  * /ws/chat    same brain, but STREAMS sentences as they are generated (desktop-
                speed talking) and accepts mic audio (Bluye's own Telugu/Hindi STT).
  * /tts        Bluye's real multilingual voice (edge-tts) for a given text.
No prompt, memory, STT, TTS, realtime or pipeline code is touched, and NO extra
Gemini call is added. emotion/language are derived locally; beast mode is
server-side state (shared with /ws via api.runtime).

Run it WITHOUT disturbing the voice app:
    python api_server.py                 # from backend/
    # or: uvicorn api.fastapi_app:app --host 0.0.0.0 --port 8085

The voice/CLI entrypoint (main.py) is completely independent and unchanged.
"""
from __future__ import annotations

import os
import time
from datetime import datetime, timezone

from fastapi import (
    FastAPI, File, HTTPException, Response, UploadFile, WebSocket, WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from api import bridge, runtime, trace
from assistant import config
from api.dashboard import dashboard
from api.mobile_gps import mobile_gps, ws_mobile
from api.phone_bridge import phone_bridge
from api.websocket import ws_chat
from navigation import clarification_agent, personal_places
from navigation.route_manager import route_manager

_HERE = os.path.dirname(__file__)


class NavigationTestRequest(BaseModel):
    """Body for the temporary POST /api/navigation/test debug endpoint."""

    destination: str = Field(..., min_length=1, description="Place to route to")


class PersonalPlaceRequest(BaseModel):
    """Body for PUT /api/navigation/places/{slot} Ã¢â‚¬â€ a saved place (V4)."""

    name: str = Field("", description="Display label, e.g. 'Home'")
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)


class ClarificationChoiceRequest(BaseModel):
    index: int = Field(..., ge=0, description="Clarification option index")


async def ws_dashboard(ws: WebSocket) -> None:
    """Real-time dashboard state push. Sends the snapshot on connect, then every
    change. The dashboard is a passive observer Ã¢â‚¬â€ it sends nothing back."""
    await ws.accept()
    client = getattr(ws, "client", None)
    cid = f"{getattr(client, 'host', '?')}:{getattr(client, 'port', '?')}"
    trace.frontend_connected(cid, getattr(client, "host", "?"))  # READ-ONLY
    q = dashboard.subscribe()
    try:
        await ws.send_json(dashboard.snapshot())
        while True:
            snap = await q.get()
            await ws.send_json(snap)
    except (WebSocketDisconnect, Exception):
        pass
    finally:
        dashboard.unsubscribe(q)
        trace.frontend_disconnected(cid)  # READ-ONLY


# ---- request / response models ----------------------------------------------
class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, description="User's text message.")


class ChatResponse(BaseModel):
    reply: str
    emotion: str
    language: str
    mode: str


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, description="Text to speak.")
    turn_id: str | None = Field(default=None, description="Dashboard turn ownership token.")


async def _synth_mp3(text: str) -> bytes:
    """Bluye's own Edge-TTS voice for this text (script-auto voice). Returns MP3."""
    import edge_tts  # type: ignore[import-not-found]  # in requirements; resolved at runtime
    from assistant.tts.engine import detect_voice

    voice = detect_voice(text)
    communicate = edge_tts.Communicate(text, voice)
    buf = bytearray()
    async for chunk in communicate.stream():
        if chunk.get("type") == "audio":
            buf.extend(chunk["data"])
    return bytes(buf)


def create_app() -> FastAPI:
    app = FastAPI(title="Bluye API", version="1.0", description="Additive HTTP surface for Bluye v1.0.")

    @app.on_event("startup")
    async def _start_watchdog() -> None:
        # Recover disconnected owners and playback that stopped heartbeating.
        import asyncio
        trace.boot_audit()              # READ-ONLY: BLUYE_TRACE startup audit
        trace.init("FastAPI")
        trace.init("Dashboard")
        trace.init("WebSocket")
        trace.init("MobileGPS")
        asyncio.create_task(dashboard.run_watchdog())
        asyncio.create_task(route_manager.run_monitoring_loop())
        # Background-intelligence bus (Bluye V2): runs entirely after each turn.
        # Isolated so a failure here never affects the conversation pipeline.
        try:
            from assistant.events import start_background_intelligence
            start_background_intelligence()
        except Exception as exc:  # noqa: BLE001
            trace.failure("BACKGROUND_INTELLIGENCE_START", exc)
        # Companion Reminder Worker: speaks routine nudges via the existing TTS
        # path only while a frontend is connected. Async, never blocks a turn.
        try:
            from assistant.reminders.companion import run_reminder_loop
            asyncio.create_task(run_reminder_loop())
        except Exception as exc:  # noqa: BLE001
            trace.failure("REMINDER_WORKER_START", exc)

    @app.on_event("shutdown")
    async def _trace_summary() -> None:
        trace.summary()                 # READ-ONLY: BLUYE_TRACE session summary

    # Allow the avatar frontend (e.g. http://localhost:3000) to call the API.
    app.add_middleware(
        CORSMiddleware, allow_origins=["*"], allow_credentials=False,
        allow_methods=["*"], allow_headers=["*"],
    )

    @app.get("/")
    def index():
        """Voice-in / voice-out test page (served same-origin, so no CORS issues)."""
        return FileResponse(os.path.join(_HERE, "webtest.html"))

    @app.get("/health")
    def health():
        return {"status": "ok", "mode": runtime.beast.mode}

    @app.post("/chat")
    def chat(req: ChatRequest):
        message = req.message.strip()

        # 1) Beast mode is deterministic state Ã¢â‚¬â€ handled BEFORE any Gemini call.
        cmd = bridge.detect_beast_command(message)
        if cmd == "activate":
            runtime.beast.set(True)
            return {"command": "beast_activation", "mode": "beast"}
        if cmd == "deactivate":
            runtime.beast.set(False)
            return {"command": "beast_deactivation", "mode": "normal"}

        # 2) Normal turn: the SAME single Gemini generation the CLI makes.
        client = runtime.get_gemini_client()
        reply = " ".join(chunk for chunk in client.stream(message)).strip()

        # 3) Derive the avatar fields locally Ã¢â‚¬â€ NO extra Gemini call.
        return ChatResponse(
            reply=reply,
            emotion=bridge.derive_emotion(message, reply),
            language=bridge.detect_language(reply),
            mode=runtime.beast.mode,
        )

    async def _tts_response(text: str, turn_id: str | None = None):
        import time as _t
        from assistant.tts.engine import detect_voice
        t0 = _t.perf_counter()
        trace.log("TTS START", turn_id,
                  voice=detect_voice((text or "").strip()) if trace.enabled() else None)
        try:
            audio = await _synth_mp3((text or "").strip())
        except Exception as e:
            trace.failure("TTS", e, turn_id)
            return Response(content=f"tts unavailable: {e}", status_code=503, media_type="text/plain")
        dt = _t.perf_counter() - t0
        trace.record_latency("tts", dt)
        trace.log("TTS COMPLETE", turn_id, bytes=len(audio), duration=f"{dt:.2f}s")
        return Response(content=audio, media_type="audio/mpeg")

    @app.get("/tts")
    async def tts_get(text: str = ""):
        """Browser-friendly: GET /tts?text=hello -> MP3 (plays inline in the browser).
        A bare GET /tts (no text) returns a usage hint instead of a 422 error."""
        if not text.strip():
            return {"usage": "GET /tts?text=your+words  ->  returns MP3 audio (Bluye speaking)."}
        return await _tts_response(text)

    @app.post("/tts")
    async def tts(req: TTSRequest):
        """Return MP3 audio of `text` in Bluye's voice (en/hi/te auto by script)."""
        return await _tts_response(req.text, req.turn_id)

    @app.post("/stt")
    async def stt(file: UploadFile = File(...)):
        """VOICE INPUT (testing helper): upload an audio file (wav/mp3/flac/ogg)
        -> Bluye's own STT transcript. This is the speech-IN side; /tts is speech-OUT.
        (In production the frontend streams mic audio to /ws/chat instead.)"""
        raw = await file.read()
        try:
            import miniaudio  # type: ignore[import-not-found]  # in requirements; resolved at runtime
            import numpy as np
            dec = miniaudio.decode(
                raw, output_format=miniaudio.SampleFormat.FLOAT32,
                nchannels=1, sample_rate=16000,
            )
            audio = np.array(dec.samples, dtype="float32")
        except Exception as e:
            return {"transcript": "", "error": f"could not decode audio: {e}"}
        text = (runtime.get_audio_stt().transcribe(audio) or "").strip()
        return {"transcript": text, "language": bridge.detect_language(text)}

    @app.get("/api/dashboard/state")
    def dashboard_state():
        """Current dashboard snapshot (reconnect recovery; WS is primary)."""
        return dashboard.snapshot()

    @app.get("/api/mobile/location")
    def mobile_location():
        """Latest phone GPS fix. `connected` is False after 10s of no updates."""
        return mobile_gps.snapshot()

    @app.get("/api/mobile/gps-status")
    def mobile_gps_status():
        """Read-only GPS diagnostics derived from the existing mobile GPS state."""
        snap = mobile_gps.snapshot()
        last_update = snap.get("last_update")
        age = None
        timestamp = None
        if last_update is not None:
            try:
                last_update_f = float(last_update)
                age = max(0.0, time.time() - last_update_f)
                timestamp = datetime.fromtimestamp(last_update_f, timezone.utc).isoformat()
            except (TypeError, ValueError, OSError):
                age = None
                timestamp = None
        connected = bool(snap.get("connected"))
        has_fix = snap.get("latitude") is not None and snap.get("longitude") is not None
        timeout_s = float(config.MOBILE_GPS_TIMEOUT_SECONDS)
        if connected:
            status = "available"
            reason = None
        elif has_fix:
            status = "timeout"
            reason = "No gps_update received within timeout threshold"
        else:
            status = "no_fix"
            reason = "No gps_update has been received yet"
        mobile_connected = phone_bridge.is_active()
        return {
            "available": connected,
            "status": status,
            "last_update_age_seconds": age,
            "last_update_timestamp": timestamp,
            "last_update_epoch_seconds": last_update,
            "timeout_seconds": timeout_s,
            "connected": connected,
            "mobile_connected": mobile_connected,
            "websocket_connected": mobile_connected,
            "latitude": snap.get("latitude"),
            "longitude": snap.get("longitude"),
            "reason": reason,
        }

    @app.get("/api/navigation/route")
    def navigation_route(response: Response):
        """Active real route (Phase 4B): polyline, ETA, remaining distance, next
        instruction Ã¢â‚¬â€ computed live against the phone's latest GPS fix. `active`
        is False when no route is set. The ORS key is never exposed here.

        Always the LIVE navigation_state snapshot Ã¢â‚¬â€ never a stale/cached route.
        Explicit no-store headers stop any browser/proxy from serving an old
        route after the destination changes (STEP 4)."""
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        snap = route_manager.snapshot()
        snap["clarification"] = clarification_agent.snapshot()
        return snap

    @app.delete("/api/navigation/route")
    def navigation_route_clear(response: Response):
        """Clear the active route. Used by voice 'stop navigation' and QA/manual
        recovery so stale in-memory routes never keep the dashboard nav UI open."""
        route_manager.stop()
        clarification_agent.clear()
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        return route_manager.snapshot()

    @app.get("/api/navigation/clarification")
    def navigation_clarification():
        return clarification_agent.snapshot()

    @app.post("/api/navigation/clarification")
    async def navigation_choose_clarification(req: ClarificationChoiceRequest):
        geo = clarification_agent.choose(req.index)
        if geo is None:
            raise HTTPException(status_code=404, detail="No clarification option found")
        clarification_agent.clear()
        started = await route_manager.start_geocoded(geo.display_name, geo)
        return {"started": started, **route_manager.snapshot()}

    # ---- Personal places (V4, STEP 7): backend storage + APIs, no dashboard ----
    @app.get("/api/navigation/places")
    def navigation_places():
        """All saved personal places (Home / Office / Gym / Favourite Cafe)."""
        return {"slots": list(personal_places.SLOTS), "places": personal_places.get_all()}

    @app.put("/api/navigation/places/{slot}")
    def navigation_set_place(slot: str, req: PersonalPlaceRequest):
        """Create/replace a saved place. 400 if the slot name is unknown."""
        try:
            record = personal_places.set_place(
                slot, req.name, req.latitude, req.longitude)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return {"slot": personal_places._normalise_slot(slot), "place": record}

    @app.delete("/api/navigation/places/{slot}")
    def navigation_delete_place(slot: str):
        """Remove a saved place. `removed` is False if it wasn't set."""
        return {"slot": personal_places._normalise_slot(slot),
                "removed": personal_places.delete(slot)}

    @app.post("/api/navigation/test")
    async def navigation_test(req: NavigationTestRequest):
        """TEMP DEBUG: start a REAL route without voice. Calls the exact same
        route_manager.start() the voice path uses, so the pipeline logs
        (ROUTE_START_REQUEST -> GPS_CONNECTED -> ROUTE_GEOCODE -> ROUTE_CREATED |
        ROUTE_FAILED reason=...) fire identically. Returns whether the route
        activated plus the live route snapshot (active/polyline/eta/steps)."""
        started, timings = await route_manager.start_profiled(req.destination)
        return {"started": bool(started), "timings": timings, **route_manager.snapshot()}

    # Streaming voice/chat WebSocket (desktop-speed sentence streaming + audio STT).
    app.add_api_websocket_route("/ws/chat", ws_chat)
    # Passive real-time state feed for the avatar dashboard.
    app.add_api_websocket_route("/ws/dashboard", ws_dashboard)
    # Phone GPS provider Ã¢â€ â€™ Pi navigation brain (receive-only location bridge).
    app.add_api_websocket_route("/ws/mobile", ws_mobile)

    return app


# Module-level app for `uvicorn api.fastapi_app:app`.
app = create_app()
