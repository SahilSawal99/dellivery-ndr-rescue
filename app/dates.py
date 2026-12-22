"""Delivery dates and slots, always in Indian time."""
from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
SLOTS = ("morning", "afternoon", "evening")
DAYS_AHEAD = 3
SUNDAY = 6

# The hour each slot is over, so "this morning" is not offered at 5 pm. The
# brief names the slots but not their hours: confirm these with Dellivery.
SLOT_ENDS = {"morning": 12, "afternoon": 16, "evening": 20}


def now() -> datetime:
    """The current time. Tests and the eval harness replace this function."""
    return datetime.now(IST)


def today() -> date:
    return now().date()


def open_slots(day: date) -> list[str]:
    current = now()
    if day == current.date():
        return [s for s in SLOTS if current.hour < SLOT_ENDS[s]]
    return list(SLOTS)


def bookable_days() -> list[date]:
    """Today to 3 days ahead, without Sundays or a today that is already over."""
    days = (today() + timedelta(days=n) for n in range(DAYS_AHEAD + 1))
    return [d for d in days if d.weekday() != SUNDAY and open_slots(d)]
