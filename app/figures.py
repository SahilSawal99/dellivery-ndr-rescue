"""The figures of the dashboard. All of them are counted from what is stored; docs/metrics.md defines each one."""
from collections import Counter
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from statistics import median
from typing import Any

from sqlalchemy import ColumnElement, and_, case, func, select

from . import dates
from .agent import HUMAN, NEEDS_DESK, OPTED_OUT, RESOLVED, WAITING
from .costs import cost
from .db import Conversation, Event, Message, TmsWrite, utc
from .desk_core import DeskCore, iso
from .escalation import HIGH, is_late
from .service import DELIVERED, OUTCOMES, SAMPLE

MOST_GROUPS = 12  # places in the list, the ones with most customers
RISK = 0.75  # of the time a person has: from here on a case is about to be late
GOAL_MINUTES = 30  # "reach every NDR customer within 30 minutes of the failed attempt": client_brief.md
ROUTINE = ("NDR_RECEIVED", "CUSTOMER_CONTACTED", "REMINDER_SENT", "AI_READ", "APP_READ", "BRAND_ANSWERED",
           "CONVERSATION_RESOLVED", "CONVERSATION_OPTED_OUT", "CONVERSATION_WAITING")

BASIS = {"rescued": "confirmed: the TMS accepted our booking. Not a delivery", "delivered": "verified: the TMS reported the delivery",
         "returned": "confirmed: the TMS accepted the return", "cost": "estimated: our counts times the prices in the settings",
         "ai_cost_usd": "measured: what the AI's provider charged for answered calls"}


class Figures(DeskCore):
    def best_view(self) -> str:
        """Sandbox customers never reply, so a pilot there looks dead. Then the tests say more."""
        with self.db.session() as s:
            answered = set(s.scalars(select(Conversation.source).where(Conversation.customer_replied_at.is_not(None)).distinct()))
        return "test" if "test" in answered and "pilot" not in answered else "pilot"

    @staticmethod
    def _chosen(source: str, brand: str = "", since: date | None = None, until: date | None = None) -> list[ColumnElement[bool]]:
        """Which conversations count. Days are days in India, both included, and are about when the parcel came to us."""
        midnight = lambda day: datetime(day.year, day.month, day.day, tzinfo=dates.IST).astimezone(UTC)
        return [Conversation.source == source, *([Conversation.order["brand"].as_string() == brand] if brand else []),
                *([Conversation.created_at >= midnight(since)] if since else []),
                *([Conversation.created_at < midnight(until + timedelta(days=1))] if until else [])]

    @staticmethod
    def _first_told(s, *chosen: ColumnElement[bool]) -> dict[str, datetime]:
        """When each customer first heard from the agent. On WhatsApp that is when the message was sent, not when we wrote it."""
        told = case((Message.delivery == "", Message.at), (Message.delivery.in_(("sent", "delivered", "read")), Message.sent_at))
        rows = s.execute(select(Message.conversation_id, func.min(told)).join(Conversation).where(
            *chosen, Message.sender == "agent").group_by(Message.conversation_id)).all()
        return {conversation_id: first for conversation_id, first in rows if first}

    def metrics(self, source: str = "pilot", brand: str = "", since: date | None = None, until: date | None = None) -> dict[str, Any]:
        """
        Three figures that must not be mixed up:
        "rescued": the TMS accepted a re-attempt from us and the parcel was not
        returned. A booking, shown as "Booked". The name is from our first version;
        "outcomes": where those parcels are now, as the TMS last told us;
        "delivered": the TMS said so. Only this is a real rescue.

        Everything is counted from what is stored, so a restart changes nothing. "basis" says
        for the figures that could be misread whether somebody confirmed them or we estimate.
        """
        chosen = self._chosen(source, brand, since, until)
        with self.db.session() as s:
            rows = s.execute(select(Conversation.id, Conversation.status, Conversation.created_at, Conversation.resolved_at, Conversation.failed_at,
                                    Conversation.customer_replied_at, Conversation.outcome, Conversation.outcome_at,
                                    Conversation.desk_since, Conversation.desk_reason,
                                    Conversation.desk_answered_at, Conversation.resolution, Conversation.ai_cost_usd,
                                    ).where(*chosen)).all()
            ok = s.execute(select(TmsWrite.conversation_id, TmsWrite.action).join(Conversation).where(
                *chosen, TmsWrite.status == "ok")).all()
            contacted = set(s.scalars(select(Message.conversation_id).join(Conversation).where(
                *chosen, Message.sender == "agent").distinct()))
            sent = s.scalar(select(func.count(Message.id)).join(Conversation).where(
                *chosen, Message.sender != "customer"))
            ours = Event.conversation_id.in_(select(Conversation.id).where(*chosen))
            with_desk = set(s.scalars(select(Event.conversation_id).where(
                Event.type.in_(("CONVERSATION_NEEDS_DESK", "DESK_TOOK_OVER")), ours).distinct()))
            desk_cases = len(with_desk)
            writes = dict(s.execute(select(TmsWrite.status, func.count(TmsWrite.id)).join(Conversation).where(
                *chosen).group_by(TmsWrite.status)).all())
            undelivered, on_whatsapp = s.execute(select(func.count(case((Message.delivery == "failed", 1))), func.count(Message.id)).join(
                Conversation).where(*chosen, Message.delivery != "")).one()
            ai_readings = s.scalar(select(func.count(Event.id)).where(Event.type == "AI_READ", ours))
            first_told = self._first_told(s, *chosen)
        did = lambda action: {i for i, a in ok if a == action}
        returned, rescued = did("rto"), did("reattempt") - did("rto")
        minutes = [(utc(r.resolved_at) - utc(r.created_at)).total_seconds() / 60 for r in rows if r.resolved_at]
        share = lambda part: round(100 * part / len(contacted), 1) if contacted else 0.0
        resolved = sum(r.resolved_at is not None for r in rows)
        replied = sum(r.customer_replied_at is not None for r in rows)
        outcomes = {name: sum(r.outcome == name for r in rows) for name in OUTCOMES}
        by_agent = sum(r.resolved_at is not None and r.id not in with_desk for r in rows)
        ai_cost = sum(r.ai_cost_usd for r in rows)
        delivered, spent = outcomes[DELIVERED], dict(messages=sent, desk_cases=desk_cases, ai_readings=ai_readings)
        return {"received": len(rows), "contacted": len(contacted), "replied": replied, "replied_percent": share(replied),
                "resolved": resolved, "resolved_percent": share(resolved),
                "rescued": len(rescued), "rescued_percent": share(len(rescued)), "returned": len(returned),
                "messages_sent": sent, "handed_to_desk": desk_cases, "ai_readings": ai_readings,
                "agent_resolved": by_agent, "agent_resolved_percent": share(by_agent), "handed_to_desk_percent": share(desk_cases),
                "returned_percent": share(len(returned)), "reattempts_booked": len(did("reattempt")),
                "tms_writes": {name: writes.get(name, 0) for name in ("ok", "pending", "rejected", "expired", "dead", "cancelled")},
                "integration_failures": self._not_worked(writes, on_whatsapp, undelivered),
                "whatsapp": {"messages": on_whatsapp, "failed": undelivered},
                "ai_cost_usd": {"total": round(ai_cost, 6), "per_conversation": round(ai_cost / len(contacted), 6) if contacted else None},
                "basis": BASIS,
                "outcomes": outcomes, "delivered": delivered, "delivered_percent": share(delivered),
                "cost": cost(self.prices, rescued=len(rescued), **spent),
                "cost_per_delivered": cost(self.prices, rescued=delivered, **spent)["per_rescue_with_desk"],
                "desk": self._desk_figures([r for r in rows if r.desk_since]), "speed": self._speed(rows, first_told),
                "recovery": self._recovery(rows, rescued, with_desk),
                "median_minutes_to_resolve": round(median(minutes), 1) if minutes else None,
                "average_minutes_to_resolve": round(sum(minutes) / len(minutes), 1) if minutes else None,
                "status": {name: sum(r.status == name for r in rows) for name in
                           (WAITING, NEEDS_DESK, HUMAN, RESOLVED, "closed", OPTED_OUT)}}

    @staticmethod
    def _not_worked(writes: dict[str, int], messages: int, undelivered: int) -> dict[str, Any]:
        """Of the changes and messages whose end is known: how many did not work out. What the customer replaced was no failure."""
        lost, ended = sum(writes.get(name, 0) for name in ("rejected", "expired", "dead")), writes.get("ok", 0) + writes.get("cancelled", 0)
        share = lambda bad, of: round(100 * bad / of, 1) if of else None
        return {"changes": lost + ended, "changes_failed": lost, "changes_failed_percent": share(lost, lost + ended),
                "messages_failed_percent": share(undelivered, messages)}

    @staticmethod
    def _recovery(rows: list, booked: set[str], with_desk: set[str]) -> dict[str, Any]:
        """
        How long until the parcel was really delivered, and who got it there: the agent alone, or with
        a person who had the case at some time. Bookings and deliveries stay apart here too.
        """
        hours = [(utc(r.outcome_at) - utc(r.failed_at or r.created_at)).total_seconds() / 3600 for r in rows if r.outcome == DELIVERED]
        group = lambda theirs: {"customers": len(theirs), "booked": sum(r.id in booked for r in theirs),
                                "delivered": sum(r.outcome == DELIVERED for r in theirs)}
        return {"median_hours": round(median(hours), 1) if hours else None, "average_hours": round(sum(hours) / len(hours), 1) if hours else None,
                "agent_alone": group([r for r in rows if r.id not in with_desk]), "with_a_person": group([r for r in rows if r.id in with_desk])}

    def _at_risk(self) -> ColumnElement[bool]:
        """Nobody has taken it, and most of the time for that is over, or all of it."""
        return and_(Conversation.status == NEEDS_DESK, Conversation.desk_since < self.service._now() - timedelta(minutes=RISK * self.sla))

    def _now_open(self, source: str, brand: str) -> dict[str, int]:
        """What the desk looks at first. It is about this moment, so the chosen days do not count here."""
        c, open_ = Conversation, Conversation.status.in_((WAITING, NEEDS_DESK, HUMAN))
        count = lambda condition: func.count(case((condition, 1)))
        with self.db.session() as s:
            row = s.execute(select(
                count(open_).label("pending"), count(c.status == NEEDS_DESK).label("needs_desk"),
                count(and_(c.status == NEEDS_DESK, c.priority == HIGH)).label("urgent"),
                count(self._at_risk()).label("at_risk"), count(c.customer_replied_at.is_not(None)).label("replied"),
                count(c.status == WAITING).label("with_agent"), count(c.status.in_((NEEDS_DESK, HUMAN))).label("with_people"),
                count(c.outcome == "booked").label("booked"), count(c.outcome == DELIVERED).label("delivered"),
            ).where(*self._chosen(source, brand))).one()
        return dict(row._mapping)

    @staticmethod
    def _speed(rows: list, first_told: dict[str, datetime]) -> dict[str, Any]:
        """
        From the courier at the door to our first message. The client asked for 30 minutes.
        Parcels that had failed before we were switched on are left out.
        """
        started = min((utc(r.created_at) for r in rows), default=None)
        waits = [max(0.0, (utc(first_told[r.id]) - utc(r.failed_at)).total_seconds() / 60)
                 for r in rows if r.failed_at and first_told.get(r.id) and utc(r.failed_at) >= started]
        return {"counted": len(waits), "within": GOAL_MINUTES, "median_minutes": round(median(waits), 1) if waits else None,
                "in_time_percent": round(100 * sum(w <= GOAL_MINUTES for w in waits) / len(waits), 1) if waits else None}

    def _desk_figures(self, cases: list) -> dict[str, Any]:
        """How fast people answered, and why the cases came. A customer's latest case counts."""
        now = self.service._now()
        late = [r for r in cases if is_late(utc(r.desk_since), r.desk_answered_at and utc(r.desk_answered_at), now, self.sla)]
        waits = [(utc(r.desk_answered_at) - utc(r.desk_since)).total_seconds() / 60 for r in cases if r.desk_answered_at]
        return {"sla_minutes": self.sla, "cases": len(cases), "late_now": sum(r.desk_answered_at is None for r in late),
                "on_time_percent": round(100 * (len(cases) - len(late)) / len(cases), 1) if cases else None,
                "median_wait_minutes": round(median(waits), 1) if waits else None,
                "reasons": dict(Counter(r.desk_reason for r in cases).most_common()),
                "open": sum(r.status in (NEEDS_DESK, HUMAN) for r in cases), "delivered": sum(r.outcome == DELIVERED for r in cases),
                "resolutions": dict(Counter(r.resolution for r in cases if r.resolution).most_common())}

    def dashboard(self, source: str = "pilot", brand: str = "", since: date | None = None, until: date | None = None) -> dict[str, Any]:
        """What waits now, the metrics, the same results in groups, and what happened last."""
        c, chosen = Conversation, self._chosen(source, brand, since, until)
        with self.db.session() as s:
            rows = s.execute(select(c.id, c.language, c.order["reason"].as_string(), c.order["brand"].as_string(),
                                    c.customer_replied_at, c.outcome, c.order["city"].as_string().label("city"),
                                    c.order["pincode"].as_string().label("pincode")).where(*chosen)).all()
            ok = s.execute(select(TmsWrite.conversation_id, TmsWrite.action).join(Conversation).where(
                *chosen, TmsWrite.status == "ok")).all()
            newest = Event.at if source == SAMPLE else Event.id  # the sample is not written in the order it happened
            # Left out: first contacts, which would push everything else off, and what a TMS line already says.
            latest = s.execute(select(Event, c.order["name"].as_string(), c.order["brand"].as_string()).join(
                Conversation, Event.conversation_id == c.id).where(
                *chosen, Event.type.not_in(ROUTINE)).order_by(newest.desc()).limit(5)).all()
        returned = {i for i, action in ok if action == "rto"}
        rescued = {i for i, action in ok if action == "reattempt"} - returned

        def split(name: Callable) -> list[dict[str, Any]]:
            groups: dict[str, dict[str, Any]] = {}
            for row in rows:
                group = groups.setdefault(name(row), {"name": name(row), "customers": 0, "replied": 0, "rescued": 0, "delivered": 0, "returned": 0})
                group["customers"] += 1
                group["replied"] += row.customer_replied_at is not None
                group["rescued"] += row.id in rescued
                group["delivered"] += row.outcome == DELIVERED
                group["returned"] += row.id in returned
            return sorted(groups.values(), key=lambda g: (-g["customers"], g["name"]))

        return {"metrics": self.metrics(source, brand, since, until),
                "groups": {"reason": split(lambda r: r[2]), "language": split(lambda r: r.language), "brand": split(lambda r: r[3]),
                           "city": split(lambda r: r.city or "Not known")[:MOST_GROUPS],
                           "pincode": split(lambda r: r.pincode or "Not known")[:MOST_GROUPS]},
                "now": self._now_open(source, brand),
                "activity": [{"id": e.id, "conversation_id": e.conversation_id, "name": name, "brand": brand,
                              "event": e.type, "detail": e.detail, "at": iso(e.at)} for e, name, brand in latest]}
