"""The figures of the dashboard. All of them are counted from what is stored; docs/metrics.md defines each one."""
from collections import Counter
from collections.abc import Callable
from datetime import datetime
from statistics import median
from typing import Any

from sqlalchemy import case, func, select

from .agent import HUMAN, NEEDS_DESK, OPTED_OUT, RESOLVED, WAITING
from .costs import cost
from .db import Conversation, Event, Message, TmsWrite, utc
from .desk_core import DeskCore, iso
from .escalation import is_late
from .service import DELIVERED, OUTCOMES, SAMPLE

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

    def metrics(self, source: str = "pilot") -> dict[str, Any]:
        """
        Three figures that must not be mixed up:
        "rescued": the TMS accepted a re-attempt from us and the parcel was not
        returned. A booking, shown as "Booked". The name is from our first version;
        "outcomes": where those parcels are now, as the TMS last told us;
        "delivered": the TMS said so. Only this is a real rescue.

        Everything is counted from what is stored, so a restart changes nothing. "basis" says
        for the figures that could be misread whether somebody confirmed them or we estimate.
        """
        with self.db.session() as s:
            rows = s.execute(select(Conversation.id, Conversation.status, Conversation.created_at, Conversation.resolved_at, Conversation.failed_at,
                                    Conversation.customer_replied_at, Conversation.outcome, Conversation.desk_since, Conversation.desk_reason,
                                    Conversation.desk_answered_at, Conversation.resolution, Conversation.ai_cost_usd,
                                    ).where(Conversation.source == source)).all()
            ok = s.execute(select(TmsWrite.conversation_id, TmsWrite.action).join(Conversation).where(
                Conversation.source == source, TmsWrite.status == "ok")).all()
            contacted = set(s.scalars(select(Message.conversation_id).join(Conversation).where(
                Conversation.source == source, Message.sender == "agent").distinct()))
            sent = s.scalar(select(func.count(Message.id)).join(Conversation).where(
                Conversation.source == source, Message.sender != "customer"))
            ours = Event.conversation_id.in_(select(Conversation.id).where(Conversation.source == source))
            with_desk = set(s.scalars(select(Event.conversation_id).where(
                Event.type.in_(("CONVERSATION_NEEDS_DESK", "DESK_TOOK_OVER")), ours).distinct()))
            desk_cases = len(with_desk)
            writes = dict(s.execute(select(TmsWrite.status, func.count(TmsWrite.id)).join(Conversation).where(
                Conversation.source == source).group_by(TmsWrite.status)).all())
            undelivered, on_whatsapp = s.execute(select(func.count(case((Message.delivery == "failed", 1))), func.count(Message.id)).join(
                Conversation).where(Conversation.source == source, Message.delivery != "")).one()
            ai_readings = s.scalar(select(func.count(Event.id)).where(Event.type == "AI_READ", ours))
            told = case((Message.delivery == "", Message.at), (Message.delivery.in_(("sent", "delivered", "read")), Message.sent_at))
            first_told = dict(s.execute(select(Message.conversation_id, func.min(told)).join(Conversation).where(
                Conversation.source == source, Message.sender == "agent").group_by(Message.conversation_id)).all())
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
                "whatsapp": {"messages": on_whatsapp, "failed": undelivered},
                "ai_cost_usd": {"total": round(ai_cost, 6), "per_conversation": round(ai_cost / len(contacted), 6) if contacted else None},
                "basis": BASIS,
                "outcomes": outcomes, "delivered": delivered, "delivered_percent": share(delivered),
                "cost": cost(self.prices, rescued=len(rescued), **spent),
                "cost_per_delivered": cost(self.prices, rescued=delivered, **spent)["per_rescue_with_desk"],
                "desk": self._desk_figures([r for r in rows if r.desk_since]), "speed": self._speed(rows, first_told),
                "median_minutes_to_resolve": round(median(minutes), 1) if minutes else None,
                "average_minutes_to_resolve": round(sum(minutes) / len(minutes), 1) if minutes else None,
                "status": {name: sum(r.status == name for r in rows) for name in
                           (WAITING, NEEDS_DESK, HUMAN, RESOLVED, "closed", OPTED_OUT)}}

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

    def dashboard(self, source: str = "pilot") -> dict[str, Any]:
        """The metrics, the same results split by reason, language and brand, and what happened last."""
        c = Conversation
        with self.db.session() as s:
            rows = s.execute(select(c.id, c.language, c.order["reason"].as_string(), c.order["brand"].as_string(),
                                    c.customer_replied_at, c.outcome).where(c.source == source)).all()
            ok = s.execute(select(TmsWrite.conversation_id, TmsWrite.action).join(Conversation).where(
                c.source == source, TmsWrite.status == "ok")).all()
            newest = Event.at if source == SAMPLE else Event.id  # the sample is not written in the order it happened
            # Left out: first contacts, which would push everything else off, and what a TMS line already says.
            latest = s.execute(select(Event, c.order["name"].as_string(), c.order["brand"].as_string()).join(
                Conversation, Event.conversation_id == c.id).where(
                c.source == source, Event.type.not_in(ROUTINE)).order_by(newest.desc()).limit(5)).all()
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

        return {"metrics": self.metrics(source),
                "groups": {"reason": split(lambda r: r[2]), "language": split(lambda r: r.language), "brand": split(lambda r: r[3])},
                "activity": [{"id": e.id, "conversation_id": e.conversation_id, "name": name, "brand": brand,
                              "event": e.type, "detail": e.detail, "at": iso(e.at)} for e, name, brand in latest]}
