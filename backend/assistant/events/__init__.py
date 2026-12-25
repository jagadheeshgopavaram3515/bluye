"""Background-intelligence event bus (Bluye V2).

Everything here runs AFTER a conversation turn has already been streamed to the
user — it must never touch or slow the conversation pipeline. The public surface
is intentionally tiny:

    from assistant.events import publish_conversation_finished
    publish_conversation_finished(user_text=..., assistant_reply=..., ...)

``publish_*`` is a non-blocking fire-and-forget enqueue (microseconds, never
raises into the caller). Background workers consume events on a single idle-
blocking daemon thread, each isolated so one crash never affects the turn,
another worker, or the assistant.
"""
from __future__ import annotations

from assistant.events.dispatcher import EventDispatcher, Priority, get_dispatcher
from assistant.events.events import ConversationFinishedEvent, MemoryUnderstoodEvent
from assistant.events.bootstrap import start_background_intelligence

__all__ = [
    "ConversationFinishedEvent",
    "MemoryUnderstoodEvent",
    "EventDispatcher",
    "Priority",
    "get_dispatcher",
    "start_background_intelligence",
    "publish_conversation_finished",
]


def publish_conversation_finished(**fields) -> None:
    """Publish a ConversationFinishedEvent. Safe to call from the hot path.

    Never raises: any failure in constructing/enqueuing the event is swallowed so
    the conversation turn can NEVER be affected by background wiring.
    """
    try:
        get_dispatcher().publish(ConversationFinishedEvent(**fields))
    except Exception:  # noqa: BLE001 — the turn must never see a background error
        pass
