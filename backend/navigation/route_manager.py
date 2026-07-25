"""Route orchestration — Phase 4B, Step 3.

RouteManager ties the pieces together:

    start("Charminar")  ->  geocode  ->  current phone GPS  ->  route engine  ->  store
    stop()              ->  clear the active route
    snapshot()          ->  live route + progress for GET /api/navigation/route

The current position is the phone's latest fix (api.mobile_gps), so a route always
starts from where the rider actually is. Network work runs off the event loop via
asyncio.to_thread so the WebSocket / server stay responsive.

Out of scope by design (Phase 4B): rerouting, arrival detection, spoken guidance,
traffic and alternative routes.
"""
from __future__ import annotations

import asyncio
import threading
from dataclasses import replace
from typing import Any

from api import trace
from api.mobile_gps import mobile_gps
from assistant import config
from assistant.core.log import get
from navigation import learning_agent
from navigation.map_matcher import match as match_location
from navigation.navigation_state import navigation_state
from navigation.place_search import search_destination
from navigation.route_engine import route as calculate_route
from navigation.timing import RouteTimer

# Always-on navigation diagnostics (independent of the BLUYE_TRACE gate) so the
# route-start pipeline can be followed in bluye.log without any env flag.
log = get("navigation")


class RouteManager:
    def __init__(self, gps_provider: Any = mobile_gps) -> None:
        self._gps = gps_provider
        # Monotonic request sequence: every start() bumps it so a slow older
        # request can never publish over a newer one (STEP 7 — latest wins).
        self._seq_lock = threading.Lock()
        self._seq = 0
        self._monitor_started = False
        self._last_reroute_at = 0.0

    async def start(self, destination: str) -> bool:
        """Geocode + calculate + store a route to ``destination``. Non-blocking.

        Every new request SUPERSEDES the previous route: the old route is cleared
        up front (so a failed/blank new request never leaves a stale route on the
        map), and the newest request always wins if two overlap.
        """
        activated, _ = await self.start_profiled(destination)
        return activated

    async def start_geocoded(self, label: str, geo) -> bool:
        """Create a route to an already-resolved destination."""
        route_label = (label or getattr(geo, "display_name", "") or "").strip()
        with self._seq_lock:
            self._seq += 1
            my_seq = self._seq
        navigation_state.clear()
        return await asyncio.to_thread(self._start_geocoded_blocking, route_label, geo, my_seq)

    async def start_profiled(self, destination: str) -> tuple[bool, list[dict]]:
        """Like start(), but also returns high-resolution stage timings."""
        timer = RouteTimer()
        label = (destination or "").strip()
        # Marks that the navigation intent actually reached the REAL route engine
        # (distinct from the mock simulator, which runs on its own path).
        trace.log("ROUTE_START_REQUEST", None, destination=label or "(empty)")
        log.info("ROUTE_START_REQUEST destination=%r", label or "(empty)")
        # STEP 2: log every destination request, exactly as received.
        trace.log("DESTINATION_REQUEST", None, text=label or "(empty)")
        log.info("DESTINATION_REQUEST=%s", label or "(empty)")
        if not label:
            trace.log("ROUTE_FAILED", None, reason="empty_destination")
            log.warning("ROUTE_FAILED reason=empty_destination")
            return False, timer.summary()

        # STEP 1 & 7: a new navigation request replaces whatever came before.
        # Clear the previous route BEFORE building the new one and stamp this
        # request's sequence number so the blocking worker can detect if a still
        # newer request arrives while it geocodes/routes.
        with self._seq_lock:
            self._seq += 1
            my_seq = self._seq
        if navigation_state.has_route():
            trace.log("NAV_CLEAR_PREVIOUS_ROUTE", None, destination=label)
            log.info("NAV_CLEAR_PREVIOUS_ROUTE destination=%r", label)
        navigation_state.clear()

        with timer.stage("Navigation Manager blocking work"):
            activated = await asyncio.to_thread(self._start_blocking, label, my_seq, timer)
        return activated, timer.summary()

    def _start_blocking(self, label: str, seq: int, timer: RouteTimer | None = None) -> bool:
        with (timer.stage("GPS snapshot") if timer else _nullcontext()):
            gps = self._gps.snapshot()
        lat, lon = gps.get("latitude"), gps.get("longitude")
        connected = gps.get("connected")
        # Step 3: prove exactly what GPS the route engine saw at creation time.
        log.info("GPS_CONNECTED=%s GPS_LAT=%s GPS_LON=%s", connected, lat, lon)
        if not connected or lat is None or lon is None:
            # No live position → cannot compute a real route. Leave any prior
            # route untouched so a transient GPS gap doesn't wipe the map.
            trace.log("ROUTE_FAILED", None, reason="no_gps", destination=label,
                      connected=connected, lat=lat, lon=lon)
            trace.log("ROUTE SKIP", None, reason="no_gps", destination=label)
            log.warning("ROUTE_FAILED reason=no_gps connected=%s lat=%s lon=%s",
                        connected, lat, lon)
            return False

        # Map matching: snap the raw fix onto the road network so the route origin
        # sits where the rider is, closing the marker-to-polyline gap. Best-effort
        # — any failure or a too-far snap leaves the raw fix as the origin.
        with (timer.stage("Map matching") if timer else _nullcontext()):
            try:
                matched = match_location(float(lat), float(lon), timer=timer)
            except TypeError:
                matched = match_location(float(lat), float(lon))
        origin_lat, origin_lon = matched.lat, matched.lon
        log.info("ROUTE_ORIGIN raw=(%.6f, %.6f) snapped=%s used=(%.6f, %.6f)",
                 float(lat), float(lon), matched.snapped, origin_lat, origin_lon)

        try:
            trace.log("ROUTE_GEOCODE", None, destination=label,
                      origin_lat=origin_lat, origin_lon=origin_lon)
            log.info("ROUTE_GEOCODE destination=%r origin_lat=%s origin_lon=%s",
                     label, origin_lat, origin_lon)
            # V3: place search + candidate ranking against the rider's raw fix,
            # falling back to the direct geocoder when no good candidate is found.
            with (timer.stage("Destination search total") if timer else _nullcontext()):
                try:
                    geo = search_destination(label, rider_lat=float(lat), rider_lon=float(lon), timer=timer)
                except TypeError:
                    geo = search_destination(label, rider_lat=float(lat), rider_lon=float(lon))
            if geo is None:
                trace.log("ROUTE_FAILED", None, reason="geocode_miss", destination=label)
                trace.log("ROUTE SKIP", None, reason="geocode_miss", destination=label)
                log.warning("ROUTE_FAILED reason=geocode_miss destination=%r", label)
                return False
            log.info("ROUTE_GEOCODE hit destination=%r -> (%.6f, %.6f) %r",
                     label, geo.latitude, geo.longitude, geo.display_name)

            with (timer.stage("ORS route total") if timer else _nullcontext()):
                try:
                    result = calculate_route(origin_lat, origin_lon, geo, label, timer=timer)
                except TypeError:
                    result = calculate_route(origin_lat, origin_lon, geo, label)
            if result is None:
                # route_engine already logged the precise reason (no_ors_key /
                # ors_http_error / ors_empty_result); this is the pipeline edge.
                trace.log("ROUTE_FAILED", None, reason="route_fail", destination=label,
                          dest_lat=geo.latitude, dest_lon=geo.longitude)
                trace.log("ROUTE SKIP", None, reason="route_fail", destination=label)
                log.warning("ROUTE_FAILED reason=route_fail destination=%r dest_lat=%s dest_lon=%s",
                            label, geo.latitude, geo.longitude)
                return False
        except Exception as exc:
            # geocode()/route() catch their own network errors, but any unexpected
            # failure here must surface as ROUTE_FAILED rather than vanish inside
            # the fire-and-forget task the caller launched.
            trace.failure("ROUTE", exc)
            trace.log("ROUTE_FAILED", None, reason="exception", destination=label,
                      type=type(exc).__name__)
            log.warning("ROUTE_FAILED reason=exception type=%s msg=%s",
                        type(exc).__name__, str(exc)[:200])
            return False

        # STEP 7: only the most recent request may publish. If a newer start()
        # bumped the sequence while we were geocoding/routing, this result is stale
        # — drop it so the latest destination wins and the old one can't resurface.
        with self._seq_lock:
            latest = self._seq
        if seq != latest:
            trace.log("ROUTE_SUPERSEDED", None, destination=label, seq=seq, latest=latest)
            log.info("ROUTE_SUPERSEDED destination=%r seq=%d latest=%d — discarding stale result",
                     label, seq, latest)
            return False

        # Record where the route was drawn from: the raw GPS marker position and
        # the snapped origin the polyline actually starts at (equal when snapping
        # was unavailable / rejected). Surfaced in GET /api/navigation/route.
        result = replace(
            result,
            origin_raw=(matched.raw_lat, matched.raw_lon),
            origin_snapped=(origin_lat, origin_lon),
        )
        with (timer.stage("Backend state update") if timer else _nullcontext()):
            navigation_state.set_route(result)
        trace.log("ROUTE_CREATED", None, destination=result.destination,
                  distance_m=round(result.distance), duration_s=round(result.duration),
                  steps=len(result.steps), points=len(result.polyline))
        log.info("ROUTE_CREATED destination=%r distance_m=%d duration_s=%d steps=%d points=%d",
                 result.destination, round(result.distance), round(result.duration),
                 len(result.steps), len(result.polyline))
        # STEP 3: confirm the active navigation state was actually replaced.
        trace.log("ROUTE_STATE_UPDATED", None, destination=result.destination,
                  distance=round(result.distance), polyline_length=len(result.polyline))
        log.info("ROUTE_STATE_UPDATED destination=%r distance=%d polyline_length=%d",
                 result.destination, round(result.distance), len(result.polyline))
        learning_agent.record_visit(geo)
        return True

    def _start_geocoded_blocking(self, label: str, geo, seq: int) -> bool:
        gps = self._gps.snapshot()
        lat, lon = gps.get("latitude"), gps.get("longitude")
        connected = gps.get("connected")
        if not connected or lat is None or lon is None:
            log.warning("ROUTE_FAILED reason=no_gps connected=%s lat=%s lon=%s",
                        connected, lat, lon)
            return False
        try:
            matched = match_location(float(lat), float(lon))
            origin_lat, origin_lon = matched.lat, matched.lon
            result = calculate_route(origin_lat, origin_lon, geo, label)
            if result is None:
                log.warning("ROUTE_FAILED reason=route_fail destination=%r", label)
                return False
        except Exception as exc:
            trace.failure("ROUTE", exc)
            log.warning("ROUTE_FAILED reason=exception type=%s msg=%s",
                        type(exc).__name__, str(exc)[:200])
            return False
        with self._seq_lock:
            if seq != self._seq:
                return False
        result = replace(
            result,
            origin_raw=(matched.raw_lat, matched.raw_lon),
            origin_snapped=(origin_lat, origin_lon),
        )
        navigation_state.set_route(result)
        learning_agent.record_visit(geo)
        log.info("ROUTE_CREATED destination=%r distance_m=%d duration_s=%d steps=%d points=%d",
                 result.destination, round(result.distance), round(result.duration),
                 len(result.steps), len(result.polyline))
        return True

    def stop(self) -> None:
        """Clear the active route (voice 'stop navigation' / cancel)."""
        if navigation_state.has_route():
            trace.log("ROUTE CLEARED", None)
        navigation_state.clear()

    def snapshot(self) -> dict:
        """The GET /api/navigation/route payload (live against the phone fix)."""
        return navigation_state.snapshot(self._gps.snapshot())

    async def run_monitoring_loop(self) -> None:
        """Monitoring Agent: arrival/off-route checks against live GPS.

        Runs continuously but does no network work unless the rider is far enough
        off-route to require a reroute, and reroutes are cooldown-limited.
        """
        if self._monitor_started:
            return
        self._monitor_started = True
        log.info("NAV_MONITOR_STARTED interval_s=%s", config.NAVIGATION_MONITOR_INTERVAL_S)
        while True:
            await asyncio.sleep(max(0.5, config.NAVIGATION_MONITOR_INTERVAL_S))
            if not config.NAVIGATION_MONITOR_ENABLED:
                continue
            try:
                snap = self.snapshot()
                if not snap.get("active"):
                    continue
                destination = str(snap.get("destination") or "").strip()
                if snap.get("arrived"):
                    log.info("NAV_ARRIVED destination=%r distance_m=%s",
                             destination, snap.get("destination_distance_m"))
                    trace.log("NAV_ARRIVED", None, destination=destination,
                              distance_m=snap.get("destination_distance_m"))
                    self.stop()
                    continue
                deviation = snap.get("route_deviation_m")
                if not isinstance(deviation, (int, float)):
                    continue
                if deviation < config.NAVIGATION_REROUTE_M:
                    continue
                now = time.monotonic()
                if now - self._last_reroute_at < config.NAVIGATION_REROUTE_COOLDOWN_S:
                    continue
                self._last_reroute_at = now
                log.info("NAV_REROUTE_REQUEST destination=%r deviation_m=%.1f",
                         destination, float(deviation))
                trace.log("NAV_REROUTE_REQUEST", None, destination=destination,
                          deviation_m=round(float(deviation), 1))
                await self.start(destination)
            except Exception as exc:
                trace.failure("NAV_MONITOR", exc)
                log.warning("NAV_MONITOR_FAILED type=%s msg=%s",
                            type(exc).__name__, str(exc)[:200])


# Process-wide singleton.
route_manager = RouteManager()


class _nullcontext:
    def __enter__(self):
        return None

    def __exit__(self, *args):
        return False
