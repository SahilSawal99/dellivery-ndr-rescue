"""Joins the agent to the database and the TMS: opens conversations, answers messages, reminds once."""
import logging
from collections.abc import Callable
from dataclasses import asdict, replace
from datetime import datetime, timedelta
from functools import partial

from sqlalchemy import delete, select, update

from . import agent, whatsapp
from .agent import CLOSED, HUMAN, NEEDS_DESK, OPTED_OUT, RESOLVED, WAITING, Order
from .bookings import GIVE_UP, QUICK_TRIES, Bookings
from .brands import Rules
from .core import BOOKED, DELIVERED, FAILED_AGAIN, ON_ITS_WAY, OUTCOMES, SAMPLE, SHARED, NotFound, Unconfirmed, _moment
from .db import (
    BrandSettings,
    Claim,
    Consent,
    Conversation,
    Message,
    OptOut,
    new_id,
    utc,
)
from .guard import is_trick
from .masking import hash_phone
from .outcomes import Outcomes
from .replies import LANGUAGES, say
from .retention import Retention
from .shared import Busy
from .tms import TmsRejected
from .understand import understand

log = logging.getLogger(__name__)
MAX_MESSAGE = 1000
READ_BY = {"ai": "AI_READ", "app": "APP_READ", "brand": "BRAND_ANSWERED"}
__all__ = ["DELIVERED", "GIVE_UP", "OUTCOMES", "QUICK_TRIES", "SAMPLE", "SHARED", "NotFound", "Service", "Unconfirmed"]


class Service(Bookings, Outcomes, Retention):
    # -- starting ---------------------------------------------------------------

    def start(self, awb: str, api_key: str, *, ndr: dict | None = None, source: str = "pilot",
              standard_rules: bool = False, once: bool = False) -> tuple[str, list[str]]:
        """
        Open the conversation for a shipment's NDR and return the first message.

        A customer who opted out gets a conversation with no messages. The
        sandbox gives every test NDR the same phone number, so conversations
        from the test hooks (source "test") use only the shipment's own flag.

        `once` is for NDRs that reach us by themselves, by polling or a webhook: each
        opens one conversation at most, however often and wherever it arrives.
        """
        owner = self.vault.fingerprint(api_key)
        greeted, seen = f"greeted:{owner}:{awb}", lambda ndr: f"ndr:{'pilot' if source == 'pilot' else owner}:{ndr['ndr_id']}"
        with self._lock(f"start:{awb}"):
            with self.db.session() as s:
                claims = [greeted, seen(ndr)] if once and ndr else [greeted]
                for claim in s.scalars(select(Claim).where(Claim.name.in_(claims))):
                    if claim.name != greeted or self._unanswered(s, claim.conversation_id):
                        return claim.conversation_id, self._agent_texts(s, claim.conversation_id)  # do not greet twice

            tms = self.tms(api_key)
            ndr = ndr or tms.get_ndr(awb)
            if ndr is None:
                raise NotFound(awb)
            shipment = tms.get_shipment(awb)
            customer, items = ndr["customer"], ndr.get("items") or [{}]
            first_name, *other_names = (customer.get("name") or "").split() or [""]
            order = Order(brand=ndr["brand"], item=items[0].get("name", "your item"), amount=ndr["cod_amount"],
                          reason=ndr["reason_code"], remark=ndr.get("courier_remark") or "",
                          city=ndr["address"]["city"], pincode=str(ndr["address"].get("pincode") or "")[:10], line1=ndr["address"]["line1"],
                          name=first_name, surname=" ".join(other_names), standard_rules=standard_rules)
            language = customer.get("preferred_language")
            language = language if language in LANGUAGES else None
            state = agent.new_state()
            state["booked"] = shipment.get("next_attempt")
            state["awaiting"] = "change" if state["booked"] else "start"
            phone_hash = hash_phone(customer["phone"])
            on_whatsapp = self.channel is not None and source == "pilot" and self.channel.may_write_to(customer["phone"])
            with self.db.session() as s:
                rules = self.rules(s, order)
                not_asked = on_whatsapp and self.consent_required and s.get(Consent, phone_hash) is None
                on_whatsapp = on_whatsapp and not not_asked
                opted_out = shipment.get("opted_out") or (source == "pilot" and s.get(OptOut, phone_hash))
                returned = shipment["status"] == "RTO_CONFIRMED"
                # Two servers can both have come this far. Only one of them gets the claims.
                new = new_id()
                for name in (greeted, seen(ndr)):
                    holder = self._claim(s, name, new)
                    if holder != new and (once if name != greeted else self._unanswered(s, holder)):
                        s.execute(delete(Claim).where(Claim.conversation_id == new))
                        return holder, self._agent_texts(s, holder)
                    s.execute(update(Claim).where(Claim.name == name).values(conversation_id=new))
                if once and (talking := self._talking(s, awb)):
                    s.execute(update(Claim).where(Claim.conversation_id == new).values(conversation_id=talking.id))
                    self._event(s, talking, "DELIVERY_FAILED_AGAIN", order.reason)
                    self._set_outcome(s, talking, FAILED_AGAIN if talking.outcome in (BOOKED, ON_ITS_WAY) else "")
                    return talking.id, []
                conversation = Conversation(
                    id=new, awb=awb, ndr_id=ndr["ndr_id"], source=source, credential_id=self.vault.store(s, api_key),
                    phone_hash=phone_hash, order=asdict(order), state=state,
                    language=rules.language(language or "en"), created_at=self._now(), updated_at=self._now(),
                    channel="whatsapp" if on_whatsapp else "web", failed_at=_moment(ndr.get("attempted_at")),
                    status=OPTED_OUT if opted_out else CLOSED if returned else WAITING)
                s.add(conversation)
                s.flush()
                self._event(s, conversation, "NDR_RECEIVED", order.reason)
                if conversation.status == WAITING and not_asked:
                    self.to_desk(s, conversation, "no consent for WhatsApp on record, so nobody wrote to them")
                elif conversation.status == WAITING:
                    if on_whatsapp:
                        self.channel.remember(customer["phone"])
                    order.name or not on_whatsapp or (order := replace(order, name="customer"))  # Meta refuses an empty name
                    self._say(s, conversation, agent.opening(order, language, state["booked"], rules), whatsapp.opening(
                        conversation.language, rules.tone, agent.first_question(order, language, state["booked"], rules),
                        name=order.name, brand=order.brand, item=order.item, amount=order.amount))
                    self._event(s, conversation, "CUSTOMER_CONTACTED", conversation.language)
                if once:
                    for before in s.scalars(select(Conversation).where(
                            Conversation.awb == awb, Conversation.source == "pilot", Conversation.id != new,
                            Conversation.outcome.in_((BOOKED, ON_ITS_WAY)))):
                        self._set_outcome(s, before, FAILED_AGAIN)  # what we booked did not work out
                return conversation.id, self._agent_texts(s, conversation.id)

    @staticmethod
    def _unanswered(s, conversation_id: str) -> bool:
        c = s.get(Conversation, conversation_id)
        return c is not None and c.status == WAITING and c.customer_replied_at is None

    @staticmethod
    def _talking(s, awb: str) -> Conversation | None:
        """The parcel's open conversation. Another failed delivery belongs in it, not in a second chat."""
        return s.scalars(select(Conversation).where(Conversation.awb == awb, Conversation.source == "pilot", Conversation.status.in_(
            (WAITING, NEEDS_DESK, HUMAN))).order_by(Conversation.created_at.desc())).first()

    # -- one customer message -----------------------------------------------------

    def receive(self, conversation_id: str, text: str, kind: str = "text", came_as: str = "",
                finished: Callable[..., None] = lambda s: None) -> list[str]:
        """
        Handle one message completely, TMS writes included, and return the replies. `kind` can be a photo, a voice message...

        A message from a queue has an id, `came_as`. If the server dies halfway, it comes again: it is
        then written down once, a booking gets its old key, and `finished` is part of the
        transaction that saves the replies, so nobody is answered twice.
        """
        text = text[:MAX_MESSAGE]
        with self.db.session() as s:
            if s.get(Conversation, conversation_id) is None:  # before the lock, which is kept for ever
                raise NotFound(conversation_id)
        with self._lock(conversation_id):
            with self.db.session() as s:
                c = s.get(Conversation, conversation_id)
                if c is None or c.forgotten or c.source == SAMPLE:
                    raise NotFound(conversation_id)
                self.write_down(s, c.id, text, kind, came_as)
                c.customer_replied_at = c.updated_at = self._now()
                if c.status == OPTED_OUT or (c.status == HUMAN and not (kind == "text" and understand(text).stop)):
                    finished(s)
                    return []  # opted out: never again. Human: the desk is talking, but STOP still counts.
                order = Order(**c.order)
                rules = self.rules(s, order)
                if c.source == "pilot" and self.paused(s) and not (kind == "text" and understand(text).stop):
                    replies = []
                    if c.status != NEEDS_DESK:  # told once that a person will answer
                        c.state = {**c.state}
                        agent.hand_over(c.state)
                        self.to_desk(s, c, "the agent is paused")
                        self._say(s, c, replies := say("to_desk", rules.language(c.language)))
                        replies = [replies]
                    finished(s)
                    return replies

            state, tms = dict(c.state), self._tms_of(c)
            ask_ai = partial(self.reader.read, conversation_id, rules=rules, brand=order.brand) if self.reader else None
            if kind == "text":
                step, language = agent.handle(order, state, text, c.language, self._pincode_check(tms), rules, ask_ai)
            else:
                step, language = agent.unreadable(order, state, kind, c.language, rules), c.language
            reading = step.reading
            if any(action == "opt_out" for action, _ in step.writes):
                return self._stop(c, order, state, language, rules, finished)
            if step.writes:
                step = agent.finish(order, state, language, self._write(c, step.writes), rules)

            with self.db.session() as s:
                c = s.get(Conversation, conversation_id)
                if reading and (reading.by == "ai" or reading.intent != "unclear"):
                    sure = f", {reading.chance:.0%} sure" if reading.chance else ""
                    self._event(s, c, READ_BY[reading.by], f"{reading}{sure}")
                    self.monitor.count("own_reader", reading.by == "app")
                if is_trick(text):
                    self._event(s, c, "SUSPICIOUS_MESSAGE", "it gives orders to a machine, so no AI was asked")
                    self.monitor.count("suspicious")
                for wish in ("leave_with", "about_call", "about_change"):
                    if state.get(wish) != c.state.get(wish):
                        self._event(s, c, "WISH_FOR_THE_COURIER", state[wish])
                self._about_the_courier(s, c, state)
                c.ai_cost_usd += (reading and reading.cost) or 0
                self._save(s, c, state, language, step)
                finished(s)
                return step.replies

    def is_a_test(self, conversation_id: str) -> bool:
        with self.db.session() as s:
            return s.scalar(select(Conversation.source).where(Conversation.id == conversation_id)) == "test"

    def _stop(self, c: Conversation, order: Order, state: dict, language: str, rules: Rules, finished: Callable[..., None]) -> list[str]:
        """STOP counts from this moment, whatever becomes of us or of the TMS. So it is saved first, and then the TMS hears of it."""
        step = agent.finish(order, state, language, [agent.WriteResult("opt_out", "ok", {})], rules)
        with self.db.session() as s:
            row = s.get(Conversation, c.id)
            stopped_already = row.status == OPTED_OUT  # in another chat, a moment ago: that one has told the TMS
            self._about_the_courier(s, row, state)
            self._save(s, row, state, language, step)
            if not stopped_already:
                self._opt_out_saved(s, row)
            finished(s)
        self._write(c, [("opt_out", {})])
        return step.replies

    def _about_the_courier(self, s, c: Conversation, state: dict) -> None:
        if state.get("about_courier") != c.state.get("about_courier"):
            self._event(s, c, "ABOUT_THE_COURIER", state["about_courier"])

    def write_down(self, s, conversation_id: str, text: str, kind: str = "text", came_as: str = "") -> None:
        """What the customer said, once."""
        if not came_as or s.scalar(select(Message.id).where(Message.wamid == came_as, Message.sender == "customer").limit(1)) is None:
            s.add(Message(conversation_id=conversation_id, sender="customer", at=self._now(), wamid=came_as or None,
                          text=text if kind == "text" else f"[{kind}] {text}".strip()))

    def _save(self, s, c: Conversation, state: dict, language: str, step: agent.Step) -> None:
        self.locks.check(c.id, s)
        if c.status == OPTED_OUT:
            step.replies.clear()  # they said STOP in another chat a moment ago
            return
        if step.status != c.status:
            self._event(s, c, f"CONVERSATION_{step.status.upper()}", step.note)
        if step.status == NEEDS_DESK and c.status != NEEDS_DESK:
            self._escalated(c, step.note)
        elif c.status == NEEDS_DESK and step.status != NEEDS_DESK:
            c.desk_since = None  # the customer and the agent solved it before a person came
        c.state, c.language, c.status = state, language, step.status
        if step.status == RESOLVED and c.resolved_at is None:
            c.resolved_at = self._now()
        if step.status == OPTED_OUT and c.source == "pilot":
            self._stop_other_chats(s, c)
        for reply in step.replies:
            self._say(s, c, reply)

    # -- background work ---------------------------------------------------------------

    def send_due_reminders(self) -> int:
        """Silence, at any point of the chat: one reminder. Still silent: the desk. Never a second reminder."""
        cutoff, count = self._now() - self.reminder_after, 0
        with self.db.session() as s:
            if self.paused(s):
                return 0
            ids = s.scalars(select(Conversation.id).where(
                Conversation.status == WAITING, Conversation.updated_at <= cutoff, Conversation.source != SAMPLE)).all()
        for conversation_id in ids:
            try:
                count += self._remind(conversation_id, cutoff)
            except Busy:
                continue  # they are writing at this moment
            except Exception:
                log.exception("a reminder could not be sent")
        return count

    def _remind(self, conversation_id: str, cutoff: datetime) -> bool:
        with self._lock(conversation_id), self.db.session() as s:
            self.locks.check(conversation_id, s)
            c = s.get(Conversation, conversation_id)
            if c.status != WAITING or utc(c.updated_at) > cutoff:
                return False
            if c.state["awaiting"] == "stop":  # they were tired of our messages, and did not write the word STOP: not one more
                self.to_desk(s, c, "may not want any more messages")
            elif c.reminded_at is None:
                c.reminded_at = self._now()
                order, rules = Order(**c.order), self.rules(s, Order(**c.order))
                language = rules.language(c.language)
                text = say("reminder", language, rules.tone, brand=order.brand)
                if c.customer_replied_at:
                    text += " " + agent.open_question(order, c.state, language, rules)
                self._say(s, c, text, whatsapp.template("reminder", language, order.brand, tone=rules.tone))
                self._event(s, c, "REMINDER_SENT")
            else:
                self.to_desk(s, c, "went quiet halfway" if c.customer_replied_at else "no reply after one reminder")
            return True

    def poll_ndrs(self, api_key: str, *, per_run: int = 10, max_contacts: int = 100) -> int:
        """
        Contact customers with a new failed delivery, newest first.

        Two pages a run: the last one, where new NDRs appear, and one from the
        backlog, moving towards older ones and then starting again. With
        `per_run` contacts this uses about 13 of the 30 requests a minute,
        leaving the rest for customers who are replying.
        """
        with self.db.session() as s:
            if self.held_back or self.paused(s):
                self.outreach, self._polled_at = "not ready" if self.held_back else "paused", self._now()
                return 0
        left = self._contacts_left(max_contacts)
        budget, started = min(per_run, left), 0
        if budget <= 0:
            if self.outreach != "limit reached":
                log.warning("contacted %s customers, the most allowed (MAX_AUTO_CONTACTS), so new ones are not contacted", max_contacts - left)
            self.outreach, self._polled_at = "limit reached", self._now()
            return 0
        self.outreach = "on"
        tms = self.tms(api_key)
        rows, last_page = tms.newest_page()
        if self._backlog_page is None or self._backlog_page >= last_page or last_page > self._last_page:
            self._backlog_page = last_page - 1  # many new ones at once fill more than the last page
        self._last_page = last_page
        if self._backlog_page >= 1:
            backlog, _ = tms.newest_page(self._backlog_page)
            if not self._unseen(backlog, api_key):
                self._backlog_page = self._backlog_page - 1 or None
            rows += backlog
        for ndr in self._unseen(rows, api_key)[:budget]:
            try:
                self.start(ndr["awb"], api_key, ndr=ndr, once=True)
                started += 1
            except (TmsRejected, KeyError, TypeError, AttributeError, IndexError) as exc:  # one bad record must not stop the others
                log.warning("skipped NDR %s: %s", ndr["ndr_id"], type(exc).__name__)
                self._bad_ndrs[ndr["ndr_id"]] = self._bad_ndrs.get(ndr["ndr_id"], 0) + 1
        self._polled_at = self._now()
        return started

    def outreach_is_stuck(self) -> bool:
        """New customers have not been looked for in over an hour, although they should be."""
        return self.outreach == "on" and self._now() - self._polled_at > timedelta(hours=1, minutes=5)

    def _unseen(self, rows: list[dict], api_key: str) -> list[dict]:
        """Leaves out the test shipments we made ourselves, but not what other keys did through the test hooks."""
        with self.db.session() as s:
            names = {f"ndr:{owner}:{r['ndr_id']}": r["ndr_id"] for r in rows for owner in ("pilot", self.vault.fingerprint(api_key))}
            seen = {names[name] for name in s.scalars(select(Claim.name).where(Claim.name.in_(names)))}
            removed = set(s.scalars(select(BrandSettings.brand).where(BrandSettings.active.is_(False))))
        given_up = {ndr_id for ndr_id, times in self._bad_ndrs.items() if times >= 3}
        return [r for r in rows if r["ndr_id"] not in seen | given_up and r.get("brand") not in removed
                and self.only_brand in ("", r.get("brand"))]
