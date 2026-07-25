"""Map matching (road snapping) via OpenRouteService Snap — Bluye V2.

The live GPS marker is accurate, but a route calculated straight from a raw fix
starts on the nearest road, leaving a visible gap between the blue GPS marker and
the route polyline. This module snaps a raw fix onto the road network BEFORE the
route is calculated, so the route origin sits on the road where the rider is:

    raw GPS -> OpenRouteService Snap API -> snapped GPS -> route calculation

    match(lat, lon) -> Matched(raw_lat, raw_lon, lat, lon, snapped, snap_distance_m)

``lat``/``lon`` on the result is the location to USE as the route origin: the
road-snapped point when snapping succeeds and lands within MAP_MATCH_MAX_SNAP_M,
otherwise the raw fix unchanged. Snapping is best-effort and self-healing:

  * Snap API disabled / no key / network error      -> use raw GPS.
  * Snapped point farther than MAP_MATCH_MAX_SNAP_M  -> use raw GPS (the snap is
    almost certainly onto the wrong road; a small gap beats a wrong start).

The OPENROUTESERVICE_API_KEY stays server-side (same key as the route engine); it
never reaches the phone or the browser. This module NEVER touches the voice
pipeline, Gemini, TTS, or the dashboard layout — it only improves GPS-to-road
alignment.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

import requests

# dotenv is normally loaded by assistant.config at import, but load defensively in
# case this module is imported first (a standalone script / test).
try:  # pragma: no cover - trivial
    from dotenv import find_dotenv, load_dotenv

    load_dotenv(find_dotenv(usecwd=True))
except Exception:  # pragma: no cover
    pass

from api import trace
from assistant import config
from assistant.core.log import get
from navigation.navigation_state import haversine
from navigation.timing import RouteTimer

log = get("navigation.match")

# ORS Snap endpoint (same profile as the route engine's driving-car directions).
SNAP_URL = "https://api.openrouteservice.org/v2/snap/driving-car/json"
_ENV_KEY = "OPENROUTESERVICE_API_KEY"


@dataclass(frozen=True)
class Matched:
    """The raw fix plus the location to use as the route origin.

    ``lat``/``lon`` is the origin to route from (snapped when good, else raw).
    ``snapped`` is True only when a road-snapped point was actually accepted.
    """

    raw_lat: float
    raw_lon: float
    lat: float
    lon: float
    snapped: bool
    snap_distance_m: float | None = None


def _api_key() -> str | None:
    key = (os.getenv(_ENV_KEY) or "").strip().strip('"')
    return key or None


def _snap(lat: float, lon: float, timer: RouteTimer | None = None) -> tuple[float, float] | None:
    """Ask ORS for the nearest road point to (lat, lon). None on any failure."""
    key = _api_key()
    if not key:
        log.warning("SNAP_SKIPPED reason=no_ors_key (%s not set)", _ENV_KEY)
        return None

    # ORS expects [lon, lat]; radius bounds how far it will look for a road.
    body = {"locations": [[lon, lat]], "radius": round(config.MAP_MATCH_RADIUS_M)}
    resp = None
    try:
        with (timer.stage("ORS Snap request") if timer else _nullcontext()):
            resp = requests.post(
                SNAP_URL,
                json=body,
                headers={"Authorization": key, "Content-Type": "application/json"},
                timeout=config.MAP_MATCH_TIMEOUT_S,
            )
        resp.raise_for_status()
        with (timer.stage("ORS Snap JSON parse") if timer else _nullcontext()):
            data = resp.json()
    except Exception as exc:  # network / HTTP / JSON error → no snap
        trace.failure("SNAP", exc)
        status = getattr(resp, "status_code", None)
        log.warning("SNAP_FAILED reason=http_error status=%s type=%s msg=%s",
                    status, type(exc).__name__, str(exc)[:160])
        return None

    locations = (data or {}).get("locations") or []
    # ORS returns null in the array for a point it could not snap (no road in
    # radius) — treat that exactly like a miss.
    if not locations or not locations[0]:
        log.info("SNAP_MISS lat=%.6f lon=%.6f radius_m=%d",
                 lat, lon, round(config.MAP_MATCH_RADIUS_M))
        return None

    point = locations[0].get("location") or []
    if len(point) < 2:
        return None
    try:
        return float(point[1]), float(point[0])  # [lon, lat] → (lat, lon)
    except (TypeError, ValueError):
        return None


def match(lat: float, lon: float, timer: RouteTimer | None = None) -> Matched:
    """Snap a raw GPS fix onto the road, falling back to raw on any problem."""
    raw = Matched(raw_lat=lat, raw_lon=lon, lat=lat, lon=lon, snapped=False)
    log.info("RAW_GPS lat=%.6f lon=%.6f", lat, lon)
    trace.log("RAW_GPS", None, lat=round(lat, 6), lon=round(lon, 6))

    if not config.MAP_MATCH_ENABLED:
        return raw

    snapped = _snap(lat, lon, timer=timer)
    if snapped is None:
        return raw

    snap_lat, snap_lon = snapped
    distance = haversine(lat, lon, snap_lat, snap_lon)
    log.info("SNAPPED_GPS lat=%.6f lon=%.6f", snap_lat, snap_lon)
    log.info("SNAP_DISTANCE_METERS %.1f", distance)
    trace.log("SNAPPED_GPS", None, lat=round(snap_lat, 6), lon=round(snap_lon, 6))
    trace.log("SNAP_DISTANCE_METERS", None, meters=round(distance, 1))

    if distance > config.MAP_MATCH_MAX_SNAP_M:
        # The snap landed too far away — almost certainly the wrong road. Keep the
        # raw fix so we never yank the route origin onto a parallel street.
        log.warning("SNAP_REJECTED distance_m=%.1f > max_m=%.1f — using raw GPS",
                    distance, config.MAP_MATCH_MAX_SNAP_M)
        return raw

    return Matched(
        raw_lat=lat, raw_lon=lon,
        lat=snap_lat, lon=snap_lon,
        snapped=True, snap_distance_m=distance,
    )


class _nullcontext:
    def __enter__(self):
        return None

    def __exit__(self, *args):
        return False
