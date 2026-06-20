"""
Dragon Emotion Engine — PLACEHOLDER.

Planned role: map Bluye's conversational/ride state to one of the dragon avatar
expressions (idle, listening, thinking, happy, alert, sleep, excited) and emit
the transitions to the display over the WebSocket.

The base already exposes the raw signals this will consume:
  * assistant.core.emotion.EmotionEngine  (mood from text)
  * Bus.state.emotion / Bus.state.speaking / mode
  * (future) bike telemetry (speed/fuel) for 'alert'/'excited'

Not implemented yet.
"""
from __future__ import annotations

AVATAR_STATES = ("idle", "listening", "thinking", "happy", "alert", "sleep", "excited")


class DragonEmotionEngine:
    """TODO: derive avatar state from mood + ride context and publish it."""

    def state_for(self, *, speaking: bool, mood: str, telemetry: dict | None = None) -> str:
        raise NotImplementedError("Dragon Emotion Engine not implemented yet.")
