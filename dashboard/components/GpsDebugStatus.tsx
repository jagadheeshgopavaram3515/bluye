"use client";

import { useEffect, useState } from "react";
import { fetchMobileGpsStatus, type MobileGpsStatus } from "@/services/bluyeApi";

type LoadState = "idle" | "loading" | "ready" | "error";

function statusLabel(status: MobileGpsStatus | null, loadState: LoadState) {
  if (loadState === "loading" && !status) return "Checking...";
  if (!status) return "Check GPS";
  return status.available ? "AVAILABLE" : status.status === "timeout" ? "TIMEOUT" : "NOT AVAILABLE";
}

function statusColor(status: MobileGpsStatus | null, loadState: LoadState) {
  if (loadState === "error") return "#ff5d5d";
  if (!status) return "#8fb2d8";
  return status.available ? "#22e0a1" : "#ff5d5d";
}

function formatTime(value: string | null | undefined) {
  if (!value) return "none";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleTimeString([], { hour12: false, hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

function formatAge(value: number | null | undefined) {
  return typeof value === "number" ? `${value.toFixed(1)} seconds` : "unknown";
}

function yesNo(value: boolean | null | undefined) {
  return value ? "CONNECTED" : "NOT CONNECTED";
}

export default function GpsDebugStatus() {
  const [open, setOpen] = useState(false);
  const [status, setStatus] = useState<MobileGpsStatus | null>(null);
  const [loadState, setLoadState] = useState<LoadState>("idle");
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    setLoadState("loading");
    setError(null);
    try {
      const next = await fetchMobileGpsStatus();
      setStatus(next);
      setLoadState("ready");
    } catch (e) {
      setLoadState("error");
      setError(e instanceof Error ? e.message : "GPS status request failed");
    }
  }

  function toggle() {
    const nextOpen = !open;
    setOpen(nextOpen);
    if (nextOpen) refresh();
  }

  useEffect(() => {
    if (!open) return;
    const id = window.setInterval(refresh, 5000);
    return () => window.clearInterval(id);
  }, [open]);

  const color = statusColor(status, loadState);
  const label = statusLabel(status, loadState);

  return (
    <div className="w-[236px] text-[11px] font-semibold tracking-wide text-white">
      <button
        type="button"
        onClick={toggle}
        className="flex w-full items-center justify-between rounded-xl border border-white/10 bg-black/55 px-3 py-2 text-left shadow-lg backdrop-blur-sm transition active:scale-[0.99]"
        aria-expanded={open}
      >
        <span className="flex items-center gap-2">
          <span aria-hidden>&#128752;</span>
          <span style={{ color }}>GPS: {label}</span>
        </span>
        <span className="text-[#8fb2d8]">{open ? "-" : "+"}</span>
      </button>

      {open && (
        <div className="mt-2 rounded-xl border border-cyan/15 bg-[#07111f]/90 p-3 shadow-xl backdrop-blur-sm">
          <div className="mb-2 flex items-center justify-between">
            <div className="text-[12px] font-black text-cyan">GPS DEBUG</div>
            <button
              type="button"
              onClick={refresh}
              className="rounded-full border border-white/10 px-2 py-0.5 text-[10px] text-[#8fb2d8] transition hover:text-white active:scale-95"
            >
              Refresh
            </button>
          </div>

          <div className="space-y-1.5 text-[#cfe5ff]">
            <div>Status: <span style={{ color }}>{status?.available ? "AVAILABLE" : status ? label : "UNKNOWN"}</span></div>
            <div>Last update: {formatTime(status?.last_update_timestamp)}</div>
            <div>Age: {formatAge(status?.last_update_age_seconds)}</div>
            <div>Timeout: {status?.timeout_seconds ?? "unknown"} seconds</div>
            <div>Mobile bridge: {status ? yesNo(status.mobile_connected) : "UNKNOWN"}</div>
            <div>WebSocket: {status ? yesNo(status.websocket_connected) : "UNKNOWN"}</div>
            {status?.latitude != null && status?.longitude != null && (
              <div className="font-mono text-[10px] text-[#9fc7ef]">
                {status.latitude.toFixed(6)}, {status.longitude.toFixed(6)}
              </div>
            )}
            {(status?.reason || error) && (
              <div className="pt-1 text-[#ffb4b4]">Reason: {status?.reason ?? error}</div>
            )}
            {loadState === "loading" && <div className="text-[#8fb2d8]">Checking...</div>}
          </div>
        </div>
      )}
    </div>
  );
}

