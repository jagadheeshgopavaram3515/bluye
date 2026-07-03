"use client";

/**
 * /map — full-screen live phone GPS (Phase 4A).
 *
 * The kiosk home page is a fixed 1280x720 transform-scaled stage; embedding an
 * interactive Leaflet map inside a CSS transform invites pointer/positioning
 * quirks. This dedicated route renders the map full-bleed so "walk with the
 * phone, watch the marker move" is easy to verify on the Pi.
 *
 * LiveMap uses Leaflet (which needs `window`), so it is loaded client-only.
 */
import dynamic from "next/dynamic";

const LiveMap = dynamic(() => import("@/components/navigation/LiveMap"), {
  ssr: false,
  loading: () => (
    <div className="flex h-full w-full items-center justify-center bg-[#081427] text-[#9ec7ee]">
      Loading map…
    </div>
  ),
});

export default function MapPage() {
  return (
    <main className="fixed inset-0 bg-[#081427]">
      <LiveMap />
    </main>
  );
}
