"""SpeechBridge — let background tasks speak through the LIVE conversation path.

Bluye V2's Reminder Worker must NOT create any new notification system. Instead it
speaks exactly like navigation guidance already does: by pushing a
``navigation_guidance`` message to the connected frontend, which plays it through
the existing TTS pipeline and its own speech queue.

The frontend speaker is a closure inside ``ws_chat`` (``send_navigation_guidance``)
that already:
  * WAITS until no conversation turn is active before speaking — so it never
    interrupts the user; if Bluye is mid-turn the reminder is effectively queued
    and spoken once the turn ends;
  * claims a fresh NAV-* turn and reuses the browser /tts playback.

This module is just a tiny registry so a background loop can reach whichever chat
connection is currently live. If nothing is connected (Bluye "off" for the rider,
no dashboard open), speaking is a no-op — we never wake anything.
"""
from __future__ import annotations

import threading
from typing import Awaitable, Callable

from assistant.core.log import get

log = get("speech")

Speaker = Callable[[str], Awaitable[None]]


class SpeechBridge:
    def __init__(self) -> None:
        self._speaker: Speaker | None = None
        self._lock = threading.Lock()

    def register(self, speaker: Speaker) -> None:
        """A chat connection offers its speaker. Most-recent connection wins."""
        with self._lock:
            self._speaker = speaker
        log.info("speech bridge: speaker registered")

    def unregister(self, speaker: Speaker) -> None:
        """Drop the speaker on disconnect (only if it's still the current one)."""
        with self._lock:
            if self._speaker is speaker:
                self._speaker = None
                log.info("speech bridge: speaker unregistered")

    def is_active(self) -> bool:
        """True when a frontend is connected and able to speak."""
        with self._lock:
            return self._speaker is not None

    async def speak(self, text: str) -> bool:
        """Speak ``text`` via the live frontend. Returns False if none connected.

        Delegates to the frontend speaker, which waits for an idle moment before
        speaking — so this never interrupts an ongoing conversation.
        """
        with self._lock:
            speaker = self._speaker
        if speaker is None:
            return False
        await speaker(text)
        return True


speech_bridge = SpeechBridge()
