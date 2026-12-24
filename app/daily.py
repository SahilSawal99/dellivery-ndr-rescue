"""
One line for each day of the pilot, from what is stored: for the console, and for the team's chat each morning.

A case counts on the day when something happened to it, so a parcel that failed on Monday and was delivered on
Wednesday is "new" on Monday and "delivered" on Wednesday. Each is counted once a day.
"""
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import select

from . import dates
from .db import AuditLog, Conversation, Counter, Event, Message, utc
from .desk_core import DeskCore

TOLD_FROM = 9  # o'clock in India
COUNTED = {"NDR_RECEIVED": "new", "CUSTOMER_CONTACTED": "contacted", "TMS_REATTEMPT_OK": "booked", "PARCEL_DELIVERED": "delivered",
           "TMS_RTO_OK": "returned", "PARCEL_RETURNED": "returned", "BOOKING_RETURNED": "returned",
           "PARCEL_FAILED_AGAIN": "failed_again", "DELIVERY_FAILED_AGAIN": "failed_again",
           "CONVERSATION_NEEDS_DESK": "to_a_person", "DESK_TOOK_OVER": "to_a_person",
           "CONVERSATION_OPTED_OUT": "stopped", "INCIDENT_REPORTED": "incidents"}
CALLS = {f"{who}_{how}": (who, how) for who in ("tms", "whatsapp") for how in ("ok", "failed")}
NAMES = ("new", "contacted", "replied", "booked", "delivered", "failed_again", "returned", "to_a_person", "stopped", "incidents")


class Daily(DeskCore):
    def days(self, last: date, count: int = 7, source: str = "pilot", brand: str = "") -> list[dict[str, Any]]:
        """The newest first."""
        midnight = lambda day: datetime.combine(day, time(), dates.IST).astimezone(UTC)
        begin, end = midnight(last - timedelta(days=count - 1)), midnight(last + timedelta(days=1))
        theirs = [Conversation.source == source, *([Conversation.order["brand"].as_string() == brand] if brand else [])]
        found: dict[date, dict[str, set]] = defaultdict(lambda: defaultdict(set))
        calls: dict[date, dict[tuple, int]] = defaultdict(lambda: defaultdict(int))
        day_of = lambda moment: utc(moment).astimezone(dates.IST).date()
        with self.db.session() as s:
            for kind, case, at in s.execute(select(Event.type, Event.conversation_id, Event.at).join(
                    Conversation, Event.conversation_id == Conversation.id).where(
                    *theirs, Event.type.in_(COUNTED), Event.at >= begin, Event.at < end)):
                found[day_of(at)][COUNTED[kind]].add(case)
            for case, at in s.execute(select(Message.conversation_id, Message.at).join(Conversation).where(
                    *theirs, Message.sender == "customer", Message.at >= begin, Message.at < end)):
                found[day_of(at)]["replied"].add(case)
            for name, hour, times in s.execute(select(Counter.name, Counter.hour, Counter.count).where(
                    Counter.name.in_(CALLS), Counter.hour >= begin, Counter.hour < end)):
                calls[day_of(hour)][CALLS[name]] += times

        def failed(day: date, who: str) -> float | None:
            """Of all parcels, also of tests: the calls are counted for the server, not for each case."""
            ok, bad = calls[day][who, "ok"], calls[day][who, "failed"]
            return round(100 * bad / (ok + bad), 1) if ok + bad else None
        return [{"day": day.isoformat(), **{name: len(found[day][name]) for name in NAMES}, "tms_failed_percent": failed(day, "tms"),
                 "whatsapp_failed_percent": failed(day, "whatsapp")} for day in (last - timedelta(days=n) for n in range(count))]

    def tell(self, say: Callable[[str], None], brand: str = "") -> bool:
        """Yesterday, in one message, once. If the message does not get through, the next run tries again."""
        yesterday = dates.today() - timedelta(days=1)
        with self.db.session() as s:
            told = select(AuditLog.id).where(AuditLog.action == "DAILY_REPORT", AuditLog.target == yesterday.isoformat())
            if dates.now().hour < TOLD_FROM or s.scalar(told.limit(1)):
                return False
        [day] = self.days(yesterday, 1, brand=brand)
        say(self.words(day))
        with self.db.session() as s:
            self.service.audit(s, "server", "DAILY_REPORT", yesterday.isoformat())
        return True

    @staticmethod
    def words(day: dict[str, Any]) -> str:
        said = ", ".join(f"{day[name]} {name.replace('_', ' ')}" for name in NAMES)
        calls = "".join(f" {who} failed in {day[key]}% of calls." for who, key in (
            ("The TMS", "tms_failed_percent"), ("WhatsApp", "whatsapp_failed_percent")) if day[key] is not None)
        return f"{day['day']}: {said}. Booked is not delivered.{calls}"
