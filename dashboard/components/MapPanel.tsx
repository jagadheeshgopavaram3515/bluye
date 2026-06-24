"use client";

/**
 * MapPanel — placeholder mini-map sized to fill its parent card exactly.
 *
 * FUTURE: swap this SVG for Leaflet + OpenStreetMap tiles (react-leaflet). Keep
 * the same outer box (h-full w-full rounded-xl) so the card layout is unchanged.
 */
const ROUTE_POINTS = [
  { x: 35, y: 132, label: "Attapur" },
  { x: 88, y: 103, label: "Mehdipatnam" },
  { x: 150, y: 72, label: "Jubilee Hills" },
  { x: 205, y: 26, label: "Mini Tirupati" },
];

function markerPosition(progress: number) {
  const p = Math.max(0, Math.min(100, progress)) / 100;
  const scaled = p * (ROUTE_POINTS.length - 1);
  const index = Math.min(Math.floor(scaled), ROUTE_POINTS.length - 2);
  const amount = scaled - index;
  const from = ROUTE_POINTS[index];
  const to = ROUTE_POINTS[index + 1];
  return {
    x: from.x + (to.x - from.x) * amount,
    y: from.y + (to.y - from.y) * amount,
  };
}

export default function MapPanel({
  progress,
  currentSegment,
}: {
  progress: number;
  currentSegment: string;
}) {
  const marker = markerPosition(progress);
  return (
    <div className="relative h-full w-full overflow-hidden rounded-xl border border-cyan/15 bg-[#081427]">
      <svg viewBox="0 0 240 150" preserveAspectRatio="xMidYMid slice" className="h-full w-full">
        {/* faint street grid */}
        <g stroke="rgba(95,140,190,0.18)" strokeWidth="1">
          {[20, 60, 100, 140, 180, 220].map((x) => (
            <line key={"v" + x} x1={x} y1="0" x2={x - 18} y2="150" />
          ))}
          {[25, 65, 105, 130].map((y) => (
            <line key={"h" + y} x1="0" y1={y} x2="240" y2={y + 6} />
          ))}
        </g>
        {/* route */}
        <polyline
          points={ROUTE_POINTS.map((point) => `${point.x},${point.y}`).join(" ")}
          fill="none"
          stroke="#3bc9ff"
          strokeWidth="4"
          strokeLinecap="round"
          style={{ filter: "drop-shadow(0 0 6px rgba(59,201,255,0.6))" }}
        />
        {ROUTE_POINTS.map((point, index) => (
          <g key={point.label}>
            <circle cx={point.x} cy={point.y} r="3" fill="#d9f6ff" />
            <text
              x={point.x + (index === ROUTE_POINTS.length - 1 ? -6 : 5)}
              y={point.y - 6}
              textAnchor={index === ROUTE_POINTS.length - 1 ? "end" : "start"}
              fill={currentSegment === point.label ? "#ffffff" : "#79a8d1"}
              fontSize="7"
              fontWeight={currentSegment === point.label ? "700" : "500"}
            >
              {point.label}
            </text>
          </g>
        ))}
        {/* current position marker (moving blue arrow) */}
        <g
          transform={`translate(${marker.x},${marker.y})`}
          style={{ transition: "transform 700ms ease-out" }}
        >
          <circle r="11" fill="rgba(59,201,255,0.18)" />
          <path d="M0 -8 L6 8 L0 4 L-6 8 Z" fill="#3bc9ff" />
        </g>
      </svg>
    </div>
  );
}
