"use client";

import { motion } from "framer-motion";

const FuelIcon = () => (
  <svg width="20" height="20" viewBox="0 0 24 24" className="text-cyan">
    <path d="M5 21V5a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v16M4 21h12" stroke="currentColor" strokeWidth="1.7" fill="none" strokeLinecap="round" />
    <path d="M15 9h2a2 2 0 0 1 2 2v5a1.5 1.5 0 0 0 3 0V8l-3-3" stroke="currentColor" strokeWidth="1.7" fill="none" strokeLinecap="round" />
    <rect x="7" y="6" width="6" height="4" rx="1" fill="currentColor" opacity="0.7" />
  </svg>
);

export default function FuelCard({ fuel = 0 }: { fuel?: number }) {
  const pct = Math.max(0, Math.min(100, fuel));
  return (
    <div className="panel-soft flex flex-col gap-2 p-3">
      <span className="text-[11px] font-semibold tracking-[0.18em] text-cyan">FUEL</span>
      <div className="flex items-center gap-2">
        <FuelIcon />
        <span className="text-[22px] font-bold tabular-nums text-white">{Math.round(pct)}%</span>
      </div>
      <div className="h-[6px] w-full overflow-hidden rounded-full bg-white/10">
        <motion.div
          className="h-full rounded-full"
          style={{ background: "linear-gradient(90deg,#1aa3e0,#3bc9ff)" }}
          initial={false}
          animate={{ width: `${pct}%` }}
          transition={{ type: "spring", stiffness: 120, damping: 20 }}
        />
      </div>
    </div>
  );
}
