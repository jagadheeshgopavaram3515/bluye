"use client";

import { motion } from "framer-motion";
import { useEffect, useRef } from "react";

export type AvatarState = "idle" | "speaking" | "listening" | "thinking";

interface AvatarProps {
  state: AvatarState;
  videoUrls?: Record<AvatarState, string>;
}

export default function Avatar({ state, videoUrls }: AvatarProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null);

  // Auto-play video if src changes
  useEffect(() => {
    if (videoRef.current) {
      try {
        videoRef.current.load();
        const p = videoRef.current.play();
        if (p && typeof p.catch === "function") p.catch(() => {});
      } catch {
        /* noop */
      }
    }
  }, [state, videoUrls]);

  const activeVideoUrl = videoUrls ? videoUrls[state] : undefined;

  // Render video player if videoUrls are provided, otherwise render clean placeholder UI
  if (activeVideoUrl) {
    return (
      <div className="relative w-full h-full overflow-hidden rounded-2xl border border-cyan/20 bg-black/60 shadow-lg">
        <video
          ref={videoRef}
          src={activeVideoUrl}
          muted
          playsInline
          loop
          className="w-full h-full object-cover"
        />
        {/* Subtle overlay status tag */}
        <div className="absolute bottom-3 left-3 px-3 py-1 rounded-full bg-black/75 border border-cyan/35 text-[11px] font-bold uppercase tracking-wider text-cyan">
          {state}
        </div>
      </div>
    );
  }

  return (
    <div className="relative flex flex-col items-center justify-center w-full h-full rounded-2xl border border-cyan/20 bg-gradient-to-b from-[#091526] to-[#040912] shadow-2xl p-6 overflow-hidden">
      {/* Background radial highlight */}
      <div className="absolute inset-0 z-0 bg-[radial-gradient(circle_at_center,rgba(59,201,255,0.06)_0%,transparent_65%)] pointer-events-none" />

      {/* Decorative Outer Rings */}
      <div className="absolute z-0 w-64 h-64 border border-cyan/5 rounded-full animate-[spin_40s_linear_infinite]" />
      <div className="absolute z-0 w-72 h-72 border border-dashed border-cyan/5 rounded-full animate-[spin_60s_linear_infinite_reverse]" />

      {/* State-driven Interactive Core */}
      <div className="relative z-10 flex items-center justify-center w-40 h-40">
        
        {/* IDLE STATE */}
        {state === "idle" && (
          <motion.div
            key="idle-avatar"
            className="flex items-center justify-center w-32 h-32 rounded-full border-2 border-cyan/25 bg-cyan/5 shadow-[0_0_20px_rgba(59,201,255,0.15)]"
            animate={{ scale: [1, 1.04, 1] }}
            transition={{ duration: 3, repeat: Infinity, ease: "easeInOut" }}
          >
            <div className="w-8 h-8 rounded-full bg-cyan/60 animate-ping" />
            <div className="absolute w-12 h-12 rounded-full border border-cyan/40" />
            <svg
              className="absolute w-10 h-10 text-cyan/70"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={1.5}
                d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z"
              />
            </svg>
          </motion.div>
        )}

        {/* SPEAKING STATE (Waveform Animation) */}
        {state === "speaking" && (
          <motion.div
            key="speaking-avatar"
            className="flex items-center justify-center gap-1.5 w-32 h-32 rounded-full border-2 border-[#1fd3ff] bg-cyan/10 shadow-[0_0_30px_rgba(31,211,255,0.3)]"
          >
            {[1, 2, 3, 4, 5].map((i) => (
              <motion.div
                key={i}
                className="w-1.5 bg-[#1fd3ff] rounded-full"
                animate={{
                  height: [12, i % 2 === 0 ? 44 : 56, 12],
                }}
                transition={{
                  duration: 0.6 + i * 0.1,
                  repeat: Infinity,
                  ease: "easeInOut",
                }}
              />
            ))}
            <div className="absolute inset-0 rounded-full border border-cyan/40 animate-ping opacity-25" />
          </motion.div>
        )}

        {/* LISTENING STATE (Microphone Graphic + Pulsing Halo) */}
        {state === "listening" && (
          <motion.div
            key="listening-avatar"
            className="flex items-center justify-center w-32 h-32 rounded-full border-2 border-emerald-500/40 bg-emerald-500/5 shadow-[0_0_30px_rgba(16,185,129,0.25)]"
            animate={{
              borderColor: ["rgba(16,185,129,0.4)", "rgba(16,185,129,0.8)", "rgba(16,185,129,0.4)"],
              backgroundColor: ["rgba(16,185,129,0.05)", "rgba(16,185,129,0.15)", "rgba(16,185,129,0.05)"],
            }}
            transition={{ duration: 1.5, repeat: Infinity, ease: "easeInOut" }}
          >
            {/* Listening waves */}
            <div className="absolute inset-0 rounded-full border-2 border-emerald-500/25 animate-ping [animation-duration:2s]" />
            <div className="absolute inset-2 rounded-full border border-emerald-500/20 animate-ping [animation-duration:1.5s]" />
            
            <svg
              className="w-12 h-12 text-emerald-400"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M19 11a7 7 0 01-7 7m0 0a7 7 0 01-7-7m7 7v4m0 0H8m4 0h4m-4-8a3 3 0 01-3-3V5a3 3 0 116 0v6a3 3 0 01-3 3z"
              />
            </svg>
          </motion.div>
        )}

        {/* THINKING STATE (Loading Ring) */}
        {state === "thinking" && (
          <motion.div
            key="thinking-avatar"
            className="flex items-center justify-center w-32 h-32 rounded-full border-2 border-yellow-500/10 bg-yellow-500/5"
          >
            <div className="absolute w-28 h-28 border-4 border-yellow-500/10 border-t-yellow-400 rounded-full animate-spin" />
            <div className="absolute w-24 h-24 border border-dashed border-yellow-500/30 rounded-full animate-[spin_8s_linear_infinite_reverse]" />
            <svg
              className="w-10 h-10 text-yellow-400/80 animate-pulse"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={1.5}
                d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z"
              />
            </svg>
          </motion.div>
        )}
      </div>

      {/* Helper Status Indicators */}
      <div className="mt-4 flex flex-col items-center gap-1.5 z-10">
        <span className="text-[12px] font-bold tracking-[0.2em] uppercase text-cyan/70">
          Interviewer State
        </span>
        <span className={`text-[15px] font-bold uppercase tracking-wider ${
          state === "idle" ? "text-cyan" :
          state === "speaking" ? "text-[#1fd3ff] animate-pulse" :
          state === "listening" ? "text-emerald-400" :
          "text-yellow-400"
        }`}>
          ● {state}
        </span>
      </div>
    </div>
  );
}
