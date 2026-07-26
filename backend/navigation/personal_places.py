"""Personal saved places — Bluye V4.

Home, Office, Gym, Favourite Cafe. When the rider says "take me home", "navigate
to office" or "go to my gym", the destination is one of these saved coordinates —
so we skip Gemini AND the place search and route straight there:

    match("home") -> Geocoded(lat, lon, "Home")   # or None if not a personal place

Each slot stores ``{"name": str, "latitude": float, "longitude": float}`` in a
backend-owned JSON file (config.PERSONAL_PLACES_FILE). The dashboard is NOT
touched here — settings are exposed as backend APIs (see fastapi_app.py).
"""
from __future__ import annotations

import json
import os
import re
import threading
import time

from api import trace
from assistant import config
from assistant.core.log import get
from navigation.navigation_state import Geocoded

log = get("navigation.places")

# Canonical slots and the spoken phrases that map to each. "Favourite cafe" needs
# a possessive/favourite qualifier so a generic "cafe" search still goes to place
# search; home/office/gym are strong personal signals on their own.
SLOTS = ("home", "office", "gym", "favourite_cafe")

_SLOT_PATTERNS: dict[str, re.Pattern] = {
    "home": re.compile(r"\bhome\b", re.I),
    "office": re.compile(r"\b(?:office|workplace|work)\b", re.I),
    "gym": re.compile(r"\b(?:gym|fitness\s+cent(?:re|er))\b", re.I),
    "favourite_cafe": re.compile(
        r"\b(?:my\s+cafe|fav(?:ou?rite)?\s+cafe|usual\s+cafe|regular\s+cafe)\b", re.I),
}

# Filler the intent layer often leaves on the destination ("my", "the", "to").
_FILLER = re.compile(r"^\s*(?:to\s+|my\s+|the\s+)+", re.I)

_lock = threading.Lock()


# ---- storage ----------------------------------------------------------------
def _load() -> dict:
    path = config.PERSONAL_PLACES_FILE
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception as exc:  # corrupt / unreadable file → behave as empty
        trace.failure("PERSONAL_PLACES_LOAD", exc)
        return {}


def _save(data: dict) -> None:
    path = config.PERSONAL_PLACES_FILE
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, path)  # atomic on the same filesystem


def _normalise_slot(slot: str) -> str:
    s = (slot or "").strip().casefold().replace(" ", "_").replace("-", "_")
    # Accept a few friendly aliases for the cafe slot.
    if s in ("cafe", "favorite_cafe", "fav_cafe", "favourite_café"):
        return "favourite_cafe"
    if s == "work":
        return "office"
    return s


# ---- public read/write API (STEP 7) -----------------------------------------
def get_all() -> dict:
    """All saved personal places, keyed by slot."""
    with _lock:
        return _load()


def get(slot: str) -> dict | None:
    """One saved place, or None if the slot is empty/invalid."""
    return get_all().get(_normalise_slot(slot))


def set_place(
    slot: str,
    name: str,
    latitude: float,
    longitude: float,
    *,
    aliases: list[str] | None = None,
    source: str = "api",
) -> dict:
    """Create/replace a personal place. Returns the stored record.

    The fixed-slot model already guarantees exactly ONE active place per type
    (setting a slot overwrites the previous one), so there is never a duplicate
    active Home/Office/Gym/Cafe. Records are enriched with ``aliases`` and
    created/updated timestamps and an ``active`` flag; these fields are optional
    and older records without them still load and resolve unchanged.
    """
    key = _normalise_slot(slot)
    if key not in SLOTS:
        raise ValueError(f"unknown personal-place slot: {slot!r} (allowed: {SLOTS})")
    now = time.time()
    with _lock:
        data = _load()
        prev = data.get(key) or {}
        record = {
            "name": str(name or key.replace("_", " ").title()),
            "latitude": float(latitude),
            "longitude": float(longitude),
            "aliases": list(aliases) if aliases else list(prev.get("aliases", [])),
            "active": True,
            "source": source,
            "created_at": prev.get("created_at", now),
            "updated_at": now,
        }
        data[key] = record
        _save(data)
    log.info("PERSONAL_PLACE_SET slot=%s name=%r (%.6f, %.6f) source=%s",
             key, record["name"], record["latitude"], record["longitude"], source)
    return record


def delete(slot: str) -> bool:
    """Remove a saved place. Returns True if something was removed."""
    key = _normalise_slot(slot)
    with _lock:
        data = _load()
        existed = key in data
        if existed:
            del data[key]
            _save(data)
    if existed:
        log.info("PERSONAL_PLACE_DELETED slot=%s", key)
    return existed


# ---- resolution (STEP 6) ----------------------------------------------------
def detect_slot(destination_text: str) -> str | None:
    """Which personal-place slot (if any) a spoken destination refers to."""
    text = _FILLER.sub("", (destination_text or "").strip())
    if not text:
        return None
    for slot, pattern in _SLOT_PATTERNS.items():
        if pattern.search(text):
            return slot
    return None


def match(destination_text: str) -> Geocoded | None:
    """Resolve a spoken destination to a SAVED personal place, or None.

    Returns None when the text is not a personal place OR the matched slot has no
    saved coordinates yet — so navigation falls through to normal resolution.
    """
    slot = detect_slot(destination_text)
    if slot is None:
        return None
    record = get(slot)
    if not record:
        # Recognised the intent ("office") but nothing saved → let the normal
        # pipeline handle it rather than failing.
        log.info("PERSONAL_PLACE_UNSET slot=%s text=%r — falling through",
                 slot, destination_text)
        return None
    try:
        lat = float(record["latitude"])
        lon = float(record["longitude"])
    except (KeyError, TypeError, ValueError):
        return None
    name = str(record.get("name") or slot.replace("_", " ").title())
    log.info("PERSONAL_PLACE_MATCH slot=%s name=%r text=%r -> (%.6f, %.6f)",
             slot, name, destination_text, lat, lon)
    trace.log("PERSONAL_PLACE_MATCH", None, slot=slot, name=name)
    return Geocoded(latitude=lat, longitude=lon, display_name=name)
