"""Route calculation via OpenRouteService Directions — Phase 4B, Step 2.

    route(start_lat, start_lon, destination, label) -> Route | None

Transport mode is fixed to ``driving-car``. We request the GeoJSON response so the
geometry arrives as plain coordinates (no polyline decoding needed). Output is a
Route with polyline, total distance/duration, turn steps and a bounding box.

The API key comes ONLY from the backend environment (OPENROUTESERVICE_API_KEY);
it is never returned to the caller and therefore never reaches the frontend/phone.
Any failure (missing key, network, empty result) returns None.
"""
from __future__ import annotations

import os

import requests

# dotenv is already loaded by assistant.config at app import, but load defensively
# in case this module is imported first (e.g. a standalone script/test).
try:  # pragma: no cover - trivial
    from dotenv import find_dotenv, load_dotenv

    load_dotenv(find_dotenv(usecwd=True))
except Exception:  # pragma: no cover
    pass

from api import trace
from assistant.core.log import get
from navigation.navigation_state import (
    Geocoded,
    Route,
    RouteStep,
    cumulative_distances,
)
from navigation.timing import RouteTimer

log = get("navigation.route")

ORS_URL = "https://api.openrouteservice.org/v2/directions/driving-car/geojson"
_TIMEOUT_S = 15.0
_ENV_KEY = "OPENROUTESERVICE_API_KEY"


def _api_key() -> str | None:
    key = (os.getenv(_ENV_KEY) or "").strip().strip('"')
    return key or None


def route(
    start_lat: float,
    start_lon: float,
    destination: Geocoded,
    label: str,
    timer: RouteTimer | None = None,
) -> Route | None:
    """Calculate a driving route from the current fix to ``destination``."""
    key = _api_key()
    if not key:
        trace.log("ROUTE NO KEY", None, reason=f"{_ENV_KEY} not set")
        # Step 4: the single most common cause of "route never activates".
        log.warning("ROUTE_FAILED reason=no_ors_key (%s not set)", _ENV_KEY)
        return None

    body = {
        # ORS expects [lon, lat] pairs, origin first.
        "coordinates": [
            [start_lon, start_lat],
            [destination.longitude, destination.latitude],
        ],
        "instructions": True,
    }
    resp = None
    try:
        with (timer.stage("OpenRouteService route request") if timer else _nullcontext()):
            resp = requests.post(
                ORS_URL,
                json=body,
                headers={"Authorization": key, "Content-Type": "application/json"},
                timeout=_TIMEOUT_S,
            )
        resp.raise_for_status()
        with (timer.stage("ORS response JSON parse") if timer else _nullcontext()):
            data = resp.json()
    except Exception as exc:  # network / HTTP / JSON error → no route
        trace.failure("ROUTE", exc)
        status = getattr(resp, "status_code", None)
        # ORS returns 401 (bad key), 403 (quota/plan), 404 (unroutable) with a
        # JSON body — surface both so the exact reason is obvious in the log.
        body_snippet = ""
        if resp is not None:
            try:
                body_snippet = resp.text[:200].replace("\n", " ")
            except Exception:
                body_snippet = ""
        log.warning("ROUTE_FAILED reason=ors_http_error status=%s type=%s msg=%s body=%s",
                    status, type(exc).__name__, str(exc)[:160], body_snippet)
        return None

    with (timer.stage("Polyline/steps parse") if timer else _nullcontext()):
        parsed = _parse_geojson(data, destination, label)
    if parsed is None:
        trace.log("ROUTE EMPTY", None, destination=label)
        log.warning("ROUTE_FAILED reason=ors_empty_result destination=%r", label)
        return None
    trace.log(
        "ROUTE OK",
        None,
        destination=label,
        distance_m=round(parsed.distance),
        points=len(parsed.polyline),
    )
    return parsed


class _nullcontext:
    def __enter__(self):
        return None

    def __exit__(self, *args):
        return False


def _parse_geojson(data: dict, destination: Geocoded, label: str) -> Route | None:
    features = (data or {}).get("features") or []
    if not features:
        return None
    feature = features[0]
    geometry = feature.get("geometry") or {}
    coords = geometry.get("coordinates") or []
    if len(coords) < 2:
        return None

    # GeoJSON is [lon, lat]; leaflet wants [lat, lon].
    polyline = [(float(c[1]), float(c[0])) for c in coords]

    props = feature.get("properties") or {}
    summary = props.get("summary") or {}
    distance = float(summary.get("distance") or 0.0)
    duration = float(summary.get("duration") or 0.0)

    steps: list[RouteStep] = []
    for segment in props.get("segments") or []:
        for step in segment.get("steps") or []:
            wp = step.get("way_points") or [0, 0]
            steps.append(
                RouteStep(
                    instruction=str(step.get("instruction") or "").strip(),
                    distance=float(step.get("distance") or 0.0),
                    duration=float(step.get("duration") or 0.0),
                    name=str(step.get("name") or "").strip(" -"),
                    wp_start=int(wp[0]) if len(wp) > 0 else 0,
                    wp_end=int(wp[-1]) if wp else 0,
                )
            )

    bbox = _bbox(feature.get("bbox") or data.get("bbox"), polyline)

    return Route(
        destination=label,
        destination_lat=destination.latitude,
        destination_lon=destination.longitude,
        polyline=polyline,
        distance=distance,
        duration=duration,
        steps=steps,
        bbox=bbox,
        cumulative=cumulative_distances(polyline),
    )


def _bbox(
    raw: list | None, polyline: list[tuple[float, float]]
) -> tuple[float, float, float, float]:
    """Return (south, west, north, east). ORS bbox is [minLon,minLat,maxLon,maxLat]."""
    if raw and len(raw) >= 4:
        min_lon, min_lat, max_lon, max_lat = raw[0], raw[1], raw[2], raw[3]
        return (float(min_lat), float(min_lon), float(max_lat), float(max_lon))
    lats = [p[0] for p in polyline]
    lons = [p[1] for p in polyline]
    return (min(lats), min(lons), max(lats), max(lons))
