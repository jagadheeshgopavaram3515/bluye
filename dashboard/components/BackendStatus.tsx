"use client";

import { useEffect, useState } from "react";
import GpsDebugStatus from "@/components/GpsDebugStatus";

const API = process.env.NEXT_PUBLIC_BLUYE_API ?? "http://localhost:8080";

/**
 * BackendStatus — tiny top-right health pill (LIVE / OFFLINE) + current avatar
 * state, so you can tell at a glance whether the backend is reachable and what
 * Bluye is doing. Polls /health every 2s; never blocks rendering.
 */
export default function BackendStatus({ state, mode }: { state: string; mode: string }) {
  const [online, setOnline] = useState<boolean | null>(null);

  useEffect(() => {
    let stop = false;
    const ping = async () => {
      try {
        const r = await fetch(API + "/health", { cache: "no-store" });
        if (!stop) setOnline(r.ok);
      } catch {
        if (!stop) setOnline(false);
      }
    };
    ping();
    const id = window.setInterval(ping, 2000);
    return () => {
      stop = true;
      window.clearInterval(id);
    };
  }, []);

  const color = online == null ? "#9aa6b8" : online ? "#22e0a1" : "#ff5d5d";
  const label = online == null ? "..." : online ? "LIVE" : "OFFLINE";
  const beast = mode && mode !== "normal";

  return (
    <div className="absolute right-3 top-2 z-50 flex flex-col items-end gap-2">
      <div className="flex items-center gap-2 rounded-full border border-white/10 bg-black/55 px-3 py-1 text-[11px] font-semibold tracking-wide backdrop-blur-sm">
        <span
          className="inline-block h-2 w-2 rounded-full"
          style={{ background: color, boxShadow: `0 0 8px ${color}`, animation: online ? "pulse 1.6s ease-in-out infinite" : undefined }}
        />
        <span style={{ color }}>{label}</span>
        <span className="text-[#8fb2d8]">
          · {state}
          {beast ? ` · ${mode}` : ""}
        </span>
      </div>
      <GpsDebugStatus />
    </div>
  );
}
