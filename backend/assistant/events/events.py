"""Event payloads for the background-intelligence bus.

Events are immutable snapshots of what happened in a turn, captured at the hook
point AFTER the reply was sent. Workers read from them; they never mutate them.
Keep these dataclasses cheap to construct — they are built on the hot path.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ConversationFinishedEvent:
    """One completed conversation turn, published once the reply is on its way.

    Carries everything a background worker could need so no worker has to reach
    back into the live pipeline:
      - ``user_text``       what the rider said (already STT'd, stripped)
      - ``assistant_reply`` what Bluye replied
      - ``turn_id``         trace id for the turn
      - ``timestamp``       wall-clock epoch seconds at hook time
      - ``gps``             mobile_gps.snapshot() dict (or None) — for place saves
      - ``language``        detected reply language (en|hi|te)
      - ``speaker_role``    "primary" | "guest"
    """

    user_text: str
    assistant_reply: str = ""
    turn_id: str | None = None
    timestamp: float = 0.0
    gps: dict | None = None
    language: str = ""
    speaker_role: str = "primary"
    meta: dict = field(default_factory=dict)
