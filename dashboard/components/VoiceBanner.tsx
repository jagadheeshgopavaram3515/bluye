"use client";

import { AnimatePresence, motion } from "framer-motion";

function Waveform() {
  const bars = [10, 18, 8, 22, 14, 20, 9];
  return (
    <div className="flex h-6 items-center gap-[3px]">
      {bars.map((h, i) => (
        <motion.span
          key={i}
          className="w-[3px] rounded-full bg-cyan"
          style={{ height: h }}
          animate={{ scaleY: [0.5, 1, 0.6, 1, 0.5] }}
          transition={{ duration: 1.1, repeat: Infinity, delay: i * 0.08, ease: "easeInOut" }}
        />
      ))}
    </div>
  );
}

export default function VoiceBanner({ reply }: { reply: string }) {
  return (
    <div
      className="panel relative mx-auto flex w-full max-w-[560px] items-center gap-3 px-5 py-3"
      style={{ borderColor: "rgba(59,201,255,0.42)", boxShadow: "0 0 22px rgba(59,201,255,0.28)" }}
    >
      <Waveform />
      <AnimatePresence mode="wait">
        <motion.p
          key={reply}
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.35 }}
          className="line-clamp-2 flex-1 text-[18px] font-medium leading-snug text-white"
        >
          {reply}
        </motion.p>
      </AnimatePresence>
    </div>
  );
}
