"""Clarification Agent for ambiguous navigation destinations."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass

from assistant.core.log import get
from navigation.navigation_state import Geocoded

log = get("navigation.clarification")
_lock = threading.Lock()
_pending: dict | None = None


@dataclass(frozen=True)
class ClarificationOption:
    label: str
    latitude: float
    longitude: float
    confidence: int
    distance_km: float | None


def set_pending(raw: str, options: list[ClarificationOption]) -> None:
    global _pending
    with _lock:
        _pending = {
            "active": True,
            "raw": raw,
            "created_at": time.time(),
            "prompt": f"I found {len(options)} places for {raw}. Which one did you mean?",
            "options": [
                {
                    "index": idx,
                    "label": option.label,
                    "latitude": option.latitude,
                    "longitude": option.longitude,
                    "confidence": option.confidence,
                    "distance_km": option.distance_km,
                }
                for idx, option in enumerate(options)
            ],
        }
    log.info("CLARIFICATION_REQUIRED raw=%r options=%d", raw, len(options))


def clear() -> None:
    global _pending
    with _lock:
        _pending = None


def snapshot() -> dict:
    with _lock:
        return dict(_pending) if _pending else {"active": False, "options": []}


def choose(index: int) -> Geocoded | None:
    with _lock:
        pending = _pending
    if not pending:
        return None
    for option in pending.get("options") or []:
        if int(option.get("index")) == index:
            return Geocoded(
                latitude=float(option["latitude"]),
                longitude=float(option["longitude"]),
                display_name=str(option["label"]),
            )
    return None
