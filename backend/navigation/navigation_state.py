"""Active-route storage + live progress derived from the phone's GPS (Phase 4B).

This module owns the *data*: the immutable route returned by the route engine and
the thread-safe holder that turns it (plus the latest phone fix) into the snapshot
GET /api/navigation/route returns. No network calls happen here — see geocoder.py
and route_engine.py for those.

Progress / remaining distance are computed by projecting the phone's current fix
onto the route polyline (nearest vertex). This is pure live visualization — there
is deliberately NO arrival detection, rerouting or announcement logic.
"""
from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass, field

from assistant import config


# ---- value objects ----------------------------------------------------------
@dataclass(frozen=True)
class Geocoded:
    """A resolved destination (Nominatim result)."""

    latitude: float
    longitude: float
    display_name: str


@dataclass(frozen=True)
class RouteStep:
    """One turn instruction from the directions response."""

    instruction: str
    distance: float  # meters for this step
    duration: float  # seconds for this step
    name: str = ""  # road name, if provided
    wp_start: int = 0  # index into the polyline where this step begins
    wp_end: int = 0  # index into the polyline where this step ends


@dataclass(frozen=True)
class Route:
    """An immutable calculated route (driving-car)."""

    destination: str  # human label shown on the dashboard
    destination_lat: float
    destination_lon: float
    polyline: list[tuple[float, float]]  # [(lat, lon), ...] — leaflet order
    distance: float  # total meters (ORS summary)
    duration: float  # total seconds (ORS summary)
    steps: list[RouteStep]
    bbox: tuple[float, float, float, float]  # (south, west, north, east)
    cumulative: list[float] = field(default_factory=list)  # geometric meters to each vertex
    # Map matching (Bluye V2): the raw GPS fix and the road-snapped origin the
    # route was actually calculated from. origin_snapped == origin_raw when
    # snapping was unavailable or rejected. Both are (lat, lon) or None.
    origin_raw: tuple[float, float] | None = None
    origin_snapped: tuple[float, float] | None = None

    @property
    def geom_length(self) -> float:
        return self.cumulative[-1] if self.cumulative else 0.0


# ---- geo helpers ------------------------------------------------------------
_EARTH_M = 6_371_000.0


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in meters."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * _EARTH_M * math.asin(math.sqrt(a))


def cumulative_distances(polyline: list[tuple[float, float]]) -> list[float]:
    """Running geometric distance (meters) from the start to each vertex."""
    cum = [0.0]
    for i in range(1, len(polyline)):
        prev, cur = polyline[i - 1], polyline[i]
        cum.append(cum[-1] + haversine(prev[0], prev[1], cur[0], cur[1]))
    return cum


# ---- formatting -------------------------------------------------------------
def fmt_distance(meters: float) -> str:
    if meters >= 1000:
        return f"{meters / 1000:.1f} km"
    return f"{round(meters)} m"


def fmt_duration(seconds: float) -> str:
    mins = int(round(seconds / 60))
    if mins >= 60:
        return f"{mins // 60} h {mins % 60} min"
    return f"{max(mins, 0)} min"


def _idle_snapshot() -> dict:
    return {
        "active": False,
        "destination": "",
        "destination_lat": None,
        "destination_lon": None,
        "distance": "",
        "distance_m": None,
        "duration": "",
        "eta": "",
        "next_instruction": "",
        "progress": 0,
        "polyline": [],
        "bbox": None,
        "steps": [],
        "raw_location": None,
        "snapped_location": None,
        "route_status": "idle",
        "route_deviation_m": None,
        "destination_distance_m": None,
        "off_route": False,
        "arrived": False,
        "last_update": None,
    }


class NavigationState:
    """Thread-safe holder for the one active route. Process-wide singleton.

    ``snapshot(current_gps)`` merges the stored route with the phone's latest fix
    to report live remaining distance / ETA / progress / next instruction.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._route: Route | None = None
        self._last_update: float | None = None  # when the route was set (epoch s)

    def set_route(self, route: Route) -> None:
        with self._lock:
            self._route = route
            self._last_update = time.time()

    def clear(self) -> None:
        with self._lock:
            self._route = None
            self._last_update = None

    def has_route(self) -> bool:
        with self._lock:
            return self._route is not None

    def snapshot(self, current_gps: dict | None = None) -> dict:
        with self._lock:
            route = self._route
            last_update = self._last_update
        if route is None:
            return _idle_snapshot()

        total = route.geom_length or route.distance
        remaining = total
        progress = 0.0
        near_idx = 0
        route_deviation_m = None
        destination_distance_m = None
        arrived = False
        off_route = False

        lat = (current_gps or {}).get("latitude")
        lon = (current_gps or {}).get("longitude")
        connected = bool((current_gps or {}).get("connected"))
        if connected and isinstance(lat, (int, float)) and isinstance(lon, (int, float)):
            near_idx, route_deviation_m = self._nearest_index_and_distance(route, lat, lon)
            done = route.cumulative[near_idx] if route.cumulative else 0.0
            remaining = max(total - done, 0.0)
            progress = (done / total * 100.0) if total > 0 else 0.0
            destination_distance_m = haversine(lat, lon, route.destination_lat, route.destination_lon)
            arrived = destination_distance_m <= config.NAVIGATION_ARRIVAL_RADIUS_M
            off_route = (
                route_deviation_m is not None
                and route_deviation_m >= config.NAVIGATION_OFF_ROUTE_M
                and not arrived
            )

        remaining = max(0.0, min(remaining, total))
        progress = max(0.0, min(progress, 100.0))
        # Remaining time scales the ORS duration by the fraction of route left.
        frac = (remaining / total) if total > 0 else 0.0
        remaining_s = route.duration * frac
        eta_clock = time.strftime("%I:%M %p", time.localtime(time.time() + remaining_s)).lstrip("0")

        return {
            "active": True,
            "destination": route.destination,
            "destination_lat": route.destination_lat,
            "destination_lon": route.destination_lon,
            "distance": fmt_distance(remaining),  # remaining distance
            "distance_m": round(remaining, 1),
            "duration": fmt_duration(route.duration),  # total trip time
            "eta": eta_clock,  # arrival clock time
            "next_instruction": self._next_instruction(route, near_idx),
            "progress": round(progress, 1),
            "polyline": [[la, lo] for la, lo in route.polyline],
            "bbox": [
                [route.bbox[0], route.bbox[1]],
                [route.bbox[2], route.bbox[3]],
            ],
            "steps": [
                {
                    "instruction": s.instruction,
                    "distance": s.distance,
                    "duration": s.duration,
                    "name": s.name,
                    "wp_start": s.wp_start,
                    "wp_end": s.wp_end,
                }
                for s in route.steps
            ],
            # Map matching (Bluye V2): the raw GPS marker position and the
            # road-snapped origin the polyline starts from. Additive — the blue
            # marker still tracks live GPS; these just expose both explicitly.
            "raw_location": list(route.origin_raw) if route.origin_raw else None,
            "snapped_location": list(route.origin_snapped) if route.origin_snapped else None,
            "route_status": "arrived" if arrived else ("off_route" if off_route else "navigating"),
            "route_deviation_m": round(route_deviation_m, 1) if route_deviation_m is not None else None,
            "destination_distance_m": round(destination_distance_m, 1) if destination_distance_m is not None else None,
            "off_route": off_route,
            "arrived": arrived,
            "last_update": last_update,
        }

    @staticmethod
    def _nearest_index(route: Route, lat: float, lon: float) -> int:
        return NavigationState._nearest_index_and_distance(route, lat, lon)[0]

    @staticmethod
    def _nearest_index_and_distance(route: Route, lat: float, lon: float) -> tuple[int, float]:
        best_i, best_d = 0, float("inf")
        for i, (vlat, vlon) in enumerate(route.polyline):
            d = haversine(lat, lon, vlat, vlon)
            if d < best_d:
                best_d, best_i = d, i
        return best_i, best_d

    @staticmethod
    def _next_instruction(route: Route, near_idx: int) -> str:
        """The instruction for the step the phone is on / approaching."""
        if not route.steps:
            return ""
        for step in route.steps:
            if step.wp_end >= near_idx:
                return step.instruction
        return route.steps[-1].instruction


# Process-wide singleton.
navigation_state = NavigationState()
