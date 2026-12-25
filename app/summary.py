"""
A case in a few sentences, for the desk: what went wrong, what the customer did, what is confirmed, and what to do next.

It is put together from what is stored, not written by an AI model. So it can leave something out, but it cannot make
anything up, and "confirmed" means the same as everywhere else: the TMS said so.
"""
from collections.abc import Sequence
from datetime import date, datetime, timedelta

from . import dates
from .agent import CLOSED, HUMAN, KEPT, NEEDS_DESK, NEEDS_NO_CALL, OPTED_OUT, RESOLVED, RUDE, WAITING, wishes_in
from .core import BOOKED, DELIVERED, FAILED_AGAIN, ON_ITS_WAY, RETURNED
from .db import Conversation, TmsWrite, utc
from .leave_with import CALL_FIRST, NOBODY_ELSE

WENT_WRONG = {
    "CUSTOMER_NOT_REACHABLE": "the courier could not reach {name}", "ADDRESS_ISSUE": "the courier could not find the address of {name}",
    "FUTURE_DELIVERY_REQUESTED": "{name} asked the courier to come later", "CUSTOMER_REFUSED": "{name} did not accept the parcel",
    "COD_NOT_READY": "{name} did not have the cash ready",
}
LANGUAGES = {"en": "English", "hinglish": "Hinglish", "hi": "Hindi", "ta": "Tamil"}
# Why a person has the case (escalation.py): in the story, and what that person can do about it.
WHY = {
    "no_reply": ("nobody answered", "Take it over and decide: another day, or back to the brand."),
    "went_quiet": ("they stopped answering halfway", "Take it over and ask once more, or decide with the brand."),
    "wants_person": ("they asked for one", "Take it over and write to them."),
    "language": ("they ask for a language that we do not write", "Phone them, or write to them in their language."),
    "not_understood": ("the agent did not understand them", "Read their messages and answer them."),
    "complaint": ("they complained about the courier", "Answer them, and tell whoever is responsible for the courier."),
    "damaged": ("they say that the parcel is damaged or was opened", "Ask the brand what should happen to it, then answer them."),
    "claim": ("they say it is paid, already delivered, or not theirs", "Check that with the brand, then answer them."),
    "question": ("a business rule passes their question on", "Answer their question."),
    "brand_setting": ("the brand wants a person to do this", "Do what the customer asked for, or explain why not."),
    "after_booking": ("they wrote again after booking", "Read what they wrote, and change the booking if needed."),
    "tms_refused": ("the TMS refused the change", "Agree on something else with them."),
    "tms_down": ("the TMS did not answer", "Look in the TMS whether the change is there, before you do it again."),
    "no_link": ("they pay online now, and the TMS gave no payment link", "Find the link in the TMS and send it to them."),
    "changed_elsewhere": ("somebody changed the booking in the TMS", "Tell them what changed, and ask whether it suits them."),
    "paused": ("the agent was paused", "Answer in its place."),
    "messages": ("they want fewer messages", "Agree with them on how to go on."),
    "no_consent": ("There is no consent for WhatsApp on record, so nobody wrote to them", "Phone them."),
    "undelivered": ("WhatsApp could not reach them", "Find another way to reach them."),
    "unanswered": ("their message could not be worked on", "Read it and answer them."),
}
ENDED = {"booked": "booked again", "returned": "sent back", "informed": "answered", "brand_takes_over": "taken over by the brand",
         "not_reached": "not reached", "duplicate": "the same case twice"}
CONFIRMED = {"address": "the new address", "prepaid": "online payment"}


def _day(moment: datetime | date) -> str:
    day = utc(moment).astimezone(dates.IST) if isinstance(moment, datetime) else moment
    return f"{day:%a} {day.day} {day:%b}"


def _clock(moment: datetime) -> str:
    return utc(moment).astimezone(dates.IST).strftime("%I:%M %p").lstrip("0").lower()


def _after(start: datetime, end: datetime) -> str:
    minutes = max(0, round((utc(end) - utc(start)).total_seconds() / 60))
    count = lambda n, unit: f"{n} {unit}{'' if n == 1 else 's'}"
    if minutes < 1:
        return "at once"
    if minutes < 90:
        return f"after {count(minutes, 'minute')}"
    return f"after {count(round(minutes / 60), 'hour') if minutes < 48 * 60 else count(round(minutes / 1440), 'day')}"


def _booked_for(c: Conversation) -> str:
    booked = c.state["booked"]
    return f"{_day(date.fromisoformat(booked['date']))}, {booked['slot']}" if booked else ""


def _listed(parts: list[str]) -> str:
    return " and ".join(filter(None, [", ".join(parts[:-1]), parts[-1]]))


def tell(c: Conversation, writes: Sequence[TmsWrite], first_told: datetime | None, now: datetime, sla_minutes: int) -> dict[str, str]:
    """`writes`: this case's changes in the TMS. `first_told`: when we first wrote to the customer."""
    return {"text": _story(c, writes, first_told), "next": _next(c, writes, now, sla_minutes)}


def _story(c: Conversation, writes: Sequence[TmsWrite], first_told: datetime | None) -> str:
    wrong = WENT_WRONG.get(c.order["reason"], "the delivery to {name} failed").format(name=c.order["name"] or "the customer")
    said = [f"On {_day(c.failed_at or c.created_at)}, {wrong}."]

    if c.customer_replied_at:
        said.append(f"They answered {_after(first_told or c.created_at, c.customer_replied_at)}, in {LANGUAGES.get(c.language, c.language)}.")
    elif first_told:
        said.append("They have not answered, not even after a reminder." if c.reminded_at else "They have not answered yet.")
    else:
        said.append("Nobody has written to them yet.")

    if where := c.state.get("leave_with"):
        said.append(f"They asked the courier to {'give it to nobody else' if where == NOBODY_ELSE else f'leave it {where}'}.")

    if call := c.state.get("about_call"):
        said.append("They want a call before the courier comes." if call == CALL_FIRST else "They need no call before the courier comes.")

    if (change := c.state.get("about_change")) and "prepaid" not in c.state["done"]:
        said.append(f"They need {change} at the door.")

    ok = [w for w in writes if w.status == "ok"]
    did = {w.action for w in ok}
    if c.status in (NEEDS_DESK, HUMAN) and c.state["booked"] and "reattempt" in did and "rto" not in did:
        note = [w.payload.get("note", "") for w in ok if w.action == "reattempt"][-1]
        if any(wish not in note for wish in wishes_in(c.state) if wish != NEEDS_NO_CALL):  # they had it after the booking
            said.append("The courier's note does not say that yet.")

    if about := c.state.get("about_courier"):
        what = {KEPT: "the courier kept money that is theirs", RUDE: "the courier was rude or asked for more money"}
        said.append(f"They say that {what.get(about, 'nobody came or called')}.")

    confirmed = [words for action, words in CONFIRMED.items() if action in did]
    if "rto" in did:
        confirmed = ["the return"]
    elif c.state["booked"] and "reattempt" in did:
        confirmed.append(f"a new delivery on {_booked_for(c)}")
    changed = [f"The TMS confirmed {_listed(confirmed)}."] if confirmed else []

    person = []
    if c.desk_since:
        why, _ = WHY.get(c.desk_reason, ("", ""))
        person.append(f"It {'waits for' if c.status == NEEDS_DESK else 'went to'} a person{f', because {why}' if why else ''}.")
        if c.desk_answered_at and c.status == HUMAN:
            person.append(f"{c.assigned_to or 'Somebody'} took it {_after(c.desk_since, c.desk_answered_at)}.")
    by_the_person = c.desk_since and any(utc(w.created_at) >= utc(c.desk_since) for w in ok)
    said += person + changed if by_the_person else changed + person
    if c.status in (RESOLVED, CLOSED):
        if c.resolution in ENDED:
            said.append(f"The desk closed it as {ENDED[c.resolution]}.")
        elif not c.outcome and "rto" not in did:
            said.append("It ended without a new delivery.")
    if c.status == OPTED_OUT:
        said.append("They want no more messages.")

    if c.outcome == DELIVERED:
        said.append(f"The parcel was delivered on {_day(c.outcome_at)}." if c.outcome_at else "The parcel was delivered.")
    elif c.outcome in (ON_ITS_WAY, FAILED_AGAIN, RETURNED) and not (c.outcome == RETURNED and "rto" in did):
        said.append({ON_ITS_WAY: "The parcel is out for delivery.", FAILED_AGAIN: "That delivery failed too.",
                     RETURNED: "The parcel went back to the brand."}[c.outcome])
    return " ".join(said)


def _next(c: Conversation, writes: Sequence[TmsWrite], now: datetime, sla_minutes: int) -> str:
    if c.status == OPTED_OUT:
        return "Do not write to them again."
    if any(w.status == "pending" for w in writes):
        return "Wait: the TMS has not confirmed the last change. It is tried again by itself."
    if c.status == NEEDS_DESK:
        _, todo = WHY.get(c.desk_reason, ("", "Take it over and answer them."))
        if not c.desk_since:
            return todo
        due = utc(c.desk_since) + timedelta(minutes=sla_minutes)
        return f"{todo} {'Late since' if due <= utc(now) else 'Answer by'} {_clock(due)}{'' if _day(due) == _day(now) else f' on {_day(due)}'}."
    if c.status == HUMAN:
        return f"{c.assigned_to or 'Somebody'} is working on it."
    if c.outcome == FAILED_AGAIN:
        return "Find out why, and agree on another day."
    if c.status == WAITING:
        return "The agent waits for their answer."
    if c.outcome == ON_ITS_WAY:
        return "Nothing now. The TMS tells us when it has arrived."
    if c.outcome == BOOKED and c.state["booked"]:
        return f"Nothing until {_booked_for(c)}. Then we ask the TMS whether it arrived."
    return "Nothing. This case is finished."
