"""PhoneCommandBridge — send lightweight JSON commands to the Android companion.

The Raspberry Pi stays the brain: it detects intent and sends a command; the phone
just executes an Android API and replies. This reuses the EXISTING /ws/mobile
socket (no new networking) — it simply makes that channel bidirectional:

    Pi  -> phone : {"type":"command","cmd_id":"c7","action":"battery.status"}
    phone -> Pi  : {"type":"command_result","cmd_id":"c7","status":"success","battery":64}

The phone connection registers itself here (mirroring SpeechBridge). A command
creates a correlation Future keyed by cmd_id; the /ws/mobile receive loop resolves
it when the matching ``command_result`` arrives. Everything runs on the server
event loop, so Futures resolve cleanly.

If no phone is connected, ``send_command`` returns ``{"status":"not_connected"}``
immediately — it never blocks or raises into a conversation turn.
"""
from __future__ import annotations

import asyncio
import itertools
import threading

from assistant.core.log import get

log = get("phone")


class PhoneCommandBridge:
    def __init__(self) -> None:
        self._ws = None                      # the live mobile WebSocket (or None)
        self._send_lock = asyncio.Lock()     # serialize sends on the one socket
        self._pending: dict[str, asyncio.Future] = {}
        self._ids = itertools.count(1)
        self._lock = threading.Lock()

    # ---- connection lifecycle (called from ws_mobile) -----------------------
    def register(self, websocket) -> None:
        with self._lock:
            self._ws = websocket
        log.info("phone command bridge: phone connected")

    def unregister(self, websocket) -> None:
        with self._lock:
            if self._ws is websocket:
                self._ws = None
        # Fail any in-flight commands so callers don't hang on a dead socket.
        for cid, fut in list(self._pending.items()):
            if not fut.done():
                fut.set_result({"status": "not_connected"})
            self._pending.pop(cid, None)
        log.info("phone command bridge: phone disconnected")

    def is_active(self) -> bool:
        with self._lock:
            return self._ws is not None

    # ---- response correlation (called from ws_mobile receive loop) ----------
    def resolve(self, cmd_id: str, result: dict) -> None:
        fut = self._pending.get(str(cmd_id))
        if fut is not None and not fut.done():
            fut.set_result(result)

    # ---- send (called from a voice turn / background) -----------------------
    async def send_command(self, action: str, params: dict | None = None,
                           *, timeout: float = 6.0) -> dict:
        """Send one command and await the phone's structured result.

        Returns the phone's result dict, or a synthetic status when the phone is
        absent / slow: not_connected | timeout. Never raises.
        """
        with self._lock:
            ws = self._ws
        if ws is None:
            return {"status": "not_connected"}
        cmd_id = f"c{next(self._ids)}"
        loop = asyncio.get_event_loop()
        fut: asyncio.Future = loop.create_future()
        self._pending[cmd_id] = fut
        payload = {"type": "command", "cmd_id": cmd_id, "action": action}
        if params:
            payload.update(params)
        try:
            async with self._send_lock:
                await ws.send_json(payload)
            log.info("phone command sent: %s %s", action, params or "")
            result = await asyncio.wait_for(fut, timeout)
            return result if isinstance(result, dict) else {"status": "error"}
        except asyncio.TimeoutError:
            return {"status": "timeout"}
        except Exception as exc:  # noqa: BLE001 — never propagate into the turn
            log.warning("phone command %s failed: %s", action, exc)
            return {"status": "error"}
        finally:
            self._pending.pop(cmd_id, None)


phone_bridge = PhoneCommandBridge()
