"""
DashboardState — single source of truth for the avatar dashboard (ADDITIVE).

This is a passive observer surface. The frozen voice engine (STT / TTS / Gemini /
memory / pipeline) is NOT modified. State transitions are PUBLISHED from the
additive API layer (api/websocket.py /ws/chat) as the conversation happens — no
timestamps, no log parsing, no transcript scraping.

Fields:
  state          idle | listening | thinking | speaking
  emotion        idle-default | listening | thinking | Talking | laughing | ...
  mode           normal | beast | beast_activation | beast_deactivation
  reply          latest assistant reply (== assistant_text)
  user_text      latest user transcript
  assistant_text latest assistant reply (voice banner source)
  nav_active     show navigation panel only when true
  music_active   music playing

Consumers:
  GET /api/dashboard/state   → snapshot (reconnect recovery)
  WS  /ws/dashboard          → pushed the snapshot on every change (real time)
"""
from __future__ import annotations

import asyncio
import re
import threading
import time
from typing import Any

from api import bridge
from api import trace
from bluye.navigation import IDLE_NAVIGATION

_GREETING_RE = re.compile(r"^\s*(hey|hi|hello|welcome back|there you are|good to see)\b", re.I)


class DashboardState:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._revision = int(time.time() * 1000)
        self._data: dict[str, Any] = {
            "state": "idle",
            "emotion": "idle-default",
            "mode": "normal",
            "turn_id": None,
            "state_revision": self._revision,
            "reply": "",
            "user_text": "",
            "assistant_text": "",
            "nav_active": False,
            "navigation": dict(IDLE_NAVIGATION),
            "music_active": False,
        }
        self._subs: set["asyncio.Queue[dict]"] = set()
        self._owners: dict[str, str] = {}  # turn_id -> websocket owner id
        self._playback_heartbeat: dict[str, float] = {}
        self._turn_started_at: dict[str, float] = {}

    def snapshot(self) -> dict:
        with self._lock:
            snap = dict(self._data)
            snap["navigation"] = dict(self._data["navigation"])
            return snap

    def set(self, **kw: Any) -> dict:
        """Update non-lifecycle fields and push a snapshot to subscribers."""
        with self._lock:
            for k, v in kw.items():
                if k not in {"state", "emotion", "turn_id", "state_revision"} and v is not None:
                    self._data[k] = v
            self._revision += 1
            self._data["state_revision"] = self._revision
            snap = dict(self._data)
            snap["navigation"] = dict(self._data["navigation"])
        self._publish(snap)
        return snap

    def _publish(self, snap: dict) -> None:
        for q in list(self._subs):
            try:
                q.put_nowait(snap)
            except Exception:
                pass  # full/closed queue → drop; client gets the next update

    def begin_turn(self, turn_id: str, owner_id: str, **kw: Any) -> dict | None:
        """Claim the dashboard for a new idle -> listening interaction."""
        if not turn_id:
            return None
        with self._lock:
            current = self._data.get("turn_id")
            state = self._data["state"]
            if current == turn_id:
                return dict(self._data)  # duplicate onset is idempotent
            if current is not None or state != "idle":
                return None
            self._owners[turn_id] = owner_id
            self._turn_started_at[turn_id] = time.monotonic()
            self._data.update({
                "turn_id": turn_id,
                "state": "listening",
                "emotion": "listening",
                **{k: v for k, v in kw.items() if v is not None},
            })
            self._revision += 1
            self._data["state_revision"] = self._revision
            snap = dict(self._data)
        self._publish(snap)
        return snap

    def transition(self, turn_id: str, state: str, emotion: str, **kw: Any) -> dict | None:
        """Apply a state change only when ``turn_id`` still owns the UI."""
        allowed = {
            "listening": {"listening", "thinking", "idle"},
            "thinking": {"thinking", "speaking", "idle"},
            "speaking": {"speaking", "idle"},
            "idle": {"idle"},
        }
        with self._lock:
            if not turn_id or self._data.get("turn_id") != turn_id:
                return None
            previous = self._data["state"]
            if state not in allowed.get(previous, set()):
                return None
            self._data.update({
                "state": state,
                "emotion": emotion,
                **{k: v for k, v in kw.items() if v is not None},
            })
            if state == "speaking":
                self._playback_heartbeat[turn_id] = time.monotonic()
            if state == "idle":
                self._data["turn_id"] = None
                self._owners.pop(turn_id, None)
                self._playback_heartbeat.pop(turn_id, None)
                self._turn_started_at.pop(turn_id, None)
            self._revision += 1
            self._data["state_revision"] = self._revision
            snap = dict(self._data)
        self._publish(snap)
        return snap

    def playback_heartbeat(self, turn_id: str) -> bool:
        with self._lock:
            if self._data.get("turn_id") != turn_id or self._data["state"] != "speaking":
                return False
            self._playback_heartbeat[turn_id] = time.monotonic()
            return True

    def owner_disconnected(self, owner_id: str) -> None:
        """Recover only the turn owned by the socket that actually disconnected."""
        with self._lock:
            turn_id = self._data.get("turn_id")
            if not turn_id or self._owners.get(turn_id) != owner_id:
                return
        self.transition(turn_id, "idle", "idle-default")

    def release_nav_turn(self, reason: str) -> str | None:
        """Release a stuck NAV-* turn without touching normal conversation turns."""
        with self._lock:
            turn_id = self._data.get("turn_id")
            if not isinstance(turn_id, str) or not turn_id.startswith("NAV-"):
                return None
        if self.transition(turn_id, "idle", "idle-default") is None:
            return None
        trace.log("NAV RELEASE", turn_id, reason=reason)
        return turn_id

    async def run_watchdog(self, interval: float = 3.0) -> None:
        """Recover playback only when its heartbeat has actually stopped."""
        # Listening and thinking are never time-reset: STT/LLM/TTS generation can
        # legitimately take tens of seconds. Only playback with a missing client
        # heartbeat is recoverable by time; socket disconnects recover immediately.
        playback_timeout = 15.0
        nav_thinking_timeout = 6.0
        while True:
            await asyncio.sleep(interval)
            with self._lock:
                st = self._data["state"]
                turn_id = self._data.get("turn_id")
                heartbeat = self._playback_heartbeat.get(turn_id or "", 0.0)
                started_at = self._turn_started_at.get(turn_id or "", 0.0)
                nav_status = self._data.get("navigation", {}).get("status")
            if not isinstance(turn_id, str) or not turn_id.startswith("NAV-"):
                if st == "speaking" and turn_id and heartbeat and time.monotonic() - heartbeat > playback_timeout:
                    self.transition(turn_id, "idle", "idle-default")
                continue
            now = time.monotonic()
            if st == "speaking" and heartbeat and now - heartbeat > playback_timeout:
                released = self.release_nav_turn("playback_timeout")
                if released:
                    trace.log("NAV TIMEOUT RELEASE", released, state=st)
                continue
            if st == "thinking" and started_at and now - started_at > nav_thinking_timeout:
                released = self.release_nav_turn("thinking_timeout")
                if released:
                    trace.log("NAV TIMEOUT RELEASE", released, state=st)
                continue
            if nav_status == "arrived":
                released = self.release_nav_turn("arrived")
                if released:
                    trace.log("NAV TIMEOUT RELEASE", released, state=st, navigation_status=nav_status)

    def subscribe(self) -> "asyncio.Queue[dict]":
        q: "asyncio.Queue[dict]" = asyncio.Queue(maxsize=32)
        self._subs.add(q)
        return q

    def unsubscribe(self, q: "asyncio.Queue[dict]") -> None:
        self._subs.discard(q)


# Process-wide singleton.
dashboard = DashboardState()


# ---- emotion mapping (reply → dashboard video emotion while SPEAKING) --------
# The conversation brain's emotion (bridge.derive_emotion, 8-value set) is mapped
# to the dashboard's avatar video vocabulary. Generic talking → "Talking" (the
# frontend rotates Talking/Talking2/Talking3 so it never freezes on one clip).
#   playful (joke/tease/funny) → laughing.mp4   (LAUGH)
#   thinking (question/wonder)  → curious.mp4    (CURIOUS)
#   angry → anger, sad → sad, goodbye → goodbye
#   happy/neutral/listening     → Talking pool   (rotates Talking/2/3)
_SPEAK_MAP = {
    "playful": "laughing",
    "thinking": "curious",
    "angry": "anger",
    "sad": "sad",
    "goodbye": "goodbye",
    "happy": "Talking",
    "neutral": "Talking",
    "listening": "Talking",
}


def speaking_emotion(user_text: str, reply: str) -> str:
    blob = f"{user_text} {reply}".lower()
    if any(w in blob for w in ("haha", "hehe", "lol", "lmao", "😂", "🤣", "funny", "laugh")):
        return "laughing"
    # A short greeting / positive-acknowledgement reply ("Hey…", "Welcome back…",
    # "There you are") → the warm approach clip (comming close happily), once.
    if _GREETING_RE.search(reply or "") and len(reply.split()) <= 14:
        return "comming close happily"
    base = bridge.derive_emotion(user_text, reply)
    return _SPEAK_MAP.get(base, "Talking")
