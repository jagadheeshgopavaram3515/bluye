"""
Mobile GPS bridge (ADDITIVE — the voice engine and dashboard are untouched).

The Android app is the GPS *provider*: it streams live location frames over the
`/ws/mobile` WebSocket. The Raspberry Pi is the navigation *brain* — this module
only RECEIVES and STORES the latest fix and EXPOSES it. There is deliberately NO
routing, no map rendering, no OpenRouteService call, and no dashboard change here.

Wire-in (see api/fastapi_app.py):
  * WS  /ws/mobile            accepts {"type":"gps_update", latitude, longitude,
                              speed, heading, accuracy, timestamp}
  * GET /api/mobile/location  returns the latest fix + a `connected` flag that
                              goes False when no update has arrived for 10s.

State is guarded by a threading.Lock (the manager is a process-wide singleton),
mirroring DashboardState so it is safe under the async server + worker threads.
"""
from __future__ import annotations

import asyncio
import threading
import time
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect

from api import trace
from api.phone_bridge import phone_bridge
from api.speech_bridge import speech_bridge
from assistant import config
from assistant.core.log import get

log = get("mobile_gps")


def _handle_phone_event(msg: dict) -> None:
    """A phone-originated event (e.g. an incoming call). Speak it, fire-and-forget,
    so the GPS receive loop is never blocked. SpeechBridge waits for an idle moment,
    so this never interrupts an ongoing conversation."""
    event = msg.get("event")
    if event == "incoming_call":
        who = (msg.get("name") or msg.get("number") or "Someone").strip()
        try:
            asyncio.get_event_loop().create_task(speech_bridge.speak(f"{who} is calling."))
        except RuntimeError:
            pass
    elif event == "call_ended":
        pass  # reserved for future spoken confirmations

# A fix older than this (no fresh frame received) is reported as disconnected.
# Configurable via MOBILE_GPS_TIMEOUT_SECONDS; generous by default so a stationary
# phone (which only heartbeats every ~5s) is never falsely marked disconnected.
STALE_TIMEOUT_S = config.MOBILE_GPS_TIMEOUT_SECONDS


def _as_float(value: Any) -> float | None:
    """Coerce an incoming JSON value to float, tolerating null/garbage."""
    if value is None:
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if result == result else None  # drop NaN


class MobileGpsManager:
    """Thread-safe holder for the latest phone GPS fix."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._latitude: float | None = None
        self._longitude: float | None = None
        self._speed: float | None = None
        self._heading: float | None = None
        self._accuracy: float | None = None
        self._last_update: float | None = None  # server receive epoch seconds
        self._last_monotonic: float | None = None  # for robust staleness check
        self._was_connected = False  # for logging the connected->timeout edge once

    def update(
        self,
        latitude: float | None,
        longitude: float | None,
        speed: float | None = None,
        heading: float | None = None,
        accuracy: float | None = None,
    ) -> bool:
        """Record a fix. Requires a valid lat/lon; other fields are optional.

        Returns True if the frame was accepted, False if lat/lon were missing.
        """
        if latitude is None or longitude is None:
            return False
        with self._lock:
            self._latitude = latitude
            self._longitude = longitude
            self._speed = speed
            self._heading = heading
            self._accuracy = accuracy
            self._last_update = time.time()
            self._last_monotonic = time.monotonic()
            self._was_connected = True
        log.info("GPS_UPDATE_RECEIVED")
        return True

    def is_connected(self) -> bool:
        with self._lock:
            return self._is_connected_locked()

    def _is_connected_locked(self) -> bool:
        connected = (
            self._last_monotonic is not None
            and (time.monotonic() - self._last_monotonic) <= STALE_TIMEOUT_S
        )
        # Log the falling edge exactly once: a live stream that just went stale.
        if self._was_connected and not connected:
            age = (
                time.monotonic() - self._last_monotonic
                if self._last_monotonic is not None else None
            )
            log.warning("GPS_TIMEOUT age_s=%.1f threshold_s=%.1f",
                        age if age is not None else -1, STALE_TIMEOUT_S)
        self._was_connected = connected
        return connected

    def snapshot(self) -> dict:
        """Latest fix in the shape GET /api/mobile/location returns."""
        with self._lock:
            connected = self._is_connected_locked()
            return {
                "connected": connected,
                "latitude": self._latitude,
                "longitude": self._longitude,
                "speed": self._speed,
                "heading": self._heading,
                "accuracy": self._accuracy,
                "last_update": self._last_update,
            }


# Process-wide singleton.
mobile_gps = MobileGpsManager()


async def ws_mobile(websocket: WebSocket) -> None:
    """Receive live GPS frames from the phone. The phone only sends; the server
    stores the latest fix and never pushes anything back (a bad frame is skipped,
    never fatal to the socket)."""
    await websocket.accept()
    client = getattr(websocket, "client", None)
    cid = f"{getattr(client, 'host', '?')}:{getattr(client, 'port', '?')}"
    trace.log("MOBILE GPS CONNECTED", None, client=cid)
    # The same socket now also carries Pi->phone commands and phone->Pi results
    # (PhoneCommandBridge). GPS is unchanged; this is purely additive.
    phone_bridge.register(websocket)
    try:
        while True:
            msg = await websocket.receive_json()
            if not isinstance(msg, dict):
                continue
            mtype = msg.get("type")
            if mtype == "ping":
                # Optional keepalive support; harmless if the client never pings.
                await websocket.send_json({"type": "pong"})
                continue
            if mtype == "command_result":
                # Reply to a Pi->phone command; resolve the waiting Future.
                phone_bridge.resolve(msg.get("cmd_id", ""), msg)
                continue
            if mtype == "phone_event":
                # Phone-originated event (incoming call, etc.) — Bluye speaks it.
                _handle_phone_event(msg)
                continue
            if mtype != "gps_update":
                continue  # ignore anything that isn't a GPS frame
            mobile_gps.update(
                latitude=_as_float(msg.get("latitude")),
                longitude=_as_float(msg.get("longitude")),
                speed=_as_float(msg.get("speed")),
                heading=_as_float(msg.get("heading")),
                accuracy=_as_float(msg.get("accuracy")),
            )
    except WebSocketDisconnect:
        pass
    except Exception as exc:  # never let one bad frame crash the endpoint
        trace.failure("MOBILE_GPS", exc, None)
    finally:
        phone_bridge.unregister(websocket)
        trace.log("MOBILE GPS DISCONNECTED", None, client=cid)
