"""
WebSocket bridge — PLACEHOLDER (Bluye Pi ↔ display ↔ Android).

Planned role:
  * Bidirectional real-time channel between the Python backend and (a) the
    Chromium dragon-avatar dashboard and (b) the Flutter Android app.
  * Pushes Bus events (status / subtitle / mood / telemetry) at the display's
    frame cadence; receives voice-text relay + control messages.

Not implemented yet. Reuses the existing Bus (assistant.core.events) as the
single source of truth — this is just a transport in front of it.
"""
from __future__ import annotations


async def serve(bus, host: str = "0.0.0.0", port: int = 8765):
    """Start the WebSocket server. TODO: implement in the Pi phase."""
    raise NotImplementedError(
        "WebSocket bridge not implemented yet — placeholder for Bluye.")
