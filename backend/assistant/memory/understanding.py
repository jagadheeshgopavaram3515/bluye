"""Memory Understanding Layer.

Converts a completed turn into canonical ``MemoryObject`` records for the
existing workers. It is deterministic, lightweight, and runs only after
``ConversationFinishedEvent`` so Gemini/TTS latency is unchanged.
"""
from __future__ import annotations

import re

from assistant.core.log import get
from assistant.events.dispatcher import Priority, get_dispatcher
from assistant.events.events import ConversationFinishedEvent, MemoryUnderstoodEvent
from assistant.memory.schema import MemoryObject

log = get("memory.understanding")

_ALL_DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
_WEEKDAYS = ["mon", "tue", "wed", "thu", "fri"]
_WEEKENDS = ["sat", "sun"]

_TE_KI = "\u0c15\u0c3f"
_TE_KU = "\u0c15\u0c41"
_HI_BAJE = "\u092c\u091c\u0947"
_TE_PRATIROJU = "\u0c2a\u0c4d\u0c30\u0c24\u0c3f\u0c30\u0c4b\u0c1c\u0c41"
_TE_PRATI_ROJU = "\u0c2a\u0c4d\u0c30\u0c24\u0c3f \u0c30\u0c4b\u0c1c\u0c41"
_TE_ROJU = "\u0c30\u0c4b\u0c1c\u0c42"
_HI_HAR_DIN = "\u0939\u0930 \u0926\u093f\u0928"
_HI_ROJ = "\u0930\u094b\u091c"
_HI_ROZ = "\u0930\u094b\u091c\u093c"
_HI_HAMESHA = "\u0939\u092e\u0947\u0936\u093e"
_TE_GYM = "\u0c1c\u0c3f\u0c2e\u0c4d"
_HI_GYM = "\u091c\u093f\u092e"
_TE_OFFICE = "\u0c06\u0c2b\u0c40\u0c38\u0c4d"
_HI_OFFICE = "\u0911\u092b\u093f\u0938"
_HI_WORK = "\u0915\u093e\u092e"
_TE_HOME = "\u0c07\u0c02\u0c1f\u0c3f"
_TE_HOUSE = "\u0c07\u0c32\u0c4d\u0c32\u0c41"
_HI_HOME = "\u0918\u0930"
_TE_NEW = "\u0c15\u0c4a\u0c24\u0c4d\u0c24"
_TE_THIS_MY = "\u0c07\u0c26\u0c3f \u0c28\u0c3e"
_HI_FORGET = "\u092d\u0942\u0932"

_CATEGORY_WEIGHTS = {
    "routine": 6,
    "goal": 7,
    "career": 7,
    "project": 7,
    "identity": 8,
    "preference": 5,
    "relationship": 7,
    "life_event": 8,
    "emotion": 5,
    "habit": 6,
    "personal_place": 7,
    "profile": 6,
    "reminder": 6,
    "skill": 6,
}

_TIME = re.compile(
    rf"\b(\d{{1,2}})(?::(\d{{2}}))?\s*([ap])\.?m\.?\b|"
    rf"\b(\d{{1,2}}):(\d{{2}})(?:\s*(?:baje|{_HI_BAJE}|ki|{_TE_KI}|{_TE_KU}))?(?!\d)|"
    rf"\b(\d{{1,2}})\s*(?:baje|{_HI_BAJE}|ki|{_TE_KI}|{_TE_KU})\b",
    re.I,
)

_HABIT_CUES = (
    "usually", "normally", "always", "often", "every day", "everyday", "daily",
    "regularly", "routine", "weekday", "weekend", "every morning",
    "every evening", "every night", "har din", "roz", "roj", "pratiroju",
    "prathi roju", "prati roju", _TE_PRATIROJU, _TE_PRATI_ROJU, _TE_ROJU,
    _HI_HAR_DIN, _HI_ROJ, _HI_ROZ, _HI_HAMESHA,
)
_WEEKDAY_CUES = ("weekday", "weekdays")
_WEEKEND_CUES = ("weekend", "weekends")

_ACTIVITY_ALIASES = [
    ("gym", ("gym", "gim", _TE_GYM, _HI_GYM)),
    ("office", ("office", "work", "workplace", _TE_OFFICE, _HI_OFFICE, _HI_WORK)),
    ("school", ("school", "college")),
    ("home", ("home", "house", _TE_HOME, _HI_HOME)),
    ("walk", ("walk", "walking")),
    ("yoga", ("yoga",)),
    ("meditation", ("meditation", "meditate")),
    ("breakfast", ("breakfast",)),
    ("lunch", ("lunch",)),
    ("dinner", ("dinner",)),
]

_PLACE_SLOTS = [
    ("home", ("home", "house", _TE_HOUSE, _TE_HOME, _HI_HOME)),
    ("office", ("office", "work", "workplace", _TE_OFFICE, _HI_OFFICE)),
    ("gym", ("gym", "gim", _TE_GYM, _HI_GYM)),
    ("favourite_cafe", ("favourite cafe", "favorite cafe", "cafe")),
]

_SAVE_CUES = (
    "this is my", "save this as my", "remember this as my", "make this my",
    "mark this as my", "set this as my", "this location is my",
    "yeh mera", "ye mera", _TE_THIS_MY,
)
_DELETE_CUES = (
    "forget my", "delete my", "remove my", "clear my", "erase my",
    "stop remembering my",
)
_MOVE_CUES = ("i moved", "moved house", "moved home", "changed house", "changed home")


def _contains_any(text: str, needles) -> bool:
    return any(n in text for n in needles)


def detect_language(text: str, fallback: str = "") -> str:
    if fallback:
        return fallback
    has_te = any("\u0c00" <= ch <= "\u0c7f" for ch in text or "")
    has_hi = any("\u0900" <= ch <= "\u097f" for ch in text or "")
    has_ascii = any(("a" <= ch.lower() <= "z") for ch in text or "")
    if sum(bool(x) for x in (has_te, has_hi, has_ascii)) > 1:
        return "mixed"
    if has_te:
        return "te"
    if has_hi:
        return "hi"
    low = (text or "").lower()
    if any(w in low for w in ("roz", "roj", "baje", "mera", "har din")):
        return "hinglish"
    return "en"


def _parse_time(text: str, activity: str = "") -> tuple[str, str] | None:
    m = _TIME.search(text or "")
    if not m:
        return None
    if m.group(1) is not None:
        hh = int(m.group(1)) % 12
        mm = int(m.group(2) or 0)
        if m.group(3).lower() == "p":
            hh += 12
    elif m.group(4) is not None:
        hh = int(m.group(4)) % 24
        mm = int(m.group(5))
        if activity == "gym" and 1 <= hh <= 7:
            hh += 12
    else:
        hh = int(m.group(6)) % 24
        mm = 0
        if activity == "gym" and 1 <= hh <= 7:
            hh += 12
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        return None
    disp_h = hh % 12 or 12
    ampm = "AM" if hh < 12 else "PM"
    return f"{hh:02d}:{mm:02d}", f"{disp_h}:{mm:02d} {ampm}"


def _activity(text: str) -> str | None:
    low = (text or "").lower()
    for canonical, aliases in _ACTIVITY_ALIASES:
        if any(alias.lower() in low for alias in aliases):
            return canonical
    return None


def _days(text: str) -> tuple[list[str], str]:
    low = (text or "").lower()
    if _contains_any(low, _WEEKDAY_CUES):
        return list(_WEEKDAYS), "weekdays"
    if _contains_any(low, _WEEKEND_CUES):
        return list(_WEEKENDS), "weekends"
    return list(_ALL_DAYS), "daily"


def _memory(kind: str, language: str, confidence: float, payload: dict) -> MemoryObject:
    return MemoryObject(
        type=kind,
        language=language,
        confidence=confidence,
        importance=_CATEGORY_WEIGHTS.get(kind, 5),
        payload=payload,
    )


def extract_memories(text: str, *, language: str = "", source: str = "conversation") -> list[MemoryObject]:
    """Extract canonical memory objects from raw text.

    This is the only deterministic language parser in the memory-worker path.
    """
    raw = text or ""
    low = raw.lower()
    lang = detect_language(raw, language)
    memories: list[MemoryObject] = []

    activity = _activity(raw)
    has_habit = _contains_any(low, _HABIT_CUES)
    if activity and has_habit:
        parsed_time = _parse_time(raw, activity)
        payload = {
            "activity": activity,
            "days": list(_ALL_DAYS),
            "frequency": "daily",
            "action": "create",
            "original_text": raw,
            "source": source,
        }
        if parsed_time:
            time24, display = parsed_time
            days, freq = _days(raw)
            payload.update({"time": display, "time24": time24, "days": days, "frequency": freq})
            memories.append(_memory("routine", lang, 0.96, payload))
        else:
            memories.append(_memory("routine", lang, 0.82, payload))

    if activity and (_contains_any(low, _DELETE_CUES) or _HI_FORGET in raw):
        memories.append(_memory("routine", lang, 0.90, {
            "activity": activity,
            "action": "delete",
            "original_text": raw,
            "source": source,
        }))

    for slot, aliases in _PLACE_SLOTS:
        if not any(alias.lower() in low for alias in aliases):
            continue
        if _contains_any(low, _SAVE_CUES) or "new" in low or _TE_NEW in raw:
            memories.append(_memory("personal_place", lang, 0.95, {
                "slot": slot,
                "action": "set",
                "original_text": raw,
                "source": source,
            }))
            break
        if _contains_any(low, _DELETE_CUES) or _HI_FORGET in raw:
            memories.append(_memory("personal_place", lang, 0.98, {
                "slot": slot,
                "action": "delete",
                "original_text": raw,
                "source": source,
            }))
            break

    if _contains_any(low, _MOVE_CUES):
        memories.append(_memory("personal_place", lang, 0.72, {
            "slot": "home",
            "action": "update",
            "original_text": raw,
            "source": source,
        }))

    return memories


def handle(event: ConversationFinishedEvent, dispatcher=None) -> None:
    memories = extract_memories(
        event.user_text or "",
        language=event.language or "",
        source="conversation",
    )
    if not memories:
        return
    (dispatcher or get_dispatcher()).publish(
        MemoryUnderstoodEvent(conversation=event, memories=memories))
    log.info("MEMORY_UNDERSTOOD count=%d text=%r", len(memories), (event.user_text or "")[:80])


def register(dispatcher=None) -> None:
    bus = dispatcher or get_dispatcher()
    bus.subscribe(
        ConversationFinishedEvent, lambda event: handle(event, dispatcher=bus),
        priority=Priority.HIGH, name="memory_understanding")
