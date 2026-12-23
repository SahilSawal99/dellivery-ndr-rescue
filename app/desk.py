"""What the ops desk can see and do. Used by the console's API."""
from collections.abc import Callable
from datetime import date, datetime
from statistics import median
from typing import Any

from sqlalchemy import case, func, select

from . import agent, dates
from .agent import HUMAN, NEEDS_DESK, OPTED_OUT, RESOLVED, WAITING, Order, done, hand_over, suggestions
from .brands import ACTIONS, STANDARD, Answer, Rules, one_line, tidy
from .costs import Prices, cost
from .db import BrandSettings, Conversation, Event, Message, TmsWrite, utc
from .reader import system_prompt
from .replies import LANGUAGES, TONES, say
from .service import NotFound, Service
from .understand import offers_money

ROUTINE = ("NDR_RECEIVED", "CUSTOMER_CONTACTED", "REMINDER_SENT", "AI_READ", "APP_READ", "BRAND_ANSWERED",
           "CONVERSATION_RESOLVED", "CONVERSATION_OPTED_OUT", "CONVERSATION_WAITING")


class NotAllowed(Exception):
    """The desk asked for something that must not happen. The text is shown to them."""


class NeedsConfirmation(Exception):
    """Allowed, but the desk has to say they are sure."""


class Desk:
    def __init__(self, service: Service, prices: Prices = Prices()) -> None:
        self.service, self.db, self.prices = service, service.db, prices

    # -- reading ------------------------------------------------------------------

    def conversations(self, *, status: str = "", reason: str = "", language: str = "", brand: str = "",
                      search: str = "", source: str = "pilot", limit: int = 100) -> dict[str, Any]:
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
        urgent = case((Conversation.status == NEEDS_DESK, 0), (Conversation.status == HUMAN, 1), else_=2)
        with self.db.session() as s:
            total = s.scalar(select(func.count()).select_from(query.subquery()))
            waiting_longest = case((Conversation.status == NEEDS_DESK, Conversation.updated_at))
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
            pending = s.scalars(select(TmsWrite.action).where(TmsWrite.conversation_id == c.id, TmsWrite.status == "pending")).all()
            order, source = Order(**c.order), c.source
            detail = {**self._summary(c), "order": c.order,
                      "suggestions": suggestions(order, c.state, c.status, c.language, self.service.rules(s, order)), "pending_writes": list(pending),
                      "messages": [{"id": m.id, "sender": m.sender, "text": m.text, "at": iso(m.at)} for m in messages],
                      "bookable": [{"date": d.isoformat(), "slots": dates.open_slots(d)} for d in dates.bookable_days()]}
        return {**detail, "timeline": self.service.timeline(detail["awb"], source)}

    @staticmethod
    def _summary(c: Conversation) -> dict[str, Any]:
        return {"id": c.id, "awb": c.awb, "name": c.order["name"], "brand": c.order["brand"], "reason": c.order["reason"],
                "language": c.language, "status": c.status, "booked": c.state["booked"], "done": c.state["done"],
                "forgotten": c.forgotten, "created_at": iso(c.created_at), "updated_at": iso(c.updated_at)}

    def metrics(self, source: str = "pilot") -> dict[str, Any]:
        """
        "Rescued" here means the TMS accepted a re-attempt from us and the parcel
        was not returned. The sandbox never reports a delivery, so this is an
        upper limit on the real figure, and the console says so.
        """
        with self.db.session() as s:
            rows = s.execute(select(Conversation.id, Conversation.status, Conversation.created_at, Conversation.resolved_at,
                                    Conversation.customer_replied_at).where(Conversation.source == source)).all()
            ok = s.execute(select(TmsWrite.conversation_id, TmsWrite.action).join(Conversation).where(
                Conversation.source == source, TmsWrite.status == "ok")).all()
            contacted = set(s.scalars(select(Message.conversation_id).join(Conversation).where(
                Conversation.source == source, Message.sender == "agent").distinct()))
            sent = s.scalar(select(func.count(Message.id)).join(Conversation).where(
                Conversation.source == source, Message.sender != "customer"))
            ours = Event.conversation_id.in_(select(Conversation.id).where(Conversation.source == source))
            desk_cases = s.scalar(select(func.count(Event.conversation_id.distinct())).where(
                Event.type.in_(("CONVERSATION_NEEDS_DESK", "DESK_TOOK_OVER")), ours))
            ai_readings = s.scalar(select(func.count(Event.id)).where(Event.type == "AI_READ", ours))
        did = lambda action: {i for i, a in ok if a == action}
        returned, rescued = did("rto"), did("reattempt") - did("rto")
        minutes = [(utc(r.resolved_at) - utc(r.created_at)).total_seconds() / 60 for r in rows if r.resolved_at]
        share = lambda part: round(100 * part / len(contacted), 1) if contacted else 0.0
        resolved = sum(r.resolved_at is not None for r in rows)
        replied = sum(r.customer_replied_at is not None for r in rows)
        return {"contacted": len(contacted), "replied": replied, "replied_percent": share(replied),
                "resolved": resolved, "resolved_percent": share(resolved),
                "rescued": len(rescued), "rescued_percent": share(len(rescued)), "returned": len(returned),
                "messages_sent": sent, "handed_to_desk": desk_cases, "ai_readings": ai_readings,
                "cost": cost(self.prices, messages=sent, desk_cases=desk_cases, rescued=len(rescued), ai_readings=ai_readings),
                "median_minutes_to_resolve": round(median(minutes), 1) if minutes else None,
                "status": {name: sum(r.status == name for r in rows) for name in
                           (WAITING, NEEDS_DESK, HUMAN, RESOLVED, "closed", OPTED_OUT)}}

    def dashboard(self, source: str = "pilot") -> dict[str, Any]:
        """The metrics, the same results split by reason, language and brand, and what happened last."""
        c = Conversation
        with self.db.session() as s:
            rows = s.execute(select(c.id, c.language, c.order["reason"].as_string(), c.order["brand"].as_string(),
                                    c.customer_replied_at).where(c.source == source)).all()
            ok = s.execute(select(TmsWrite.conversation_id, TmsWrite.action).join(Conversation).where(
                c.source == source, TmsWrite.status == "ok")).all()
            # Left out: first contacts, which would push everything else off, and what a TMS line already says.
            latest = s.execute(select(Event, c.order["name"].as_string(), c.order["brand"].as_string()).join(
                Conversation, Event.conversation_id == c.id).where(
                c.source == source, Event.type.not_in(ROUTINE)).order_by(Event.id.desc()).limit(5)).all()
        returned = {i for i, action in ok if action == "rto"}
        rescued = {i for i, action in ok if action == "reattempt"} - returned

        def split(name: Callable) -> list[dict[str, Any]]:
            groups: dict[str, dict[str, Any]] = {}
            for row in rows:
                group = groups.setdefault(name(row), {"name": name(row), "customers": 0, "replied": 0, "rescued": 0, "returned": 0})
                group["customers"] += 1
                group["replied"] += row.customer_replied_at is not None
                group["rescued"] += row.id in rescued
                group["returned"] += row.id in returned
            return sorted(groups.values(), key=lambda g: (-g["customers"], g["name"]))

        return {"metrics": self.metrics(source),
                "groups": {"reason": split(lambda r: r[2]), "language": split(lambda r: r.language), "brand": split(lambda r: r[3])},
                "activity": [{"id": e.id, "conversation_id": e.conversation_id, "name": name, "brand": brand,
                              "event": e.type, "detail": e.detail, "at": iso(e.at)} for e, name, brand in latest]}

    # -- settings per brand ---------------------------------------------------------

    def brands(self) -> dict[str, Any]:
        """Every brand we have had a customer for, with its settings, and how each tone sounds."""
        with self.db.session() as s:
            names = s.scalars(select(Conversation.order["brand"].as_string()).distinct()).all()
            saved = {row.brand: row for row in s.scalars(select(BrandSettings))}
        return {"brands": [self._brand(name, saved.get(name)) for name in sorted({*names, *saved}, key=str.lower)],
                "ai_model": self.service.reader is not None,
                "examples": {tone: say("hello", "en", tone, name="Asha", brand="{brand}", item="Kurta", amount=399) for tone in TONES}}

    @staticmethod
    def _brand(name: str, row: BrandSettings | None) -> dict[str, Any]:
        rules = row or STANDARD
        return {"name": name, "tone": rules.tone, "languages": list(rules.languages), "actions": list(rules.actions),
                "answers": list(rules.answers), "notes": rules.notes,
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
            old = s.get(BrandSettings, name)
            s.merge(BrandSettings(brand=name, tone=tone, languages=languages, actions=actions, changed_at=self.service._now(), changed_by=by,
                                  answers=answers if answers is not None else old.answers if old else [],
                                  notes=notes.replace("\x00", "").strip() if notes is not None else old.notes if old else ""))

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

    # -- acting. `by` is who did it, kept in the timeline; empty for the shared login. ----

    def take_over(self, conversation_id: str, by: str = "") -> None:
        self._set_status(conversation_id, HUMAN, "DESK_TOOK_OVER", by)

    def hand_back(self, conversation_id: str, by: str = "") -> None:
        self._set_status(conversation_id, WAITING, "DESK_HANDED_BACK", by, only_from=HUMAN)

    def resolve(self, conversation_id: str, by: str = "") -> None:
        self._set_status(conversation_id, RESOLVED, "DESK_RESOLVED", by, only_from=HUMAN)

    def send(self, conversation_id: str, text: str, sure: bool = False, by: str = "") -> None:
        text = text.strip()
        if not text:
            raise NotAllowed("Write a message first.")
        if offers_money(text) and not sure:
            raise NeedsConfirmation("This mentions a discount, refund or free delivery. Nobody may promise those. Send it anyway?")
        with self.service._lock(conversation_id), self.db.session() as s:
            c = self._get(s, conversation_id)
            self._must_be_ours(c)
            c.updated_at = self.service._now()
            s.add(Message(conversation_id=c.id, sender="desk", text=text[:1000], at=c.updated_at))
            if by:
                self.service._event(s, c, "DESK_WROTE", f"by {by}")

    def act(self, conversation_id: str, action: str, day: date | None = None, slot: str | None = None,
            by: str = "") -> None:
        """Book a re-attempt or confirm a return, through the same safe write path as the agent."""
        if action == "reattempt":
            if day not in dates.bookable_days() or slot not in dates.open_slots(day):
                raise NotAllowed("That day or time cannot be booked.")
            payload = {"date": day.isoformat(), "slot": slot, "note": "Booked by the NDR desk"}
        elif action == "rto":
            payload = {"reason": "Confirmed by the NDR desk"}
        else:
            raise NotAllowed("Unknown action.")
        with self.service._lock(conversation_id):
            with self.db.session() as s:
                c = self._get(s, conversation_id)
                self._must_be_ours(c)
                if "rto" in c.state["done"]:
                    raise NotAllowed("This order is already going back to the brand.")
                if action == "reattempt" and c.state["booked"] == {"date": payload["date"], "slot": slot}:
                    raise NotAllowed("That slot is already booked.")
                if by:
                    self.service._event(s, c, "DESK_ASKED_FOR_RETURN" if action == "rto" else "DESK_ASKED_FOR_REATTEMPT", f"by {by}")
            results = self.service._write(c, [(action, payload)])  # an address that still waited may go first
            result = results[-1]
            self.service._remember(conversation_id, [r for r in results if r.outcome == "ok"])
            if result.outcome == "ok":
                with self.db.session() as s:
                    c = self._get(s, conversation_id)
                    c.resolved_at = c.resolved_at or self.service._now()
                    order = Order(**c.order)
                    self.service._say(s, c, done(order, result, c.language, self.service.rules(s, order)))  # so the customer knows it too
            elif result.outcome == "unknown":
                raise NotAllowed("The TMS did not confirm it. It will be retried automatically; do not book it again.")
            else:
                raise NotAllowed(f"The TMS refused it ({result.code}).")

    def _set_status(self, conversation_id: str, status: str, event: str, by: str = "", only_from: str | None = None) -> None:
        with self.service._lock(conversation_id), self.db.session() as s:
            c = self._get(s, conversation_id)
            if c.status == OPTED_OUT:
                raise NotAllowed("This customer opted out. Nobody may message them.")
            if c.forgotten:
                raise NotAllowed("This conversation is too old. Its details were deleted.")
            if only_from:
                self._must_be_ours(c)
            if c.status == status:
                return
            c.status, c.updated_at = status, self.service._now()
            c.state = {**c.state}
            hand_over(c.state, to_desk=False)
            if status == RESOLVED:
                c.resolved_at = c.resolved_at or c.updated_at
            self.service._event(s, c, event, f"by {by}" if by else "")

    @staticmethod
    def _must_be_ours(c: Conversation) -> None:
        if c.status == OPTED_OUT:
            raise NotAllowed("This customer opted out. Nobody may message them.")
        if c.status != HUMAN:
            raise NotAllowed("Take over the conversation first.")

    @staticmethod
    def _get(s, conversation_id: str) -> Conversation:
        c = s.get(Conversation, conversation_id)
        if c is None:
            raise NotFound(conversation_id)
        return c


def iso(value: datetime) -> str:
    return utc(value).isoformat()
