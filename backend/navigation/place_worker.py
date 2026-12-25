"""Place Worker — background extraction of personal places from conversation.

Runs on the event bus AFTER a turn is already spoken, so it adds ZERO latency to
the conversation. When the rider says things like:

    "this is my home"            -> save current GPS as Home
    "save this as my office"     -> save current GPS as Office
    "this is my new gym"         -> overwrite Gym with current GPS
    "forget my home"             -> delete Home

it writes to ``personal_places`` (the same store navigation reads for "take me
home"), so the update is picked up automatically on the next navigation with no
extra sync step.

Extraction is DELIBERATELY deterministic (regex, no LLM call): most turns match
nothing and cost a couple of string checks — cheap and quota-free on a Pi, and it
never fires an API request. Only an explicit place declaration does any work, and
even then it is a single small JSON write.
"""
from __future__ import annotations

import re

from assistant.core.log import get
from assistant.events.dispatcher import Priority, get_dispatcher
from assistant import config
from assistant.events.events import ConversationFinishedEvent, MemoryUnderstoodEvent
from navigation import personal_places

log = get("events.place")

# A save verb / "this is …" framing must be present so plain mentions of "home"
# in casual chat ("I'm going home") never overwrite a saved place.
_SAVE_CUE = re.compile(
    r"\b(?:this is|here'?s|here is|save (?:this|here|it) as|make this|mark this as|"
    r"set (?:this|here|it) as|remember this as|store this as|"
    r"call this|this location is)\b",
    re.I,
)
_DELETE_CUE = re.compile(r"\b(?:forget|delete|remove|clear|erase|unset)\b", re.I)

# The slot the rider named, with a possessive "my" so we only act on the rider's
# own places. "new" is allowed ("my new home") and ignored — the slot is unique.
_MY_SLOT = re.compile(
    r"\bmy\s+(?:new\s+|current\s+)?"
    r"(home|house|office|workplace|work|gym|fitness\s+cent(?:re|er)|"
    r"(?:favou?rite\s+|usual\s+|regular\s+)?caf[eé]|(?:favou?rite\s+|usual\s+|regular\s+)?cafe)\b",
    re.I,
)

# Map the spoken slot word to a canonical personal-place slot.
_WORD_TO_SLOT = [
    (re.compile(r"^(?:home|house)$", re.I), "home"),
    (re.compile(r"^(?:office|workplace|work)$", re.I), "office"),
    (re.compile(r"^(?:gym|fitness)", re.I), "gym"),
    (re.compile(r"caf", re.I), "favourite_cafe"),
]


def _slot_from_word(word: str) -> str | None:
    w = (word or "").strip().lower()
    for pattern, slot in _WORD_TO_SLOT:
        if pattern.search(w):
            return slot
    return None


def extract_place_command(text: str) -> dict | None:
    """Return {op: 'set'|'delete', slot: str} for a place declaration, else None.

    Pure function (no I/O) so it is trivially unit-testable and safe to call on
    every turn. Returns None for the overwhelming majority of turns.
    """
    if not text:
        return None
    slot_match = _MY_SLOT.search(text)
    if not slot_match:
        return None
    slot = _slot_from_word(slot_match.group(1))
    if not slot:
        return None
    if _DELETE_CUE.search(text):
        return {"op": "delete", "slot": slot}
    if _SAVE_CUE.search(text):
        return {"op": "set", "slot": slot}
    return None


def _pretty(slot: str) -> str:
    return slot.replace("_", " ").title()


def handle(event: ConversationFinishedEvent) -> None:
    """Event handler: detect and apply a personal-place command. Isolated by the
    dispatcher, so any failure here can never affect the turn or other workers."""
    cmd = extract_place_command(event.user_text or "")
    if not cmd:
        return

    slot = cmd["slot"]
    if cmd["op"] == "delete":
        removed = personal_places.delete(slot)
        log.info("PLACE_WORKER delete slot=%s removed=%s text=%r",
                 slot, removed, (event.user_text or "")[:80])
        return

    # op == "set" — needs the rider's current location.
    gps = event.gps or {}
    lat, lon = gps.get("latitude"), gps.get("longitude")
    if not gps.get("connected") or lat is None or lon is None:
        log.info("PLACE_WORKER set slot=%s SKIPPED — no GPS fix (text=%r)",
                 slot, (event.user_text or "")[:80])
        return

    record = personal_places.set_place(
        slot, _pretty(slot), float(lat), float(lon), source="conversation")
    log.info("PLACE_WORKER set slot=%s -> (%.6f, %.6f) from %r",
             slot, record["latitude"], record["longitude"], (event.user_text or "")[:80])


def handle_understood(event: MemoryUnderstoodEvent) -> None:
    """Apply canonical personal-place objects from the understanding layer."""
    for memory in event.memories:
        if memory.type != "personal_place":
            continue
        if memory.confidence < config.MEMORY_PLACE_CONFIDENCE_THRESHOLD:
            log.info("PLACE_WORKER ignored low-confidence memory id=%s confidence=%.2f",
                     memory.id, memory.confidence)
            continue
        payload = memory.payload or {}
        slot = payload.get("slot")
        action = payload.get("action") or "set"
        if not slot:
            continue
        if action in {"delete", "deactivate", "archive"}:
            removed = personal_places.delete(slot)
            log.info("PLACE_WORKER canonical delete slot=%s removed=%s", slot, removed)
            continue

        gps = event.conversation.gps or {}
        lat, lon = gps.get("latitude"), gps.get("longitude")
        if not gps.get("connected") or lat is None or lon is None:
            log.info("PLACE_WORKER canonical set slot=%s SKIPPED - no GPS fix", slot)
            continue
        record = personal_places.set_place(
            slot, _pretty(slot), float(lat), float(lon),
            source=f"canonical:{memory.language or 'unknown'}")
        log.info("PLACE_WORKER canonical set slot=%s -> (%.6f, %.6f)",
                 slot, record["latitude"], record["longitude"])


def register(dispatcher=None) -> None:
    """Subscribe the Place Worker to conversation-finished events."""
    (dispatcher or get_dispatcher()).subscribe(
        MemoryUnderstoodEvent, handle_understood,
        priority=Priority.MEDIUM, name="place_worker")
