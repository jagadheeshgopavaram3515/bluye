"use client";

/**
 * LiveMap — Phase 4A live phone GPS + Phase 4B real route drawing.
 *
 * Shows OpenStreetMap tiles with the phone's current position (marker + accuracy
 * circle), and, when a route is active, draws the calculated polyline, the
 * destination marker, and an info panel (ETA / remaining distance / next turn).
 *
 * Data sources (both polled once a second):
 *   GET /api/mobile/location    — live GPS (Phase 4A)
 *   GET /api/navigation/route   — active route (Phase 4B)
 *
 * NO routing happens here — the backend owns geocoding + OpenRouteService and the
 * key never reaches the browser. This component only visualizes.
 *
 * Leaflet touches `window`, so this component must never be server-rendered.
 * Load it via next/dynamic with { ssr: false } (see app/map/page.tsx).
 * The markers are SVG CircleMarkers (not Leaflet image markers) so we don't
 * depend on Leaflet's default marker PNGs, which 404 under bundlers.
 */
import "leaflet/dist/leaflet.css";

import { useEffect, useRef, useState } from "react";
import {
  Circle,
  CircleMarker,
  MapContainer,
  Polyline,
  TileLayer,
  useMap,
} from "react-leaflet";
import {
  pollMobileLocation,
  pollNavigationRoute,
  type MobileLocation,
  type NavigationRoute,
} from "@/services/bluyeApi";

// Neutral starting view (Hyderabad) shown behind the "waiting" overlay until the
// first real fix arrives and we recenter.
const FALLBACK_CENTER: [number, number] = [17.385, 78.4867];
const FALLBACK_ZOOM = 13;
const FIRST_FIX_ZOOM = 17;

function hasFix(loc: MobileLocation): loc is MobileLocation & {
  latitude: number;
  longitude: number;
} {
  return (
    loc.connected &&
    typeof loc.latitude === "number" &&
    typeof loc.longitude === "number"
  );
}

/**
 * Follows the live position: zoom-in + center on the first fix, then gently pan
 * to keep the marker in view on every later fix. While a route is active we let
 * FitRoute own the view instead, so the whole route stays framed.
 */
function FollowPosition({
  position,
  paused,
}: {
  position: [number, number] | null;
  paused: boolean;
}) {
  const map = useMap();
  const centeredOnce = useRef(false);

  useEffect(() => {
    if (!position || paused) return;
    if (!centeredOnce.current) {
      centeredOnce.current = true;
      map.setView(position, FIRST_FIX_ZOOM);
    } else {
      map.panTo(position);
    }
  }, [map, position, paused]);

  return null;
}

/** Fit the map to a route's bounding box once, when a new route arrives. */
function FitRoute({ route }: { route: NavigationRoute }) {
  const map = useMap();
  const lastKey = useRef<string>("");

  useEffect(() => {
    if (!route.active || !route.bbox) return;
    const key = `${route.destination}:${route.polyline.length}`;
    if (key === lastKey.current) return;
    lastKey.current = key;
    map.fitBounds(route.bbox, { padding: [40, 40] });
  }, [map, route]);

  return null;
}

function StatusPill({ connected }: { connected: boolean }) {
  return (
    <div className="pointer-events-none absolute right-3 top-3 z-[1000]">
      <span
        className={
          "flex items-center gap-2 rounded-full px-3 py-1 text-[12px] font-semibold shadow-lg backdrop-blur " +
          (connected
            ? "bg-emerald-500/90 text-white"
            : "bg-amber-500/90 text-black")
        }
      >
        <span
          className={
            "h-2 w-2 rounded-full " +
            (connected ? "bg-white" : "bg-black/70 animate-pulse")
          }
        />
        {connected ? "Phone connected" : "Waiting for GPS"}
      </span>
    </div>
  );
}

/** Bottom overlay: destination + ETA/distance + next turn (Phase 4B). */
function RouteInfo({ route }: { route: NavigationRoute }) {
  return (
    <div className="pointer-events-none absolute inset-x-3 bottom-3 z-[1000]">
      <div className="mx-auto max-w-[520px] rounded-2xl border border-cyan/20 bg-[#0b1a30]/90 px-5 py-3 text-white shadow-xl backdrop-blur">
        <div className="flex items-center justify-between gap-3">
          <span className="text-[12px] font-semibold tracking-[0.2em] text-cyan">
            NAVIGATION
          </span>
          <span className="max-w-[280px] truncate text-[13px] font-semibold">
            {route.destination}
          </span>
        </div>
        {route.next_instruction && (
          <div className="mt-1 truncate text-[14px] font-semibold">
            {route.next_instruction}
          </div>
        )}
        <div className="mt-1 flex items-center gap-4 text-[13px] text-[#9ec7ee]">
          <span>
            <span className="font-semibold text-white">{route.distance}</span> left
          </span>
          {route.eta && (
            <span>
              ETA <span className="font-semibold text-white">{route.eta}</span>
            </span>
          )}
          {route.duration && (
            <span className="text-[#6f93b8]">{route.duration} total</span>
          )}
        </div>
        <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-white/10">
          <div
            className="h-full rounded-full bg-cyan transition-[width] duration-700 ease-out"
            style={{ width: `${Math.max(0, Math.min(100, route.progress))}%` }}
          />
        </div>
      </div>
    </div>
  );
}

export default function LiveMap() {
  const [loc, setLoc] = useState<MobileLocation | null>(null);
  const [route, setRoute] = useState<NavigationRoute | null>(null);

  useEffect(() => pollMobileLocation(setLoc, { intervalMs: 1000 }), []);
  useEffect(() => pollNavigationRoute(setRoute, { intervalMs: 1000 }), []);

  const fix = loc && hasFix(loc) ? loc : null;
  const position: [number, number] | null = fix
    ? [fix.latitude, fix.longitude]
    : null;
  const connected = !!loc?.connected;
  const routeActive = !!route?.active && route.polyline.length > 1;
  const destination: [number, number] | null =
    route?.active &&
    typeof route.destination_lat === "number" &&
    typeof route.destination_lon === "number"
      ? [route.destination_lat, route.destination_lon]
      : null;

  return (
    <div className="relative h-full w-full overflow-hidden">
      <MapContainer
        center={FALLBACK_CENTER}
        zoom={FALLBACK_ZOOM}
        className="h-full w-full"
        scrollWheelZoom
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />

        {routeActive && (
          <Polyline
            positions={route!.polyline}
            pathOptions={{
              color: "#3bc9ff",
              weight: 6,
              opacity: 0.9,
              lineJoin: "round",
              lineCap: "round",
            }}
          />
        )}

        {destination && (
          <CircleMarker
            center={destination}
            radius={9}
            pathOptions={{
              color: "#ffffff",
              weight: 2,
              fillColor: "#ff4d6d",
              fillOpacity: 1,
            }}
          />
        )}

        {position && (
          <>
            {typeof fix?.accuracy === "number" && fix.accuracy > 0 && (
              <Circle
                center={position}
                radius={fix.accuracy}
                pathOptions={{
                  color: "#3bc9ff",
                  weight: 1,
                  fillColor: "#3bc9ff",
                  fillOpacity: 0.12,
                }}
              />
            )}
            <CircleMarker
              center={position}
              radius={8}
              pathOptions={{
                color: "#ffffff",
                weight: 2,
                fillColor: "#3bc9ff",
                fillOpacity: 1,
              }}
            />
          </>
        )}

        <FollowPosition position={position} paused={routeActive} />
        {route && <FitRoute route={route} />}
      </MapContainer>

      <StatusPill connected={connected} />

      {routeActive && route && <RouteInfo route={route} />}

      {!fix && (
        <div className="pointer-events-none absolute inset-0 z-[900] flex items-center justify-center bg-[#081427]/70 backdrop-blur-sm">
          <div className="rounded-2xl border border-cyan/20 bg-[#0b1a30]/90 px-6 py-4 text-center shadow-xl">
            <div className="text-[15px] font-semibold text-white">
              Waiting for phone GPS…
            </div>
            <div className="mt-1 text-[12px] text-[#9ec7ee]">
              Open the Bluye app on your phone and start location sharing.
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
