"""What the ops desk can see and do. Used by the console's API."""
import re
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from sqlalchemy import case, func, select

from . import agent, backup, dates
from .agent import HUMAN, NEEDS_DESK, OPTED_OUT, RESOLVED, WAITING, Order, done, hand_over, suggestions
from .bookings import state_of
from .brand_desk import BrandDesk
from .brands import one_line
from .charts import Charts
from .db import AuditLog, Conversation, Incoming, Message, Note, TmsWrite, WebhookEvent, utc
from .desk_core import NeedsConfirmation, NotAllowed, Taken, iso
from .escalation import HIGH, NORMAL, PRIORITIES, RESOLUTIONS
from .masking import hash_phone
from .service import SHARED, NotFound, Unconfirmed
from .shared import Busy
from .summary import tell
from .understand import offers_money

MAX_NOTES = 100
PHONE_KEY = "phone:"
SLOW = {"webhooks": timedelta(minutes=10), "incoming": timedelta(minutes=5), "outgoing": timedelta(minutes=10)}  # when a queue is too slow
__all__ = ["Desk", "NeedsConfirmation", "NotAllowed", "Taken"]


class Desk(Charts, BrandDesk):
    backups_expected = False  # in production

    # -- reading ------------------------------------------------------------------

    def conversations(self, *, status: str = "", reason: str = "", language: str = "", brand: str = "",
                      search: str = "", source: str = "pilot", only: str = "", outcome: str = "", by: str = "",
                      limit: int = 100, skip: int = 0) -> dict[str, Any]:
        """The live list: cases that need a person first, the longest waiting on top, then the most recent."""
        query = select(Conversation).where(Conversation.source == source)
        for column, value in ((Conversation.status, status), (Conversation.language, language),
                              (Conversation.order["reason"].as_string(), reason),
                              (Conversation.order["brand"].as_string(), brand)):
            if value:
                query = query.where(column == value)
        if search.startswith(PHONE_KEY):
            query = query.where(Conversation.phone_hash == search.removeprefix(PHONE_KEY), Conversation.phone_hash != "")
        elif search:
            term = search.strip()
            query = query.where(Conversation.awb.icontains(term, autoescape=True)
                                | Conversation.order["name"].as_string().icontains(term, autoescape=True))
        if only == "mine":
            query = query.where(Conversation.assigned_to == (by or SHARED), Conversation.status.in_((NEEDS_DESK, HUMAN)))
        if only == "late":
            query = query.where(Conversation.status == NEEDS_DESK, Conversation.desk_since < self.service._now() - timedelta(minutes=self.sla))
        if only == "risk":
            query = query.where(self._at_risk())
        if only == "urgent":
            query = query.where(Conversation.status == NEEDS_DESK, Conversation.priority == HIGH)
        if only == "replied":
            query = query.where(Conversation.customer_replied_at.is_not(None))
        if only == "open":
            query = query.where(Conversation.status.in_((WAITING, NEEDS_DESK, HUMAN)))
        if only == "people":
            query = query.where(Conversation.status.in_((NEEDS_DESK, HUMAN)))
        if outcome:
            query = query.where(Conversation.outcome == outcome)
        waits, first = Conversation.status == NEEDS_DESK, Conversation.priority == HIGH
        urgent = case((waits & first, 0), (waits, 1), (Conversation.status == HUMAN, 2), else_=3)
        with self.db.session() as s:
            total = s.scalar(select(func.count()).select_from(query.subquery()))
            waiting_longest = case((Conversation.status == NEEDS_DESK, func.coalesce(Conversation.desk_since, Conversation.updated_at)))
            order = (urgent, waiting_longest, Conversation.updated_at.desc(), Conversation.awb, Conversation.id)
            rows = s.scalars(query.order_by(*order).offset(skip).limit(limit)).all()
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
            writes = s.scalars(select(TmsWrite).where(TmsWrite.conversation_id == c.id).order_by(TmsWrite.id)).all()
            order, source = Order(**c.order), c.source
            rules, new = self.service.rules(s, order), c.state.get("saved_address") or {}
            story = tell(c, writes, self._first_told(s, Conversation.id == c.id).get(c.id), self.service._now(), self.sla)
            detail = {**self._summary(c), "story": story, "order": c.order, "may": list(rules.actions),
                      "new_address": ", ".join(filter(None, (new.get(part) for part in ("line1", "landmark", "pincode")))),
                      "suggestions": suggestions(order, c.state, c.status, c.language, rules),
                      "pending_writes": [w.action for w in writes if w.status == "pending"],
                      "changes": [{"what": w.action, "state": state_of(w), "tries": w.attempts, "problem": w.problem, "key": w.idempotency_key,
                                   "wish": f"{w.payload['date']} {w.payload['slot']}" if w.action == "reattempt" else "",
                                   "asked_at": iso(w.created_at), "tried_at": iso(w.tried_at) if w.tried_at else None} for w in writes],
                      "tms_status": c.tms_status,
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
            payload = {"date": day.isoformat(), "slot": slot}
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
                if action == "reattempt":
                    payload["note"] = agent.note_for_the_courier(c.state, "Booked by the NDR desk")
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
            elif result.code == "PARCEL_CLOSED":
                raise NotAllowed(f"The TMS says this parcel was {result.response['parcel']} already, so nothing was changed.")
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
            c.state.pop("untold", None)  # a person knows now what they wish for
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

    def assign_many(self, ids: list[str], to: str, people: list[str], by: str = "") -> dict[str, Any]:
        """Each on its own, so that one that cannot be given does not hold up the rest."""
        given, left = [], []
        for conversation_id in dict.fromkeys(ids):
            try:
                self.assign(conversation_id, to, people, by)
                given.append(conversation_id)
            except (NotAllowed, NotFound, Busy) as exc:
                why = str(exc) if isinstance(exc, NotAllowed) else "It is not there, or somebody is working on it."
                left.append({"id": conversation_id, "why": why})
        return {"assigned": given, "not_assigned": left}

    @staticmethod
    def phone_key(phone: str) -> str:
        return PHONE_KEY + hash_phone(phone)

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
                        older(Message, Message.delivery == "new", Message.at < now - SLOW["outgoing"]),
                    "WhatsApp messages of the last day that nobody has confirmed":
                        older(Message, Message.delivery == "unknown", Message.at < now - SLOW["outgoing"], Message.at > now - timedelta(days=1))}
            late = s.scalar(select(func.count(Conversation.id)).where(
                Conversation.source == "pilot", Conversation.status == NEEDS_DESK,
                Conversation.customer_replied_at.is_not(None),  # who never wrote is a call to make, but is not waiting for us
                Conversation.desk_since < service._now() - timedelta(minutes=self.sla)))
            paused, no_backup = service.paused(s), self.backups_expected and backup.overdue(s, service._now())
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
                                                 ai_paused=ai == "paused", given_up=dead, slow=slow, paused=paused, no_backup=no_backup)}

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

