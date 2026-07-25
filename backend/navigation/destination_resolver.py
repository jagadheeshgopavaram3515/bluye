"""AI-assisted destination resolution — Bluye V2.

Ambiguous spoken destinations resolve to the wrong place under direct geocoding:
"Golkonda" lands near Mumbai instead of Golconda Fort, Hyderabad. A hand-kept
alias table only ever covers the names we thought of in advance.

This layer sits between STT and the geocoder:

    Voice -> STT -> resolve_destination() -> geocode -> OpenRouteService

``resolve_destination`` asks Gemini (the existing shared client) to normalise a
messy, misheard, or abbreviated place name into a single canonical string a
geocoder can resolve unambiguously — inferring the city and landmark and
expanding abbreviations:

    resolve_destination("Golkonda")
        -> {"resolved_name": "Golconda Fort Hyderabad Telangana India",
            "confidence": 0.97}

It NEVER geocodes and NEVER touches OpenRouteService. It is purely a text
normaliser. When confidence is low (or the LLM is unavailable), the caller
(`geocoder.geocode`) falls back to the raw geocoder + manual alias table, so
navigation is never worse than before this layer existed.
"""
from __future__ import annotations

import json
import re
import threading

from assistant import config
from assistant.core.log import get
from navigation.timing import RouteTimer

log = get("navigation")

# V4: the prompt is built per call around the rider's live location context, so a
# bare "Airport" resolves to the airport of the rider's CURRENT city.
_SYSTEM = (
    "You are Bluye Navigation. Resolve a rider's spoken destination into a single "
    "canonical place name a geocoder (Nominatim / OpenStreetMap) can resolve to "
    "exactly one location.\n"
    "Current Rider Location\n"
    "Latitude: {lat}\n"
    "Longitude: {lon}\n"
    "Current City: {city}\n"
    "Current State: {state}\n"
    "Current Country: {country}\n\n"
    'User said: "{user_text}"\n\n'
    "Resolve the destination exactly as a rider in THIS location would intend it. "
    "When the rider does not name a city, assume the current city above. Infer the "
    "intended: city, landmark, airport, railway station, shopping mall, "
    "restaurant, fuel station, or hospital. Expand abbreviations (HYD -> "
    "Hyderabad, blr -> Bengaluru, stn -> Station) and correct speech-to-text "
    "misspellings (Golkonda -> Golconda Fort). Append the city, state and country "
    "so the result is unambiguous.\n"
    "Return ONLY valid JSON, no prose:\n"
    '{{"resolved_name": "", "confidence": 0.0}}\n'
    "confidence is your certainty resolved_name points to the intended place; use "
    "a LOW value when the input is too vague to place. Do not explain."
)


def _build_prompt(user_text: str, context: dict | None) -> str:
    ctx = context or {}
    city, state, country = _hint_parts()
    return _SYSTEM.format(
        lat=ctx.get("latitude") if ctx.get("latitude") is not None else "unknown",
        lon=ctx.get("longitude") if ctx.get("longitude") is not None else "unknown",
        city=ctx.get("city") or city,
        state=ctx.get("state") or state,
        country=ctx.get("country") or country,
        user_text=user_text,
    )


def _hint_parts() -> tuple[str, str, str]:
    parts = [p.strip() for p in (config.DEST_RESOLVER_REGION_HINT or "").split(",")]
    city = parts[0] if len(parts) > 0 else ""
    state = parts[1] if len(parts) > 1 else ""
    country = parts[2] if len(parts) > 2 else ""
    return city, state, country


def _strip_json(text: str) -> str:
    """Pull the outermost JSON object out of a (possibly fenced) model reply."""
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?", "", t).strip()
    t = re.sub(r"```$", "", t).strip()
    start, end = t.find("{"), t.rfind("}")
    return t[start:end + 1] if start != -1 and end != -1 else t


class _ResolverLLM:
    """Thin wrapper over the shared Gemini client. Best-effort: any failure raises
    and the caller degrades to the raw geocoder."""

    def __init__(self) -> None:
        from assistant.llm.gemini_keys import GEMINI_API_CLIENT
        self._client = GEMINI_API_CLIENT
        try:
            from google.genai import types
            self._types = types
        except Exception:
            self._types = None
        self.model = config.DEST_RESOLVER_MODEL

    def resolve(self, user_text: str, context: dict | None = None) -> str:
        prompt = _build_prompt(user_text, context)
        if self._types is not None:
            cfg = self._types.GenerateContentConfig(
                temperature=0.0,
                max_output_tokens=200,
                response_mime_type="application/json",
            )
            resp = self._client.models.generate_content(
                model=self.model, contents=prompt, config=cfg)
        else:  # older SDK without typed config
            resp = self._client.models.generate_content(
                model=self.model, contents=prompt)
        return getattr(resp, "text", "") or ""


# Lazily-built singleton so importing this module never forces an SDK/key load.
_llm: _ResolverLLM | None = None
_llm_failed = False
_llm_lock = threading.Lock()

# Cache of successful resolutions, keyed by the casefolded raw text. Bounded so a
# long-running session can't grow it without limit.
_CACHE: dict[str, dict] = {}
_CACHE_LOCK = threading.Lock()
_CACHE_MAX = 512


def _get_llm() -> _ResolverLLM | None:
    global _llm, _llm_failed
    if _llm is not None or _llm_failed:
        return _llm
    with _llm_lock:
        if _llm is None and not _llm_failed:
            try:
                _llm = _ResolverLLM()
            except Exception:
                _llm_failed = True
                log.info("destination resolver LLM unavailable; raw geocoder only",
                         exc_info=True)
    return _llm


def _cache_get(key: str) -> dict | None:
    with _CACHE_LOCK:
        return _CACHE.get(key)


def _cache_put(key: str, value: dict) -> None:
    with _CACHE_LOCK:
        if len(_CACHE) >= _CACHE_MAX and key not in _CACHE:
            # Simple bound: drop an arbitrary existing entry (FIFO-ish).
            _CACHE.pop(next(iter(_CACHE)), None)
        _CACHE[key] = value


def clear_cache() -> None:
    """Reset the resolution cache (used by tests)."""
    with _CACHE_LOCK:
        _CACHE.clear()


def _fallback(raw: str) -> dict:
    """A zero-confidence result telling the caller to use the raw geocoder."""
    log.info("DESTINATION_RESOLVED text=%r resolved=%r (fallback)", raw, raw)
    log.info("DESTINATION_CONFIDENCE text=%r confidence=0.00 (fallback)", raw)
    return {"resolved_name": raw, "confidence": 0.0}


def resolve_destination(
    user_text: str,
    context: dict | None = None,
    timer: RouteTimer | None = None,
) -> dict:
    """Normalise a spoken destination into a canonical, geocodable place name.

    ``context`` is the rider's location context ({latitude, longitude, city,
    state, country}); it makes a bare "Airport" resolve to the airport of the
    rider's CURRENT city. Returns ``{"resolved_name": str, "confidence": float}``.

    Confidence 0.0 means "no better than the raw text" — the caller should fall
    back to the raw geocoder + manual aliases. Successful (confident) resolutions
    are cached per (text, city), so a repeated destination in the same city costs
    one Gemini call, not many (STEP 9).
    """
    raw = (user_text or "").strip()
    log.info("DESTINATION_RAW text=%r", raw)
    if not raw:
        return _fallback(raw)

    # Cache key includes the rider's city: "Airport" in Hyderabad and in Bengaluru
    # must not share a cached resolution.
    city = str((context or {}).get("city") or "").casefold()
    key = f"{raw.casefold()}@{city}"
    cached = _cache_get(key)
    if cached is not None:
        log.info("DESTINATION_RESOLVED text=%r resolved=%r (cache)",
                 raw, cached["resolved_name"])
        log.info("DESTINATION_CONFIDENCE text=%r confidence=%.2f (cache)",
                 raw, cached["confidence"])
        return dict(cached)

    if not config.DEST_RESOLVER_ENABLED:
        return _fallback(raw)

    llm = _get_llm()
    if llm is None:
        return _fallback(raw)

    try:
        with (timer.stage("Gemini destination resolver") if timer else _nullcontext()):
            raw_reply = llm.resolve(raw, context)
        with (timer.stage("Destination JSON parsing") if timer else _nullcontext()):
            payload = json.loads(_strip_json(raw_reply))
        resolved_name = str(payload.get("resolved_name") or "").strip()
        confidence = float(payload.get("confidence"))
    except Exception:
        log.info("DESTINATION_RESOLVED text=%r resolved=<llm_error>", raw,
                 exc_info=True)
        return _fallback(raw)

    # Clamp to the documented [0, 1] range; an empty name is unusable.
    confidence = max(0.0, min(1.0, confidence))
    if not resolved_name:
        confidence = 0.0
        resolved_name = raw

    result = {"resolved_name": resolved_name, "confidence": confidence}
    log.info("DESTINATION_RESOLVED text=%r resolved=%r", raw, resolved_name)
    log.info("DESTINATION_CONFIDENCE text=%r confidence=%.2f", raw, confidence)

    # Only cache confident, usable resolutions — a low-confidence guess should be
    # retried next time (the LLM/model may do better, or config may change).
    if confidence >= config.DEST_RESOLVER_MIN_CONFIDENCE:
        _cache_put(key, dict(result))
    return result


class _nullcontext:
    def __enter__(self):
        return None

    def __exit__(self, *args):
        return False
