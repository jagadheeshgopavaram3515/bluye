"use client";

import { useEffect, useRef, useState } from "react";

/**
 * Bluye Avatar Animation Engine.
 *
 * Design goals (Raspberry Pi 5, 60fps, never black, always alive):
 *  - Every clip is a preloaded <video> element (preload="auto"). Switching a clip
 *    NEVER re-fetches or remounts — we only toggle opacity (CSS crossfade).
 *  - `idle` is a permanent base layer that's always playing underneath, so there
 *    is never a black frame during any transition.
 *  - Only the active clip (+ the one fading out) decode at a time; faded-out
 *    overlays are paused to save CPU.
 *  - All videos are muted → autoplay works with no user gesture.
 *
 * Driven by (state, emotion, mode) from the backend — pure presentation, no
 * assistant/STT/TTS/Gemini logic here.
 */

const CLIP_FILE: Record<string, string> = {
  idle: "ideal-default.mp4",
  startup: "startup.mp4",
  listening: "listening.mp4",
  thinking: "thinking.mp4",
  talking1: "Talking.mp4",
  talking2: "Talking2.mp4",
  talking3: "Talking3.mp4",
  laughing: "laughing.mp4",
  sad: "Sad.mp4",
  anger: "anger.mp4",
  hungry: "hungry.mp4",
  curious: "Curious.mp4",
  greeting: "comming close happly.mp4",
  goodbye: "goodbye.mp4",
  beastIn: "beastmode activation.mp4",
  beastLoop: "being in beastmode.mp4",
  beastOut: "beast mode deactivation.mp4",
};
const clipSrc = (k: string) => "/videos/" + encodeURIComponent(CLIP_FILE[k]);
const REACTION_AUDIO: Record<string, string> = {
  laughing: "/audio/laughing.mp3",
  anger: "/audio/anger.mp3",
  hungry: "/audio/hunger.mp3",
};

// Clips that loop while active; everything else plays once and fires onEnded.
const LOOPING = new Set([
  "idle", "listening", "thinking", "talking1", "talking2", "talking3",
  "sad", "curious", "goodbye", "beastLoop",
]);
const TALKING = ["talking1", "talking2", "talking3"];
// Only laugh and hunger use the DOM-visible + media-ready gate before play().
// Anger intentionally retains its existing direct playback path.
const GATED_REACTIONS = new Set(["laughing", "hungry"]);

export default function BluyeAvatar({
  state,
  emotion,
  mode,
  turnId,
}: {
  state: string;
  emotion: string;
  mode: string;
  turnId?: string | null;
}) {
  const refs = useRef<Record<string, HTMLVideoElement | null>>({});
  const [active, setActive] = useState<string>("startup");
  const [composited, setComposited] = useState<Set<string>>(
    () => new Set(["idle", "startup"]),
  );
  const [startupComplete, setStartupComplete] = useState(false);
  const activeRef = useRef("startup");
  const startupStarted = useRef(false);
  const stateRef = useRef(state);
  const turnIdRef = useRef<string | null>(turnId ?? null);
  const beastRef = useRef(false);
  const talkTimer = useRef<ReturnType<typeof setInterval> | null>(null);
  const exprTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const oneShotEnd = useRef<null | (() => void)>(null);
  const lastTalk = useRef<string>("");
  const reactionRef = useRef<{ clip: string; token: number; turnId: string | null } | null>(null);
  const reactionToken = useRef(0);
  const reactionAudioRef = useRef<HTMLAudioElement | null>(null);
  const reactionProgress = useRef<{ video: boolean; audio: boolean } | null>(null);
  const pendingGatedPlay = useRef<{ clip: string; token: number } | null>(null);
  const reactionCleanupRef = useRef<(() => void) | null>(null);

  useEffect(() => {
    stateRef.current = state;
  }, [state]);

  useEffect(() => {
    turnIdRef.current = turnId ?? null;
  }, [turnId]);

  function audit(
    event: string,
    extra: Record<string, unknown> = {},
    level: "log" | "warn" | "error" = "log",
  ) {
    console[level](`[REACTION_AUDIT] ${event}`, {
      turn_id: reactionRef.current?.turnId ?? turnIdRef.current ?? null,
      ...extra,
    });
  }

  // ---- crossfade primitive: play `clip`, fade it in, pause the previous ----
  function activateClipLayer(clip: string) {
    // Make the incoming layer compositable before fading it in. Outgoing layers
    // stay visible until their opacity transition finishes, then are removed
    // from Chromium's compositor with visibility:hidden.
    setComposited((current) => {
      if (current.has(clip)) return current;
      const next = new Set(current);
      next.add(clip);
      return next;
    });
    const prev = activeRef.current;
    activeRef.current = clip;
    setActive(clip);
    if (prev && prev !== clip && prev !== "idle") {
      window.setTimeout(() => {
        if (activeRef.current !== prev) {
          try {
            const outgoing = refs.current[prev];
            outgoing?.pause();
            if (outgoing) outgoing.currentTime = 0;
          } catch {
            /* noop */
          }
          setComposited((current) => {
            if (!current.has(prev)) return current;
            const next = new Set(current);
            next.delete(prev);
            return next;
          });
        }
      }, 420); // after the crossfade
    }
  }

  function playClip(clip: string): Promise<void> | undefined {
    activateClipLayer(clip);
    const v = refs.current[clip];
    if (v) {
      try {
        if (!LOOPING.has(clip)) v.currentTime = 0;
        const p = v.play();
        if (p && typeof p.catch === "function") p.catch(() => {});
        return p;
      } catch {
        /* noop */
      }
    }
  }

  // ---- pre-warm / cool the talking pool --------------------------------------
  // Talking clips only ever play while "speaking", so their decoder is cold when
  // a reply begins — the crossfade then briefly reveals the always-on idle base
  // underneath (looks like "idle video before it talks"). Pre-decode them during
  // "thinking" (composited + playing but opacity 0) so the first talking frame is
  // already on-screen the instant speech starts.
  function warmTalking() {
    setComposited((current) => {
      if (TALKING.every((c) => current.has(c))) return current;
      const next = new Set(current);
      for (const c of TALKING) next.add(c);
      return next;
    });
    for (const c of TALKING) {
      const v = refs.current[c];
      if (!v) continue;
      try {
        const p = v.play();
        if (p && typeof p.catch === "function") p.catch(() => {});
      } catch {
        /* noop */
      }
    }
  }

  // Stop + drop any talking layer that isn't the one on screen, so pre-warmed or
  // rotated-past clips don't keep decoding once we're no longer speaking.
  function coolTalking() {
    const activeClip = activeRef.current;
    setComposited((current) => {
      let next: Set<string> | null = null;
      for (const c of TALKING) {
        if (c !== activeClip && current.has(c)) {
          next = next ?? new Set(current);
          next.delete(c);
        }
      }
      return next ?? current;
    });
    for (const c of TALKING) {
      if (c === activeClip) continue;
      const v = refs.current[c];
      if (!v) continue;
      try {
        v.pause();
        v.currentTime = 0;
      } catch {
        /* noop */
      }
    }
  }

  function clearTimers() {
    if (talkTimer.current) {
      clearInterval(talkTimer.current);
      talkTimer.current = null;
    }
    if (exprTimer.current) {
      clearTimeout(exprTimer.current);
      exprTimer.current = null;
    }
    oneShotEnd.current = null;
    coolTalking();
  }

  function stopTalking() {
    if (talkTimer.current) {
      clearInterval(talkTimer.current);
      talkTimer.current = null;
    }
  }

  // ---- talking pool: rotate Talking/2/3 every 2.5–4s, never repeat ----
  function startTalking() {
    if (reactionRef.current) return;
    if (talkTimer.current) return; // already rotating
    console.log("[AVATAR] talking_start");
    const pick = () => {
      let c = lastTalk.current;
      while (c === lastTalk.current) c = TALKING[Math.floor(Math.random() * TALKING.length)];
      lastTalk.current = c;
      playClip(c);
      // re-arm with a fresh random interval (2.5–4s) for organic timing
      if (talkTimer.current) clearInterval(talkTimer.current);
      talkTimer.current = setInterval(pick, 2500 + Math.random() * 1500);
    };
    pick();
  }

  function afterExpression() {
    oneShotEnd.current = null;
    if (beastRef.current) return;
    if (stateRef.current === "speaking") startTalking();
    else {
      clearTimers(); // stops rotation + cools the pre-warmed talking pool
      playClip("idle");
    }
  }

  function cancelReaction(reason: string) {
    const reaction = reactionRef.current;
    if (!reaction) return;
    pendingGatedPlay.current = null;
    try {
      reactionCleanupRef.current?.();
    } catch {
      /* noop */
    }
    reactionCleanupRef.current = null;
    reactionRef.current = null;
    reactionToken.current += 1;
    reactionProgress.current = null;
    oneShotEnd.current = null;
    stopTalking();
    const video = refs.current[reaction.clip];
    try {
      video?.pause();
      if (video) video.currentTime = 0;
      reactionAudioRef.current?.pause();
      if (reactionAudioRef.current) reactionAudioRef.current.currentTime = 0;
    } catch {
      /* noop */
    }
    coolTalking();
    console.log("[AVATAR] reaction_cancel", reaction.clip, reason);
    console.log("[REACTION_AUDIT] reaction_cancelled", {
      turn_id: reaction.turnId ?? turnIdRef.current ?? null,
      clip: reaction.clip,
      token: reaction.token,
      reason,
    });
    window.dispatchEvent(new CustomEvent("bluye-reaction-complete", {
      detail: { clip: reaction.clip, completed: false, reason, turnId: reaction.turnId },
    }));
  }

  function attachFirstFrameLogger(v: HTMLVideoElement, clip: string, token: number) {
    let firstFrameLogged = false;
    const logFirstFrame = () => {
      if (firstFrameLogged) return;
      if (reactionRef.current?.token !== token) return;
      firstFrameLogged = true;
      audit("video_first_frame", {
        clip,
        token,
        currentTime: v.currentTime,
        readyState: v.readyState,
        videoWidth: v.videoWidth,
        videoHeight: v.videoHeight,
      });
    };
    const vAny = v as HTMLVideoElement & {
      requestVideoFrameCallback?: (cb: () => void) => number;
    };
    if (typeof vAny.requestVideoFrameCallback === "function") {
      vAny.requestVideoFrameCallback(() => logFirstFrame());
    } else {
      const onTimeUpdate = () => {
        if (v.currentTime > 0 && v.readyState >= 2) {
          v.removeEventListener("timeupdate", onTimeUpdate);
          logFirstFrame();
        }
      };
      v.addEventListener("timeupdate", onTimeUpdate);
    }
  }

  function startReactionAudio(clip: string, token: number) {
    const audioSrc = REACTION_AUDIO[clip];
    if (!audioSrc) return;
    const audio = new Audio(audioSrc);
    audio.volume = 1;
    reactionAudioRef.current = audio;
    const audioFinished = (kind: "ended" | "error") => {
      if (reactionRef.current?.token !== token) return;
      if (kind === "ended") {
        audit("reaction_audio_ended", { clip, token, src: audioSrc });
      } else {
        audit("audio_error", {
          clip,
          token,
          source: "reaction_audio",
          src: audioSrc,
          code: audio.error?.code ?? null,
          message: audio.error?.message ?? null,
        }, "error");
      }
      if (reactionProgress.current) reactionProgress.current.audio = true;
      finishReactionIfReady(clip, token);
    };
    audio.onplay = () => {
      if (reactionRef.current?.token !== token) return;
      audit("reaction_audio_started", { clip, token, src: audioSrc });
    };
    audio.onended = () => audioFinished("ended");
    audio.onerror = () => audioFinished("error");
    audit("reaction_audio_play_called", { clip, token, src: audioSrc });
    audio.play().catch((err: unknown) => {
      const e = err as { name?: string; message?: string } | undefined;
      audit("audio_error", {
        clip,
        token,
        source: "reaction_audio_play_rejected",
        src: audioSrc,
        name: e?.name ?? "UnknownError",
        message: e?.message ?? String(err),
      }, "error");
      // Audio failure is non-fatal, but must release the shared barrier.
      audioFinished("error");
    });
  }

  function startReaction(clip: string) {
    const lockedTurnId = turnIdRef.current ?? null;
    if (reactionRef.current?.clip === clip) {
      const sameTurn =
        lockedTurnId === null ||
        reactionRef.current.turnId === null ||
        reactionRef.current.turnId === lockedTurnId;
      if (sameTurn) {
        audit("stale_event_ignored", { reason: "reaction_already_active", clip });
        return;
      }
    }
    if (reactionRef.current) cancelReaction("replaced");
    stopTalking();
    coolTalking();
    const token = ++reactionToken.current;
    reactionRef.current = { clip, token, turnId: lockedTurnId };
    reactionProgress.current = { video: false, audio: !REACTION_AUDIO[clip] };
    oneShotEnd.current = null;
    console.log("[AVATAR] reaction_start", clip);
    audit("reaction_requested", { clip, token });

    // For LAUGH and HUNGRY: commit visible layer first, then wait until the
    // element is visible in DOM (not visibility:hidden / opacity:0) and media
    // is ready before calling play(). ANGER keeps its exact existing path below.
    if (GATED_REACTIONS.has(clip)) {
      pendingGatedPlay.current = { clip, token };
      activateClipLayer(clip);
      return;
    }

    const v = refs.current[clip];
    audit("video_element_ready", {
      clip,
      token,
      exists: !!v,
      src: v?.currentSrc || v?.getAttribute("src") || null,
      readyState: v?.readyState ?? null,
      networkState: v?.networkState ?? null,
      paused: v?.paused ?? null,
      ended: v?.ended ?? null,
      visibilityBefore: v?.style.visibility ?? null,
      opacityBefore: v?.style.opacity ?? null,
    });
    if (v) attachFirstFrameLogger(v, clip, token);
    audit("video_play_called", { clip, token });
    const playPromise = playClip(clip);
    playPromise?.then(
      () => {
        if (reactionRef.current?.token !== token) return;
        audit("video_play_resolved", {
          clip,
          token,
          paused: refs.current[clip]?.paused ?? null,
          readyState: refs.current[clip]?.readyState ?? null,
        });
      },
      (err: unknown) => {
        const e = err as { name?: string; message?: string } | undefined;
        audit("video_play_rejected", {
          clip,
          token,
          name: e?.name ?? "UnknownError",
          message: e?.message ?? String(err),
        }, "error");
        if (reactionRef.current?.token !== token) return;
        cancelReaction("playback_error");
        afterExpression();
      },
    );
    startReactionAudio(clip, token);
  }

  // Wait for React commit + visible paint + media readiness before calling
  // video.play() on LAUGH and HUNGRY reactions.
  useEffect(() => {
    const pending = pendingGatedPlay.current;
    if (!pending) return;
    const { clip, token } = pending;
    if (reactionRef.current?.token !== token) {
      pendingGatedPlay.current = null;
      return;
    }
    if (active !== clip || !composited.has(clip)) return;
    const v = refs.current[clip];
    if (!v) return;

    pendingGatedPlay.current = null;
    let cancelled = false;
    let rafId = 0;
    let waitTimer: ReturnType<typeof setTimeout> | null = null;
    let readyListener: (() => void) | null = null;

    const cleanup = () => {
      cancelled = true;
      if (rafId) cancelAnimationFrame(rafId);
      if (waitTimer) clearTimeout(waitTimer);
      if (readyListener) {
        v.removeEventListener("canplay", readyListener);
        v.removeEventListener("loadeddata", readyListener);
      }
    };
    reactionCleanupRef.current = cleanup;

    const startNow = () => {
      if (cancelled || reactionRef.current?.token !== token) return;
      if (reactionCleanupRef.current === cleanup) reactionCleanupRef.current = null;
      const computed = window.getComputedStyle(v);
      audit("video_element_ready", {
        clip,
        token,
        exists: true,
        src: v.currentSrc || v.getAttribute("src") || null,
        readyState: v.readyState,
        networkState: v.networkState,
        paused: v.paused,
        ended: v.ended,
        visibility: computed.visibility,
        opacity: computed.opacity,
      });
      try {
        if (v.currentTime !== 0) v.currentTime = 0;
      } catch {
        /* noop */
      }
      attachFirstFrameLogger(v, clip, token);
      audit("video_play_called", { clip, token });
      let playPromise: Promise<void> | undefined;
      try {
        playPromise = v.play();
      } catch (err) {
        const e = err as { name?: string; message?: string } | undefined;
        audit("video_play_rejected", {
          clip,
          token,
          name: e?.name ?? "PlayThrow",
          message: e?.message ?? String(err),
        }, "error");
        cancelReaction("playback_error");
        afterExpression();
        return;
      }
      playPromise?.then(
        () => {
          if (reactionRef.current?.token !== token) return;
          audit("video_play_resolved", {
            clip,
            token,
            paused: v.paused,
            readyState: v.readyState,
          });
        },
        (err: unknown) => {
          const e = err as { name?: string; message?: string } | undefined;
          audit("video_play_rejected", {
            clip,
            token,
            name: e?.name ?? "UnknownError",
            message: e?.message ?? String(err),
          }, "error");
          if (reactionRef.current?.token !== token) return;
          cancelReaction("playback_error");
          afterExpression();
        },
      );
      startReactionAudio(clip, token);
    };

    const waitUntilVisibleAndReady = (framesLeft: number) => {
      if (cancelled || reactionRef.current?.token !== token) return;
      const computed = window.getComputedStyle(v);
      const isVisible = computed.visibility !== "hidden" && parseFloat(computed.opacity || "0") > 0;
      if (!isVisible && framesLeft > 0) {
        rafId = requestAnimationFrame(() => waitUntilVisibleAndReady(framesLeft - 1));
        return;
      }
      if (v.readyState >= 2) {
        startNow();
        return;
      }
      if (v.networkState === HTMLMediaElement.NETWORK_EMPTY) {
        try {
          v.load();
        } catch {
          /* noop */
        }
      }
      readyListener = () => {
        if (readyListener) {
          v.removeEventListener("canplay", readyListener);
          v.removeEventListener("loadeddata", readyListener);
          readyListener = null;
        }
        if (waitTimer) {
          clearTimeout(waitTimer);
          waitTimer = null;
        }
        startNow();
      };
      v.addEventListener("canplay", readyListener);
      v.addEventListener("loadeddata", readyListener);
      waitTimer = setTimeout(() => {
        if (readyListener) {
          v.removeEventListener("canplay", readyListener);
          v.removeEventListener("loadeddata", readyListener);
          readyListener = null;
        }
        startNow();
      }, 2500);
    };

    rafId = requestAnimationFrame(() => waitUntilVisibleAndReady(20));
    return cleanup;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, composited]);

  function finishReactionIfReady(clip: string, token: number) {
    const progress = reactionProgress.current;
    if (progress?.video && progress.audio) finishReaction(clip, token);
  }

  function playReactionAudio(clip: string) {
    const audioSrc = REACTION_AUDIO[clip];
    if (!audioSrc) return;
    try {
      reactionAudioRef.current?.pause();
      const audio = new Audio(audioSrc);
      reactionAudioRef.current = audio;
      audio.volume = 1;
      audio.onended = () => {
        if (reactionAudioRef.current === audio) reactionAudioRef.current = null;
      };
      audio.onerror = () => {
        console.error("[REACTION_DIAG] reaction_audio_error", clip, audioSrc);
        if (reactionAudioRef.current === audio) reactionAudioRef.current = null;
      };
      audio.play().catch(() => {
        if (reactionAudioRef.current === audio) reactionAudioRef.current = null;
      });
    } catch {
      /* noop */
    }
  }

  function finishReaction(clip: string, token = reactionToken.current) {
    const reaction = reactionRef.current;
    if (!reaction || reaction.clip !== clip || reaction.token !== token) return;
    reactionRef.current = null;
    oneShotEnd.current = null;
    try {
      reactionAudioRef.current?.pause();
      if (reactionAudioRef.current) reactionAudioRef.current.currentTime = 0;
    } catch {
      /* noop */
    }
    reactionAudioRef.current = null;
    reactionProgress.current = null;
    console.log("[AVATAR] reaction_ended", clip);
    console.log("[REACTION_AUDIT] reaction_finished", {
      turn_id: reaction.turnId ?? turnIdRef.current ?? null,
      clip,
      token,
    });
    window.dispatchEvent(new CustomEvent("bluye-reaction-complete", {
      detail: { clip, completed: true, turnId: reaction.turnId },
    }));
    afterExpression();
  }

  // ---- orchestrator ----
  useEffect(() => {
    // Always play the startup animation once when the dashboard first loads.
    // Backend state changes received during it are preserved and applied as
    // soon as the one-shot clip ends.
    if (!startupComplete) {
      if (["laughing", "anger", "hungry"].includes((emotion || "").toLowerCase())) {
        audit("stale_event_ignored", { reason: "startup_not_complete", state, emotion });
      }
      if (!startupStarted.current) {
        startupStarted.current = true;
        clearTimers();
        oneShotEnd.current = () => {
          oneShotEnd.current = null;
          setStartupComplete(true);
        };
        playClip("startup");
      }
      return;
    }

    const m = (mode || "").toLowerCase();
    const beastWanted = m === "beast" || m === "beast_activation";

    // Beast transitions take priority and ignore normal state/emotion.
    if (m === "beast_activation" || (beastWanted && !beastRef.current)) {
      beastRef.current = true;
      clearTimers();
      oneShotEnd.current = () => {
        oneShotEnd.current = null;
        playClip("beastLoop"); // loop forever until deactivation
      };
      playClip("beastIn");
      return;
    }
    if (m === "beast_deactivation" || (!beastWanted && beastRef.current)) {
      beastRef.current = false;
      clearTimers();
      oneShotEnd.current = () => {
        oneShotEnd.current = null;
        playClip("idle");
      };
      playClip("beastOut");
      return;
    }
    if (beastRef.current) return; // stay in beast loop

    const e = (emotion || "").toLowerCase();

    // A reaction owns the avatar until its real video ended event. Backend
    // speaking updates are expected during TTS and must not restart talking.
    if (reactionRef.current) {
      if (state === "speaking" && e === reactionRef.current.clip) {
        const sameTurn =
          turnIdRef.current === null ||
          reactionRef.current.turnId === null ||
          reactionRef.current.turnId === turnIdRef.current;
        if (sameTurn) return;
      }
      if (state === "speaking" && e !== reactionRef.current.clip
          && !["laughing", "anger", "hungry", "comming close happily", "greeting"].includes(e)) {
        audit("stale_event_ignored", {
          reason: "reaction_owns_avatar_during_speaking",
          active_clip: reactionRef.current.clip,
          incoming_state: state,
          incoming_emotion: e,
        });
        return;
      }
      audit("reaction_overwritten", {
        active_clip: reactionRef.current.clip,
        new_state: state,
        new_emotion: e,
      }, "warn");
      cancelReaction("interrupted");
    }

    if (e === "startup") {
      clearTimers();
      playClip("startup");
    } else if (state === "listening") {
      clearTimers();
      playClip("listening");
    } else if (state === "thinking") {
      clearTimers();
      playClip("thinking");
      warmTalking(); // pre-decode talking clips so speaking shows instantly (no idle flash)
    } else if (state === "speaking") {
      if (e === "laughing") {
        startReaction("laughing");
      } else if (e === "sad") {
        clearTimers();
        playClip("sad"); // hold sad through the spoken response
      } else if (e === "anger") {
        startReaction("anger");
      } else if (e === "hungry") {
        startReaction("hungry");
      } else if (e === "comming close happily" || e === "greeting") {
        stopTalking();
        oneShotEnd.current = afterExpression;
        playClip("greeting");
      } else if (e === "goodbye") {
        clearTimers();
        playClip("goodbye"); // hold through the farewell
      } else {
        startTalking(); // generic talking pool
      }
    } else {
      // idle
      clearTimers();
      playClip("idle");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state, emotion, mode, startupComplete]);

  // Start the permanent idle base on mount (muted → autoplay allowed).
  useEffect(() => {
    const v = refs.current["idle"];
    try {
      v?.play?.()?.catch?.(() => {});
    } catch {
      /* noop */
    }
    return () => {
      if (talkTimer.current) clearInterval(talkTimer.current);
      if (exprTimer.current) clearTimeout(exprTimer.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    // `isolate` + z-0 makes the whole avatar a SINGLE background stacking context:
    // its internal clip z-indexes (idle 0 / active 20) stay contained here and can
    // NEVER rise above the dashboard overlay (z-10). So the panels stay visible no
    // matter which clip is playing (listening / thinking / speaking / beast).
    <div className="absolute inset-0 isolate z-0 overflow-hidden bg-black">
      {Object.keys(CLIP_FILE).map((clip) => {
        const isIdle = clip === "idle";
        const visible = isIdle || active === clip;
        const isComposited = isIdle || composited.has(clip);
        return (
          <video
            key={clip}
            ref={(el) => {
              refs.current[clip] = el;
            }}
            src={clipSrc(clip)}
            muted
            playsInline
            preload="auto"
            loop={LOOPING.has(clip)}
            onEnded={
              LOOPING.has(clip)
                ? undefined
                : () => {
                    if (activeRef.current !== clip) {
                      if (reactionRef.current?.clip === clip) {
                        audit("stale_event_ignored", { event: "onEnded", reason: "active_mismatch", clip, active: activeRef.current });
                      }
                      return;
                    }
                    // Ignore a late ended event from a playback that was
                    // cancelled/restarted on the same element.
                    if (!refs.current[clip]?.ended) {
                      if (reactionRef.current?.clip === clip) {
                        audit("stale_event_ignored", { event: "onEnded", reason: "element_not_ended", clip });
                      }
                      return;
                    }
                    if (reactionRef.current?.clip === clip) {
                      const v = refs.current[clip];
                      audit("reaction_video_ended", {
                        clip,
                        token: reactionRef.current.token,
                        currentTime: v?.currentTime ?? null,
                        duration: v?.duration ?? null,
                      });
                      if (reactionProgress.current) reactionProgress.current.video = true;
                      finishReactionIfReady(clip, reactionRef.current.token);
                    }
                    else oneShotEnd.current?.();
                  }
            }
            onError={() => {
              const v = refs.current[clip];
              console.error("[REACTION_DIAG] reaction_video_error", clip, CLIP_FILE[clip]);
              audit("video_error", {
                clip,
                file: CLIP_FILE[clip],
                code: v?.error?.code ?? null,
                message: v?.error?.message ?? null,
              }, "error");
              if (reactionRef.current?.clip === clip) {
                cancelReaction("video_error");
                afterExpression();
              }
            }}
            className="absolute inset-0 h-full w-full object-cover"
            style={{
              opacity: visible ? 1 : 0,
              visibility: isComposited ? "visible" : "hidden",
              transition: "opacity 320ms ease",
              zIndex: isIdle ? 0 : active === clip ? 20 : 10,
            }}
          />
        );
      })}
    </div>
  );
}
