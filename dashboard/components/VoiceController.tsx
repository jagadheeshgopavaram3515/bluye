"use client";

import { useEffect, useRef, useState } from "react";

const API = process.env.NEXT_PUBLIC_BLUYE_API ?? "http://localhost:8080";
const WS_URL = API.replace(/^http/i, "ws") + "/ws/chat";
const PICKUP_LINE = "Hey, I'm here. Where are we headed?";

// VAD thresholds — EXACT values from the proven webtest.html hands-free path.
// autoGainControl ON (browser default) keeps the mic level healthy so these
// fixed thresholds work without any calibration/adaptation/gain.
const VAD_START = 0.035; // begin an utterance above this RMS
const VAD_STOP = 0.018; // below this = silence
// Adaptive end-of-turn silence. Short replies end after exactly VAD_SILENCE_MS
// (no added latency); only utterances LONGER than VAD_SILENCE_GROW_AFTER_MS get
// extra tolerance, so a mid-sentence pause in a long message won't cut it off.
// The window is frozen the instant speech stops (see below) so it can never
// inflate while we wait — that runaway was the source of the extra ~2s latency.
const VAD_SILENCE_MS = 650; // base trailing silence — quick answers end this fast
const VAD_SILENCE_MAX_MS = 2000; // cap once an utterance is long
const VAD_SILENCE_GROW_AFTER_MS = 1500; // speech shorter than this uses the base unchanged
const VAD_SILENCE_GROW_MS_PER_SEC = 180; // +tolerance per second spoken beyond that
const VAD_MIN_MS = 320; // shortest utterance that counts as speech
const ECHO_COOLDOWN_MS = 350; // brief post-playback guard before listening resumes
const VAD_PEAK_MIN = 0.08; // utterance must contain a real, loud speech peak

type NavigationGuidance = { text: string; turnId: string };

/**
 * VoiceController — makes the dashboard its OWN voice client (not just observer).
 *
 *  - opens /ws/chat, captures the mic with the SAME simple browser VAD as the
 *    proven webtest.html (onset → listening, silence → audio_pcm16)
 *  - on load, speaks a pickup line and begins hands-free listening (no button)
 *  - plays Bluye's TTS reply and signals listening / playback_done
 *
 * The avatar + state still come from /ws/dashboard (this component does not draw
 * the avatar). Kiosk: launch chromium with --autoplay-policy=no-user-gesture-
 * required and pre-granted mic so it starts with zero taps. In a normal browser
 * a single tap anywhere unlocks audio/mic.
 */
export default function VoiceController({
  onPlaybackState,
}: {
  onPlaybackState?: (state: "speaking" | "idle", emotion?: string, turnId?: string | null) => void;
}) {
  const [needTap, setNeedTap] = useState(false);
  const needTapRef = useRef(false);
  const wsRef = useRef<WebSocket | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const speakingRef = useRef(false);
  const busyRef = useRef(false);
  const currentTurnRef = useRef<string | null>(null);
  const turnSeqRef = useRef(0);
  const playbackStartedRef = useRef(false);
  const playbackHeartbeatRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const cooldownRef = useRef(0);
  const micStarted = useRef(false);
  const guidanceQueueRef = useRef<NavigationGuidance[]>([]);
  const wsOpenWaitersRef = useRef<((open: boolean) => void)[]>([]);
  // Hold the audio graph in refs so it can NEVER be garbage-collected mid-session
  // (mirrors webtest.html's module-level vars; a GC'd ctx/proc kills the mic).
  const ctxRef = useRef<AudioContext | null>(null);
  const nodesRef = useRef<{
    src?: MediaStreamAudioSourceNode;
    proc?: ScriptProcessorNode;
    mute?: GainNode;
    stream?: MediaStream;
  }>({});
  const lastUrlRef = useRef<string | null>(null);

  // ---- /ws/chat (drive the conversation) ----
  useEffect(() => {
    let stopped = false;
    let reconnectTimer: number | undefined;
    function connect() {
      if (stopped) return;
      const ws = new WebSocket(WS_URL);
      wsRef.current = ws;
      ws.onopen = () => {
        const waiters = wsOpenWaitersRef.current.splice(0);
        waiters.forEach((resolve) => resolve(true));
      };
      ws.onmessage = (e) => {
        try {
          const m = JSON.parse(e.data);
          if (m.type !== "pong") console.log("[CLIENT] received type=" + m.type); // STAGE 12 (temp)
          if (m.type === "navigation_guidance" && m.say && m.turn_id) {
            enqueueNavigationGuidance(m.say, m.turn_id);
          } else if (m.type === "navigation_clear") {
            clearNavigationGuidance();
          } else if (m.type === "done" && m.reply && m.turn_id === currentTurnRef.current) {
            console.log("[CLIENT] received assistant reply"); // STAGE 12 (temp)
            console.log("[REACTION_DIAG] frontend_done", {
              turn_id: m.turn_id,
              avatar_emotion: m.avatar_emotion ?? "Talking",
              emotional_reaction: m.emotional_decision?.reaction ?? "UNKNOWN",
            });
            const reactionEmotion = m.emotional_decision?.reaction === "HUNGRY"
              ? "hungry"
              : m.emotional_decision?.reaction === "LAUGH"
                ? "laughing"
                : m.avatar_emotion ?? "Talking";
            console.log("[REACTION_AUDIT] websocket_done_received", {
              turn_id: m.turn_id,
              avatar_emotion: m.avatar_emotion ?? "Talking",
              emotional_reaction: m.emotional_decision?.reaction ?? "NONE",
              resolved_emotion: reactionEmotion,
            });
            speak(m.reply, m.turn_id, reactionEmotion);
          } else if (m.type === "command" && m.say && m.turn_id === currentTurnRef.current) {
            speak(m.say, m.turn_id, "Talking");
          } else if (m.type === "ignored" && m.turn_id === currentTurnRef.current) {
            releaseTurn(m.turn_id);
          }
        } catch {
          /* ignore */
        }
      };
      ws.onclose = () => {
        const waiters = wsOpenWaitersRef.current.splice(0);
        waiters.forEach((resolve) => resolve(false));
        const activeTurn = currentTurnRef.current;
        if (activeTurn) {
          releaseTurn(activeTurn);
          audioRef.current?.pause();
        }
        if (!stopped) reconnectTimer = window.setTimeout(connect, 1200);
      };
      ws.onerror = () => {
        try {
          ws.close();
        } catch {
          /* noop */
        }
      };
    }
    connect();
    // App-level heartbeat: keeps the chat socket warm through long silent gaps.
    const ping = window.setInterval(() => wsSend({ type: "ping" }), 25000);
    return () => {
      stopped = true;
      window.clearTimeout(reconnectTimer);
      window.clearInterval(ping);
      try {
        wsRef.current?.close();
      } catch {
        /* noop */
      }
      clearPlaybackHeartbeat();
      audioRef.current?.pause();
    };
  }, []);

  function wsSend(obj: unknown): boolean {
    const ws = wsRef.current;
    const t = (obj as { type?: string })?.type;
    if (ws && ws.readyState === 1) {
      console.log("[CLIENT] websocket send type=" + t); // STAGE 4 (temp)
      ws.send(JSON.stringify(obj));
      return true;
    } else {
      console.log("[CLIENT] websocket send DROPPED type=" + t + " readyState=" + (ws ? ws.readyState : "none")); // STAGE 4 (temp)
      return false;
    }
  }

  function waitForWsOpen(timeoutMs = 3000): Promise<boolean> {
    const ws = wsRef.current;
    if (ws?.readyState === WebSocket.OPEN) return Promise.resolve(true);
    return new Promise((resolve) => {
      const timer = window.setTimeout(() => {
        wsOpenWaitersRef.current = wsOpenWaitersRef.current.filter((fn) => fn !== done);
        resolve(false);
      }, timeoutMs);
      const done = (open: boolean) => {
        window.clearTimeout(timer);
        resolve(open);
      };
      wsOpenWaitersRef.current.push(done);
    });
  }

  function newTurnId(): string {
    turnSeqRef.current += 1;
    return `TURN-${String(turnSeqRef.current).padStart(4, "0")}`;
  }

  function clearPlaybackHeartbeat() {
    if (playbackHeartbeatRef.current) {
      clearInterval(playbackHeartbeatRef.current);
      playbackHeartbeatRef.current = null;
    }
  }

  function releaseTurn(turnId: string) {
    if (currentTurnRef.current !== turnId) return;
    clearPlaybackHeartbeat();
    playbackStartedRef.current = false;
    speakingRef.current = false;
    busyRef.current = false;
    currentTurnRef.current = null;
    flushNavigationGuidance();
  }

  function navigationCanSpeak(): boolean {
    return !currentTurnRef.current && !speakingRef.current && !busyRef.current;
  }

  function enqueueNavigationGuidance(text: string, turnId: string) {
    guidanceQueueRef.current.push({ text, turnId });
    flushNavigationGuidance();
  }

  function clearNavigationGuidance() {
    guidanceQueueRef.current = [];
    const activeTurn = currentTurnRef.current;
    if (activeTurn?.startsWith("NAV-")) {
      audioRef.current?.pause();
      releaseTurn(activeTurn);
    }
  }

  function flushNavigationGuidance() {
    if (!navigationCanSpeak()) {
      return;
    }
    const next = guidanceQueueRef.current.shift();
    if (!next) return;
    playNavigationGuidance(next.text, next.turnId);
  }

  function playNavigationGuidance(text: string, turnId: string) {
    if (!navigationCanSpeak()) {
      guidanceQueueRef.current.unshift({ text, turnId });
      return;
    }
    currentTurnRef.current = turnId;
    busyRef.current = true;
    playbackStartedRef.current = false;
    void speak(text, turnId, "Talking");
  }

  // ---- TTS playback (Bluye's real voice) ----
  async function speak(text: string, turnId: string, emotion: string): Promise<boolean> {
    const isGatedReaction = emotion === "hungry" || emotion === "laughing";
    const postReactionEmotion = isGatedReaction ? "Talking" : emotion;
    const mappedReaction = emotion === "laughing"
      ? "LAUGH"
      : emotion === "anger"
        ? "MOCK_ANNOYED"
        : emotion === "hungry"
          ? "HUNGRY"
          : "NONE";

    try {
      // Start LAUGH / HUNGRY reaction independently of /tts fetch so a TTS
      // failure can never suppress a valid reaction or freeze avatar state.
      const reactionGatePromise = isGatedReaction
        ? new Promise<boolean>((resolve) => {
            let settled = false;
            const cleanup = () => {
              window.removeEventListener("bluye-reaction-complete", onComplete);
              window.clearTimeout(timer);
            };
            const finish = (ok: boolean) => {
              if (settled) return;
              settled = true;
              cleanup();
              resolve(ok);
            };
            const onComplete = (event: Event) => {
              const detail = (event as CustomEvent<{ clip?: string; completed?: boolean; reason?: string; turnId?: string | null }>).detail;
              if (detail?.clip !== emotion) {
                console.log("[REACTION_AUDIT] stale_event_ignored", { turn_id: turnId, expected_clip: emotion, received_clip: detail?.clip });
                return;
              }
              if (detail?.turnId && detail.turnId !== turnId) {
                console.log("[REACTION_AUDIT] stale_event_ignored", { turn_id: turnId, received_turn_id: detail.turnId, clip: detail.clip });
                return;
              }
              finish(detail.completed === true);
            };
            const timer = window.setTimeout(() => {
              console.warn("[REACTION_AUDIT] reaction_timeout", { turn_id: turnId, emotion, timeout_ms: 30000 });
              finish(false);
            }, 30000);
            window.addEventListener("bluye-reaction-complete", onComplete);
            console.log("[REACTION_AUDIT] reaction_gate_started", { turn_id: turnId, emotion });
            onPlaybackState?.("speaking", emotion, turnId);
          })
        : null;

      let blob: Blob | null = null;
      let ttsFailed = false;
      try {
        const r = await fetch(API + "/tts", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text, turn_id: turnId }),
        });
        if (!r.ok) {
          console.error("[REACTION_AUDIT] tts_http_error", { turn_id: turnId, status: r.status, emotion });
          ttsFailed = true;
        } else {
          blob = await r.blob();
        }
      } catch (err) {
        console.error("[REACTION_AUDIT] tts_fetch_error", {
          turn_id: turnId,
          emotion,
          message: err instanceof Error ? err.message : String(err),
        });
        ttsFailed = true;
      }

      if (reactionGatePromise) {
        const completed = await reactionGatePromise;
        if (currentTurnRef.current !== turnId) {
          console.warn("[REACTION_AUDIT] stale_event_ignored", { turn_id: turnId, stage: "after_reaction_gate", active_turn: currentTurnRef.current });
          return false;
        }
        if (!completed && !ttsFailed) {
          // A cancelled/failed reaction must not strand the reply.
          onPlaybackState?.("speaking", "Talking", turnId);
        }
      }

      if (ttsFailed || !blob) {
        if (isGatedReaction && currentTurnRef.current === turnId) {
          onPlaybackState?.("idle", undefined, turnId);
        }
        wsSend({ type: "audio_end", turn_id: turnId, reason: "tts_error" });
        releaseTurn(turnId);
        return false;
      }

      if (currentTurnRef.current !== turnId) {
        console.warn("[REACTION_AUDIT] stale_event_ignored", { turn_id: turnId, stage: "after_tts_fetch", active_turn: currentTurnRef.current });
        return false;
      }
      const a = audioRef.current ?? new Audio();
      audioRef.current = a;
      a.onplay = () => {
        if (currentTurnRef.current !== turnId) {
          a.pause();
          return;
        }
        if (playbackStartedRef.current) return;
        playbackStartedRef.current = true;
        console.log("[REACTION_DIAG] frontend_playback_start", {
          turn_id: turnId,
          emotion: postReactionEmotion,
          mapped_reaction: mappedReaction,
        });
        console.log("[REACTION_AUDIT] tts_onplay", {
          turn_id: turnId,
          emotion: postReactionEmotion,
          original_reaction_emotion: emotion,
          mapped_reaction: mappedReaction,
        });
        speakingRef.current = true;
        // Drive the sibling avatar immediately from the browser's real audio
        // event. After a gated reaction completes, switch emotion to Talking so
        // the reaction video/audio never restart over Edge TTS playback.
        onPlaybackState?.("speaking", postReactionEmotion, turnId);
        wsSend({ type: "audio_start", turn_id: turnId, emotion: postReactionEmotion });
        clearPlaybackHeartbeat();
        playbackHeartbeatRef.current = setInterval(
          () => wsSend({ type: "playback_heartbeat", turn_id: turnId }),
          3000
        );
      };
      a.onended = () => {
        cooldownRef.current = performance.now() + ECHO_COOLDOWN_MS; // let echo die
        onPlaybackState?.("idle", undefined, turnId);
        wsSend({ type: "audio_end", turn_id: turnId, reason: "ended" });
        releaseTurn(turnId);
      };
      a.onpause = () => {
        cooldownRef.current = performance.now() + ECHO_COOLDOWN_MS;
        if (playbackStartedRef.current && currentTurnRef.current === turnId) {
          onPlaybackState?.("idle", undefined, turnId);
          wsSend({ type: "audio_end", turn_id: turnId, reason: "paused" });
          releaseTurn(turnId);
        }
      };
      a.onerror = () => {
        console.error("[REACTION_AUDIT] audio_error", { turn_id: turnId, source: "tts", emotion: postReactionEmotion });
        onPlaybackState?.("idle", undefined, turnId);
        wsSend({ type: "audio_end", turn_id: turnId, reason: "playback_error" });
        releaseTurn(turnId);
      };
      // Revoke the previous clip's URL so long conversations don't leak memory.
      if (lastUrlRef.current) {
        try {
          URL.revokeObjectURL(lastUrlRef.current);
        } catch {
          /* noop */
        }
      }
      const url = URL.createObjectURL(blob);
      lastUrlRef.current = url;
      a.src = url;
      console.log("[REACTION_AUDIT] tts_play_called", {
        turn_id: turnId,
        emotion: postReactionEmotion,
        original_reaction_emotion: emotion,
      });
      await a.play(); // throws if autoplay is blocked
      return true;
    } catch {
      if (isGatedReaction && currentTurnRef.current === turnId) {
        onPlaybackState?.("idle", undefined, turnId);
      }
      wsSend({ type: "audio_end", turn_id: turnId, reason: "playback_error" });
      releaseTurn(turnId);
      return false;
    }
  }

  // ---- mic capture + VAD (identical behavior to webtest.html hands-free) ----
  function i16b64(f32: Float32Array): string {
    const i16 = new Int16Array(f32.length);
    for (let i = 0; i < f32.length; i++) {
      const v = Math.max(-1, Math.min(1, f32[i]));
      i16[i] = v < 0 ? v * 0x8000 : v * 0x7fff;
    }
    const u8 = new Uint8Array(i16.buffer);
    let s = "";
    const CH = 0x8000;
    for (let i = 0; i < u8.length; i += CH) {
      s += String.fromCharCode.apply(null, Array.from(u8.subarray(i, i + CH)));
    }
    return btoa(s);
  }

  async function initMic(): Promise<boolean> {
    if (micStarted.current) return true;
    let stream: MediaStream;
    try {
      // Same constraints as the working webtest page: browser default processing
      // (autoGainControl ON) so the mic level is healthy for the fixed thresholds.
      stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
    } catch {
      return false;
    }
    const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    const ctx = new Ctx();
    try {
      await ctx.resume();
    } catch {
      /* noop */
    }
    const rate = ctx.sampleRate;
    const source = ctx.createMediaStreamSource(stream);
    const proc = ctx.createScriptProcessor(4096, 1, 1);

    // VAD state (closure-local, exactly like webtest.html).
    let vSpeaking = false;
    let vFrames: Float32Array[] = [];
    let vSilenceAt = 0;
    let vSilenceNeeded = 0; // end-of-turn window, frozen when speech stops
    let vSpeechAt = 0;
    let vPeak = 0;
    let listeningSent = false; // SAFETY: every "listening" must reach audio OR cancel
    let frameCount = 0; // STAGE 1: throttle the rms log

    const cancelListening = () => {
      if (listeningSent) {
        console.log("[VAD] listening cancel");
        const turnId = currentTurnRef.current;
        if (turnId) {
          wsSend({ type: "listening_cancel", turn_id: turnId });
          releaseTurn(turnId);
        }
        listeningSent = false;
      }
    };
    const emit = () => {
      const len = vFrames.reduce((a, c) => a + c.length, 0);
      if (!len) {
        cancelListening();
        return;
      }
      const b = new Float32Array(len);
      let off = 0;
      for (const c of vFrames) {
        b.set(c, off);
        off += c.length;
      }
      // STAGE 3 (temp)
      console.log(`[CLIENT] sending audio_pcm16 duration=${(b.length / rate).toFixed(2)}s bytes=${b.length * 2}`);
      const turnId = currentTurnRef.current;
      if (!turnId) return;
      wsSend({ type: "listening_end", turn_id: turnId });
      if (!wsSend({ type: "audio_pcm16", turn_id: turnId, sample_rate: rate, encoding: "int16", data: i16b64(b) })) {
        releaseTurn(turnId);
      }
      listeningSent = false;
    };

    proc.onaudioprocess = (e) => {
      const now = performance.now();
      // Half-duplex: ignore the mic while Bluye speaks AND a moment after (echo).
      if (speakingRef.current || now < cooldownRef.current) {
        if (vSpeaking) cancelListening(); // SAFETY: don't strand a "listening"
        vSpeaking = false;
        vFrames = [];
        vPeak = 0;
        vSilenceAt = 0;
        return;
      }
      // A turn remains owned from VAD onset through STT, Gemini, TTS generation,
      // and playback. Do not create an overlapping turn while it is active.
      if (busyRef.current && !vSpeaking) return;
      const buf = e.inputBuffer.getChannelData(0);
      let s = 0;
      for (let i = 0; i < buf.length; i++) s += buf[i] * buf[i];
      const rms = Math.sqrt(s / buf.length);
      if (frameCount++ % 12 === 0) console.log(`[MIC] rms=${rms.toFixed(4)}`); // STAGE 1 (temp)

      if (!vSpeaking) {
        if (rms > VAD_START) {
          const turnId = newTurnId();
          currentTurnRef.current = turnId;
          busyRef.current = true;
          vSpeaking = true;
          vSpeechAt = now;
          vSilenceAt = 0;
          vPeak = rms;
          vFrames = [new Float32Array(buf)];
          listeningSent = true;
          console.log(`[MIC] speech detected rms=${rms.toFixed(4)}`); // STAGE 1 (temp)
          console.log("[CLIENT] sending listening"); // STAGE 2 (temp)
          if (!wsSend({ type: "listening_start", turn_id: turnId })) {
            releaseTurn(turnId);
            vSpeaking = false;
            vFrames = [];
            listeningSent = false;
          }
        }
      } else {
        vFrames.push(new Float32Array(buf));
        if (rms > vPeak) vPeak = rms;
        if (rms < VAD_STOP) {
          if (!vSilenceAt) {
            // Speech just stopped: FREEZE the end-of-turn window now, based on how
            // long the user actually spoke. Short utterances keep the snappy base;
            // only speech beyond VAD_SILENCE_GROW_AFTER_MS earns extra tolerance.
            // Freezing here means the window can't inflate while we wait.
            vSilenceAt = now;
            const spokenMs = now - vSpeechAt;
            const extraMs = Math.max(0, spokenMs - VAD_SILENCE_GROW_AFTER_MS);
            vSilenceNeeded = Math.min(
              VAD_SILENCE_MAX_MS,
              VAD_SILENCE_MS + (extraMs / 1000) * VAD_SILENCE_GROW_MS_PER_SEC
            );
          } else if (now - vSilenceAt > vSilenceNeeded) {
            console.log(`[VAD] silence detected (waited ${Math.round(vSilenceNeeded)}ms after ${Math.round(vSilenceAt - vSpeechAt)}ms speech)`);
            vSpeaking = false;
            const longEnough = now - vSpeechAt >= VAD_MIN_MS;
            const loudEnough = vPeak >= VAD_PEAK_MIN;
            if (longEnough && loudEnough) emit(); // → audio_pcm16
            else cancelListening(); // → listening_cancel (discard noise)
            vFrames = [];
            vSilenceAt = 0;
            vPeak = 0;
          }
        } else {
          vSilenceAt = 0;
        }
      }
    };

    const mute = ctx.createGain();
    mute.gain.value = 0; // no mic echo
    source.connect(proc);
    proc.connect(mute);
    mute.connect(ctx.destination);
    ctxRef.current = ctx;
    nodesRef.current = { src: source, proc, mute, stream };
    micStarted.current = true;
    return true;
  }

  async function start() {
    const mic = await initMic();
    if (!mic) {
      needTapRef.current = true;
      setNeedTap(true);
      return;
    }
    const socketReady = await waitForWsOpen();
    if (!socketReady) {
      needTapRef.current = true;
      setNeedTap(true);
      return;
    }
    // pickup line: avatar talks the greeting, then returns to idle.
    const turnId = newTurnId();
    currentTurnRef.current = turnId;
    busyRef.current = true;
    wsSend({ type: "avatar", turn_id: turnId, state: "thinking", emotion: "startup", reply: PICKUP_LINE });
    const ok = await speak(PICKUP_LINE, turnId, "startup"); // startup clip + pickup line, then idle
    needTapRef.current = !ok;
    setNeedTap(!ok);
  }

  // ---- auto-start on load; one tap anywhere unlocks if the browser blocks it ----
  useEffect(() => {
    start();
    const onTap = () => {
      if (needTapRef.current || !micStarted.current) start();
    };
    window.addEventListener("pointerdown", onTap);
    return () => {
      window.removeEventListener("pointerdown", onTap);
      // Release the mic + audio graph so the browser's mic indicator turns off on unmount.
      const { src, proc, mute, stream } = nodesRef.current;
      if (proc) proc.onaudioprocess = null;
      [src, proc, mute].forEach((n) => {
        try {
          n?.disconnect();
        } catch {
          /* noop */
        }
      });
      stream?.getTracks().forEach((t) => t.stop());
      ctxRef.current?.close().catch(() => {});
      ctxRef.current = null;
      nodesRef.current = {};
      micStarted.current = false;
      if (lastUrlRef.current) {
        URL.revokeObjectURL(lastUrlRef.current);
        lastUrlRef.current = null;
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (!needTap) return null;
  return (
    <div onClick={start} className="absolute inset-0 z-50 grid cursor-pointer place-items-center bg-black/55">
      <div className="rounded-xl border border-cyan/40 bg-ink/80 px-7 py-5 text-center">
        <div className="text-[19px] font-semibold text-cyan">Tap to wake Bluye</div>
        <div className="text-[13px] text-[#8fb2d8]">enables microphone + voice</div>
      </div>
    </div>
  );
}
