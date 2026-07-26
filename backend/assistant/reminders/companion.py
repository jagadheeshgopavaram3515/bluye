"""Companion Reminder Worker (Bluye V2).

Watches learned routines and, when it's about time to leave, speaks ONE natural
nudge through the existing TTS path (SpeechBridge -> navigation_guidance). There
is deliberately NO external notification system of any kind: it only ever speaks,
and only while Bluye is running AND a frontend is connected. If nothing is
connected, it does nothing — it never wakes anything.

Behaviour (per spec):
  * Fully asynchronous background loop; never blocks STT/LLM/TTS/RAG/navigation or
    the conversation. Zero conversation latency.
  * Never interrupts: SpeechBridge waits for an idle moment, so a due reminder is
    effectively queued behind an ongoing turn and spoken once it ends.
  * Speaks each routine at most once per day; the "spoken" flag is keyed by date,
    so it resets automatically at midnight.
  * reminder time = routine time − travel time − buffer. Travel time is computed
    (best-effort, cached per day) from the current GPS to the routine's saved
    place; if unavailable it falls back to a configured default.
  * No busy-waiting, no polling storms, no extra LLM calls.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

from assistant import config
from assistant.core.log import get
from assistant.memory import routines as routine_store

log = get("reminders")

# datetime.weekday(): Monday=0 .. Sunday=6
_WEEKDAY = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]

# Which routine activities have a saved place we can route to for travel time.
_ACT_TO_SLOT = {
    "gym": "gym", "office": "office", "work": "office", "workplace": "office",
    "home": "home", "cafe": "favourite_cafe", "favourite cafe": "favourite_cafe",
}

_spoken: dict[str, str] = {}                     # routine_key -> "YYYY-MM-DD"
_travel_cache: dict[str, tuple[str, float]] = {}  # routine_key -> (date, minutes)


# ---- pure helpers (unit-testable) -------------------------------------------
def _today_str(now: datetime) -> str:
    return now.strftime("%Y-%m-%d")


def _routine_dt(now: datetime, time24: str) -> datetime | None:
    try:
        hh, mm = (int(x) for x in str(time24).split(":"))
    except Exception:
        return None
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        return None
    return now.replace(hour=hh, minute=mm, second=0, microsecond=0)


def slot_for_activity(activity: str) -> str | None:
    return _ACT_TO_SLOT.get((activity or "").strip().lower())


def should_fire(now: datetime, routine: dict, travel_min: float) -> float | None:
    """Return minutes-until-leave if the reminder is due right now, else None.

    Pure: given the clock, a routine, and a travel estimate, decide whether we're
    inside the [reminder_time, reminder_time + window] firing window on a day the
    routine runs. Does NOT consider the once-per-day flag (caller owns that).
    """
    if not routine.get("active", True):
        return None
    days = routine.get("days") or _WEEKDAY
    if _WEEKDAY[now.weekday()] not in days:
        return None
    rt = _routine_dt(now, routine.get("time24", ""))
    if rt is None:
        return None
    leave_dt = rt - timedelta(minutes=travel_min)
    reminder_dt = leave_dt - timedelta(minutes=config.REMINDER_BUFFER_MIN)
    if now < reminder_dt:
        return None  # not time yet
    if (now - reminder_dt).total_seconds() / 60.0 > config.REMINDER_WINDOW_MIN:
        return None  # missed the window
    return max(0.0, (leave_dt - now).total_seconds() / 60.0)


def reminder_text(activity: str, time_display: str, mins_to_leave: float) -> str:
    act = activity or "your outing"
    when = f" to reach by {time_display}" if time_display else ""
    m = int(round(mins_to_leave))
    if m >= 2:
        return f"Hey — heads up, you'll want to leave for {act} in about {m} minutes{when}."
    return f"Hey — it's about time to head out for {act}{when}."


# ---- travel time (best-effort, cached; blocking -> run in a thread) ---------
def _travel_minutes(key: str, activity: str, now: datetime) -> float:
    cached = _travel_cache.get(key)
    if cached and cached[0] == _today_str(now):
        return cached[1]
    minutes = config.REMINDER_DEFAULT_TRAVEL_MIN
    try:
        from api.mobile_gps import mobile_gps
        from navigation import personal_places, route_engine
        from navigation.navigation_state import Geocoded
        slot = slot_for_activity(activity)
        gps = mobile_gps.snapshot()
        place = personal_places.get(slot) if slot else None
        if place and gps.get("connected") and gps.get("latitude") is not None:
            result = route_engine.route(
                float(gps["latitude"]), float(gps["longitude"]),
                Geocoded(float(place["latitude"]), float(place["longitude"]),
                         place.get("name", slot)),
                place.get("name", slot))
            if result is not None:
                minutes = max(0.0, result.duration / 60.0)
    except Exception as exc:  # noqa: BLE001 — travel is best-effort
        log.info("reminder travel calc failed (%s) — using default", exc)
    _travel_cache[key] = (_today_str(now), minutes)
    return minutes


# ---- the loop ---------------------------------------------------------------
async def _deliver(text: str, key: str, day: str) -> None:
    from api.speech_bridge import speech_bridge
    try:
        ok = await asyncio.wait_for(speech_bridge.speak(text), timeout=300)
        if not ok and _spoken.get(key) == day:
            _spoken.pop(key, None)  # nothing connected — allow a later retry
    except Exception as exc:  # noqa: BLE001
        log.info("reminder delivery failed: %s", exc)
        if _spoken.get(key) == day:
            _spoken.pop(key, None)


async def _check_due() -> None:
    from api.speech_bridge import speech_bridge
    if not speech_bridge.is_active():
        return  # Bluye "off" for the rider / no frontend open -> do nothing
    now = datetime.now()
    today = _today_str(now)
    for key, r in routine_store.get_all().items():
        rt = _routine_dt(now, r.get("time24", ""))
        if rt is None:
            continue
        lead_min = (rt - now).total_seconds() / 60.0
        # Skip work outside the window: too far ahead, or well past.
        if lead_min > config.REMINDER_MAX_LEAD_MIN or lead_min < -config.REMINDER_WINDOW_MIN:
            continue
        if _spoken.get(key) == today:
            continue
        travel = await asyncio.to_thread(_travel_minutes, key, r.get("activity", ""), now)
        mins_to_leave = should_fire(now, r, travel)
        if mins_to_leave is None:
            continue
        text = reminder_text(r.get("activity", ""), r.get("time", ""), mins_to_leave)
        _spoken[key] = today  # mark BEFORE delivering so it never repeats mid-wait
        log.info("REMINDER due activity=%r time=%s travel=%.0fm leave_in=%.0fm -> %r",
                 r.get("activity"), r.get("time24"), travel, mins_to_leave, text)
        asyncio.create_task(_deliver(text, key, today))


async def run_reminder_loop() -> None:
    """Start the companion reminder loop. Safe to launch at app startup."""
    if not config.REMINDER_ENABLED:
        log.info("companion reminder worker disabled")
        return
    log.info("companion reminder worker online (interval=%ss)",
             config.REMINDER_CHECK_INTERVAL_S)
    while True:
        await asyncio.sleep(config.REMINDER_CHECK_INTERVAL_S)
        try:
            await _check_due()
        except Exception as exc:  # noqa: BLE001 — loop must survive anything
            log.warning("reminder check error: %s", exc)
