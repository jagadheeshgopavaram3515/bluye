"use client";

import { useEffect, useState } from "react";

const Note = () => (
  <svg width="22" height="22" viewBox="0 0 24 24" className="text-cyan">
    <path d="M9 18V5l10-2v13" stroke="currentColor" strokeWidth="1.6" fill="none" strokeLinecap="round" />
    <circle cx="6.5" cy="18" r="2.6" fill="currentColor" />
    <circle cx="16.5" cy="16" r="2.6" fill="currentColor" />
  </svg>
);
const Prev = () => (
  <svg width="22" height="22" viewBox="0 0 24 24" className="text-white">
    <path d="M18 6v12L9 12l9-6zM7 5v14" stroke="currentColor" strokeWidth="1.8" fill="none" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);
const Next = () => (
  <svg width="22" height="22" viewBox="0 0 24 24" className="text-white">
    <path d="M6 6v12l9-6-9-6zM17 5v14" stroke="currentColor" strokeWidth="1.8" fill="none" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);
const Pause = () => (
  <svg width="20" height="20" viewBox="0 0 24 24" className="text-cyan">
    <rect x="6.5" y="5" width="3.6" height="14" rx="1.2" fill="currentColor" />
    <rect x="13.9" y="5" width="3.6" height="14" rx="1.2" fill="currentColor" />
  </svg>
);
const Play = () => (
  <svg width="20" height="20" viewBox="0 0 24 24" className="text-cyan">
    <path d="M7 5l12 7-12 7V5z" fill="currentColor" />
  </svg>
);

export default function MusicPanel({
  song = "Night Ride",
  artist = "Arijit Singh",
  playing = true,
}: {
  song?: string;
  artist?: string;
  playing?: boolean;
}) {
  const [isPlaying, setPlaying] = useState(playing);
  useEffect(() => setPlaying(playing), [playing]);

  return (
    <div className="flex w-full items-center gap-4 px-1">
      <Note />
      <div className="min-w-0">
        <div className="truncate text-[16px] font-semibold leading-tight text-white">{song}</div>
        <div className="truncate text-[13px] text-[#8fb2d8]">{artist}</div>
      </div>
      <div className="ml-auto flex items-center gap-3">
        <button className="grid h-9 w-9 place-items-center rounded-full hover:bg-white/5" aria-label="Previous">
          <Prev />
        </button>
        <button
          onClick={() => setPlaying((p) => !p)}
          className="grid h-11 w-11 place-items-center rounded-full border border-cyan/40 bg-cyan/10 shadow-glowsoft"
          aria-label="Play/Pause"
        >
          {isPlaying ? <Pause /> : <Play />}
        </button>
        <button className="grid h-9 w-9 place-items-center rounded-full hover:bg-white/5" aria-label="Next">
          <Next />
        </button>
      </div>
    </div>
  );
}
