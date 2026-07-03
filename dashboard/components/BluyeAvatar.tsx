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
  sad: "sad.mp4",
  anger: "anger.mp4",
  curious: "curious.mp4",
  greeting: "comming close happly.mp4",
  goodbye: "goodbye.mp4",
  beastIn: "beastmode activation.mp4",
  beastLoop: "being in beastmode.mp4",
  beastOut: "beast mode deactivation.mp4",
};
const clipSrc = (k: string) => "/videos/" + encodeURIComponent(CLIP_FILE[k]);

// Clips that loop while active; everything else plays once and fires onEnded.
const LOOPING = new Set([
  "idle", "listening", "thinking", "talking1", "talking2", "talking3",
  "sad", "anger", "curious", "goodbye", "beastLoop",
]);
const TALKING = ["talking1", "talking2", "talking3"];

export default function BluyeAvatar({
  state,
  emotion,
  mode,
}: {
  state: string;
  emotion: string;
  mode: string;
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
  const beastRef = useRef(false);
  const talkTimer = useRef<ReturnType<typeof setInterval> | null>(null);
  const exprTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const oneShotEnd = useRef<null | (() => void)>(null);
  const lastTalk = useRef<string>("");

  useEffect(() => {
    stateRef.current = state;
  }, [state]);

  // ---- crossfade primitive: play `clip`, fade it in, pause the previous ----
  function playClip(clip: string) {
    // Make the incoming layer compositable before fading it in. Outgoing layers
    // stay visible until their opacity transition finishes, then are removed
    // from Chromium's compositor with visibility:hidden.
    setComposited((current) => {
      if (current.has(clip)) return current;
      const next = new Set(current);
      next.add(clip);
      return next;
    });
    const v = refs.current[clip];
    if (v) {
      try {
        if (!LOOPING.has(clip)) v.currentTime = 0;
        const p = v.play();
        if (p && typeof p.catch === "function") p.catch(() => {});
      } catch {
        /* noop */
      }
    }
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
    if (talkTimer.current) return; // already rotating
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

  // ---- orchestrator ----
  useEffect(() => {
    // Always play the startup animation once when the dashboard first loads.
    // Backend state changes received during it are preserved and applied as
    // soon as the one-shot clip ends.
    if (!startupComplete) {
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
        stopTalking();
        oneShotEnd.current = afterExpression; // laugh once → back to talking
        playClip("laughing");
      } else if (e === "sad") {
        clearTimers();
        playClip("sad"); // hold sad through the spoken response
      } else if (e === "anger") {
        clearTimers();
        playClip("anger");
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
                    if (activeRef.current === clip) oneShotEnd.current?.();
                  }
            }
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
