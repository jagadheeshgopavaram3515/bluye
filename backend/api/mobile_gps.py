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

import threading
import time
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect

from api import trace

# A fix older than this (no fresh frame received) is reported as disconnected.
STALE_TIMEOUT_S = 10.0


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
        return True

    def is_connected(self) -> bool:
        with self._lock:
            return self._is_connected_locked()

    def _is_connected_locked(self) -> bool:
        if self._last_monotonic is None:
            return False
        return (time.monotonic() - self._last_monotonic) <= STALE_TIMEOUT_S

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
        trace.log("MOBILE GPS DISCONNECTED", None, client=cid)
