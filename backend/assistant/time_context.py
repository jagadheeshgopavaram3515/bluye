"""Fast, local clock helpers shared by spoken-time paths."""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from assistant import config


def now() -> datetime:
    try:
        return datetime.now(ZoneInfo(config.ASSISTANT_TIMEZONE))
    except ZoneInfoNotFoundError:
        # IST has no daylight-saving transitions, so this fallback remains exact.
        from datetime import timedelta, timezone
        return datetime.now(timezone(timedelta(hours=5, minutes=30), name="IST"))
