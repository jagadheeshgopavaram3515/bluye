"""Navigation learning agent.

Stores only lightweight place preferences: destination name, rounded coordinate,
visit count, and last-used timestamp. It intentionally does not store route
polylines, raw GPS traces, or full ride history.
"""
from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import dataclass

from assistant import config
from assistant.core.log import get
from navigation.navigation_state import Geocoded, haversine

log = get("navigation.learning")
_lock = threading.Lock()


@dataclass(frozen=True)
class HistorySignal:
    visits: int
    score: float


def _path() -> str:
    return config.NAVIGATION_HISTORY_FILE


def _load() -> dict:
    path = _path()
    if not os.path.exists(path):
        return {"places": []}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {"places": []}
    except Exception:
        log.info("NAV_HISTORY_LOAD_FAILED", exc_info=True)
        return {"places": []}


def _save(data: dict) -> None:
    path = _path()
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def clear() -> None:
    with _lock:
        _save({"places": []})


def record_visit(place: Geocoded) -> None:
    """Record a successful navigation destination as a preference signal."""
    name = (place.display_name or "").strip()
    if not name:
        return
    lat = round(float(place.latitude), 5)
    lon = round(float(place.longitude), 5)
    now = time.time()
    with _lock:
        data = _load()
        places = data.setdefault("places", [])
        found = None
        for item in places:
            try:
                if haversine(lat, lon, float(item["latitude"]), float(item["longitude"])) <= 80:
                    found = item
                    break
            except Exception:
                continue
        if found is None:
            found = {"name": name, "latitude": lat, "longitude": lon, "visits": 0}
            places.append(found)
        found["name"] = name
        found["latitude"] = lat
        found["longitude"] = lon
        found["visits"] = int(found.get("visits") or 0) + 1
        found["last_visit"] = now
        places.sort(key=lambda p: (int(p.get("visits") or 0), float(p.get("last_visit") or 0)), reverse=True)
        del places[config.NAVIGATION_HISTORY_MAX_PLACES:]
        _save(data)
    log.info("NAV_HISTORY_RECORDED name=%r visits=%d", name[:120], found["visits"])


def signal_for(display_name: str, latitude: float, longitude: float) -> HistorySignal:
    """Return a bounded score for a candidate based on previous selections."""
    with _lock:
        data = _load()
    best_visits = 0
    name = (display_name or "").casefold()
    for item in data.get("places", []):
        try:
            item_lat = float(item["latitude"])
            item_lon = float(item["longitude"])
            visits = int(item.get("visits") or 0)
        except Exception:
            continue
        same_area = haversine(latitude, longitude, item_lat, item_lon) <= 120
        name_overlap = item.get("name") and str(item["name"]).casefold() in name
        if same_area or name_overlap:
            best_visits = max(best_visits, visits)
    if best_visits <= 0:
        return HistorySignal(0, 0.0)
    return HistorySignal(best_visits, min(1.0, best_visits / max(config.NAVIGATION_HISTORY_VISITS_FOR_MAX_SCORE, 1)))
