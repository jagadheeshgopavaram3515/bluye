"""
Navigation — PLACEHOLDER.

Planned role: turn-by-turn navigation with Bluye commentary. The Android app
owns the Google Maps SDK; this module relays destinations/route state between the
voice layer and the phone, and feeds spoken guidance into the TTS queue.

Exposed to the LLM as tools (navigate_home / navigate_to) via assistant.tools.
Not implemented yet.
"""
from __future__ import annotations


class Navigator:
    """TODO: start/stop navigation and stream guidance to TTS."""

    def navigate_to(self, destination: str) -> dict:
        raise NotImplementedError("Navigation not implemented yet.")
