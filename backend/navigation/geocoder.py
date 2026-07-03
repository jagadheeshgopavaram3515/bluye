"""Destination search via Nominatim (OpenStreetMap) — Phase 4B, Step 1.

Turns a spoken destination string ("Charminar") into coordinates:

    geocode("Charminar") -> Geocoded(latitude, longitude, display_name) | None

Nominatim is free and needs no key, but its usage policy REQUIRES a descriptive
User-Agent and light request rates. We call it once per navigation command, so we
stay well within limits. Any failure returns None (the caller shows "no route").
"""
from __future__ import annotations

import requests

from api import trace
from navigation.navigation_state import Geocoded

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
# Nominatim policy requires an identifying User-Agent with contact info.
_USER_AGENT = "Bluye-Navigation/1.0 (contact: santhoshainleni@gmail.com)"
_TIMEOUT_S = 10.0


def geocode(query: str) -> Geocoded | None:
    """Resolve a place name to a single best-match coordinate, or None."""
    q = (query or "").strip()
    if not q:
        return None
    try:
        resp = requests.get(
            NOMINATIM_URL,
            params={"q": q, "format": "jsonv2", "limit": 1, "addressdetails": 0},
            headers={"User-Agent": _USER_AGENT, "Accept-Language": "en"},
            timeout=_TIMEOUT_S,
        )
        resp.raise_for_status()
        results = resp.json()
    except Exception as exc:  # network / JSON / HTTP error → no destination
        trace.failure("GEOCODE", exc)
        return None

    if not isinstance(results, list) or not results:
        trace.log("GEOCODE MISS", None, query=q)
        return None

    top = results[0]
    try:
        geo = Geocoded(
            latitude=float(top["lat"]),
            longitude=float(top["lon"]),
            display_name=str(top.get("display_name") or q),
        )
    except (KeyError, TypeError, ValueError) as exc:
        trace.failure("GEOCODE", exc)
        return None

    trace.log("GEOCODE HIT", None, query=q, name=geo.display_name)
    return geo
