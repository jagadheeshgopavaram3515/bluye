"use client";

import { motion } from "framer-motion";

const Bolt = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" className="text-cyan">
    <path d="M13 2L4 14h6l-1 8 9-12h-6l1-8z" fill="currentColor" />
  </svg>
);

export default function BatteryCard({ battery = 0 }: { battery?: number }) {
  // Map a 12V system roughly: 11.8V (empty) → 14.4V (charging full).
  const pct = Math.max(4, Math.min(100, ((battery - 11.8) / (14.4 - 11.8)) * 100));
  return (
    <div className="panel-soft flex flex-col gap-2 p-3">
      <span className="text-[11px] font-semibold tracking-[0.18em] text-cyan">BATTERY</span>
      <div className="flex items-center gap-2">
        <Bolt />
        <span className="text-[22px] font-bold tabular-nums text-white">{battery.toFixed(1)} v</span>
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
