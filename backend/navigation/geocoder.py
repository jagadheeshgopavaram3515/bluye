"""Destination search via Nominatim (OpenStreetMap) — Phase 4B, Step 1.

Turns a spoken destination string ("Charminar") into coordinates:

    geocode("Charminar") -> Geocoded(latitude, longitude, display_name) | None

Nominatim is free and needs no key, but its usage policy REQUIRES a descriptive
User-Agent and light request rates. We call it once per navigation command, so we
stay well within limits. Any failure returns None (the caller shows "no route").

Bluye V2: before geocoding, an AI destination resolver (destination_resolver)
normalises messy spoken names ("Golkonda") into canonical, geocodable strings
("Golconda Fort Hyderabad Telangana India"). The manual alias table below is now
only the FALLBACK for when the resolver is unavailable or unsure.
"""
from __future__ import annotations

import requests

from api import trace
from navigation.destination_resolver import resolve_destination
from navigation.navigation_state import Geocoded
from navigation.timing import RouteTimer

from assistant import config

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
# Nominatim policy requires an identifying User-Agent with contact info.
_USER_AGENT = "Bluye-Navigation/1.0 (contact: santhoshainleni@gmail.com)"
_TIMEOUT_S = 10.0

# Well-known local landmarks that Nominatim resolves ambiguously (e.g. "Golkonda"
# matches a place near Mumbai instead of Golconda Fort, Hyderabad). Keys are
# compared case-insensitively against the trimmed query; values are the fully
# qualified search strings we send to Nominatim instead.
_DESTINATION_ALIASES = {
    "golkonda": "Golconda Fort Hyderabad Telangana India",
    "golconda": "Golconda Fort Hyderabad Telangana India",
    "golconda fort": "Golconda Fort Hyderabad Telangana India",
    "charminar": "Charminar Hyderabad Telangana India",
    "hussain sagar": "Hussain Sagar Junction Necklace Road Hyderabad",
    "hussain sagar, hyderabad, telangana, india": "Hussain Sagar Junction Necklace Road Hyderabad",
    "hussain sagar hyderabad telangana india": "Hussain Sagar Junction Necklace Road Hyderabad",
    "tank bund": "Lower Tank Bund Hyderabad Telangana India",
    "hitech city": "Hitech City Hyderabad Telangana India",
    "airport": "Airport Approach Road Shamshabad",
    "hyderabad airport": "Airport Approach Road Shamshabad",
    "rajiv gandhi international airport": "Airport Approach Road Shamshabad",
    "rajiv gandhi international airport, hyderabad, telangana, india": "Airport Approach Road Shamshabad",
    "rajiv gandhi international airport hyderabad telangana india": "Airport Approach Road Shamshabad",
}


def resolve_alias(query: str) -> str:
    """Map a known-ambiguous destination to a fully qualified search string.

    Case-insensitive; unknown destinations pass through unchanged. This is the
    FALLBACK path used only when the AI resolver is unavailable or not confident.
    """
    q = (query or "").strip()
    resolved = _DESTINATION_ALIASES.get(q.casefold())
    if resolved and resolved != q:
        trace.log("DEST_ALIAS_MATCH", None, original=q, resolved=resolved)
        return resolved
    return q


def resolve_search_text(
    query: str,
    context: dict | None = None,
    timer: RouteTimer | None = None,
) -> str:
    """Pick the string to geocode: AI-resolved canonical name when confident,
    otherwise the manual alias table / raw text.

    Public so the place-search layer reuses the exact same Gemini-resolver + alias
    step before it queries Nominatim. ``context`` (V4) is the rider's location
    context, passed through to the resolver so a bare "Airport" resolves locally.
    """
    raw = (query or "").strip()
    if not raw:
        return raw
    try:
        try:
            resolution = resolve_destination(raw, context, timer=timer)
        except TypeError:
            resolution = resolve_destination(raw, context)
    except Exception as exc:  # resolver must never break navigation
        trace.failure("DEST_RESOLVE", exc)
        resolution = None

    if (resolution
            and resolution.get("resolved_name")
            and resolution.get("confidence", 0.0) >= config.DEST_RESOLVER_MIN_CONFIDENCE):
        return resolve_alias(str(resolution["resolved_name"]).strip())

    # Low confidence / resolver unavailable → raw geocoder + manual aliases.
    return resolve_alias(raw)


def geocode(query: str, timer: RouteTimer | None = None) -> Geocoded | None:
    """Resolve a place name to a single best-match coordinate, or None."""
    q = resolve_search_text(query, timer=timer)
    if not q:
        return None
    try:
        with (timer.stage("Fallback geocoder request") if timer else _nullcontext()):
            resp = requests.get(
                NOMINATIM_URL,
                params={"q": q, "format": "jsonv2", "limit": 1, "addressdetails": 0},
                headers={"User-Agent": _USER_AGENT, "Accept-Language": "en"},
                timeout=_TIMEOUT_S,
            )
        resp.raise_for_status()
        with (timer.stage("Fallback geocoder JSON parse") if timer else _nullcontext()):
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


class _nullcontext:
    def __enter__(self):
        return None

    def __exit__(self, *args):
        return False
