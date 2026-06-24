"use client";

import { motion } from "framer-motion";

const CX = 180;
const CY = 180;
const R = 150; // arc radius
const START = 135; // deg (lower-left)
const SWEEP = 270; // total deg, gap at bottom
const RPM_MAX = 12000;
const REDLINE = 10000;

function polar(cx: number, cy: number, r: number, deg: number) {
  const rad = (deg * Math.PI) / 180;
  return { x: cx + r * Math.cos(rad), y: cy + r * Math.sin(rad) };
}
function arc(cx: number, cy: number, r: number, a0: number, a1: number) {
  const s = polar(cx, cy, r, a0);
  const e = polar(cx, cy, r, a1);
  const large = a1 - a0 <= 180 ? 0 : 1;
  return `M ${s.x} ${s.y} A ${r} ${r} 0 ${large} 1 ${e.x} ${e.y}`;
}

export default function Speedometer({
  speed = 0,
  rpm = 0,
  gear = 0,
}: {
  speed?: number;
  rpm?: number;
  gear?: number;
}) {
  const t = Math.max(0, Math.min(1, rpm / RPM_MAX));
  const angle = START + t * SWEEP;
  const ticks = [0, 2, 4, 6, 8, 10, 12];

  return (
    <div className="relative h-[360px] w-[360px]">
      <svg viewBox="0 0 360 360" className="h-full w-full overflow-visible">
        <defs>
          <linearGradient id="rpmGrad" x1="0" y1="1" x2="1" y2="0">
            <stop offset="0%" stopColor="#1aa3e0" />
            <stop offset="70%" stopColor="#3bc9ff" />
            <stop offset="100%" stopColor="#ff3b46" />
          </linearGradient>
          <filter id="glow" x="-50%" y="-50%" width="200%" height="200%">
            <feGaussianBlur stdDeviation="3.2" result="b" />
            <feMerge>
              <feMergeNode in="b" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        {/* background track */}
        <path
          d={arc(CX, CY, R, START, START + SWEEP)}
          fill="none"
          stroke="rgba(59,201,255,0.14)"
          strokeWidth="10"
          strokeLinecap="round"
        />
        {/* redline segment */}
        <path
          d={arc(CX, CY, R, START + (REDLINE / RPM_MAX) * SWEEP, START + SWEEP)}
          fill="none"
          stroke="rgba(255,59,70,0.55)"
          strokeWidth="10"
          strokeLinecap="round"
        />
        {/* animated RPM value arc */}
        <motion.path
          d={arc(CX, CY, R, START, START + SWEEP)}
          fill="none"
          stroke="url(#rpmGrad)"
          strokeWidth="10"
          strokeLinecap="round"
          pathLength={1}
          strokeDasharray="1 1"
          initial={false}
          animate={{ strokeDashoffset: 1 - t }}
          transition={{ type: "spring", stiffness: 90, damping: 18 }}
          filter="url(#glow)"
        />

        {/* ticks + labels */}
        {ticks.map((k) => {
          const tt = k / 12;
          const a = START + tt * SWEEP;
          const p1 = polar(CX, CY, R - 14, a);
          const p2 = polar(CX, CY, R - 4, a);
          const lp = polar(CX, CY, R - 30, a);
          const red = k >= 10;
          return (
            <g key={k}>
              <line
                x1={p1.x}
                y1={p1.y}
                x2={p2.x}
                y2={p2.y}
                stroke={red ? "#ff3b46" : "#7fb8e6"}
                strokeWidth="2.5"
                strokeLinecap="round"
              />
              <text
                x={lp.x}
                y={lp.y + 4}
                textAnchor="middle"
                fontSize="14"
                fontWeight={600}
                fill={red ? "#ff6671" : "#9ec7ee"}
              >
                {k}
              </text>
            </g>
          );
        })}

        {/* x1000 RPM label (top) */}
        <text x={CX} y={48} textAnchor="middle" fontSize="11" letterSpacing="2" fill="#5e7da3">
          x1000 RPM
        </text>
        <text x={CX} y={64} textAnchor="middle" fontSize="11" letterSpacing="2" fill="#ff5b66" opacity={0.8}>
          {/* redline marker text spacer */}
        </text>

        {/* needle */}
        <motion.g
          style={{ transformOrigin: `${CX}px ${CY}px` }}
          initial={false}
          animate={{ rotate: angle }}
          transition={{ type: "spring", stiffness: 90, damping: 18 }}
        >
          <line x1={CX} y1={CY} x2={CX + R - 26} y2={CY} stroke="#3bc9ff" strokeWidth="3" strokeLinecap="round" filter="url(#glow)" />
        </motion.g>
        <circle cx={CX} cy={CY} r="7" fill="#0a1222" stroke="#3bc9ff" strokeWidth="2" />
      </svg>

      {/* center digital speed */}
      <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
        <div className="mt-2 flex items-end leading-none">
          <span
            className="text-[78px] font-bold tabular-nums tracking-tight text-white"
            style={{ textShadow: "0 0 18px rgba(59,201,255,0.35)" }}
          >
            {String(Math.round(speed)).padStart(3, "0")}
          </span>
        </div>
        <div className="text-[15px] font-semibold tracking-widest text-[#9ec7ee]">km/h</div>

        {/* gear + ROAD badge */}
        <div className="mt-3 flex flex-col items-center">
          <span className="label text-[11px] text-[#5e7da3]">GEAR</span>
          <span className="text-[34px] font-bold leading-none text-cyan" style={{ textShadow: "0 0 14px rgba(59,201,255,0.5)" }}>
            {gear}
          </span>
          <span className="mt-1 rounded-md border border-cyan/40 bg-cyan/10 px-3 py-0.5 text-[12px] font-semibold tracking-[0.2em] text-cyan">
            ROAD
          </span>
        </div>
      </div>
    </div>
  );
}
