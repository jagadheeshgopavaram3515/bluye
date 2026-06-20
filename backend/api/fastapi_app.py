"""
FastAPI app — PLACEHOLDER (Bluye Pi backend).

Planned role (per the Bluye design doc):
  * REST + WebSocket server on the Raspberry Pi.
  * Bridges the Android app (voice relay, music, calls) and the display UI.
  * Exposes /health (reuses assistant.core.health), /telemetry, /state.

Not implemented yet. The voice assistant runs via assistant.core.pipeline; this
HTTP surface is additive and will sit IN FRONT of the same Bus.
"""
from __future__ import annotations


def create_app():
    """Return a configured FastAPI instance. TODO: implement in the Pi phase."""
    raise NotImplementedError(
        "FastAPI surface not implemented yet — placeholder for Bluye Pi backend.")
