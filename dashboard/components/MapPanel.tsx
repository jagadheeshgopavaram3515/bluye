"use client";

import dynamic from "next/dynamic";

const MiniRouteMap = dynamic(() => import("./MiniRouteMap"), {
  ssr: false,
  loading: () => (
    <div className="flex h-full w-full items-center justify-center bg-[#081427] text-[11px] font-semibold text-[#8fb2d8]">
      Loading map
    </div>
  ),
});

export default function MapPanel({
  progress,
  currentSegment,
  destination,
  polyline,
  currentPosition,
  destinationPosition,
}: {
  progress: number;
  currentSegment: string;
  destination: string;
  polyline: [number, number][];
  currentPosition: [number, number] | null;
  destinationPosition: [number, number] | null;
}) {
  return (
    <div className="relative h-full w-full overflow-hidden bg-[#081427]">
      <MiniRouteMap
        polyline={polyline}
        current={currentPosition}
        destination={destinationPosition}
      />
      <div className="pointer-events-none absolute inset-x-2 top-2 z-[500] flex items-center justify-between gap-2">
        <span className="max-w-[120px] truncate rounded-full bg-[#07111f]/85 px-2 py-1 text-[10px] font-semibold text-cyan">
          {currentSegment || "Route"}
        </span>
        <span className="max-w-[120px] truncate rounded-full bg-[#07111f]/85 px-2 py-1 text-[10px] font-semibold text-white">
          {destination}
        </span>
      </div>
      <div className="pointer-events-none absolute inset-x-2 bottom-2 z-[500] h-1 overflow-hidden rounded-full bg-white/15">
        <div
          className="h-full rounded-full bg-cyan transition-[width] duration-700 ease-out"
          style={{ width: `${Math.max(0, Math.min(100, progress))}%` }}
        />
      </div>
    </div>
  );
}
