"""Dates and times as the venues see them.

Bookings are stored with a calendar date in Sarajevo time; Lambda itself runs in UTC.
"""

from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

VENUE_TZ = ZoneInfo("Europe/Sarajevo")


def now() -> datetime:
    return datetime.now(VENUE_TZ)


def today() -> date:
    return now().date()


def has_ended(day: str, start: float, duration_min: int) -> bool:
    """True once a booking on `day` starting at `start` (hours, e.g. 18.5) is over."""
    midnight = datetime.combine(date.fromisoformat(day), time())
    end = midnight + timedelta(hours=start, minutes=duration_min)
    return end <= now().replace(tzinfo=None)


def dated(record: dict[str, Any]) -> dict[str, Any]:
    """Give a sample record a real date. Samples say `dayOffset`: days from the day they load."""
    out = dict(record)
    offset = out.pop("dayOffset", None)
    if "date" not in out:
        out["date"] = (today() + timedelta(days=int(offset or 0))).isoformat()
    return out


def dated_slot_key(key: str) -> str:
    """Same for sample slot blocks: `venue:court:2` becomes `venue:court:<date>`."""
    court, _, day = key.rpartition(":")
    if not day.isdigit():
        return key
    return f"{court}:{(today() + timedelta(days=int(day))).isoformat()}"
