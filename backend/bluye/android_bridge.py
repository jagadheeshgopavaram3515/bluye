"""
Android Backend bridge — PLACEHOLDER.

Planned role: the Pi-side counterpart of the Flutter Android app. Over a
WebSocket it receives helmet-mic audio/text and call/music events from the phone,
and sends Bluye's replies + actions (accept/reject call, play music, navigate)
back. Call-management intents (CALL_ACCEPT / CALL_REJECT / CALL_REPLY_LATER) are
inferred by the existing LLM and dispatched here.

Not implemented yet. Sits on top of api/websocket.py and the existing Bus.
"""
from __future__ import annotations


class AndroidBridge:
    """TODO: relay audio/calls/music between the phone and the Bus."""

    async def handle(self, message: dict):
        raise NotImplementedError("Android bridge not implemented yet.")
