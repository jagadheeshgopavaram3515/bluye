"""Routine memory + Routine Worker (Bluye V2 background intelligence).

Learns the rider's recurring routines from ordinary conversation, entirely on the
background event bus (zero conversation latency). When the rider says things like:

    "I usually go to the gym at 5:30 PM"      -> routine: gym @ 17:30 daily
    "I go to office at 9 every weekday"       -> routine: office @ 09:00 weekdays
    "forget my gym routine"                   -> delete

it upserts into a small JSON store, one active routine per activity (no
duplicates). Extraction is DELIBERATELY deterministic (regex — no LLM call, no
quota) and conservative: it only fires when a habit cue AND a clock time AND an
activity are all present, so casual "meet me at 5" never becomes a routine.

This is a pure learning/memory worker: it stores routines. It does NOT schedule
notifications — that is the (separate) Reminder Worker, which additionally needs a
server->client push channel.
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
from assistant.events.dispatcher import Priority, get_dispatcher
from assistant.events.events import ConversationFinishedEvent, MemoryUnderstoodEvent

log = get("events.routine")

_ALL_DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
_DAY_NAMES = {
    "monday": "mon", "tuesday": "tue", "wednesday": "wed", "thursday": "thu",
    "friday": "fri", "saturday": "sat", "sunday": "sun",
}

# A habit cue is REQUIRED — this is what separates a routine from a one-off plan.
_HABIT = re.compile(
    r"\b(?:usually|normally|always|often|every\s*day|everyday|daily|regularly|"
    r"routine|weekdays?|weekends?|each\s+(?:morning|evening|night|day)|"
    r"every\s+(?:morning|evening|night|weekday|weekend|monday|tuesday|wednesday|thursday|friday|saturday|sunday)|"
    r"on\s+(?:weekdays?|weekends?|mondays?|tuesdays?|wednesdays?|thursdays?|fridays?|saturdays?|sundays?))\b",
    re.I,
)
_DELETE = re.compile(r"\b(?:forget|delete|remove|clear|stop|cancel)\b", re.I)

_TIME = re.compile(
    r"\b(\d{1,2})(?::(\d{2}))?\s*([ap])\.?m\.?\b|\b(\d{1,2}):(\d{2})\b", re.I)

_ACT_PATTERNS = [
    re.compile(r"\b(?:go|going|goto|head(?:ing)?)\s+(?:to\s+)?(?:the\s+|my\s+)?"
               r"(?P<act>[a-z][a-z ]{1,25}?)\s+(?:at|by|around|every|on|for)\b", re.I),
    re.compile(r"\b(?:hit|visit|reach|attend)\s+(?:the\s+|my\s+)?"
               r"(?P<act>[a-z][a-z ]{1,20}?)\s+(?:at|by|around|every|on)\b", re.I),
    re.compile(r"\b(?P<act>gym|office|work|school|college|breakfast|lunch|dinner|"
               r"walk|running|run|jog(?:ging)?|meditation|yoga|prayer|namaz|puja|"
               r"class|practice|nap)\b", re.I),
    re.compile(r"\b(?P<act>wake\s*up|sleep|go\s+to\s+bed)\b", re.I),
]

_lock = threading.Lock()


# ---- time parsing -----------------------------------------------------------
def _parse_time(text: str) -> dict | None:
    m = _TIME.search(text or "")
    if not m:
        return None
    if m.group(1) is not None:  # 12h with am/pm
        hh = int(m.group(1)) % 12
        mm = int(m.group(2) or 0)
        if m.group(3).lower() == "p":
            hh += 12
    else:  # bare HH:MM (24h)
        hh = int(m.group(4)) % 24
        mm = int(m.group(5))
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        return None
    disp_h = hh % 12 or 12
    ampm = "AM" if hh < 12 else "PM"
    return {"hh24mm": f"{hh:02d}:{mm:02d}", "display": f"{disp_h}:{mm:02d} {ampm}"}


def _days_freq(text: str) -> tuple[list[str], str]:
    t = (text or "").lower()
    if "weekday" in t:
        return (["mon", "tue", "wed", "thu", "fri"], "weekdays")
    if "weekend" in t:
        return (["sat", "sun"], "weekends")
    named = [short for full, short in _DAY_NAMES.items() if full in t]
    if named:
        return (named, "weekly")
    return (list(_ALL_DAYS), "daily")


def _extract_activity(text: str) -> str | None:
    for pat in _ACT_PATTERNS:
        m = pat.search(text or "")
        if m:
            act = re.sub(r"\s+", " ", m.group("act")).strip().lower()
            # strip a trailing filler word the greedy capture may include
            act = re.sub(r"\b(?:place|centre|center)$", "", act).strip()
            if act and len(act) <= 30:
                return act
    return None


def extract_routine(text: str) -> dict | None:
    """Return {activity, time, time24, days, frequency} for a routine, else None.

    Pure function (no I/O). Conservative: requires a habit cue + a clock time + an
    activity, so it stays silent on the overwhelming majority of turns.
    """
    if not text or not _HABIT.search(text):
        return None
    tm = _parse_time(text)
    if not tm:
        return None
    activity = _extract_activity(text)
    if not activity:
        return None
    days, freq = _days_freq(text)
    return {
        "activity": activity,
        "time": tm["display"],
        "time24": tm["hh24mm"],
        "days": days,
        "frequency": freq,
    }


# ---- storage ----------------------------------------------------------------
def _load() -> dict:
    path = config.ROUTINES_FILE
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception as exc:  # corrupt/unreadable → behave as empty
        trace.failure("ROUTINES_LOAD", exc)
        return {}


def _save(data: dict) -> None:
    path = config.ROUTINES_FILE
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def _key(activity: str) -> str:
    return re.sub(r"\s+", "_", (activity or "").strip().lower())


def get_all() -> dict:
    with _lock:
        return _load()


def upsert(activity: str, time_display: str, time24: str, days: list[str],
           frequency: str, *, source: str = "conversation") -> dict:
    """Create/replace a routine. One active routine per activity (no duplicates)."""
    key = _key(activity)
    now = time.time()
    with _lock:
        data = _load()
        prev = data.get(key) or {}
        record = {
            "activity": activity,
            "time": time_display,
            "time24": time24,
            "days": list(days),
            "frequency": frequency,
            "active": True,
            "source": source,
            "created_at": prev.get("created_at", now),
            "updated_at": now,
        }
        data[key] = record
        _save(data)
    log.info("ROUTINE_SET activity=%r time=%s days=%s freq=%s",
             activity, time24, ",".join(days), frequency)
    return record


def delete(activity: str) -> bool:
    key = _key(activity)
    with _lock:
        data = _load()
        existed = key in data
        if existed:
            del data[key]
            _save(data)
    if existed:
        log.info("ROUTINE_DELETED activity=%r", activity)
    return existed


# ---- worker -----------------------------------------------------------------
def handle(event: ConversationFinishedEvent) -> None:
    """Detect and store a routine from a finished turn. Isolated by the
    dispatcher — any failure here can never affect the turn or other workers."""
    text = event.user_text or ""
    # Delete path: "forget/stop my gym routine".
    if _DELETE.search(text) and re.search(r"\broutine\b", text, re.I):
        activity = _extract_activity(text)
        if activity:
            delete(activity)
        return
    routine = extract_routine(text)
    if not routine:
        return
    upsert(routine["activity"], routine["time"], routine["time24"],
           routine["days"], routine["frequency"])
    log.info("ROUTINE_WORKER learned %r @ %s (%s) from %r",
             routine["activity"], routine["time24"], routine["frequency"], text[:80])


def handle_understood(event: MemoryUnderstoodEvent) -> None:
    """Store canonical routine objects from the shared understanding layer."""
    for memory in event.memories:
        if memory.type != "routine":
            continue
        if memory.confidence < config.MEMORY_ROUTINE_CONFIDENCE_THRESHOLD:
            log.info("ROUTINE_WORKER ignored low-confidence memory id=%s confidence=%.2f",
                     memory.id, memory.confidence)
            continue
        payload = memory.payload or {}
        activity = (payload.get("activity") or "").strip()
        time_display = (payload.get("time") or "").strip()
        time24 = (payload.get("time24") or "").strip()
        days = payload.get("days") or list(_ALL_DAYS)
        frequency = payload.get("frequency") or "daily"
        action = payload.get("action") or "create"
        if not activity:
            continue
        if action in {"delete", "deactivate", "archive"}:
            delete(activity)
            continue
        if not time_display or not time24:
            continue
        upsert(activity, time_display, time24, days, frequency,
               source=f"canonical:{memory.language or 'unknown'}")
        log.info("ROUTINE_WORKER canonical learned %r @ %s (%s) confidence=%.2f",
                 activity, time24, frequency, memory.confidence)


def register(dispatcher=None) -> None:
    (dispatcher or get_dispatcher()).subscribe(
        MemoryUnderstoodEvent, handle_understood,
        priority=Priority.MEDIUM, name="routine_worker")
