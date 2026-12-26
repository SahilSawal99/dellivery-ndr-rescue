"""
Cases for the desk: why each one came, and when a person should have answered.

The clock starts when a case comes to the desk and stops when a person takes it.
It runs day and night, because the desk's hours are not known to us.
"""
from datetime import datetime, timedelta

NORMAL, HIGH = PRIORITIES = ("normal", "high")
# Somebody is waiting for an answer that only a person can give, or still believes something that is no longer true.
URGENT = {"wants_person", "language", "complaint", "claim", "damaged", "changed_elsewhere", "tms_refused", "tms_down", "no_link", "unanswered"}
RESOLUTIONS = ("booked", "returned", "informed", "brand_takes_over", "not_reached", "duplicate", "other")  # how a person ended a case
REASONS = {  # our words in the notes that agent.py and service.py write -> what the console counts
    "not understood": "not_understood", "asked: ": "question",
    "says it is": "claim", "says the parcel": "damaged", "complains about": "complaint",
    "asked for a person": "wants_person", "asks for a language": "language",
    "wants fewer": "messages", "may not want": "messages",
    "the TMS refused": "tms_refused", "the TMS did not": "tms_down", "the TMS gave no": "no_link",
    "went quiet": "went_quiet", "no reply": "no_reply",
    "no consent": "no_consent", "WhatsApp: we could not": "unanswered", "WhatsApp: ": "undelivered", "sent ": "not_understood",
    "changed in the TMS": "changed_elsewhere", "the agent is paused": "paused", "wrote ": "after_booking", "wants ": "after_booking",
}


def reason_of(note: str) -> str:
    if note.endswith("wants a person to do it"):
        return "brand_setting"
    return next((code for words, code in REASONS.items() if note.startswith(words)), "other")


def is_late(since: datetime, answered: datetime | None, now: datetime, minutes: int) -> bool:
    return (answered or now) - since > timedelta(minutes=minutes)
