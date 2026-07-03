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
from navigation.geocoder import geocode
from navigation.navigation_state import navigation_state
from navigation.route_engine import route as calculate_route


class RouteManager:
    def __init__(self, gps_provider: Any = mobile_gps) -> None:
        self._gps = gps_provider

    async def start(self, destination: str) -> bool:
        """Geocode + calculate + store a route to ``destination``. Non-blocking."""
        label = (destination or "").strip()
        if not label:
            return False
        return await asyncio.to_thread(self._start_blocking, label)

    def _start_blocking(self, label: str) -> bool:
        gps = self._gps.snapshot()
        lat, lon = gps.get("latitude"), gps.get("longitude")
        if not gps.get("connected") or lat is None or lon is None:
            # No live position → cannot compute a real route. Leave any prior
            # route untouched so a transient GPS gap doesn't wipe the map.
            trace.log("ROUTE SKIP", None, reason="no_gps", destination=label)
            return False

        geo = geocode(label)
        if geo is None:
            trace.log("ROUTE SKIP", None, reason="geocode_miss", destination=label)
            return False

        result = calculate_route(float(lat), float(lon), geo, label)
        if result is None:
            trace.log("ROUTE SKIP", None, reason="route_fail", destination=label)
            return False

        navigation_state.set_route(result)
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
