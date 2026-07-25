"""Rider location context — Bluye V4.

Reverse-geocodes the rider's current GPS ONCE into a city/state/country context so
the Gemini destination resolver and the candidate ranker can understand a spoken
destination the way a local rider would ("Airport" in Hyderabad vs in Bengaluru).

    get_location_context(lat, lon) -> {
        "latitude": float | None,
        "longitude": float | None,
        "city": str, "state": str, "country": str,
    }

The result is cached and reused until the rider moves more than
``LOCATION_CONTEXT_CACHE_M`` metres, so a stationary or slow rider costs a single
Nominatim reverse call. Any failure degrades to the configured region hint — this
module never raises and never touches the GPS bridge (it only READS a fix passed
to it), dashboard, route engine, or voice pipeline.
"""
from __future__ import annotations

import threading

import requests

from api import trace
from assistant import config
from assistant.core.log import get
from navigation.navigation_state import haversine

log = get("navigation.context")

NOMINATIM_REVERSE_URL = "https://nominatim.openstreetmap.org/reverse"
_USER_AGENT = "Bluye-Navigation/1.0 (contact: santhoshainleni@gmail.com)"
_TIMEOUT_S = 10.0

_lock = threading.Lock()
_cached_center: tuple[float, float] | None = None
_cached_context: dict | None = None


def _hint_parts() -> tuple[str, str, str]:
    """(city, state, country) parsed from the configured region hint."""
    parts = [p.strip() for p in (config.DEST_RESOLVER_REGION_HINT or "").split(",")]
    city = parts[0] if len(parts) > 0 else ""
    state = parts[1] if len(parts) > 1 else ""
    country = parts[2] if len(parts) > 2 else ""
    return city, state, country


def _hint_context(lat: float | None, lon: float | None) -> dict:
    city, state, country = _hint_parts()
    return {
        "latitude": lat,
        "longitude": lon,
        "city": city,
        "state": state,
        "country": country,
    }


def _reverse(lat: float, lon: float) -> dict:
    """Reverse-geocode a fix into city/state/country. Region hint on failure."""
    try:
        resp = requests.get(
            NOMINATIM_REVERSE_URL,
            params={"lat": lat, "lon": lon, "format": "jsonv2",
                    "zoom": 10, "addressdetails": 1},
            headers={"User-Agent": _USER_AGENT, "Accept-Language": "en"},
            timeout=_TIMEOUT_S,
        )
        resp.raise_for_status()
        address = (resp.json() or {}).get("address") or {}
    except Exception as exc:  # reverse lookup is best-effort; never fatal
        trace.failure("REVERSE_GEOCODE", exc)
        return _hint_context(lat, lon)

    hint_city, hint_state, hint_country = _hint_parts()
    city = str(
        address.get("city")
        or address.get("town")
        or address.get("municipality")
        or address.get("village")
        or address.get("state_district")
        or address.get("county")
        or hint_city
    )
    state = str(address.get("state") or hint_state)
    country = str(address.get("country") or hint_country)
    return {
        "latitude": lat,
        "longitude": lon,
        "city": city,
        "state": state,
        "country": country,
    }


def _log(ctx: dict, cached: bool) -> None:
    tag = " (cache)" if cached else ""
    log.info("LOCATION_CONTEXT lat=%s lon=%s city=%r state=%r country=%r%s",
             ctx.get("latitude"), ctx.get("longitude"),
             ctx.get("city"), ctx.get("state"), ctx.get("country"), tag)
    trace.log("LOCATION_CONTEXT", None, city=ctx.get("city"),
              state=ctx.get("state"), country=ctx.get("country"), cached=cached)


def get_location_context(lat: float | None, lon: float | None) -> dict:
    """Return the rider's {latitude, longitude, city, state, country} context.

    Cached until the rider moves more than LOCATION_CONTEXT_CACHE_M metres.
    """
    global _cached_center, _cached_context

    if lat is None or lon is None:
        ctx = _hint_context(lat, lon)
        _log(ctx, cached=False)
        return ctx

    with _lock:
        if _cached_center is not None and _cached_context is not None:
            moved = haversine(lat, lon, _cached_center[0], _cached_center[1])
            if moved <= config.LOCATION_CONTEXT_CACHE_M:
                ctx = dict(_cached_context)
                # Reflect the live fix; keep the cached city/state/country.
                ctx["latitude"], ctx["longitude"] = lat, lon
                _log(ctx, cached=True)
                return ctx

    ctx = _reverse(lat, lon)  # network call outside the lock
    with _lock:
        _cached_center = (lat, lon)
        _cached_context = ctx
    _log(ctx, cached=False)
    return dict(ctx)


def clear_cache() -> None:
    """Reset the context cache (used by tests)."""
    global _cached_center, _cached_context
    with _lock:
        _cached_center = None
        _cached_context = None
