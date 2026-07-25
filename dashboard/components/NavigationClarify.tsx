"use client";

import { motion } from "framer-motion";
import { chooseClarification, clearNavigationRoute, type NavigationRoute } from "@/services/bluyeApi";

/**
 * Shown when the backend found candidate destinations but wasn't confident
 * enough to auto-route (route.clarification.active). Large, glanceable, tap-to-
 * choose targets for the Raspberry Pi touchscreen. Selecting an option POSTs to
 * the clarification endpoint; the 1s route poll then flips the map to the live
 * route, so no extra state wiring is needed here.
 */
export default function NavigationClarify({ route }: { route: NavigationRoute }) {
  const c = route.clarification;
  if (!c?.active) return null;
  const options = c.options ?? [];

  return (
    <motion.div
      key="nav-clarify"
      className="absolute inset-0 z-[30] grid place-items-center bg-[#05080f]/80 backdrop-blur-sm"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.25, ease: "easeOut" }}
    >
      <div className="w-[560px] max-w-[92%] rounded-3xl border border-cyan/25 bg-[#07111f]/95 p-6 shadow-2xl">
        <div className="text-[13px] font-black uppercase tracking-[0.14em] text-[#82b7df]">
          Choose destination
        </div>
        <div className="mt-1 text-[22px] font-black leading-tight text-white">
          {c.prompt || `Which "${c.raw ?? ""}" did you mean?`}
        </div>

        <div className="mt-4 flex flex-col gap-3">
          {options.map((o) => (
            <button
              key={o.index}
              type="button"
              onClick={() => chooseClarification(o.index)}
              className="group flex items-center gap-4 rounded-2xl border border-white/12 bg-white/[0.04] px-4 py-4 text-left transition active:scale-[0.98] hover:border-cyan/40 hover:bg-cyan/10"
            >
              <span className="grid h-11 w-11 shrink-0 place-items-center rounded-full bg-cyan text-[20px] font-black text-[#03111d]">
                ➤
              </span>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[17px] font-bold text-white">
                  {firstPart(o.label)}
                </span>
                <span className="block truncate text-[13px] text-[#9ec7ee]">
                  {restPart(o.label)}
                </span>
              </span>
              {typeof o.distance_km === "number" && (
                <span className="shrink-0 text-right">
                  <span className="block text-[20px] font-black text-cyan">
                    {o.distance_km.toFixed(1)}
                  </span>
                  <span className="block text-[11px] font-semibold uppercase text-[#82b7df]">km</span>
                </span>
              )}
            </button>
          ))}
        </div>

        <button
          type="button"
          onClick={() => clearNavigationRoute()}
          className="mt-4 w-full rounded-2xl border border-white/12 py-3 text-[14px] font-bold uppercase tracking-[0.08em] text-[#9ec7ee] transition active:scale-[0.98] hover:bg-white/5"
        >
          Cancel
        </button>
      </div>
    </motion.div>
  );
}

// "Mehfil hotel, Narayanaguda Road, Hyderabad, ..." → name + the rest, so the
// primary line stays glanceable and the detail line carries the address.
function firstPart(label: string): string {
  return label.split(",")[0]?.trim() || label;
}
function restPart(label: string): string {
  const parts = label.split(",").slice(1).map((s) => s.trim());
  return parts.slice(0, 3).join(", ");
}
