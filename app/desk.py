"""What the ops desk can see and do. Used by the console's API."""
import re
from collections import Counter
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from statistics import median
from typing import Any

from sqlalchemy import case, func, select

from . import agent, dates
from .agent import HUMAN, NEEDS_DESK, OPTED_OUT, RESOLVED, WAITING, Order, done, hand_over, suggestions
from .brands import ACTIONS, STANDARD, Answer, Rules, one_line, tidy
from .costs import Prices, cost
from .db import AuditLog, BrandSettings, Conversation, Event, Incoming, Message, Note, TmsWrite, WebhookEvent, utc
from .escalation import HIGH, NORMAL, PRIORITIES, RESOLUTIONS, is_late
from .reader import system_prompt
from .replies import LANGUAGES, TONES, day_name, say
from .service import DELIVERED, OUTCOMES, SAMPLE, SHARED, NotFound, Service, Unconfirmed
from .understand import offers_money

BRAND_NAME = re.compile(r"[^\W_][\w .,&'’+!()/-]{0,59}")
MAX_BRANDS, MAX_NOTES = 200, 100
SLOW = {"webhooks": timedelta(minutes=10), "incoming": timedelta(minutes=5), "outgoing": timedelta(minutes=10)}  # when a queue is too slow
GOAL_MINUTES = 30  # "reach every NDR customer within 30 minutes of the failed attempt": client_brief.md
CALLED = {"tone": "tone", "languages": "languages", "actions": "what the agent may do", "answers": "business rules", "notes": "notes for the AI"}
ROUTINE = ("NDR_RECEIVED", "CUSTOMER_CONTACTED", "REMINDER_SENT", "AI_READ", "APP_READ", "BRAND_ANSWERED",
           "CONVERSATION_RESOLVED", "CONVERSATION_OPTED_OUT", "CONVERSATION_WAITING")


BASIS = {"rescued": "confirmed: the TMS accepted our booking. Not a delivery", "delivered": "verified: the TMS reported the delivery",
         "returned": "confirmed: the TMS accepted the return", "cost": "estimated: our counts times the prices in the settings",
         "ai_cost_usd": "measured: what the AI's provider charged for answered calls"}


class NotAllowed(Exception):
    """The desk asked for something that must not happen. The text is shown to them."""


class Taken(NotAllowed):
    """A colleague has this case. Whoever still wants it has to name them, so that nobody takes one by accident."""

    def __init__(self, owner: str) -> None:
        super().__init__(f"{owner} has this conversation.")
        self.owner = owner


class NeedsConfirmation(Exception):
    """Allowed, but the desk has to say they are sure."""


class Desk:
    def __init__(self, service: Service, prices: Prices = Prices(), sla_minutes: int = 60) -> None:
        self.service, self.db, self.prices, self.sla = service, service.db, prices, sla_minutes

    # -- reading ------------------------------------------------------------------

    def conversations(self, *, status: str = "", reason: str = "", language: str = "", brand: str = "",
                      search: str = "", source: str = "pilot", only: str = "", by: str = "", limit: int = 100) -> dict[str, Any]:
        """The live list: cases that need a person first, the longest waiting on top, then the most recent."""
        query = select(Conversation).where(Conversation.source == source)
        for column, value in ((Conversation.status, status), (Conversation.language, language),
                              (Conversation.order["reason"].as_string(), reason),
                              (Conversation.order["brand"].as_string(), brand)):
            if value:
                query = query.where(column == value)
        if search:
            term = search.strip()
            query = query.where(Conversation.awb.icontains(term, autoescape=True)
                                | Conversation.order["name"].as_string().icontains(term, autoescape=True))
        if only == "mine":
            query = query.where(Conversation.assigned_to == (by or SHARED), Conversation.status.in_((NEEDS_DESK, HUMAN)))
        if only == "late":
            query = query.where(Conversation.status == NEEDS_DESK, Conversation.desk_since < self.service._now() - timedelta(minutes=self.sla))
        waits, first = Conversation.status == NEEDS_DESK, Conversation.priority == HIGH
        urgent = case((waits & first, 0), (waits, 1), (Conversation.status == HUMAN, 2), else_=3)
        with self.db.session() as s:
            total = s.scalar(select(func.count()).select_from(query.subquery()))
            waiting_longest = case((Conversation.status == NEEDS_DESK, func.coalesce(Conversation.desk_since, Conversation.updated_at)))
            rows = s.scalars(query.order_by(urgent, waiting_longest, Conversation.updated_at.desc()).limit(limit)).all()
            newest = select(func.max(Message.id)).where(Message.conversation_id.in_([c.id for c in rows])).group_by(Message.conversation_id)
            last = {m.conversation_id: m for m in s.scalars(select(Message).where(Message.id.in_(newest)))}
            brands = s.scalars(select(Conversation.order["brand"].as_string()).where(Conversation.source == source).distinct())
            return {"total": total, "brands": sorted(brands), "conversations": [
                {**self._summary(c), "last_message": {"sender": last[c.id].sender, "text": last[c.id].text[:140]} if c.id in last else None}
                for c in rows]}

    def conversation(self, conversation_id: str) -> dict[str, Any]:
        with self.db.session() as s:
            c = self._get(s, conversation_id)
            messages = s.scalars(select(Message).where(Message.conversation_id == c.id).order_by(Message.id)).all()
            notes = s.scalars(select(Note).where(Note.conversation_id == c.id).order_by(Note.id)).all()
            pending = s.scalars(select(TmsWrite.action).where(TmsWrite.conversation_id == c.id, TmsWrite.status == "pending")).all()
            order, source = Order(**c.order), c.source
            rules, new = self.service.rules(s, order), c.state.get("saved_address") or {}
            detail = {**self._summary(c), "order": c.order, "may": list(rules.actions),
                      "new_address": ", ".join(filter(None, (new.get(part) for part in ("line1", "landmark", "pincode")))),
                      "suggestions": suggestions(order, c.state, c.status, c.language, rules),
                      "pending_writes": list(pending), "tms_status": c.tms_status,
                      "notes": [{"id": n.id, "who": n.who, "text": n.text, "at": iso(n.at)} for n in notes],
                      "messages": [{"id": m.id, "sender": m.sender, "text": m.text, "at": iso(m.at), "delivery": m.delivery}
                                   for m in messages],
                      "bookable": [{"date": d.isoformat(), "slots": dates.open_slots(d)} for d in dates.bookable_days()]}
        return {**detail, "timeline": self.service.timeline(detail["awb"], source)}

    def _summary(self, c: Conversation) -> dict[str, Any]:
        due = c.desk_since and utc(c.desk_since) + timedelta(minutes=self.sla)
        return {"id": c.id, "source": c.source, "channel": c.channel, "awb": c.awb,
                "name": c.order["name"], "brand": c.order["brand"], "reason": c.order["reason"],
                "language": c.language, "status": c.status, "booked": c.state["booked"], "done": c.state["done"],
                "outcome": c.outcome, "outcome_at": iso(c.outcome_at) if c.outcome_at else None,
                "assigned_to": c.assigned_to, "desk_reason": c.desk_reason, "priority": c.priority, "resolution": c.resolution,
                "due_at": iso(due) if due and not c.desk_answered_at else None,
                "forgotten": c.forgotten, "created_at": iso(c.created_at), "updated_at": iso(c.updated_at)}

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
                "tms_writes": {name: writes.get(name, 0) for name in ("ok", "pending", "rejected", "expired", "dead")},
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

    # -- settings per brand ---------------------------------------------------------

    def brands(self) -> dict[str, Any]:
        """Every brand that was added or had a customer, with its settings, and how each tone sounds."""
        with self.db.session() as s:
            names = self._with_customers(s)
            saved = {row.brand: row for row in s.scalars(select(BrandSettings))}
        return {"brands": [{**self._brand(name, saved.get(name)), "customers": names[name]} for name in sorted({*names, *saved}, key=str.lower)],
                "ai_model": self.service.reader is not None,
                "examples": {tone: say("hello", "en", tone, name="Asha", brand="{brand}", item="Kurta", amount=399) for tone in TONES}}

    @staticmethod
    def _with_customers(s) -> Counter:
        brand = Conversation.order["brand"].as_string()
        return Counter(dict(s.execute(select(brand, func.count()).where(Conversation.source != SAMPLE).group_by(brand)).all()))

    def add_brand(self, name: str, by: str = "") -> str:
        """A new brand with the standard settings, or a removed one with its old settings. Returns its name."""
        name = one_line(name)
        if not BRAND_NAME.fullmatch(name):
            raise NotAllowed("Use letters, numbers and simple signs for the brand's name, 60 at most.")
        with self.service._lock("brands"), self.db.session() as s:
            saved = {row.brand.lower(): row for row in s.scalars(select(BrandSettings))}
            row = saved.get(name.lower())
            if (row and row.active) or (not row and name.lower() in map(str.lower, self._with_customers(s))):
                raise NotAllowed(f"{name} is already on the list.")
            if len(saved) >= MAX_BRANDS:
                raise NotAllowed(f"There can be {MAX_BRANDS} brands at most.")
            if row:
                row.active, row.changed_at, row.changed_by = True, self.service._now(), by
            else:
                row = self._standard(name, by)
                s.add(row)
            self.service.audit(s, by, "BRAND_ADDED", row.brand)
            return row.brand

    def remove_brand(self, name: str, by: str = "") -> None:
        """
        Nobody new is contacted for it. Conversations that are open go on with its
        settings, because those customers were promised an answer. A brand that never
        had a customer is really deleted.
        """
        with self.service._lock("brands"), self.db.session() as s:
            row, customers = s.get(BrandSettings, name), self._with_customers(s)[name]
            if row is None and not customers:
                raise NotFound(name)
            if customers:
                row = row or s.merge(self._standard(name, by))
                row.active, row.changed_at, row.changed_by = False, self.service._now(), by
            else:
                s.delete(row)
            self.service.audit(s, by, "BRAND_REMOVED", name, "its settings are kept" if customers else "it had no customers")

    def _standard(self, name: str, by: str) -> BrandSettings:
        return BrandSettings(brand=name, tone=STANDARD.tone, languages=list(STANDARD.languages), actions=list(STANDARD.actions),
                             answers=[], notes="", active=True, changed_at=self.service._now(), changed_by=by)

    @staticmethod
    def _brand(name: str, row: BrandSettings | None) -> dict[str, Any]:
        rules = row or STANDARD
        return {"name": name, "tone": rules.tone, "languages": list(rules.languages), "actions": list(rules.actions),
                "answers": list(rules.answers), "notes": rules.notes, "active": row.active if row else True,
                "changed_at": iso(row.changed_at) if row else None, "changed_by": row.changed_by if row else ""}

    def set_brand(self, name: str, tone: str, languages: list[str], actions: list[str], by: str = "",
                  answers: list[dict[str, Any]] | None = None, notes: str | None = None) -> None:
        """`answers` and `notes` are the brand's business rules. None leaves them as they are."""
        if name not in {brand["name"] for brand in self.brands()["brands"]}:
            raise NotFound(name)
        if answers is not None:
            answers = self._tidy(answers, name)
        languages, actions = [x for x in LANGUAGES if x in languages], [x for x in ACTIONS if x in actions]
        if tone not in TONES or not languages:
            raise NotAllowed("Choose a tone and at least one language.")
        with self.service._lock(f"brand:{name}"), self.db.session() as s:
            row = s.get(BrandSettings, name)
            if row is None:
                row = self._standard(name, by)
                s.add(row)
            new = {"tone": tone, "languages": languages, "actions": actions}
            if answers is not None:
                new["answers"] = answers
            if notes is not None:
                new["notes"] = notes.replace("\x00", "").strip()
            changed = [CALLED[key] for key, value in new.items() if getattr(row, key) != value]
            for key, value in new.items():
                setattr(row, key, value)
            row.changed_at, row.changed_by = self.service._now(), by
            self.service.audit(s, by, "BRAND_CHANGED", name, ", ".join(changed) or "saved without a change")

    @staticmethod
    def _tidy(answers: list[dict[str, Any]], brand: str) -> list[dict[str, Any]]:
        try:
            return tidy(answers, brand)
        except ValueError as exc:
            raise NotAllowed(str(exc)) from None

    def try_brand(self, name: str, tone: str, languages: list[str], actions: list[str], answers: list[dict[str, Any]],
                  notes: str, text: str = "") -> dict[str, Any]:
        """
        What the agent would say with these settings, before anyone saves them:
        the first message of a made-up customer who was not at home. Without the
        AI model, and nothing is stored or sent.
        """
        rules = Rules(tone, tuple(languages), tuple(actions), tuple(map(Answer.load, self._tidy(answers, name))), notes.strip())
        result: dict[str, Any] = {"prompt": system_prompt(rules, name)}
        if text := one_line(text):
            order = Order(name, "Kurta", 399, "CUSTOMER_NOT_REACHABLE", "", "Pune", "", "Asha")
            step, language = agent.handle(order, agent.new_state() | {"awaiting": "start"}, text, rules.language("en"), lambda _: True, rules)
            reading, unknown = step.reading, (say("not_understood", language), say("redirect", language, brand=name))
            result["says"] = " ".join(step.replies) or say("opted_out", language)
            result["by"] = ("rule" if reading and reading.by == "brand" else "unknown" if result["says"].startswith(unknown)
                            else "reader" if reading and reading.intent != "unclear" else "agent")
            result["because"] = str(reading) if result["by"] in ("rule", "reader") else ""
        return result

    def try_agent(self, texts: list[str]) -> dict[str, Any]:
        """
        The front page's "write as a customer": the real agent and a made-up order. The page sends
        everything the visitor wrote, so nothing is stored here. Nothing is sent to an AI or to the
        TMS either: `would` names what a yes would now have written there.
        """
        order, state, language = Order("Snitch", "Kurta", 399, "CUSTOMER_NOT_REACHABLE", "", "Pune", "", "Asha"), agent.new_state(), "en"
        state["awaiting"] = "start"
        for text in texts:
            step, language = agent.handle(order, state, text, language, lambda _: True)
            if step.writes or step.status in (OPTED_OUT, NEEDS_DESK, RESOLVED):
                break
        day = state["day"] and date.fromisoformat(state["day"])
        wish = ("stop" if step.status == OPTED_OUT else "person" if step.status == NEEDS_DESK else "return" if state["rto"]
                else "online" if state["prepaid"] else "address" if state["address"] else "day" if day or state["slot"] else "")
        return {"says": " ".join(step.replies) or (say("opted_out", language) if step.status == OPTED_OUT else ""), "language": language,
                "wish": wish, "day": day_name(day, "en") if day else "", "slot": state["slot"] or "",
                "by": "reader" if step.reading and step.reading.intent != "unclear" else "rules",
                "asks_for_yes": state["awaiting"] == "confirm" and not step.writes, "would": [action for action, _ in step.writes],
                "answers": [] if step.writes else suggestions(order, state, step.status, language)}

    # -- acting. `by` is who did it, kept in the timeline; empty for the shared login. ----

    def take_over(self, conversation_id: str, by: str = "", take_from: str = "") -> None:
        """Of two people at the same moment one gets it, and the other hears who has it. `take_from`: yes, from this colleague."""
        self._set_status(conversation_id, HUMAN, "DESK_TOOK_OVER", by, take_from=take_from)

    def hand_back(self, conversation_id: str, by: str = "") -> None:
        self._set_status(conversation_id, WAITING, "DESK_HANDED_BACK", by, only_from=HUMAN)

    def resolve(self, conversation_id: str, by: str = "", resolution: str = "") -> None:
        """`resolution`: how it ended, one of RESOLUTIONS. Left out, it is what was done in the TMS."""
        if resolution and resolution not in RESOLUTIONS:
            raise NotAllowed("Choose how it ended.")
        self._set_status(conversation_id, RESOLVED, "DESK_RESOLVED", by, only_from=HUMAN, resolution=resolution)

    def add_note(self, conversation_id: str, text: str, by: str = "") -> None:
        """For colleagues only. Neither the customer nor an AI ever sees it."""
        with self.db.session() as s:
            c = self._get_to_change(s, conversation_id)
            if c.forgotten:
                raise NotAllowed("This customer's details were deleted.")
            if s.scalar(select(func.count(Note.id)).where(Note.conversation_id == c.id)) >= MAX_NOTES:
                raise NotAllowed(f"There can be {MAX_NOTES} notes at most.")
            s.add(Note(conversation_id=c.id, who=by or SHARED, text=text.strip()[:1000], at=self.service._now()))
            self.service.audit(s, by, "NOTE_ADDED", c.awb)

    def set_priority(self, conversation_id: str, priority: str, by: str = "") -> None:
        if priority not in PRIORITIES:
            raise NotAllowed("Unknown priority.")
        with self.service._lock(conversation_id), self.db.session() as s:
            c = self._get_to_change(s, conversation_id)
            if c.priority != priority:
                c.priority = priority
                self.service._event(s, c, "PRIORITY_RAISED" if priority == HIGH else "PRIORITY_LOWERED", f"by {by}" if by else "")
                self.service.audit(s, by, "PRIORITY_CHANGED", c.awb, priority)

    def send(self, conversation_id: str, text: str, sure: bool = False, by: str = "") -> None:
        text = text.strip()
        if not text:
            raise NotAllowed("Write a message first.")
        if offers_money(text) and not sure:
            raise NeedsConfirmation("This mentions a discount, refund or free delivery. Nobody may promise those. Send it anyway?")
        with self.service._lock(conversation_id), self.db.session() as s:
            c = self._get_to_change(s, conversation_id)
            self._must_be_ours(c, by)
            c.updated_at = self.service._now()
            self.service._say(s, c, text[:1000], sender="desk")
            if by:
                self.service._event(s, c, "DESK_WROTE", f"by {by}")
            self.service.audit(s, by, "MESSAGE_SENT", c.awb, "it mentions money, and they confirmed it" if offers_money(text) else "")

    def act(self, conversation_id: str, action: str, day: date | None = None, slot: str | None = None,
            by: str = "", address: dict[str, str] | None = None) -> None:
        """Change the delivery for the customer, through the same safe write path as the agent."""
        if action == "reattempt":
            if day not in dates.bookable_days() or slot not in dates.open_slots(day):
                raise NotAllowed("That day or time cannot be booked.")
            payload = {"date": day.isoformat(), "slot": slot, "note": "Booked by the NDR desk"}
        elif action == "rto":
            payload = {"reason": "Confirmed by the NDR desk"}
        elif action == "prepaid":
            payload = {"mode": "prepaid"}
        elif action == "address" and address:
            payload = {key: one_line(address.get(key) or "") for key in ("line1", "landmark", "pincode")}
            if not re.fullmatch(r"[1-9]\d{5}", payload["pincode"]) or not re.search(r"[^\W\d_]", payload["line1"]):
                raise NotAllowed("Write the house and street, and a pincode of 6 digits.")
        else:
            raise NotAllowed("Unknown action.")
        with self.service._lock(conversation_id):
            with self.db.session() as s:
                c = self._get_to_change(s, conversation_id)
                self._must_be_ours(c, by)
                if "rto" in c.state["done"]:
                    raise NotAllowed("This order is already going back to the brand.")
                if action == "reattempt" and c.state["booked"] == {"date": payload["date"], "slot": slot}:
                    raise NotAllowed("That slot is already booked.")
                rules = self.service.rules(s, Order(**c.order))
                if action == "prepaid" and ("prepaid" in c.state["done"] or "prepaid" not in rules.actions):
                    raise NotAllowed("They already pay online." if "prepaid" in c.state["done"] else
                                     f"{c.order['brand']} does not offer online payment.")
            if action == "address":
                if not self.service._pincode_check(self.service._tms_of(c))(payload["pincode"]):
                    raise NotAllowed(f"The courier does not deliver to {payload['pincode']}.")
                payload["city"] = agent.city_of(payload["pincode"], c.order["city"])
            asked = {"rto": "RETURN", "reattempt": "REATTEMPT", "address": "ADDRESS", "prepaid": "ONLINE_PAYMENT"}[action]
            with self.db.session() as s:
                if by:
                    self.service._event(s, c, f"DESK_ASKED_FOR_{asked}", f"by {by}")
                self.service.audit(s, by, f"{asked}_ASKED", c.awb, f"{payload['date']} {slot}" if action == "reattempt" else "")
            results = self.service._write(c, [(action, payload)])  # an address that still waited may go first
            result = results[-1]
            self.service._remember(conversation_id, [r for r in results if r.outcome == "ok"])
            if result.outcome == "ok":
                with self.db.session() as s:
                    c = self._get_to_change(s, conversation_id)
                    if action in ("reattempt", "rto"):  # a new address alone does not bring the parcel
                        c.resolved_at = c.resolved_at or self.service._now()
                    order = Order(**c.order)
                    self.service._say(s, c, " ".join(done(order, r, c.language, rules) for r in results))  # so the customer knows it too
            elif result.outcome == "unknown":
                raise NotAllowed("The TMS did not confirm it. It will be retried automatically; do not book it again.")
            else:
                raise NotAllowed(f"The TMS refused it ({result.code}).")

    def _set_status(self, conversation_id: str, status: str, event: str, by: str = "", only_from: str | None = None,
                    take_from: str = "", resolution: str = "") -> None:
        with self.service._lock(conversation_id), self.db.session() as s:
            c = self._get_to_change(s, conversation_id)
            if c.status == OPTED_OUT:
                raise NotAllowed("This customer opted out. Nobody may message them.")
            if c.forgotten:
                raise NotAllowed("This conversation is too old. Its details were deleted.")
            if only_from:
                self._must_be_ours(c, by)
            before = c.assigned_to if c.status in (NEEDS_DESK, HUMAN) and c.assigned_to != (by or SHARED) else ""
            if status == HUMAN and before and before != take_from:
                raise Taken(before)
            if c.status == status and not before:
                return
            c.status, c.updated_at = status, self.service._now()
            if status == HUMAN:
                c.assigned_to = by or SHARED
                if c.desk_since and c.desk_answered_at is None:
                    c.desk_answered_at = c.updated_at
            elif status == WAITING:
                c.assigned_to, c.priority = "", NORMAL
            c.state = {**c.state}
            hand_over(c.state, to_desk=False)
            if status == RESOLVED:
                c.resolved_at = c.resolved_at or c.updated_at
                c.resolution = resolution or ("returned" if "rto" in c.state["done"] else "booked" if c.state["booked"] else "other")
            more = f"from {before}" if status == HUMAN and before else resolution
            self.service._event(s, c, event, ", ".join(filter(None, [f"by {by}" if by else "", more.replace("_", " ")])))
            self.service.audit(s, by, event, c.awb, more.replace("_", " "))

    def assign(self, conversation_id: str, to: str, people: list[str], by: str = "") -> None:
        """Say whose case it is. That alone does not stop its clock: they still have to take it."""
        if to and to not in people:
            raise NotAllowed("There is no such person.")
        with self.service._lock(conversation_id), self.db.session() as s:
            c = self._get_to_change(s, conversation_id)
            if c.status not in (NEEDS_DESK, HUMAN):
                raise NotAllowed("Only a case for the desk can be given to somebody.")
            if c.assigned_to != to:
                c.assigned_to = to
                self.service._event(s, c, "DESK_ASSIGNED", " ".join(filter(None, [f"to {to}" if to else "to nobody", by and f"by {by}"])))
                self.service.audit(s, by, "DESK_ASSIGNED", c.awb, f"to {to or 'nobody'}")

    def forget(self, conversation_id: str, by: str = "") -> None:
        """Delete what we know about this customer, in all their chats: messages, name, address, number. STOP and the figures stay."""
        with self.db.session() as s:
            self._get_to_change(s, conversation_id)
        try:
            self.service.forget(conversation_id, by)
        except Unconfirmed:
            raise NotAllowed("The TMS has not confirmed the last change yet. Try again once it has.") from None

    def make_link(self, conversation_id: str, by: str = "") -> dict[str, Any]:
        """A new link to the customer's web chat. Its key is shown this once."""
        with self.db.session() as s:
            c = self._get_to_change(s, conversation_id)
            if c.forgotten or c.channel != "web":
                raise NotAllowed("This customer's details were deleted." if c.forgotten else "This customer is on WhatsApp, and needs no link.")
            key, ends = self.service.links.make(s, c.id, by)
            self.service.audit(s, by, "CHAT_LINK_MADE", c.awb)
            return {"link": f"/chat#{key}", "expires_at": iso(ends), "links": self.service.links.count(s, c.id)}

    def revoke_links(self, conversation_id: str, by: str = "") -> int:
        with self.db.session() as s:
            c = self._get_to_change(s, conversation_id)
            if ended := self.service.links.revoke(s, c.id):
                self.service.audit(s, by, "CHAT_LINKS_REVOKED", c.awb, str(ended))
            return ended

    def system(self) -> dict[str, Any]:
        """For the System page: is everything we depend on well, and what waits?"""
        service = self.service
        with self.db.session() as s:
            of = lambda status: select(func.count(TmsWrite.id)).where(TmsWrite.status == status)
            pending, oldest = s.scalar(of("pending")), s.scalar(select(func.min(TmsWrite.created_at)).where(TmsWrite.status == "pending"))
            tried_again = s.scalar(of("ok").where(TmsWrite.attempts > 1))
            refused, expired, dead = s.scalar(of("rejected")), s.scalar(of("expired")), s.scalar(of("dead"))
            now, older = service._now(), lambda table, *where: s.scalar(select(func.count()).select_from(table).where(*where))
            slow = {"Webhooks that have waited too long":
                        older(WebhookEvent, WebhookEvent.status == "new", WebhookEvent.received_at < now - SLOW["webhooks"]),
                    "WhatsApp messages from customers that have waited too long":
                        older(Incoming, Incoming.status == "new", Incoming.at < now - SLOW["incoming"]),
                    "WhatsApp messages to customers that have waited too long":
                        older(Message, Message.delivery == "new", Message.at < now - SLOW["outgoing"])}
            late = s.scalar(select(func.count(Conversation.id)).where(
                Conversation.source == "pilot", Conversation.status == NEEDS_DESK,
                Conversation.customer_replied_at.is_not(None),  # who never wrote is a call to make, but is not waiting for us
                Conversation.desk_since < service._now() - timedelta(minutes=self.sla)))
            by_state = dict(s.execute(select(Message.delivery, func.count()).where(
                Message.delivery != "", Message.at > service._now() - timedelta(hours=24)).group_by(Message.delivery)).all())
        figures = service.monitor.figures()
        newest = figures["webhooks"]["newest"]
        figures["webhooks"]["newest"] = iso(newest) if newest else None
        ai = "off" if service.reader is None else "paused" if service.reader.paused else "on"
        if service.channel is None:
            del figures["whatsapp"]
        else:
            figures["whatsapp"] |= {"waiting": sum(by_state.get(k, 0) for k in ("new", "sending")), "undelivered": by_state.get("failed", 0),
                                    "arrived": by_state.get("delivered", 0) + by_state.get("read", 0), "unsure": by_state.get("unknown", 0),
                                    "on_the_way": by_state.get("sent", 0)}
        return {**figures, "ai_model": ai, "outreach": service.outreach,
                "writes": {"pending": pending, "oldest": iso(oldest) if oldest else None, "confirmed_later": tried_again, "refused": refused,
                           "expired": expired, "given_up": dead},
                "alerts": service.monitor.alerts(stuck_writes=service.stuck_writes(), late_cases=late, outreach_stuck=service.outreach_is_stuck(),
                                                 ai_paused=ai == "paused", given_up=dead, slow=slow)}

    def watch(self, tell: Callable[[str], None]) -> None:
        """
        Tell the team's chat what is wrong now, once, and once more when it is over. The
        audit log remembers what was told, so a restart or a second server repeats nothing.
        """
        kind = lambda text: " ".join(word for word in text.split() if not word.isdigit())
        now = {kind(text): text for text in self.system()["alerts"]}
        with self.db.session() as s:
            known = dict(s.execute(select(AuditLog.detail, AuditLog.action).where(
                AuditLog.action.in_(("ALERT", "ALERT_OVER"))).order_by(AuditLog.id)).all())
        news = [("ALERT", what, text) for what, text in now.items() if known.get(what) != "ALERT"]
        news += [("ALERT_OVER", what, f"Over: {what}") for what, action in known.items() if action == "ALERT" and what not in now]
        for action, what, text in news:
            tell(text)
            with self.db.session() as s:
                self.service.audit(s, "server", action, detail=what)

    def audit_log(self, before: int = 0, limit: int = 50) -> list[dict[str, Any]]:
        query = select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)
        with self.db.session() as s:
            return [{"id": a.id, "at": iso(a.at), "who": a.who, "action": a.action, "target": a.target, "detail": a.detail}
                    for a in s.scalars(query.where(AuditLog.id < before) if before else query)]

    # -- what was given up ------------------------------------------------------------------

    def given_up(self) -> dict[str, Any]:
        """Work that failed too often. It waits here for a person, and nothing of it is lost."""
        with self.db.session() as s:
            writes = s.execute(select(TmsWrite, Conversation.order["brand"].as_string()).join(Conversation).where(
                TmsWrite.status == "dead").order_by(TmsWrite.id.desc()).limit(50)).all()
            webhooks = s.scalars(select(WebhookEvent).where(WebhookEvent.status == "failed").order_by(
                WebhookEvent.received_at.desc()).limit(50)).all()
            return {"writes": [{"id": str(w.id), "conversation_id": w.conversation_id, "awb": w.awb, "brand": brand, "what": w.action,
                                "attempts": w.attempts, "problem": w.problem, "at": iso(w.created_at)}
                               for w, brand in writes],
                    "webhooks": [{"id": n.id, "awb": n.awb, "what": n.kind, "attempts": n.attempts, "problem": n.problem,
                                  "at": iso(n.received_at)} for n in webhooks]}

    def decide(self, kind: str, item: str, again: bool, by: str = "") -> None:
        """Try it again (a write keeps its key, so it cannot happen twice), or set it aside."""
        action = "TRIED_AGAIN" if again else "SET_ASIDE"
        if kind == "webhooks":
            with self.db.session() as s:
                news = s.get(WebhookEvent, item)
                if news is None or news.status != "failed":
                    raise NotFound(item)
                news.status, news.attempts, news.done_at = "new" if again else "skipped", 0, None
                self.service.audit(s, by, action, news.awb, "a webhook")
            return
        with self.db.session() as s:
            row = s.get(TmsWrite, int(item)) if item.isdecimal() and len(item) < 10 else None
        if row is None:
            raise NotFound(item)
        with self.service._lock(row.conversation_id), self.db.session() as s:
            row = s.get(TmsWrite, row.id)
            if row.status != "dead":
                raise NotFound(item)
            if again:
                self.service.revive(s, row)
            else:
                row.status = "replaced"
            self.service.audit(s, by, action, row.awb, row.action)

    @staticmethod
    def _must_be_ours(c: Conversation, by: str) -> None:
        if c.status == OPTED_OUT:
            raise NotAllowed("This customer opted out. Nobody may message them.")
        if c.status != HUMAN:
            raise NotAllowed("Take over the conversation first.")
        if c.assigned_to not in ("", by or SHARED):
            raise Taken(c.assigned_to)

    def _get_to_change(self, s, conversation_id: str) -> Conversation:
        c = self._get(s, conversation_id)
        if c.source == SAMPLE:
            raise NotAllowed("This customer is made up, so nothing can be changed here. Use “Try as a customer” to work on a real conversation.")
        return c

    @staticmethod
    def _get(s, conversation_id: str) -> Conversation:
        c = s.get(Conversation, conversation_id)
        if c is None:
            raise NotFound(conversation_id)
        return c


def iso(value: datetime) -> str:
    return utc(value).astimezone(UTC).isoformat()  # PostgreSQL hands times back in its own zone
