"use client";

import MapPanel from "./MapPanel";
import type { Navigation } from "@/services/bluyeApi";

function turnGlyph(instruction: string) {
  const text = instruction.toLowerCase();
  if (text.includes("right")) return "→";
  if (text.includes("left")) return "←";
  if (text.includes("roundabout")) return "⟳";
  if (text.includes("arrive")) return "•";
  return "↑";
}

export default function NavigationPanel({ nav }: { nav: Navigation }) {
  const m = (nav.distance || "").match(/^([\d.]+)\s*(\D*)$/);
  const distNum = m ? m[1] : nav.distance;
  const distUnit = m ? m[2] : "";

  return (
    <div className="panel flex h-full w-full flex-col p-4">
      <div className="flex items-center justify-between">
        <span className="text-[13px] font-semibold tracking-[0.22em] text-cyan">NAVIGATION</span>
        <div className="flex items-center gap-1">
          <span className="max-w-[145px] truncate text-[12px] font-semibold text-white">
            {nav.destination}
          </span>
          <span className="text-[18px] font-bold text-cyan">⌃</span>
        </div>
      </div>

      <div className="mt-2 flex items-start gap-3">
        <div className="mt-1 grid h-10 w-10 shrink-0 place-items-center rounded-full bg-cyan text-[25px] font-black text-[#03111d]">
          {turnGlyph(nav.next_turn)}
        </div>
        <div className="min-w-0">
          <div className="text-[12px] text-[#9ec7ee]">{nav.next_turn} in</div>
          <div className="leading-none text-white">
            <span className="text-[34px] font-bold">{distNum}</span>
            <span className="ml-1 text-[17px] font-semibold">{distUnit}</span>
          </div>
          <div className="mt-1 max-w-[190px] truncate text-[13px] font-semibold text-white">{nav.road}</div>
        </div>
      </div>

      <div className="mt-2 flex items-center justify-between text-[11px]">
        <span className="max-w-[150px] truncate text-[#9ec7ee]">
          {nav.current_segment || "Preparing route"}
        </span>
        <span className="font-semibold text-white">{nav.remaining} • {nav.eta}</span>
      </div>
      <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-white/10">
        <div
          className="h-full rounded-full bg-cyan transition-[width] duration-700 ease-out"
          style={{ width: `${Math.max(0, Math.min(100, nav.progress))}%` }}
        />
      </div>

      <div className="mt-2 min-h-0 flex-1">
        <MapPanel
          progress={nav.progress}
          currentSegment={nav.current_segment}
          destination={nav.destination}
          polyline={nav.polyline}
          currentPosition={nav.current_position}
          destinationPosition={nav.destination_position}
        />
      </div>
    </div>
  );
}
