"use client";

import "leaflet/dist/leaflet.css";

import L from "leaflet";
import { memo, useEffect, useMemo, useRef, useState } from "react";
import {
  Circle,
  CircleMarker,
  MapContainer,
  Marker,
  Polyline,
  TileLayer,
  ZoomControl,
  useMap,
} from "react-leaflet";
import {
  pollMobileLocation,
  pollNavigationRoute,
  type MobileLocation,
  type NavigationRoute,
} from "@/services/bluyeApi";

const FALLBACK_CENTER: [number, number] = [17.385, 78.4867];
const IDLE_ZOOM = 15;
const MOVE_MS = 850;
const CAMERA_MIN_MS = 700;
const ROUTE_LOOKAHEAD_M = 220;

function hasFix(loc: MobileLocation | null): loc is MobileLocation & {
  latitude: number;
  longitude: number;
} {
  return !!loc?.connected && typeof loc.latitude === "number" && typeof loc.longitude === "number";
}

function formatMeters(value?: number | null): string {
  if (typeof value !== "number" || !Number.isFinite(value)) return "";
  if (value >= 1000) return `${(value / 1000).toFixed(1)} km`;
  return `${Math.max(10, Math.round(value / 10) * 10)} m`;
}

function formatSpeed(speed?: number | null): string {
  if (typeof speed !== "number" || !Number.isFinite(speed)) return "--";
  return `${Math.max(0, Math.round(speed * 3.6))} km/h`;
}

function routeKey(route: NavigationRoute | null) {
  if (!route?.active) return "idle";
  return `${route.destination}:${route.polyline.length}:${route.last_update ?? 0}`;
}

function haversineMeters(a: [number, number], b: [number, number]) {
  const r = 6371000;
  const p1 = (a[0] * Math.PI) / 180;
  const p2 = (b[0] * Math.PI) / 180;
  const dp = ((b[0] - a[0]) * Math.PI) / 180;
  const dl = ((b[1] - a[1]) * Math.PI) / 180;
  const h =
    Math.sin(dp / 2) * Math.sin(dp / 2) +
    Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) * Math.sin(dl / 2);
  return 2 * r * Math.asin(Math.sqrt(h));
}

function nearestRouteIndex(route: [number, number][], pos: [number, number] | null) {
  if (!pos || route.length === 0) return 0;
  let best = 0;
  let bestD = Infinity;
  for (let i = 0; i < route.length; i += 1) {
    const d = haversineMeters(pos, route[i]);
    if (d < bestD) {
      bestD = d;
      best = i;
    }
  }
  return best;
}

function routePointAhead(route: NavigationRoute | null, pos: [number, number] | null, meters = ROUTE_LOOKAHEAD_M) {
  if (!route?.active || !pos || route.polyline.length < 2) return pos;
  let idx = nearestRouteIndex(route.polyline, pos);
  let remaining = meters;
  while (idx < route.polyline.length - 1) {
    const from = route.polyline[idx];
    const to = route.polyline[idx + 1];
    const seg = haversineMeters(from, to);
    if (seg >= remaining) {
      const t = seg <= 0 ? 0 : remaining / seg;
      return [from[0] + (to[0] - from[0]) * t, from[1] + (to[1] - from[1]) * t] as [number, number];
    }
    remaining -= seg;
    idx += 1;
  }
  return route.polyline[route.polyline.length - 1];
}

function distanceToNextManeuver(route: NavigationRoute | null, position: [number, number] | null) {
  if (!route?.active || !position || !route.polyline.length) return null;
  const idx = nearestRouteIndex(route.polyline, position);
  const step = route.steps?.find((s) => typeof s.wp_end === "number" && s.wp_end >= idx);
  const end = typeof step?.wp_end === "number" ? route.polyline[Math.min(step.wp_end, route.polyline.length - 1)] : null;
  return end ? haversineMeters(position, end) : step?.distance ?? null;
}

function activeStep(route: NavigationRoute | null, position: [number, number] | null) {
  if (!route?.active || !route.steps?.length || !position) return route?.steps?.[0];
  const idx = nearestRouteIndex(route.polyline, position);
  return route.steps.find((s) => typeof s.wp_end === "number" && s.wp_end >= idx) ?? route.steps[route.steps.length - 1];
}

function navigationZoom(route: NavigationRoute | null, position: [number, number] | null, speed: number | null) {
  const next = distanceToNextManeuver(route, position);
  const kmh = typeof speed === "number" ? speed * 3.6 : 0;
  const instruction = (route?.next_instruction || "").toLowerCase();
  if (route?.off_route) return 17;
  if (instruction.includes("roundabout")) return 19;
  if (typeof next === "number" && next <= 90) return 19;
  if (typeof next === "number" && next <= 260) return 18.5;
  if (kmh >= 75) return 16.8;
  if (kmh >= 45) return 17.5;
  return 18;
}

function maneuverLabel(instruction: string) {
  const text = instruction.toLowerCase();
  if (text.includes("right")) return "RIGHT TURN";
  if (text.includes("left")) return "LEFT TURN";
  if (text.includes("roundabout")) return "ROUNDABOUT";
  if (text.includes("arrive")) return "ARRIVE";
  if (text.includes("u-turn") || text.includes("uturn")) return "U-TURN";
  return "CONTINUE";
}

function maneuverClass(instruction: string) {
  const text = instruction.toLowerCase();
  if (text.includes("right")) return "turn-right";
  if (text.includes("left")) return "turn-left";
  if (text.includes("roundabout")) return "roundabout";
  if (text.includes("arrive")) return "arrive";
  return "straight";
}

function motorcycleIcon(heading: number) {
  return L.divIcon({
    className: "bluye-moto-marker",
    iconSize: [64, 64],
    iconAnchor: [32, 32],
    html: `<div class="bluye-moto-bearing" style="--heading:${heading}deg"><div class="bluye-moto-focus"></div><div class="bluye-moto-arrow"></div><div class="bluye-moto-core"></div></div>`,
  });
}

const destinationIcon = L.divIcon({
  className: "bluye-destination-marker",
  iconSize: [34, 44],
  iconAnchor: [17, 42],
  html: `<div class="bluye-dest-pin"><div></div></div>`,
});

function SmoothRiderMarker({ position, heading }: { position: [number, number] | null; heading: number }) {
  const markerRef = useRef<L.Marker | null>(null);
  const currentRef = useRef<[number, number] | null>(position);
  const rafRef = useRef<number | null>(null);
  const icon = useMemo(() => motorcycleIcon(heading), [heading]);

  useEffect(() => {
    const marker = markerRef.current;
    if (!marker || !position) return;
    const from = currentRef.current ?? position;
    const to = position;
    const started = performance.now();
    if (rafRef.current) cancelAnimationFrame(rafRef.current);
    const frame = (now: number) => {
      const t = Math.min(1, (now - started) / MOVE_MS);
      const eased = 1 - Math.pow(1 - t, 3);
      marker.setLatLng([from[0] + (to[0] - from[0]) * eased, from[1] + (to[1] - from[1]) * eased]);
      if (t < 1) rafRef.current = requestAnimationFrame(frame);
      else currentRef.current = to;
    };
    rafRef.current = requestAnimationFrame(frame);
    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
    };
  }, [position]);

  if (!position) return null;
  return <Marker ref={markerRef} position={position} icon={icon} zIndexOffset={1200} />;
}

function NavigationCamera({
  position,
  heading,
  navigating,
  route,
  speed,
  compact = false,
}: {
  position: [number, number] | null;
  heading: number;
  navigating: boolean;
  route: NavigationRoute | null;
  speed: number | null;
  compact?: boolean;
}) {
  const map = useMap();
  const lastMoveAt = useRef(0);
  const lastRouteKey = useRef("");
  const centeredOnce = useRef(false);

  useEffect(() => {
    if (!position) return;
    const now = performance.now();
    if (navigating && now - lastMoveAt.current < CAMERA_MIN_MS) return;
    lastMoveAt.current = now;

    if (navigating) {
      // A small embedded panel reads clearer one step wider than full-screen.
      const zoom = navigationZoom(route, position, speed) - (compact ? 1 : 0);
      const ahead = routePointAhead(route, position, ROUTE_LOOKAHEAD_M);
      const focus: [number, number] = ahead
        ? [position[0] * 0.35 + ahead[0] * 0.65, position[1] * 0.35 + ahead[1] * 0.65]
        : position;
      const riderPoint = map.project(position, zoom);
      const focusPoint = map.project(focus, zoom);
      const leadX = (focusPoint.x - riderPoint.x) * 0.35;
      const leadY = (focusPoint.y - riderPoint.y) * 0.35;
      // Keep the rider in the lower third but ALWAYS on-screen: scale the offset
      // to the map height (no fixed floor), so a small embedded panel doesn't
      // shove the marker off the bottom edge under the maneuver card.
      const screenOffsetY = Math.min(map.getSize().y * 0.2, 220);
      const target = map.unproject([riderPoint.x + leadX, riderPoint.y + leadY - screenOffsetY], zoom);
      map.flyTo(target, zoom, { animate: true, duration: 0.75, easeLinearity: 0.18 });
      return;
    }

    if (!centeredOnce.current) {
      centeredOnce.current = true;
      map.setView(position, IDLE_ZOOM, { animate: true });
    } else {
      map.panTo(position, { animate: true, duration: 0.65 });
    }
  }, [heading, map, navigating, position, route, speed]);

  useEffect(() => {
    if (!route?.active || !route.bbox || position) return;
    const key = routeKey(route);
    if (key === lastRouteKey.current) return;
    lastRouteKey.current = key;
    map.fitBounds(route.bbox, { padding: [80, 80], animate: true });
  }, [map, position, route]);

  return null;
}

function StatusPill({ connected, accuracy }: { connected: boolean; accuracy: number | null }) {
  const weak = connected && typeof accuracy === "number" && accuracy > 35;
  return (
    <div className="pointer-events-none absolute right-4 top-4 z-[1000]">
      <span className={`bluye-nav-pill ${connected && !weak ? "is-good" : "is-warn"}`}>
        <span />
        {connected ? (weak ? "GPS weak" : "GPS live") : "Waiting for GPS"}
      </span>
    </div>
  );
}

function Compass({ heading }: { heading: number }) {
  return (
    <div className="pointer-events-none absolute right-4 top-16 z-[1000] grid h-12 w-12 place-items-center rounded-full border border-white/15 bg-[#07111f]/82 text-white shadow-xl backdrop-blur">
      <div className="text-[11px] font-black" style={{ transform: `rotate(${-heading}deg)` }}>
        N
      </div>
    </div>
  );
}

function ManeuverIcon({ instruction }: { instruction: string }) {
  return (
    <div className={`bluye-turn-icon ${maneuverClass(instruction)}`}>
      <span />
    </div>
  );
}

function NavigationHeader({
  route,
  speed,
  accuracy,
}: {
  route: NavigationRoute;
  speed: number | null;
  accuracy: number | null;
}) {
  return (
    <div className="pointer-events-none absolute left-4 right-20 top-4 z-[1000]">
      <div className="bluye-nav-header">
        <div className="min-w-0">
          <div className="truncate text-[13px] font-bold uppercase tracking-[0.08em] text-[#82b7df]">Navigating to</div>
          <div className="truncate text-[22px] font-black leading-tight text-white">{route.destination}</div>
        </div>
        <div className="grid grid-cols-3 gap-3 text-right">
          <Metric label="ETA" value={route.eta || "--"} />
          <Metric label="Left" value={route.distance || "--"} />
          <Metric label="Speed" value={formatSpeed(speed)} />
        </div>
        <div className="hidden text-right md:block">
          <div className="text-[11px] font-bold uppercase text-[#82b7df]">GPS</div>
          <div className="text-[16px] font-black text-white">{typeof accuracy === "number" ? `${accuracy.toFixed(0)} m` : "--"}</div>
        </div>
      </div>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <div className="text-[11px] font-bold uppercase text-[#82b7df]">{label}</div>
      <div className="text-[17px] font-black text-white">{value}</div>
    </div>
  );
}

function RouteCard({
  route,
  position,
}: {
  route: NavigationRoute;
  position: [number, number] | null;
}) {
  const step = activeStep(route, position);
  const nextDistance = formatMeters(distanceToNextManeuver(route, position) ?? step?.distance);
  const street = step?.name || route.destination;
  const label = maneuverLabel(route.next_instruction || step?.instruction || "");

  return (
    <div className="pointer-events-none absolute inset-x-4 bottom-4 z-[1000]">
      <div className="bluye-maneuver-card mx-auto max-w-[820px]">
        <div className="flex items-center gap-5 px-5 py-4">
          <ManeuverIcon instruction={route.next_instruction || step?.instruction || ""} />
          <div className="min-w-0 flex-1">
            <div className="text-[13px] font-black uppercase tracking-[0.1em] text-[#8bcdf5]">{label}</div>
            <div className="mt-1 truncate text-[34px] font-black leading-none text-white">
              {nextDistance || "Continue"}
            </div>
            <div className="mt-2 truncate text-[18px] font-bold text-[#bedfff]">
              {route.next_instruction || "Continue"} {street ? `onto ${street}` : ""}
            </div>
          </div>
          <div className="hidden min-w-[130px] text-right sm:block">
            <div className="text-[12px] font-bold uppercase text-[#82b7df]">Arrival</div>
            <div className="text-[24px] font-black text-white">{route.eta || "--"}</div>
            <div className="mt-1 text-[14px] font-bold text-[#bedfff]">{route.distance || "--"} left</div>
          </div>
        </div>
        <div className="h-2 bg-white/10">
          <div
            className="h-full rounded-r-full bg-[#35d6ff] transition-[width] duration-700 ease-out"
            style={{ width: `${Math.max(0, Math.min(100, route.progress))}%` }}
          />
        </div>
      </div>
    </div>
  );
}

function BottomInfoPanel({
  route,
  position,
}: {
  route: NavigationRoute;
  position: [number, number] | null;
}) {
  const step = activeStep(route, position);
  return (
    <div className="pointer-events-none absolute bottom-[152px] left-4 z-[1000] hidden w-[300px] md:block">
      <div className="bluye-nav-bottom">
        <Metric label="Current road" value={step?.name || "Route"} />
        <Metric label="Travel time" value={route.duration || "--"} />
        <Metric label="Status" value={route.route_status === "off_route" ? "Off route" : "On route"} />
      </div>
    </div>
  );
}

// ---- Compact overlay: a single small card pinned to the TOP of the embedded
// dashboard panel. Destination + ETA on one row, the next maneuver on the next,
// so the rest of the square stays clear map. No floating banners.
function CompactTop({
  route,
  position,
}: {
  route: NavigationRoute;
  position: [number, number] | null;
}) {
  const step = activeStep(route, position);
  const nextDistance = formatMeters(distanceToNextManeuver(route, position) ?? step?.distance);
  const street = step?.name || route.destination;
  return (
    <div className="pointer-events-none absolute left-2 right-10 top-2 z-[1000]">
      <div className="rounded-xl border border-white/10 bg-[#07111f]/90 px-2.5 py-1.5 backdrop-blur">
        <div className="flex items-center justify-between gap-2">
          <div className="min-w-0">
            <div className="text-[8px] font-bold uppercase tracking-[0.12em] text-[#82b7df]">Navigating to</div>
            <div className="truncate text-[13px] font-black leading-tight text-white">{route.destination}</div>
          </div>
          <div className="shrink-0 text-right">
            <div className="text-[13px] font-black leading-none text-white">{route.eta || "--"}</div>
            <div className="mt-0.5 text-[10px] font-bold text-[#bedfff]">{route.distance || "--"}</div>
          </div>
        </div>
        <div className="mt-1.5 flex items-center gap-2 border-t border-white/10 pt-1.5">
          <div className="scale-[0.6] -ml-2 -my-1"><ManeuverIcon instruction={route.next_instruction || step?.instruction || ""} /></div>
          <div className="shrink-0 text-[16px] font-black leading-none text-white">{nextDistance || "Continue"}</div>
          <div className="min-w-0 truncate text-[11px] font-semibold text-[#bedfff]">
            {route.next_instruction || "Continue"} {street ? `onto ${street}` : ""}
          </div>
        </div>
      </div>
    </div>
  );
}

function NavBanner({ route, connected }: { route: NavigationRoute | null; connected: boolean }) {
  const [message, setMessage] = useState("");
  const lastKey = useRef("");
  const lastStatus = useRef("");

  useEffect(() => {
    let next = "";
    const key = routeKey(route);
    if (!connected) next = "GPS signal lost";
    else if (route?.arrived) next = "Destination reached";
    else if (route?.off_route) next = "Recalculating route...";
    else if (route?.active && key !== lastKey.current && lastKey.current) next = "Route updated";
    else if (route?.active && lastStatus.current === "off_route" && route.route_status === "navigating") next = "Back on route";

    lastKey.current = key;
    lastStatus.current = route?.route_status || "";
    if (!next) return;
    setMessage(next);
    const timer = window.setTimeout(() => setMessage(""), 2600);
    return () => window.clearTimeout(timer);
  }, [connected, route]);

  if (!message) return null;
  return (
    <div className="pointer-events-none absolute left-1/2 top-[92px] z-[1000] -translate-x-1/2">
      <div className={`bluye-nav-banner ${message.includes("lost") || message.includes("Recalculating") ? "warn" : ""}`}>
        {message}
      </div>
    </div>
  );
}

function MapPerfProbe() {
  useEffect(() => {
    let frames = 0;
    let last = performance.now();
    let raf = 0;
    const loop = (now: number) => {
      frames += 1;
      if (now - last >= 5000) {
        console.info(`MAP_RENDER_FPS ${Math.round((frames * 1000) / (now - last))}`);
        frames = 0;
        last = now;
      }
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, []);
  return null;
}

const RouteLayers = memo(function RouteLayers({
  route,
  position,
}: {
  route: NavigationRoute | null;
  position: [number, number] | null;
}) {
  const active = !!route?.active && route.polyline.length > 1;
  const split = useMemo(() => {
    if (!active || !route) return { completed: [], remaining: [] as [number, number][] };
    const idx = nearestRouteIndex(route.polyline, position);
    return {
      completed: route.polyline.slice(0, Math.max(1, idx + 1)),
      remaining: route.polyline.slice(Math.max(0, idx)),
    };
  }, [active, position, route]);

  if (!active || !route) return null;
  const baseRemaining = split.remaining.length > 1 ? split.remaining : route.polyline;
  // Start the drawn line at the rider's EXACT marker position, not at the first
  // polyline vertex (which OpenRouteService snaps to the nearest road, i.e. the
  // next street). This makes the blue line always connect to the marker.
  const remaining = position ? [position, ...baseRemaining] : baseRemaining;
  return (
    <>
      {split.completed.length > 1 && (
        <Polyline
          key={`done-${routeKey(route)}`}
          positions={split.completed}
          pathOptions={{ color: "#667085", weight: 9, opacity: 0.45, lineJoin: "round", lineCap: "round" }}
        />
      )}
      <Polyline
        key={`halo-${routeKey(route)}`}
        positions={remaining}
        pathOptions={{ color: route.off_route ? "#4a1d05" : "#051321", weight: 18, opacity: 0.8, lineJoin: "round", lineCap: "round" }}
      />
      <Polyline
        key={`route-${routeKey(route)}`}
        positions={remaining}
        pathOptions={{
          color: route.off_route ? "#ffb020" : "#1fd3ff",
          weight: 10,
          opacity: 0.98,
          lineJoin: "round",
          lineCap: "round",
          dashArray: route.off_route ? "14 14" : undefined,
        }}
      />
    </>
  );
});

export default function LiveMap({ compact = false }: { compact?: boolean }) {
  const [loc, setLoc] = useState<MobileLocation | null>(null);
  const [route, setRoute] = useState<NavigationRoute | null>(null);

  useEffect(() => pollMobileLocation(setLoc, { intervalMs: 1000 }), []);
  useEffect(() => pollNavigationRoute(setRoute, { intervalMs: 1000 }), []);

  const fix = hasFix(loc) ? loc : null;
  const position: [number, number] | null = fix ? [fix.latitude, fix.longitude] : null;
  const heading = typeof fix?.heading === "number" ? fix.heading : 0;
  const routeActive = !!route?.active && route.polyline.length > 1;
  const destination: [number, number] | null =
    route?.active && typeof route.destination_lat === "number" && typeof route.destination_lon === "number"
      ? [route.destination_lat, route.destination_lon]
      : null;

  return (
    <div className="relative h-full w-full overflow-hidden bg-[#07111f]">
      <MapContainer
        center={position ?? FALLBACK_CENTER}
        zoom={position ? IDLE_ZOOM : 13}
        className="h-full w-full bluye-nav-map"
        zoomControl={false}
        scrollWheelZoom
        preferCanvas
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          maxZoom={19}
          keepBuffer={5}
        />
        <ZoomControl position="bottomright" />
        <RouteLayers route={route} position={position} />
        {destination && <Marker position={destination} icon={destinationIcon} zIndexOffset={900} />}
        {position && typeof fix?.accuracy === "number" && fix.accuracy > 0 && (
          <Circle
            center={position}
            radius={fix.accuracy}
            pathOptions={{ color: "#1fd3ff", weight: 1, fillColor: "#1fd3ff", fillOpacity: 0.1 }}
          />
        )}
        {position && !routeActive && (
          <CircleMarker
            center={position}
            radius={6}
            pathOptions={{ color: "#ffffff", weight: 2, fillColor: "#1fd3ff", fillOpacity: 1 }}
          />
        )}
        <SmoothRiderMarker position={position} heading={heading} />
        <NavigationCamera position={position} heading={heading} navigating={routeActive} route={route} speed={fix?.speed ?? null} compact={compact} />
        <MapPerfProbe />
      </MapContainer>

      {compact ? (
        <>{routeActive && route && <CompactTop route={route} position={position} />}</>
      ) : (
        <>
          {routeActive && route && <NavigationHeader route={route} speed={fix?.speed ?? null} accuracy={fix?.accuracy ?? null} />}
          <StatusPill connected={!!loc?.connected} accuracy={fix?.accuracy ?? null} />
          <Compass heading={heading} />
          <NavBanner route={route} connected={!!loc?.connected} />
          {routeActive && route && <BottomInfoPanel route={route} position={position} />}
          {routeActive && route && <RouteCard route={route} position={position} />}
        </>
      )}

      {!fix && (
        <div className="pointer-events-none absolute inset-0 z-[900] flex items-center justify-center bg-[#07111f]/72 backdrop-blur-sm">
          <div className="rounded-2xl border border-cyan/20 bg-[#07111f]/90 px-6 py-4 text-center shadow-xl">
            <div className="text-[15px] font-semibold text-white">Waiting for phone GPS...</div>
            <div className="mt-1 text-[12px] text-[#9ec7ee]">Open the Bluye app and start location sharing.</div>
          </div>
        </div>
      )}
    </div>
  );
}
