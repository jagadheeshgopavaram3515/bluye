"""Place search + candidate ranking — Bluye V3, context-aware in V4.

Direct geocoding (one Nominatim hit, limit=1) is fine for a unique landmark like
"Charminar" but picks the wrong result for destinations that exist in many cities
— "Tank Bund", "Airport", "Railway Station", "Domino's". This module runs the
context-aware pipeline:

    Helmet mic -> STT -> [personal place?] -> rider context -> Gemini resolver
      -> Nominatim place search (top 5) -> candidate ranking -> ORS

    search_destination(query, rider_lat, rider_lon) -> Geocoded | None

Ranking prefers, in order of weight: a match to the rider's CURRENT city, being
NEAR the rider, a category match (query "Airport" -> an aeroway candidate), and
OSM importance. A proximity guard ensures a place hundreds of km away is never
chosen when an equivalent one sits nearby.

Personal places ("home", "office") short-circuit the whole pipeline. When search
finds nothing usable it falls back to the direct geocoder, and successful searches
are cached. This module NEVER touches the GPS bridge, dashboard, voice, or route
engine — the chosen candidate is handed to OpenRouteService as a geocode() result.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass
from difflib import SequenceMatcher
import math

import requests

from api import trace
from assistant import config
from assistant.core.log import get
from navigation import clarification_agent, learning_agent, location_context, personal_places
from navigation.geocoder import geocode, resolve_alias, resolve_search_text
from navigation.navigation_state import Geocoded, haversine
from navigation.timing import RouteTimer

log = get("navigation.search")

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
# Nominatim policy requires an identifying User-Agent with contact info.
_USER_AGENT = "Bluye-Navigation/1.0 (contact: santhoshainleni@gmail.com)"
_TIMEOUT_S = 10.0

# Spoken category keywords -> the OSM class/type tokens that satisfy them. Used to
# reward a candidate whose kind matches what the rider asked for (STEP 4).
_CATEGORY_KEYWORDS: dict[str, set[str]] = {
    "airport": {"aeroway", "aerodrome"},
    "railway": {"railway", "station", "train_station"},
    "station": {"railway", "station", "train_station", "bus_station"},
    "bus": {"bus_station", "bus_stop"},
    "hospital": {"hospital", "healthcare", "clinic"},
    "mall": {"mall", "marketplace", "retail"},
    "shopping": {"mall", "marketplace", "retail"},
    "restaurant": {"restaurant", "fast_food", "food"},
    "cafe": {"cafe", "coffee"},
    "fuel": {"fuel", "gas", "petrol"},
    "petrol": {"fuel", "gas", "petrol"},
    "pharmacy": {"pharmacy", "chemist"},
}


@dataclass
class Candidate:
    """One Nominatim search result plus its computed ranking signals."""

    display_name: str
    latitude: float
    longitude: float
    importance: float
    type: str
    category: str = ""
    city: str = ""
    distance_km: float | None = None
    visits: int = 0
    score: float = 0.0


# ---- Nominatim access -------------------------------------------------------
def _viewbox(lat: float, lon: float, radius_km: float) -> str:
    lat_delta = radius_km / 111.0
    lon_delta = radius_km / max(111.0 * math.cos(math.radians(lat)), 1.0)
    west = lon - lon_delta
    south = lat - lat_delta
    east = lon + lon_delta
    north = lat + lat_delta
    return f"{west},{north},{east},{south}"


def _search_nominatim(
    query: str,
    limit: int,
    rider_lat: float | None = None,
    rider_lon: float | None = None,
    radius_km: float | None = None,
    timer: RouteTimer | None = None,
) -> list[Candidate]:
    """Return up to ``limit`` candidate places for ``query`` (may be empty)."""
    params = {
        "q": query,
        "format": "jsonv2",
        "limit": max(1, limit),
        "addressdetails": 1,  # gives address.city for the city-match signal
    }
    if rider_lat is not None and rider_lon is not None and radius_km is not None:
        params["viewbox"] = _viewbox(float(rider_lat), float(rider_lon), float(radius_km))
        params["bounded"] = 1
    with (timer.stage("Nominatim place search") if timer else _nullcontext()):
        resp = requests.get(
            NOMINATIM_URL,
            params=params,
            headers={"User-Agent": _USER_AGENT, "Accept-Language": "en"},
            timeout=_TIMEOUT_S,
        )
    resp.raise_for_status()
    with (timer.stage("Nominatim JSON parse") if timer else _nullcontext()):
        results = resp.json()
    if not isinstance(results, list):
        return []

    candidates: list[Candidate] = []
    for r in results:
        try:
            lat = float(r["lat"])
            lon = float(r["lon"])
        except (KeyError, TypeError, ValueError):
            continue  # skip a malformed row rather than fail the whole search
        address = r.get("address") or {}
        city = (
            address.get("city")
            or address.get("town")
            or address.get("municipality")
            or address.get("village")
            or address.get("state_district")
            or address.get("county")
            or ""
        )
        candidates.append(Candidate(
            display_name=str(r.get("display_name") or query),
            latitude=lat,
            longitude=lon,
            importance=_as_importance(r.get("importance")),
            type=str(r.get("type") or r.get("addresstype") or ""),
            category=str(r.get("category") or r.get("class") or ""),
            city=str(city),
        ))
    return candidates


def _as_importance(value) -> float:
    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return 0.0


def _get_context(rider_lat: float | None, rider_lon: float | None) -> dict:
    """Rider location context (city/state/country) — cached in location_context."""
    return location_context.get_location_context(rider_lat, rider_lon)


def _expected_categories(query_text: str) -> set[str]:
    """OSM class/type tokens the rider's words imply (empty if none)."""
    text = (query_text or "").casefold()
    expected: set[str] = set()
    for keyword, tokens in _CATEGORY_KEYWORDS.items():
        if keyword in text:
            expected |= tokens
    return expected


def _name_similarity(query_text: str, display_name: str) -> float:
    query = (query_text or "").casefold().strip()
    name = (display_name or "").casefold().strip()
    if not query or not name:
        return 0.0
    if query in name:
        return 1.0
    first = name.split(",", 1)[0]
    return max(
        SequenceMatcher(None, query, first).ratio(),
        SequenceMatcher(None, query, name).ratio() * 0.8,
    )


# ---- ranking ----------------------------------------------------------------
def _rank(
    candidates: list[Candidate],
    rider_lat: float | None,
    rider_lon: float | None,
    rider_city: str,
    query_text: str,
) -> list[Candidate]:
    """Score every candidate and return them sorted best-first (STEP 4)."""
    rc = (rider_city or "").casefold()
    expected = _expected_categories(query_text)
    for c in candidates:
        if rider_lat is not None and rider_lon is not None:
            c.distance_km = haversine(rider_lat, rider_lon, c.latitude, c.longitude) / 1000.0
            dist_score = 1.0 / (1.0 + c.distance_km / max(config.PLACE_SEARCH_DIST_SCALE_KM, 0.1))
        else:
            dist_score = 0.5  # no fix → neutral distance signal

        city_match = 1.0 if rc and (rc == c.city.casefold() or rc in c.display_name.casefold()) else 0.0
        cat_match = 1.0 if expected and (c.type.casefold() in expected or c.category.casefold() in expected) else 0.0
        name_match = _name_similarity(query_text, c.display_name)
        history = learning_agent.signal_for(c.display_name, c.latitude, c.longitude)
        c.visits = history.visits

        c.score = (
            config.PLACE_SEARCH_W_CITY * city_match
            + config.PLACE_SEARCH_W_DISTANCE * dist_score
            + config.PLACE_SEARCH_W_IMPORTANCE * c.importance
            + config.PLACE_SEARCH_W_CATEGORY * cat_match
            + config.PLACE_SEARCH_W_NAME * name_match
            + config.PLACE_SEARCH_W_HISTORY * history.score
        )

    # Sort by score, breaking ties by importance then proximity for stability.
    candidates.sort(
        key=lambda c: (c.score, c.importance, -(c.distance_km if c.distance_km is not None else 1e9)),
        reverse=True,
    )
    return candidates


def _call_search(query: str, limit: int, rider_lat: float | None, rider_lon: float | None,
                 radius_km: float | None, timer: RouteTimer | None) -> list[Candidate]:
    try:
        return _search_nominatim(query, limit, rider_lat=rider_lat, rider_lon=rider_lon,
                                 radius_km=radius_km, timer=timer)
    except TypeError:
        # Older tests/stubs provide the original two-argument shape.
        return _search_nominatim(query, limit)


def _search_expanding(
    query: str,
    limit: int,
    rider_lat: float | None,
    rider_lon: float | None,
    rider_city: str,
    rider_state: str,
    rider_country: str,
    timer: RouteTimer | None = None,
) -> list[Candidate]:
    """Nearby Search Agent: 5km -> 10km -> 25km -> city -> state -> country."""
    if rider_lat is not None and rider_lon is not None:
        for radius in config.PLACE_SEARCH_RADII_KM:
            with (timer.stage(f"Nearby search radius {radius:g}km") if timer else _nullcontext()):
                found = _call_search(query, limit, rider_lat, rider_lon, radius, timer)
            if found:
                log.info("NEARBY_SEARCH_RESULTS query=%r radius_km=%s count=%d",
                         query, radius, len(found))
                trace.log("NEARBY_SEARCH_RESULTS", None, query=query,
                          radius_km=radius, count=len(found))
                return found
    scopes = [
        ("city", f"{query}, {rider_city}" if rider_city else ""),
        ("state", f"{query}, {rider_state}" if rider_state else ""),
        ("country", f"{query}, {rider_country}" if rider_country else ""),
        ("global", query),
    ]
    seen: set[str] = set()
    for scope, scoped_query in scopes:
        scoped_query = scoped_query.strip(" ,")
        key = scoped_query.casefold()
        if not scoped_query or key in seen:
            continue
        seen.add(key)
        with (timer.stage(f"Nearby search {scope}") if timer else _nullcontext()):
            found = _call_search(scoped_query, limit, rider_lat, rider_lon, None, timer)
        if found:
            trace.log("NEARBY_SEARCH_RESULTS", None, query=scoped_query,
                      scope=scope, count=len(found))
            return found
    return []


def _apply_proximity_guard(candidates: list[Candidate]) -> list[Candidate]:
    """STEP 5: if any candidate is within NEAR_KM, drop the ones beyond FAR_KM so a
    faraway namesake can't win when an equivalent place sits nearby."""
    with_dist = [c for c in candidates if c.distance_km is not None]
    if not with_dist:
        return candidates
    has_near = any(c.distance_km <= config.PLACE_SEARCH_NEAR_KM for c in with_dist)
    if not has_near:
        return candidates
    kept = [c for c in candidates
            if c.distance_km is None or c.distance_km <= config.PLACE_SEARCH_FAR_KM]
    return kept or candidates


# ---- successful-search cache (STEP 9) ---------------------------------------
_search_cache: dict[str, Geocoded] = {}
_cache_lock = threading.Lock()
_CACHE_MAX = 256


def _cache_key(resolved: str, rider_city: str) -> str:
    return f"{resolved.casefold()}@{(rider_city or '').casefold()}"


def clear_cache() -> None:
    """Reset the successful-search cache (used by tests)."""
    with _cache_lock:
        _search_cache.clear()
    clarification_agent.clear()


def _geocode_timed(query: str, timer: RouteTimer | None = None) -> Geocoded | None:
    try:
        return geocode(query, timer=timer)
    except TypeError:
        return geocode(query)


def _best_effort_geocode(
    raw: str,
    resolved: str,
    rider_city: str,
    timer: RouteTimer | None = None,
) -> Geocoded | None:
    """Geocode that degrades gracefully instead of returning None outright.

    Tries, in order: the raw spoken text, the resolved canonical string, then
    EACH comma-component of the resolved string (qualified by the rider's city),
    and finally the rider's city itself. This rescues multi-place / hard-to-find
    POIs regardless of word order — e.g. both "Jubilee Hills, Mini Tirupati
    Temple" and "Mini TTD Temple, Jubilee Hills" (temple absent from OSM) still
    open the map on "Jubilee Hills, Hyderabad" rather than showing nothing.
    """
    for query in (raw, resolved):
        if query:
            hit = _geocode_timed(query, timer=timer)
            if hit is not None:
                return hit

    # Walk every component of the resolved string and return the first that
    # geocodes. The resolver may place the specific POI first ("Mini TTD Temple,
    # Jubilee Hills, ...") or the area first — iterating in order finds whichever
    # locality actually exists in OSM. Skip the rider's own city/state/country so
    # we prefer a real neighbourhood over routing to a generic city centroid.
    admin = {p.strip().lower() for p in (rider_city or "").split(",")}
    parts = [p.strip() for p in (resolved or "").split(",") if p.strip()]
    for part in parts:
        low = part.lower()
        if low in admin or low in {"india"} or len(part) < 3:
            continue
        candidate = f"{part}, {rider_city}" if rider_city and rider_city.lower() not in low else part
        hit = _geocode_timed(candidate, timer=timer)
        if hit is not None:
            log.info("PLACE_SEARCH best-effort component fallback %r -> %r", candidate, hit.display_name[:80])
            trace.log("PLACE_SEARCH_AREA_FALLBACK", None, query=candidate)
            return hit

    # Last resort: the rider's city centre, so navigation still opens a map.
    if rider_city:
        hit = _geocode_timed(rider_city, timer=timer)
        if hit is not None:
            log.info("PLACE_SEARCH best-effort city fallback %r", rider_city)
            trace.log("PLACE_SEARCH_CITY_FALLBACK", None, query=rider_city)
            return hit
    return None


# ---- public entry point -----------------------------------------------------
def search_destination(
    query: str,
    rider_lat: float | None = None,
    rider_lon: float | None = None,
    timer: RouteTimer | None = None,
) -> Geocoded | None:
    """Search + rank candidate places, returning the best as a Geocoded.

    Personal places short-circuit the pipeline; on no usable candidate it falls
    back to the direct geocoder; on total failure it returns None ("No suitable
    destination found."). Never raises (STEP 10).
    """
    raw = (query or "").strip()
    if not raw:
        return None

    # STEP 6: a saved personal place ("home"/"office") routes directly — no Gemini,
    # no place search.
    try:
        with (timer.stage("Personal places lookup") if timer else _nullcontext()):
            personal = personal_places.match(raw)
    except Exception as exc:  # a bad places file must never break navigation
        trace.failure("PERSONAL_PLACE", exc)
        personal = None
    if personal is not None:
        trace.log("PLACE_SELECTED", None, source="personal",
                  name=personal.display_name)
        log.info("PLACE_SELECTED source=personal name=%r -> (%.6f, %.6f)",
                 personal.display_name, personal.latitude, personal.longitude)
        return personal

    if not config.PLACE_SEARCH_ENABLED:
        return _geocode_timed(raw, timer=timer)

    # Known local aliases are deterministic and should not pay Gemini or reverse
    # geocoding cold-start cost. Ambiguous/general text still uses the full
    # context-aware resolver below.
    alias = resolve_alias(raw)
    if alias != raw and timer is not None:
        resolved = alias
        rider_city = ""
        context = {}
    else:
        # STEP 1: rider location context (cached reverse geocode).
        with (timer.stage("Reverse geocoding/location context") if timer else _nullcontext()):
            context = _get_context(rider_lat, rider_lon)
        rider_city = str(context.get("city") or "")

        # STEP 2: context-aware Gemini resolver (falls back to alias on low confidence).
        try:
            resolved = resolve_search_text(raw, context, timer=timer)
        except TypeError:
            resolved = resolve_search_text(raw, context)

    # STEP 9: reuse a previous successful search for the same resolved query + city.
    ckey = _cache_key(resolved, rider_city)
    with _cache_lock:
        hit = _search_cache.get(ckey)
    if hit is not None:
        log.info("PLACE_SELECTED source=cache name=%r", hit.display_name)
        trace.log("PLACE_SELECTED", None, source="cache", name=hit.display_name)
        return Geocoded(hit.latitude, hit.longitude, hit.display_name)

    # STEP 3: Nearby Search Agent fetches several candidates, expanding only
    # when the tighter local radius finds nothing.
    try:
        candidates = _search_expanding(
            resolved,
            config.PLACE_SEARCH_LIMIT,
            rider_lat,
            rider_lon,
            rider_city,
            str(context.get("state") or ""),
            str(context.get("country") or ""),
            timer=timer,
        )
    except Exception as exc:  # network / HTTP / JSON error → fall back
        trace.failure("PLACE_SEARCH", exc)
        candidates = []

    if not candidates:
        trace.log("PLACE_SEARCH_RESULTS", None, query=resolved, count=0)
        log.info("PLACE_SEARCH_RESULTS query=%r count=0 — falling back to geocoder", resolved)
        fallback = _best_effort_geocode(raw, resolved, rider_city, timer=timer)
        if fallback is None:
            log.warning("No suitable destination found for %r", raw)
            trace.log("NO_SUITABLE_DESTINATION", None, query=raw)
        return fallback

    # STEP 4/5: rank against the rider, then enforce the proximity guard.
    with (timer.stage("Candidate ranking") if timer else _nullcontext()):
        ranked = _apply_proximity_guard(_rank(candidates, rider_lat, rider_lon, rider_city, raw))

    # STEP 8: log the candidate set, each score, and the final selection.
    trace.log("PLACE_SEARCH_RESULTS", None, query=resolved, count=len(ranked),
              rider_city=rider_city)
    log.info("PLACE_SEARCH_RESULTS query=%r count=%d rider_city=%r",
             resolved, len(ranked), rider_city)
    for c in ranked:
        dist = f"{c.distance_km:.1f}km" if c.distance_km is not None else "n/a"
        confidence = min(99, round(c.score * 100))
        log.info("PLACE_SCORE score=%.3f confidence=%d dist=%s visits=%d importance=%.3f cat=%s type=%s city=%r name=%r",
                 c.score, confidence, dist, c.visits, c.importance, c.category,
                 c.type, c.city, c.display_name[:80])
        trace.log("PLACE_SCORE", None, score=round(c.score, 3),
                  confidence=confidence,
                  distance_km=round(c.distance_km, 2) if c.distance_km is not None else None,
                  visits=c.visits, importance=round(c.importance, 3),
                  category=c.category, type=c.type,
                  name=c.display_name[:80])

    best = ranked[0]
    best_confidence = min(99, round(best.score * 100))
    ambiguous_margin = (
        len(ranked) > 1
        and config.PLACE_SEARCH_CLARIFY_MARGIN > 0
        and best.visits <= 0
        and (best.score - ranked[1].score) < config.PLACE_SEARCH_CLARIFY_MARGIN
    )
    if best_confidence < round(config.PLACE_SEARCH_CONFIDENCE_THRESHOLD * 100) or ambiguous_margin:
        # Record the alternatives so a future clarification UI / voice prompt can
        # offer them, but NEVER leave the rider with no route. A low search score
        # usually means the ranked candidates are weak (e.g. the only "Jubilee
        # Hills" hit is a faraway namesake), so fall back to the direct geocoder —
        # the pre-V3 behavior that reliably returns the neighbourhood centroid.
        # Only if the geocoder also misses do we use the best-effort search
        # candidate, so the map still opens instead of silently doing nothing.
        clarification_agent.set_pending(raw, [
            clarification_agent.ClarificationOption(
                label=c.display_name,
                latitude=c.latitude,
                longitude=c.longitude,
                confidence=min(99, round(c.score * 100)),
                distance_km=round(c.distance_km, 2) if c.distance_km is not None else None,
            )
            for c in ranked[:3]
        ])
        trace.log("PLACE_SEARCH_LOW_CONFIDENCE", None, query=raw,
                  confidence=best_confidence, options=min(3, len(ranked)))

        # A NEARBY ranked candidate always beats a distant geocoder namesake:
        # "Mehfil hotel" 7 km away in the rider's city must win over the famous
        # "Mehfil Hotel" in London. Auto-pick it so the map opens on the right
        # place; the clarification stays recorded so the rider can still switch.
        if best.distance_km is not None and best.distance_km <= config.PLACE_SEARCH_FAR_KM:
            log.info("PLACE_SEARCH low confidence (%d%%) — auto-picking NEARBY candidate %r (%.1f km)",
                     best_confidence, best.display_name[:80], best.distance_km)
            # fall through to select `best` below.
        else:
            # No nearby candidate — try the geocoder, but REJECT a result that
            # lands absurdly far from the rider (wrong-city/country namesake), so
            # ORS is never handed an impossible cross-continent route.
            log.info("PLACE_SEARCH low confidence (%d%%) — no nearby candidate, trying geocoder for %r",
                     best_confidence, raw)
            fallback = _best_effort_geocode(raw, resolved, rider_city, timer=timer)
            if fallback is not None:
                fb_km = (
                    haversine(rider_lat, rider_lon, fallback.latitude, fallback.longitude) / 1000.0
                    if rider_lat is not None and rider_lon is not None else None
                )
                if fb_km is None or fb_km <= config.PLACE_SEARCH_FAR_KM:
                    return fallback
                log.warning("PLACE_SEARCH geocoder result %r is %.0f km away (> %.0f) — rejecting wrong-region namesake",
                            fallback.display_name[:80], fb_km, config.PLACE_SEARCH_FAR_KM)
                trace.log("PLACE_SEARCH_FAR_REJECTED", None, query=raw, distance_km=round(fb_km))
            log.info("PLACE_SEARCH geocoder missed/rejected — using best-effort candidate %r",
                     best.display_name[:80])
        # fall through to select `best` below rather than returning None.

    if best.score < config.PLACE_SEARCH_MIN_SCORE:
        # Nothing scored well enough — treat as "no good candidate" (STEP 10).
        log.info("PLACE_SEARCH best score %.3f < min %.3f — falling back to geocoder",
                 best.score, config.PLACE_SEARCH_MIN_SCORE)
        return _geocode_timed(raw, timer=timer)

    trace.log("PLACE_SELECTED", None, source="search", name=best.display_name[:120],
              score=round(best.score, 3),
              lat=round(best.latitude, 6), lon=round(best.longitude, 6))
    log.info("PLACE_SELECTED source=search name=%r score=%.3f -> (%.6f, %.6f)",
             best.display_name[:120], best.score, best.latitude, best.longitude)

    chosen = Geocoded(
        latitude=best.latitude,
        longitude=best.longitude,
        display_name=best.display_name,
    )
    with _cache_lock:
        if len(_search_cache) >= _CACHE_MAX and ckey not in _search_cache:
            _search_cache.pop(next(iter(_search_cache)), None)
        _search_cache[ckey] = chosen
    return chosen


class _nullcontext:
    def __enter__(self):
        return None

    def __exit__(self, *args):
        return False
