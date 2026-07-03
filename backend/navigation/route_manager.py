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
from typing import Any

from api import trace
from api.mobile_gps import mobile_gps
from assistant.core.log import get
from navigation.geocoder import geocode
from navigation.navigation_state import navigation_state
from navigation.route_engine import route as calculate_route

# Always-on navigation diagnostics (independent of the BLUYE_TRACE gate) so the
# route-start pipeline can be followed in bluye.log without any env flag.
log = get("navigation")


class RouteManager:
    def __init__(self, gps_provider: Any = mobile_gps) -> None:
        self._gps = gps_provider

    async def start(self, destination: str) -> bool:
        """Geocode + calculate + store a route to ``destination``. Non-blocking."""
        label = (destination or "").strip()
        # Marks that the navigation intent actually reached the REAL route engine
        # (distinct from the mock simulator, which runs on its own path).
        trace.log("ROUTE_START_REQUEST", None, destination=label or "(empty)")
        log.info("ROUTE_START_REQUEST destination=%r", label or "(empty)")
        if not label:
            trace.log("ROUTE_FAILED", None, reason="empty_destination")
            log.warning("ROUTE_FAILED reason=empty_destination")
            return False
        return await asyncio.to_thread(self._start_blocking, label)

    def _start_blocking(self, label: str) -> bool:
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

        try:
            trace.log("ROUTE_GEOCODE", None, destination=label,
                      origin_lat=lat, origin_lon=lon)
            log.info("ROUTE_GEOCODE destination=%r origin_lat=%s origin_lon=%s",
                     label, lat, lon)
            geo = geocode(label)
            if geo is None:
                trace.log("ROUTE_FAILED", None, reason="geocode_miss", destination=label)
                trace.log("ROUTE SKIP", None, reason="geocode_miss", destination=label)
                log.warning("ROUTE_FAILED reason=geocode_miss destination=%r", label)
                return False
            log.info("ROUTE_GEOCODE hit destination=%r -> (%.6f, %.6f) %r",
                     label, geo.latitude, geo.longitude, geo.display_name)

            result = calculate_route(float(lat), float(lon), geo, label)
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

        navigation_state.set_route(result)
        trace.log("ROUTE_CREATED", None, destination=result.destination,
                  distance_m=round(result.distance), duration_s=round(result.duration),
                  steps=len(result.steps), points=len(result.polyline))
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


# Process-wide singleton.
route_manager = RouteManager()
