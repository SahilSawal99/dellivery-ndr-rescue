"""Joins the agent to the database and the TMS."""
import logging
import threading
from collections import defaultdict
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from functools import partial

from sqlalchemy import func, or_, select, update

from . import agent, dates
from .agent import CLOSED, HUMAN, NEEDS_DESK, OPTED_OUT, RESOLVED, WAITING, Order, WriteResult
from .brands import STANDARD, Answer, Rules
from .db import BrandSettings, Conversation, Database, Event, Message, OptOut, TmsWrite, utc
from .masking import hash_phone
from .reader import Reader
from .replies import LANGUAGES, say
from .tms import TmsClient, TmsRejected, TmsUnavailable
from .understand import understand

log = logging.getLogger(__name__)
MAX_MESSAGE = 1000
READ_BY = {"ai": "AI_READ", "app": "APP_READ", "brand": "BRAND_ANSWERED"}
SEND_ORDER = ("opt_out", "address", "prepaid", "reattempt", "rto")  # a booking to the wrong address would only fail again


def _decision(payload: dict) -> dict:
    """What was decided, without the remark about who decided it."""
    return {k: v for k, v in payload.items() if k not in ("note", "reason")}


class NotFound(Exception):
    pass


def rules_of(row: BrandSettings) -> Rules:
    return Rules(row.tone, tuple(row.languages), tuple(row.actions), tuple(map(Answer.load, row.answers)), row.notes)


class Service:
    def __init__(self, db: Database, make_tms: Callable[[str], TmsClient], reminder_after: timedelta, reader: Reader | None = None) -> None:
        self.db, self._make_tms, self.reminder_after, self.reader = db, make_tms, reminder_after, reader
        self._clients: dict[str, TmsClient] = {}
        # One message at a time per conversation: two quick replies must not both book.
        self._locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)
        self._guard = threading.Lock()
        self._backlog_page: int | None = None
        self._last_page = 0
        self._bad_ndrs: set[str] = set()  # could not be read, so do not try them on every run
        self.outreach = "off"  # for /ready
        self._polled_at = self._now()

    def tms(self, api_key: str) -> TmsClient:
        with self._guard:
            if api_key not in self._clients:
                if len(self._clients) >= 500:  # the test hooks accept any key, so do not keep them all
                    self._clients.pop(next(iter(self._clients)))
                self._clients[api_key] = self._make_tms(api_key)
            return self._clients[api_key]

    def _lock(self, name: str) -> threading.Lock:
        with self._guard:
            return self._locks[name]

    # -- starting ---------------------------------------------------------------

    def start(self, awb: str, api_key: str, *, ndr: dict | None = None, source: str = "pilot",
              standard_rules: bool = False) -> tuple[str, list[str]]:
        """
        Open the conversation for a shipment's NDR and return the first message.

        A customer who opted out gets a conversation with no messages. The
        sandbox gives every test NDR the same phone number, so conversations
        from the test hooks (source "test") use only the shipment's own flag.
        """
        with self._lock(f"start:{awb}"):
            with self.db.session() as s:
                existing = s.scalars(select(Conversation).where(
                    Conversation.awb == awb, Conversation.status == WAITING,
                    Conversation.customer_replied_at.is_(None))).first()
                if existing and existing.tms_api_key == api_key:
                    return existing.id, self._agent_texts(s, existing.id)  # do not greet twice

            tms = self.tms(api_key)
            ndr = ndr or tms.get_ndr(awb)
            if ndr is None:
                raise NotFound(awb)
            shipment = tms.get_shipment(awb)
            customer, items = ndr["customer"], ndr.get("items") or [{}]
            first_name, *other_names = (customer.get("name") or "").split() or [""]
            order = Order(brand=ndr["brand"], item=items[0].get("name", "your item"), amount=ndr["cod_amount"],
                          reason=ndr["reason_code"], remark=ndr.get("courier_remark") or "",
                          city=ndr["address"]["city"], line1=ndr["address"]["line1"],
                          name=first_name, surname=" ".join(other_names), standard_rules=standard_rules)
            language = customer.get("preferred_language")
            language = language if language in LANGUAGES else None
            state = agent.new_state()
            state["booked"] = shipment.get("next_attempt")
            state["awaiting"] = "change" if state["booked"] else "start"
            phone_hash = hash_phone(customer["phone"])

            with self.db.session() as s:
                rules = self.rules(s, order)
                opted_out = shipment.get("opted_out") or (source == "pilot" and s.get(OptOut, phone_hash))
                returned = shipment["status"] == "RTO_CONFIRMED"
                conversation = Conversation(
                    awb=awb, ndr_id=ndr["ndr_id"], source=source, tms_api_key=api_key, phone_hash=phone_hash, order=asdict(order), state=state,
                    language=rules.language(language or "en"), created_at=self._now(), updated_at=self._now(),
                    status=OPTED_OUT if opted_out else CLOSED if returned else WAITING)
                s.add(conversation)
                s.flush()
                self._event(s, conversation, "NDR_RECEIVED", order.reason)
                if conversation.status == WAITING:
                    self._say(s, conversation, agent.opening(order, language, state["booked"], rules))
                    self._event(s, conversation, "CUSTOMER_CONTACTED", conversation.language)
                return conversation.id, self._agent_texts(s, conversation.id)

    # -- one customer message -----------------------------------------------------

    def receive(self, conversation_id: str, text: str) -> list[str]:
        """Handle one message completely, TMS writes included, and return the replies."""
        text = text[:MAX_MESSAGE]
        with self.db.session() as s:
            if s.get(Conversation, conversation_id) is None:  # before the lock, which is kept for ever
                raise NotFound(conversation_id)
        with self._lock(conversation_id):
            with self.db.session() as s:
                c = s.get(Conversation, conversation_id)
                if c is None or c.forgotten:
                    raise NotFound(conversation_id)
                s.add(Message(conversation_id=c.id, sender="customer", text=text, at=self._now()))
                c.customer_replied_at = c.updated_at = self._now()
                if c.status == OPTED_OUT or (c.status == HUMAN and not understand(text).stop):
                    return []  # opted out: never again. Human: the desk is talking, but STOP still counts.
                order = Order(**c.order)
                rules = self.rules(s, order)

            state, tms = dict(c.state), self.tms(c.tms_api_key)
            ask_ai = partial(self.reader.read, conversation_id, rules=rules, brand=order.brand) if self.reader else None
            step, language = agent.handle(order, state, text, c.language, self._pincode_check(tms), rules, ask_ai)
            reading = step.reading
            if step.writes:
                step = agent.finish(order, state, language, self._write(c, step.writes), rules)

            with self.db.session() as s:
                c = s.get(Conversation, conversation_id)
                if reading and (reading.by == "ai" or reading.intent != "unclear"):
                    self._event(s, c, READ_BY[reading.by], str(reading))
                self._save(s, c, state, language, step)
                return step.replies

    def _save(self, s, c: Conversation, state: dict, language: str, step: agent.Step) -> None:
        if c.status == OPTED_OUT:
            step.replies.clear()  # they said STOP in another chat a moment ago
            return
        if step.status != c.status:
            self._event(s, c, f"CONVERSATION_{step.status.upper()}", step.note)
        c.state, c.language, c.status = state, language, step.status
        if step.status == RESOLVED and c.resolved_at is None:
            c.resolved_at = self._now()
        if step.status == OPTED_OUT and c.source == "pilot":
            self._stop_other_chats(s, c)
        for reply in step.replies:
            self._say(s, c, reply)

    def _stop_other_chats(self, s, c: Conversation) -> None:
        """STOP is about the person, not the parcel: end their other chats, and tell the TMS for those parcels too."""
        if s.get(OptOut, c.phone_hash) is None:
            s.add(OptOut(phone_hash=c.phone_hash, at=self._now()))
        for other in s.scalars(select(Conversation).where(Conversation.phone_hash == c.phone_hash, Conversation.source == "pilot",
                                                          Conversation.id != c.id, Conversation.status != OPTED_OUT, Conversation.tms_api_key != "")):
            other.status, other.updated_at = OPTED_OUT, self._now()
            self._event(s, other, "CONVERSATION_OPTED_OUT", "STOP in another chat")
            s.add(TmsWrite(conversation_id=other.id, awb=other.awb, action="opt_out", payload={}, created_at=self._now()))

    @staticmethod
    def _pincode_check(tms: TmsClient) -> Callable[[str], bool]:
        def check(pincode: str) -> bool:
            try:
                return tms.is_serviceable(pincode)
            except TmsUnavailable:
                return True  # the address write checks it again
        return check

    # -- writing to the TMS ---------------------------------------------------------

    def _write(self, c: Conversation, writes: list[tuple[str, dict]]) -> list[WriteResult]:
        """
        Save every write first, then send them in order, stopping at a failure.

        Each new decision gets a new key, because the TMS answers a reused key
        with the old result. But the same decision as last time gets its old key
        again: we may have crashed, or lost the response, after the TMS did it.
        That is what keeps one booking one booking.
        """
        with self.db.session() as s:
            last = {w.action: w for w in self._writes_of(s, c.id, "pending", "ok")}
            unfinished = {a: w for a, w in last.items() if w.status == "pending" and a != "opt_out"}
            rows = []
            for action, payload in writes:
                old = last.get(action)
                if old and _decision(old.payload) == _decision(payload):
                    rows.append(old)
                    unfinished.pop(action, None)
                else:
                    rows.append(TmsWrite(conversation_id=c.id, awb=c.awb, action=action, payload=payload, created_at=self._now()))
            final = {"rto", "opt_out"}  # these, and a change of mind about them, replace everything else
            keep = set() if final & {*unfinished, *(action for action, _ in writes)} else set(unfinished) - {action for action, _ in writes}
            for old in unfinished.values():
                if old.action in keep:
                    rows.append(old)  # a new address that waits must still arrive before the booking
                else:
                    old.status = "replaced"
            rows.sort(key=lambda w: SEND_ORDER.index(w.action))
            s.add_all(rows)
        return self._send_all(c, rows)

    def _send_all(self, c: Conversation, rows: list[TmsWrite]) -> list[WriteResult]:
        results = []
        for row in rows:
            result = self._send(c, row)
            results.append(result)
            if result.outcome == "rejected":
                with self.db.session() as s:  # never book a slot for an address that was refused
                    s.execute(update(TmsWrite).where(TmsWrite.id.in_([r.id for r in rows]),
                                                     TmsWrite.status == "pending").values(status="replaced"))
            if result.outcome != "ok":
                break
        return results

    @staticmethod
    def _writes_of(s, conversation_id: str, *status: str) -> list[TmsWrite]:
        return list(s.scalars(select(TmsWrite).where(
            TmsWrite.conversation_id == conversation_id, TmsWrite.status.in_(status)).order_by(TmsWrite.id)))

    def _send(self, c: Conversation, row: TmsWrite) -> WriteResult:
        try:
            response = self.tms(c.tms_api_key).write(row.awb, row.action, row.payload, row.idempotency_key)
            result = WriteResult(row.action, "ok", row.payload, response)
        except TmsRejected as exc:
            result = WriteResult(row.action, "rejected", row.payload, code=exc.code)
        except TmsUnavailable as exc:
            log.warning("TMS write %s for %s not confirmed: %s", row.action, row.awb, exc)
            return WriteResult(row.action, "unknown", row.payload)  # stays pending
        with self.db.session() as s:
            s.get(TmsWrite, row.id).status = result.outcome
            detail = {"reattempt": lambda p: f"{p['date']} {p['slot']}",
                      "address": lambda p: f"pincode {p['pincode']}"}.get(row.action, lambda p: "")(row.payload)
            self._event(s, c, f"TMS_{row.action.upper()}_{result.outcome.upper()}", detail or result.code)
        return result

    # -- background work ---------------------------------------------------------------

    def finish_pending_writes(self) -> int:
        """Complete writes that were left unconfirmed, with their original keys, and tell the customer."""
        with self.db.session() as s:
            waiting = s.scalars(select(TmsWrite.conversation_id).where(TmsWrite.status == "pending").distinct()).all()
        completed = 0
        for conversation_id in waiting:
            with self._lock(conversation_id):
                with self.db.session() as s:
                    c, rows = s.get(Conversation, conversation_id), self._writes_of(s, conversation_id, "pending")
                results = self._send_all(c, rows)
                completed += sum(r.outcome == "ok" for r in results)
                if results and results[-1].outcome != "unknown":
                    self._tell(c, results)
                else:
                    self._remember(conversation_id, [r for r in results if r.outcome == "ok"])
        return completed

    def _tell(self, c: Conversation, results: list[WriteResult]) -> None:
        """The customer was told "not confirmed yet", or nothing at all if we crashed. Now we know."""
        order, state = Order(**c.order), dict(c.state)
        # Not if a person is talking to them now, or if they have begun something else since.
        if c.status not in (WAITING, NEEDS_DESK) or not agent.is_open_decision(order, state, [(r.action, r.payload) for r in results]):
            self._remember(c.id, [r for r in results if r.outcome == "ok"])
            return
        with self.db.session() as s:
            step = agent.finish(order, state, c.language, results, self.rules(s, order))
            self._save(s, s.get(Conversation, c.id), state, c.language, step)

    def stuck_writes(self) -> int:
        """Writes the background job has not been able to finish for an hour. Someone should look."""
        with self.db.session() as s:
            return s.scalar(select(func.count(TmsWrite.id)).where(
                TmsWrite.status == "pending", TmsWrite.created_at < self._now() - timedelta(hours=1)))

    def _remember(self, conversation_id: str, results: list[WriteResult]) -> None:
        """Tell the agent about writes it did not make itself in this turn."""
        if not results:
            return
        with self.db.session() as s:
            c = s.get(Conversation, conversation_id)
            state = dict(c.state)
            for r in results:
                agent.note_done(state, r)
            c.state = state

    def send_due_reminders(self) -> int:
        """Silence, at any point of the chat: one reminder. Still silent: the desk. Never a second reminder."""
        cutoff, count = self._now() - self.reminder_after, 0
        with self.db.session() as s:
            ids = s.scalars(select(Conversation.id).where(Conversation.status == WAITING, Conversation.updated_at <= cutoff)).all()
        for conversation_id in ids:
            with self._lock(conversation_id), self.db.session() as s:
                c = s.get(Conversation, conversation_id)
                if c.status != WAITING or utc(c.updated_at) > cutoff:
                    continue
                if c.reminded_at is None:
                    c.reminded_at = self._now()
                    order, rules = Order(**c.order), self.rules(s, Order(**c.order))
                    language = rules.language(c.language)
                    text = say("reminder", language, rules.tone, brand=order.brand)
                    if c.customer_replied_at:
                        text += " " + agent.open_question(order, c.state, language, rules)
                    self._say(s, c, text)
                    self._event(s, c, "REMINDER_SENT")
                else:
                    c.status, c.updated_at = NEEDS_DESK, self._now()
                    self._event(s, c, "CONVERSATION_NEEDS_DESK", "went quiet halfway" if c.customer_replied_at else "no reply after one reminder")
                count += 1
        return count

    def poll_ndrs(self, api_key: str, *, per_run: int = 10, max_contacts: int = 100) -> int:
        """
        Contact customers with a new failed delivery, newest first.

        Two pages a run: the last one, where new NDRs appear, and one from the
        backlog, moving towards older ones and then starting again. With
        `per_run` contacts this uses about 13 of the 30 requests a minute,
        leaving the rest for customers who are replying.
        """
        with self.db.session() as s:
            contacted = s.scalar(select(func.count()).select_from(Conversation).where(Conversation.source == "pilot"))
        budget, started = min(per_run, max_contacts - contacted), 0
        if budget <= 0:
            if self.outreach != "limit reached":
                log.warning("contacted %s customers, the most allowed (MAX_AUTO_CONTACTS), so new ones are not contacted", contacted)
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
                self.start(ndr["awb"], api_key, ndr=ndr)
                started += 1
            except (TmsRejected, KeyError, TypeError, AttributeError, IndexError) as exc:  # one bad record must not stop the others
                log.warning("skipped NDR %s: %s", ndr["ndr_id"], type(exc).__name__)
                self._bad_ndrs.add(ndr["ndr_id"])
        self._polled_at = self._now()
        return started

    def outreach_is_stuck(self) -> bool:
        """New customers have not been looked for in over an hour, although they should be."""
        return self.outreach == "on" and self._now() - self._polled_at > timedelta(hours=1, minutes=5)

    def _unseen(self, rows: list[dict], api_key: str) -> list[dict]:
        """Leaves out the test shipments we made ourselves, but not what other keys did through the test hooks."""
        with self.db.session() as s:
            seen = set(s.scalars(select(Conversation.ndr_id).where(Conversation.ndr_id.in_([r["ndr_id"] for r in rows]), or_(
                Conversation.source == "pilot", Conversation.tms_api_key == api_key))))
        return [r for r in rows if r["ndr_id"] not in seen | self._bad_ndrs]

    def forget_old(self, days: int) -> int:
        """
        Remove personal data from conversations untouched for this many days:
        what was said, names, addresses, and the TMS key. What is left (reason,
        outcome, times) keeps the metrics right. Opt-outs are kept for ever, as
        a keyed hash, because STOP has no end date.
        """
        cutoff = self._now() - timedelta(days=days)
        with self.db.session() as s:
            old = s.scalars(select(Conversation).where(Conversation.updated_at < cutoff, Conversation.tms_api_key != "")).all()
            for c in old:
                c.tms_api_key = ""
                c.order = {**c.order, "name": "", "surname": "", "line1": "", "remark": ""}
                c.state = {**agent.new_state(), "done": c.state["done"], "booked": c.state["booked"]}
                if c.status in (WAITING, NEEDS_DESK, HUMAN):
                    c.status = CLOSED
            ids = [c.id for c in old]
            s.execute(update(Message).where(Message.conversation_id.in_(ids)).values(text="[deleted]"))
            s.execute(update(TmsWrite).where(TmsWrite.conversation_id.in_(ids), TmsWrite.action == "address").values(payload={}))
            s.execute(update(TmsWrite).where(TmsWrite.conversation_id.in_(ids), TmsWrite.status == "pending").values(status="expired"))
        return len(old)

    @staticmethod
    def rules(s, order: Order) -> Rules:
        """The brand's settings as they are now, so a change counts from the customer's next message."""
        row = None if order.standard_rules else s.get(BrandSettings, order.brand)
        return rules_of(row) if row else STANDARD

    # -- small helpers --------------------------------------------------------------------

    def timeline(self, awb: str, source: str = "pilot") -> list[dict]:
        with self.db.session() as s:
            rows = s.scalars(select(Event).join(Conversation, Event.conversation_id == Conversation.id).where(
                Event.awb == awb, Conversation.source == source).order_by(Event.id)).all()
            return [{"at": utc(e.at).isoformat(), "event": e.type, "detail": e.detail} for e in rows]

    @staticmethod
    def _now() -> datetime:
        return dates.now().astimezone(UTC)

    def _say(self, s, c: Conversation, text: str) -> None:
        s.add(Message(conversation_id=c.id, sender="agent", text=text, at=self._now()))
        c.updated_at = self._now()
        s.flush()

    def _event(self, s, c: Conversation, kind: str, detail: str = "") -> None:
        s.add(Event(awb=c.awb, conversation_id=c.id, type=kind, detail=detail[:200], at=self._now()))

    @staticmethod
    def _agent_texts(s, conversation_id: str) -> list[str]:
        return list(s.scalars(select(Message.text).where(
            Message.conversation_id == conversation_id, Message.sender == "agent").order_by(Message.id)))
