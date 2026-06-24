"use client";

import { useEffect, useState } from "react";

function Bluetooth() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" className="text-cyan">
      <path
        d="M7 7l10 10-5 4V3l5 4L7 17"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function Signal() {
  return (
    <svg width="22" height="14" viewBox="0 0 22 14" className="text-cyan">
      {[0, 1, 2, 3].map((i) => (
        <rect
          key={i}
          x={i * 5}
          y={11 - i * 3}
          width="3.2"
          height={3 + i * 3}
          rx="1"
          fill="currentColor"
          opacity={1 - i * 0.12}
        />
      ))}
    </svg>
  );
}

function Phone() {
  return (
    <svg width="11" height="16" viewBox="0 0 11 16" className="text-cyan">
      <rect x="0.6" y="0.6" width="9.8" height="14.8" rx="2" stroke="currentColor" strokeWidth="1.2" fill="none" />
      <rect x="2.4" y="2.4" width="6.2" height="9" rx="1" fill="currentColor" opacity="0.85" />
    </svg>
  );
}

function Sun() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" className="text-amber">
      <circle cx="12" cy="12" r="4.4" fill="currentColor" />
      {Array.from({ length: 8 }).map((_, i) => {
        const a = (i * Math.PI) / 4;
        return (
          <line
            key={i}
            x1={12 + Math.cos(a) * 7}
            y1={12 + Math.sin(a) * 7}
            x2={12 + Math.cos(a) * 9.5}
            y2={12 + Math.sin(a) * 9.5}
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinecap="round"
          />
        );
      })}
    </svg>
  );
}

function Cloud() {
  return (
    <svg width="20" height="14" viewBox="0 0 24 16" className="text-[#8fb2d8]">
      <path
        d="M7 13h10a4 4 0 0 0 .3-7.98A5.5 5.5 0 0 0 6.6 6.2 3.6 3.6 0 0 0 7 13Z"
        fill="currentColor"
        opacity="0.85"
      />
    </svg>
  );
}

export default function StatusBar({
  connected = true,
  temperature = 28,
}: {
  connected?: boolean;
  temperature?: number;
}) {
  const [time, setTime] = useState("07:45 PM");

  useEffect(() => {
    const fmt = () => {
      const d = new Date();
      let h = d.getHours();
      const m = d.getMinutes();
      const ap = h >= 12 ? "PM" : "AM";
      h = h % 12 || 12;
      setTime(`${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")} ${ap}`);
    };
    fmt();
    const id = setInterval(fmt, 1000);
    return () => clearInterval(id);
  }, []);

  return (
    <div className="relative flex h-[44px] w-full items-center justify-between px-6 text-[15px]">
      <div className="flex items-center gap-2 text-[#cfe4ff]">
        <Bluetooth />
        <span className="font-medium tracking-wide">{connected ? "Connected" : "Offline"}</span>
        <span className="ml-3 flex items-center gap-1.5">
          <Signal />
          <Phone />
        </span>
      </div>

      <div className="absolute left-1/2 -translate-x-1/2 text-[17px] font-semibold tracking-[0.18em] text-white">
        {time}
      </div>

      <div className="flex items-center gap-2 text-[#cfe4ff]">
        <Sun />
        <span className="font-medium">{temperature}°C</span>
        <Cloud />
      </div>
    </div>
  );
}
