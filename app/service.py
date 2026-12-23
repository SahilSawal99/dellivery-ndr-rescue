"""Joins the agent to the database and the TMS."""
import logging
import re
import threading
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager, ExitStack
from dataclasses import asdict, replace
from datetime import UTC, date, datetime, timedelta
from functools import partial

from sqlalchemy import delete, func, or_, select, update

from . import agent, dates, whatsapp
from .agent import CLOSED, HUMAN, NEEDS_DESK, OPTED_OUT, RESOLVED, WAITING, Order, WriteResult
from .brands import STANDARD, Answer, Rules
from .db import (
    AuditLog,
    BrandSettings,
    Claim,
    Conversation,
    Credential,
    Database,
    Event,
    Incoming,
    Message,
    Note,
    OptOut,
    TmsWrite,
    WebhookEvent,
    new_id,
    upsert,
    utc,
)
from .escalation import HIGH, NORMAL, URGENT, reason_of
from .guard import is_trick
from .links import Links
from .masking import hash_phone
from .monitor import Monitor
from .reader import Reader
from .replies import LANGUAGES, say
from .shared import Busy, Counts, Locks, SharedLimit
from .tms import TmsClient, TmsRejected, TmsUnavailable
from .understand import understand
from .vault import Vault
from .webhooks import News

log = logging.getLogger(__name__)


def _moment(told: object) -> datetime | None:
    """A time from the TMS, or nothing if it is not one."""
    try:
        moment = datetime.fromisoformat(str(told))
        return moment.astimezone(UTC) if moment.tzinfo else moment.replace(tzinfo=UTC)
    except ValueError:
        return None


MAX_MESSAGE = 1000
SHARED = "shared login"
SAMPLE = "demo"  # the source of made-up customers (sample.py): shown in the console, and left alone by everything else
DELETED = "[deleted]"
READ_BY = {"ai": "AI_READ", "app": "APP_READ", "brand": "BRAND_ANSWERED"}
BOOKED, ON_ITS_WAY, DELIVERED, FAILED_AGAIN, RETURNED = OUTCOMES = ("booked", "out_for_delivery", "delivered", "failed_again", "returned")
# The TMS's words for them. The sandbox only ever shows the first three; the others are our guess (docs/discovery.md).
TMS_STATUS = {"REATTEMPT_SCHEDULED": BOOKED, "RTO_CONFIRMED": RETURNED, "NDR": FAILED_AGAIN,
              "OUT_FOR_DELIVERY": ON_ITS_WAY, "DELIVERED": DELIVERED}
OUTCOME_EVERY, OUTCOME_DAYS, OUTCOMES_A_RUN = timedelta(minutes=30), 10, 3
NEWS_AGE, NEWS_TRIES = timedelta(seconds=10), 5
SOURCES = BY_WRITE, BY_WEBHOOK, BY_POLLING = ("our_write", "webhook", "polling")  # how we came to ask. The answer is always the TMS's own
SHOWN_AS = {BOOKED: ("REATTEMPT_SCHEDULED",), RETURNED: ("RTO_CONFIRMED",), FAILED_AGAIN: ("DELIVERY_FAILED",),
            ON_ITS_WAY: ("OUT_FOR_DELIVERY",), DELIVERED: ("DELIVERED",)}  # in the TMS's timeline
# A write that is not confirmed: tried on every run at first, then slowly, and after a day a person decides (Desk.dead_letters).
QUICK_TRIES, SLOWLY, GIVE_UP = 10, timedelta(minutes=10), timedelta(hours=24)
SEND_ORDER = ("opt_out", "address", "prepaid", "reattempt", "rto")  # a booking to the wrong address would only fail again


def _decision(payload: dict) -> dict:
    """What was decided, without the remark about who decided it."""
    return {k: v for k, v in payload.items() if k not in ("note", "reason")}


def _said_at(shipment: object, *names: str) -> datetime | None:
    """When the TMS says that it happened: the latest line of its own timeline with one of these names."""
    lines = shipment.get("timeline") if isinstance(shipment, dict) else None
    return next((_moment(line.get("at")) for line in reversed(lines or []) if line.get("event") in names), None)


class NotFound(Exception):
    pass


class Unconfirmed(Exception):
    """The TMS has not said yet what became of a change, so its conversation cannot be deleted."""


def rules_of(row: BrandSettings) -> Rules:
    return Rules(row.tone, tuple(row.languages), tuple(row.actions), tuple(map(Answer.load, row.answers)), row.notes)


class Service:
    def __init__(self, db: Database, make_tms: Callable[[str], TmsClient], reminder_after: timedelta, reader: Reader | None = None,
                 vault: Vault | None = None, counts: Counts | None = None, monitor: Monitor | None = None, link_days: int = 7) -> None:
        self.db, self._make_tms, self.reminder_after, self.reader = db, make_tms, reminder_after, reader
        self.vault, self.counts, self.locks = vault or Vault(db), counts or Counts(db), Locks(db)
        self._clients: dict[str, TmsClient] = {}
        self._guard = threading.Lock()
        self._backlog_page: int | None = None
        self._last_page = 0
        self._bad_ndrs: set[str] = set()  # could not be read, so do not try them on every run
        self.outreach = "off"  # for /ready
        self.channel = None  # WhatsApp, if it is set up (channel.make). Without it, and for tests, everything is the web chat
        self.monitor = monitor or Monitor(db)
        self.links = Links(db, self._now, link_days)
        self._polled_at = self._now()

    def tms(self, api_key: str) -> TmsClient:
        with self._guard:
            if api_key not in self._clients:
                if len(self._clients) >= 500:  # the test hooks accept any key, so do not keep them all
                    self._clients.pop(next(iter(self._clients)))
                self._clients[api_key] = self._make_tms(api_key)
            return self._clients[api_key]

    def _tms_of(self, c: Conversation) -> TmsClient:
        """The only place where a stored key is opened."""
        return self.tms(self.vault.open(c.credential_id))

    def _lock(self, name: str, **patience: float) -> AbstractContextManager[None]:
        """One message at a time per conversation, on all servers: two quick replies must not both book."""
        return self.locks.hold(name, **patience)

    def limit(self, name: str, count: int, seconds: float = 60) -> SharedLimit:
        return SharedLimit(self.counts, name, count, seconds)

    def _claim(self, s, name: str, conversation_id: str) -> str:
        """Who has this? `conversation_id` if nobody had. The row stays locked until the transaction ends."""
        return s.scalar(upsert(s, Claim).values(name=name[:220], conversation_id=conversation_id, at=self._now()).on_conflict_do_update(
            index_elements=[Claim.name], set_={"at": self._now()}).returning(Claim.conversation_id))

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
                          city=ndr["address"]["city"], line1=ndr["address"]["line1"],
                          name=first_name, surname=" ".join(other_names), standard_rules=standard_rules)
            language = customer.get("preferred_language")
            language = language if language in LANGUAGES else None
            state = agent.new_state()
            state["booked"] = shipment.get("next_attempt")
            state["awaiting"] = "change" if state["booked"] else "start"
            phone_hash = hash_phone(customer["phone"])
            on_whatsapp = self.channel is not None and source == "pilot" and self.channel.may_write_to(customer["phone"])
            if on_whatsapp:
                self.channel.remember(customer["phone"])

            with self.db.session() as s:
                rules = self.rules(s, order)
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
                if conversation.status == WAITING:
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

            state, tms = dict(c.state), self._tms_of(c)
            ask_ai = partial(self.reader.read, conversation_id, rules=rules, brand=order.brand) if self.reader else None
            if kind == "text":
                step, language = agent.handle(order, state, text, c.language, self._pincode_check(tms), rules, ask_ai)
            else:
                step, language = agent.unreadable(order, state, kind, c.language, rules), c.language
            reading = step.reading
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
                c.ai_cost_usd += (reading and reading.cost) or 0
                self._save(s, c, state, language, step)
                finished(s)
                return step.replies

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

    def _escalated(self, c: Conversation, note: str) -> None:
        c.desk_since, c.desk_answered_at, c.desk_reason = self._now(), None, reason_of(note)
        c.priority, c.resolution = HIGH if c.desk_reason in URGENT else NORMAL, ""

    def to_desk(self, s, c: Conversation, note: str) -> None:
        c.status, c.updated_at = NEEDS_DESK, self._now()
        self._event(s, c, "CONVERSATION_NEEDS_DESK", note)
        self._escalated(c, note)

    def _stop_other_chats(self, s, c: Conversation) -> None:
        """STOP is about the person, not the parcel: end their other chats, and tell the TMS for those parcels too."""
        if s.get(OptOut, c.phone_hash) is None:
            s.add(OptOut(phone_hash=c.phone_hash, at=self._now()))
        for other in s.scalars(select(Conversation).where(
                Conversation.phone_hash == c.phone_hash, Conversation.source == "pilot", Conversation.id != c.id,
                Conversation.status != OPTED_OUT, Conversation.credential_id.is_not(None))):
            other.status, other.updated_at, other.desk_since = OPTED_OUT, self._now(), None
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
            last = {w.action: w for w in self._writes_of(s, c.id, "pending", "ok", "dead")}  # given up is still not known to have failed
            unfinished = {a: w for a, w in last.items() if w.status != "ok" and a != "opt_out"}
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
            for row in rows:
                if row.status == "dead":
                    row.status, row.created_at = "pending", self._now()
            rows.sort(key=lambda w: SEND_ORDER.index(w.action))
            s.add_all(rows)
        return self._send_all(c, rows)

    def _send_all(self, c: Conversation, rows: list[TmsWrite]) -> list[WriteResult]:
        results = []
        for row in rows:
            self.locks.check(c.id)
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
        """Send one write, or find out what became of it. Sending again is safe: the key is the same."""
        status = ""
        try:
            if self._too_late(row):
                # Sent now it would be refused. But an earlier try may have arrived, and only the answer was lost.
                shipment = self._already_done(c, row)
                result = WriteResult(row.action, "ok", row.payload, shipment) if shipment else WriteResult(
                    row.action, "rejected", row.payload, code="BAD_DATE")
                status = "" if shipment else "expired"
            else:
                response = self._tms_of(c).write(row.awb, row.action, row.payload, row.idempotency_key)
                result = WriteResult(row.action, "ok", row.payload, response)
        except TmsRejected as exc:
            if exc.status in (401, 403):  # that is about our key, and no answer to what the customer wants
                return self._not_confirmed(row, f"the TMS refused our key: {exc.status}")
            result = WriteResult(row.action, "rejected", row.payload, code=exc.code)
            if exc.code != "OPTED_OUT" and (shipment := self._already_done(c, row, quietly=True)):
                result = WriteResult(row.action, "ok", row.payload, shipment)
        except TmsUnavailable as exc:
            return self._not_confirmed(row, str(exc))
        with self.db.session() as s:
            stored = s.get(TmsWrite, row.id)
            stored.status, stored.attempts, stored.problem = status or result.outcome, stored.attempts + 1, result.code[:60]
            stored.tried_at, said_at = self._now(), None
            if result.outcome == "ok" and row.action in ("reattempt", "rto"):
                became = BOOKED if row.action == "reattempt" else RETURNED
                said_at = _said_at(result.response, *SHOWN_AS[became])
                self._set_outcome(s, s.get(Conversation, c.id), became, BY_WRITE, said_at)
            detail = {"reattempt": lambda p: f"{p['date']} {p['slot']}",
                      "address": lambda p: f"pincode {p['pincode']}"}.get(row.action, lambda p: "")(row.payload)
            self._event(s, c, f"TMS_{row.action.upper()}_{result.outcome.upper()}", detail or result.code, BY_WRITE, said_at)
        return result

    def _not_confirmed(self, row: TmsWrite, problem: str) -> WriteResult:
        log.warning("TMS write %s for %s not confirmed: %s", row.action, row.awb, problem)
        with self.db.session() as s:
            s.execute(update(TmsWrite).where(TmsWrite.id == row.id).values(
                attempts=TmsWrite.attempts + 1, problem=problem[:60], tried_at=self._now()))
        return WriteResult(row.action, "unknown", row.payload)  # stays pending

    @staticmethod
    def _too_late(row: TmsWrite) -> bool:
        """A booking that waited so long for the TMS that its time is over."""
        if row.action != "reattempt" or not row.attempts:
            return False
        day = date.fromisoformat(row.payload["date"])
        return day < dates.today() or row.payload["slot"] not in dates.open_slots(day)

    def _already_done(self, c: Conversation, row: TmsWrite, quietly: bool = False) -> dict | None:
        """The shipment, if it already is as this write wants it. Then the TMS did it, whatever it answered."""
        try:
            shipment = self._tms_of(c).get_shipment(row.awb)
        except (TmsRejected, TmsUnavailable):
            if quietly:
                return None
            raise
        wanted = row.payload
        done = {"reattempt": lambda: shipment.get("next_attempt") == {"date": wanted["date"], "slot": wanted["slot"]},
                "rto": lambda: shipment.get("status") == "RTO_CONFIRMED",
                "address": lambda: all((shipment.get("address") or {}).get(key) == wanted[key] for key in ("line1", "pincode")),
                "prepaid": lambda: str(shipment.get("payment_mode", "")).startswith("PREPAID"),
                "opt_out": lambda: bool(shipment.get("opted_out"))}[row.action]()
        return shipment if done else None

    # -- what became of the parcel ----------------------------------------------------

    def _set_outcome(self, s, c: Conversation, outcome: str, source: str = "", said_at: datetime | None = None) -> None:
        c.outcome_checked_at = self._now()
        if outcome and outcome != c.outcome:
            c.outcome, c.outcome_at = outcome, self._now()
            if outcome in (ON_ITS_WAY, DELIVERED, FAILED_AGAIN):  # the others already have a line of their own
                self._event(s, c, f"PARCEL_{outcome.upper()}", source=source, said_at=said_at)

    def _look_up_outcome(self, conversation_id: str, source: str) -> None:
        """
        Ask the TMS. Its answer is the whole truth, so it does not matter in which order news arrives,
        or how often. One question at a time, so that a slow old answer cannot replace a newer one.
        A status that we do not know changes nothing: it is written down as it is.
        """
        with self._lock(f"outcome:{conversation_id}"):
            with self.db.session() as s:
                c = s.get(Conversation, conversation_id)
            if c.forgotten:
                return
            shipment = self._tms_of(c).get_shipment(c.awb)
            told = re.sub(r"[^A-Z0-9_]", "_", str(shipment.get("status") or "NONE").upper())[:40]
            outcome = TMS_STATUS.get(told, "")
            if outcome == FAILED_AGAIN and not self._failed_after_booking(shipment):
                outcome = ""  # the failure that we wrote to them about
            with self.db.session() as s:
                c = s.get(Conversation, conversation_id)
                if told not in TMS_STATUS and told != c.tms_status:
                    log.warning("the TMS has a status we do not know: %s", told)
                    self._event(s, c, "PARCEL_STATUS_UNKNOWN", told, source, _said_at(shipment, told))
                c.tms_status = told
                self._set_outcome(s, c, outcome, source, _said_at(shipment, *SHOWN_AS.get(outcome, ())))

    @staticmethod
    def _failed_after_booking(shipment: dict) -> bool:
        events = [e.get("event") for e in shipment.get("timeline") or []]
        return "REATTEMPT_SCHEDULED" in events and "DELIVERY_FAILED" in events[events.index("REATTEMPT_SCHEDULED"):]

    def check_outcomes(self) -> int:
        """From the booked day on, ask what happened: a few parcels a minute, each every half hour, for ten days."""
        booked_for = Conversation.state["booked"]["date"].as_string()
        with self.db.session() as s:
            ids = s.scalars(select(Conversation.id).where(
                Conversation.source == "pilot", Conversation.outcome.in_((BOOKED, ON_ITS_WAY)), Conversation.credential_id.is_not(None),
                booked_for <= dates.today().isoformat(), booked_for >= (dates.today() - timedelta(days=OUTCOME_DAYS)).isoformat(),
                or_(Conversation.outcome_checked_at.is_(None), Conversation.outcome_checked_at < self._now() - OUTCOME_EVERY),
            ).order_by(Conversation.outcome_checked_at).limit(OUTCOMES_A_RUN)).all()
        for conversation_id in ids:
            self._look_up_outcome(conversation_id, BY_POLLING)
        return len(ids)

    # -- news from the TMS (webhooks.py) -------------------------------------------------

    def take_news(self, news: News) -> bool:
        """Keep it for the background job. False if we had it already."""
        with self.db.session() as s:
            return s.scalar(upsert(s, WebhookEvent).values(
                id=news.id, kind=news.kind, awb=news.awb, status="new", attempts=0, problem="", received_at=self._now(),
            ).on_conflict_do_nothing().returning(WebhookEvent.id)) is not None

    def work_on_news(self, api_key: str, max_contacts: int = 100) -> int:
        """
        A moment after it came: a delivery that somebody makes with "Try as a
        customer" is announced too, and must become a test, not a pilot customer.
        """
        with self.db.session() as s:
            waiting = s.scalars(select(WebhookEvent).where(
                WebhookEvent.status == "new", WebhookEvent.received_at <= self._now() - NEWS_AGE).order_by(WebhookEvent.received_at).limit(10)).all()
        for news in waiting:
            try:
                status, problem = self._follow_up(news, api_key, max_contacts), ""
            except (TmsUnavailable, Busy) as exc:
                status, problem = "new", str(exc)
            except (TmsRejected, NotFound, KeyError, TypeError, AttributeError, IndexError) as exc:
                status, problem = "failed", f"{type(exc).__name__}: {exc}"
            with self.db.session() as s:
                row = s.get(WebhookEvent, news.id)
                row.attempts += 1
                row.status = "failed" if status == "new" and row.attempts >= NEWS_TRIES else status
                row.problem, row.done_at = problem[:60], None if row.status == "new" else self._now()
        return len(waiting)

    def _follow_up(self, news: WebhookEvent, api_key: str, max_contacts: int) -> str:
        if news.kind.startswith("ndr"):
            ndr = self.tms(api_key).get_ndr(news.awb)
            if ndr is None:
                raise NotFound(news.awb)
            if not self._unseen([ndr], api_key) or self._contacts_left(max_contacts) <= 0:
                return "skipped"  # polling was first, or MAX_AUTO_CONTACTS is reached
            self.start(news.awb, api_key, ndr=ndr, once=True)
            return "done"
        with self.db.session() as s:
            ids = s.scalars(select(Conversation.id).where(
                Conversation.source != SAMPLE, Conversation.awb == news.awb, Conversation.credential_id.is_not(None),
                Conversation.outcome.in_((BOOKED, ON_ITS_WAY)))).all()
        for conversation_id in ids:
            self._look_up_outcome(conversation_id, BY_WEBHOOK)
        return "done" if ids else "skipped"

    def _contacts_left(self, most: int) -> int:
        with self.db.session() as s:
            return most - s.scalar(select(func.count()).select_from(Conversation).where(Conversation.source == "pilot"))

    # -- background work ---------------------------------------------------------------

    def finish_pending_writes(self) -> int:
        """Complete writes that were left unconfirmed, with their original keys, and tell the customer."""
        tries, last_try = func.max(TmsWrite.attempts), func.max(TmsWrite.tried_at)
        with self.db.session() as s:
            waiting = s.execute(select(TmsWrite.conversation_id, tries, last_try).where(
                TmsWrite.status == "pending").group_by(TmsWrite.conversation_id)).all()
        completed = 0
        for conversation_id, tried, at in waiting:
            if tried >= QUICK_TRIES and at and utc(at) > self._now() - SLOWLY:
                continue
            try:
                with self._lock(conversation_id, patience=1):
                    completed += self._finish_writes(conversation_id)
            except Busy:
                continue  # someone is talking to this customer; next time
            except Exception:  # one that is broken must not stop the others
                log.exception("an unconfirmed change could not be worked on")
        return completed

    def _finish_writes(self, conversation_id: str) -> int:
        with self.db.session() as s:
            c, rows = s.get(Conversation, conversation_id), self._writes_of(s, conversation_id, "pending")
        results = self._send_all(c, rows)
        if results and results[-1].outcome != "unknown":
            self._tell(c, results)
        else:
            self._remember(conversation_id, [r for r in results if r.outcome == "ok"])
            self._give_up(conversation_id)
        return sum(r.outcome == "ok" for r in results)

    def _give_up(self, conversation_id: str) -> None:
        """
        A day without an answer. Whether the TMS did it is still not known, so the write keeps its key:
        the desk can send it again, and the same wish of the customer uses it again.
        """
        with self.db.session() as s:
            rows = self._writes_of(s, conversation_id, "pending")
            if not any(r.attempts >= QUICK_TRIES and utc(r.created_at) < self._now() - GIVE_UP for r in rows):
                return
            c = s.get(Conversation, conversation_id)
            for row in rows:
                row.status = "dead"
                self._event(s, c, f"TMS_{row.action.upper()}_GIVEN_UP", f"after {row.attempts} tries", BY_WRITE)
            if c.status in (WAITING, NEEDS_DESK, RESOLVED) and any(r.action != "opt_out" for r in rows):
                self.to_desk(s, c, "the TMS did not answer for a day")

    def revive(self, s, row: TmsWrite) -> None:
        """Try a given-up write again, with its old key. It was tried before, so it is not sent for a day that is over."""
        row.status, row.created_at, row.attempts, row.tried_at = "pending", self._now(), 1, None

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
            if c.reminded_at is None:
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
                self._bad_ndrs.add(ndr["ndr_id"])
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
        return [r for r in rows if r["ndr_id"] not in seen | self._bad_ndrs and r.get("brand") not in removed]

    def catch_up(self, days: int = 14) -> dict[str, int]:
        """
        After a restore: the backup does not know what happened after it was made. A booking we have
        forgotten would be made twice, and somebody who said STOP would hear from us again. The TMS
        still knows both, so ask it about every conversation of the last days before the server starts.
        """
        with self.db.session() as s:
            recent = s.scalars(select(Conversation.id).where(
                Conversation.updated_at > self._now() - timedelta(days=days), Conversation.credential_id.is_not(None),
                Conversation.source != SAMPLE, Conversation.status != OPTED_OUT).order_by(Conversation.updated_at.desc())).all()
        found = {"asked": len(recent), "stopped": 0, "to_desk": 0, "unknown": 0}
        for conversation_id in recent:
            with self._lock(conversation_id):
                with self.db.session() as s:
                    c = s.get(Conversation, conversation_id)
                try:
                    shipment = self._tms_of(c).get_shipment(c.awb)
                except (TmsRejected, TmsUnavailable):
                    found["unknown"] += 1
                    continue
                with self.db.session() as s:
                    c = s.get(Conversation, conversation_id)
                    booked, returned = shipment.get("next_attempt"), shipment["status"] == "RTO_CONFIRMED"
                    waiting = self._writes_of(s, c.id, "pending")  # these are finished with their old keys, as always
                    known = [c.state["booked"], *({"date": w.payload["date"], "slot": w.payload["slot"]} for w in waiting if w.action == "reattempt")]
                    sent_back = returned and "rto" not in c.state["done"] and all(w.action != "rto" for w in waiting)
                    if shipment.get("opted_out"):
                        c.status, c.updated_at, c.desk_since = OPTED_OUT, self._now(), None
                        self._event(s, c, "CONVERSATION_OPTED_OUT", "the TMS says so")
                        if c.source == "pilot":
                            self._stop_other_chats(s, c)
                        found["stopped"] += 1
                    elif sent_back or (booked and booked not in known):
                        # What was open in the backup is history: neither a yes nor a saved write may bring it back.
                        c.state = {**agent.new_state(), "booked": booked, "done": ["rto"] if returned else []}
                        for old in waiting:
                            old.status = "replaced"
                        c.status, c.updated_at = NEEDS_DESK, self._now()
                        self._event(s, c, "CONVERSATION_NEEDS_DESK", note := "the TMS knows more than our backup")
                        self._escalated(c, note)
                        self._set_outcome(s, c, RETURNED if returned else BOOKED)
                        found["to_desk"] += 1
        return found

    def forget_old(self, days: int, queue_days: int = 10, audit_days: int = 365) -> int:
        """
        Remove personal data from conversations untouched for this many days:
        what was said, names, addresses, and the TMS key. What is left (reason,
        outcome, times) keeps the metrics right. Opt-outs are kept for ever, as
        a keyed hash, because STOP has no end date.
        """
        cutoff = self._now() - timedelta(days=days)
        with self.db.session() as s:
            old = s.scalars(select(Conversation).where(
                Conversation.updated_at < cutoff, Conversation.credential_id.is_not(None), Conversation.source != SAMPLE)).all()
            self._forget(s, old)
            s.execute(delete(AuditLog).where(AuditLog.at < self._now() - timedelta(days=audit_days)))
            s.execute(delete(WebhookEvent).where(WebhookEvent.received_at < cutoff))
            s.execute(delete(Incoming).where(Incoming.at < self._now() - timedelta(days=queue_days)))
        return len(old)

    def forget(self, conversation_id: str, by: str = "") -> None:
        """
        The same for one customer, now, because they asked for it: all their chats, and what
        waits in the WhatsApp queues. The sandbox gives every test the same phone number, so
        a test is deleted alone.

        Their locks are held meanwhile, so nobody is answering them or booking for them.
        Raises Unconfirmed while the TMS has not said what became of a change.
        """
        with self.db.session() as s:
            c = s.get(Conversation, conversation_id)
        if c is None or c.forgotten:
            raise NotFound(conversation_id)
        people = [person for person in (c.phone_hash, c.user_hash) if person and c.source == "pilot"]
        with ExitStack() as locks:
            for person in people:
                locks.enter_context(self._lock(f"whatsapp:{person}"))  # as channel.work does: first the person, then the chat
            with self.db.session() as s:
                same = or_(Conversation.phone_hash.in_(people), Conversation.user_hash.in_(people))
                ids = sorted({c.id, *(s.scalars(select(Conversation.id).where(
                    same, Conversation.source == "pilot", Conversation.credential_id.is_not(None))) if people else ())})
            for each in ids:
                locks.enter_context(self._lock(each))
            with self.db.session() as s:
                if s.scalar(select(func.count(TmsWrite.id)).where(TmsWrite.conversation_id.in_(ids), TmsWrite.status == "pending")):
                    raise Unconfirmed
                theirs = [s.get(Conversation, each) for each in ids]
                if people:
                    sent = select(Message.wamid).where(Message.conversation_id.in_(ids), Message.wamid.is_not(None))
                    s.execute(delete(Incoming).where(or_(
                        Incoming.phone_hash.in_(people), Incoming.user_hash.in_(people), Incoming.reply_to.in_(sent))))
                self._forget(s, theirs)
                for each in theirs:
                    self.audit(s, by, "PERSONAL_DATA_DELETED", each.awb)
            if self.channel:
                self.channel.forget(c.phone_hash)

    def _forget(self, s, old: Sequence[Conversation]) -> None:
        """
        What stays: the parcel's number, brand, item, amount, city, reason, times and outcome, for the
        figures and for disputes with the courier. And the hash of a number that said STOP, in opt_outs.
        """
        for c in old:
            c.credential_id, c.phone_hash, c.user_hash = None, "", ""
            c.order = {**c.order, "name": "", "surname": "", "line1": "", "remark": ""}
            c.state = {**agent.new_state(), "done": c.state["done"], "booked": c.state["booked"]}
            if c.status in (WAITING, NEEDS_DESK, HUMAN):
                c.status, c.desk_since = CLOSED, c.desk_since if c.desk_answered_at else None
        ids = [c.id for c in old]
        s.execute(update(Message).where(Message.conversation_id.in_(ids)).values(text=DELETED, template=None, wamid=None))
        s.execute(update(Message).where(Message.conversation_id.in_(ids), Message.delivery.in_(("new", "sending"))).values(delivery="failed"))
        s.execute(update(Event).where(Event.conversation_id.in_(ids), Event.type.like("TMS_ADDRESS%")).values(detail=""))  # it named the pincode
        self.links.forget(s, ids)
        s.execute(update(TmsWrite).where(TmsWrite.conversation_id.in_(ids), TmsWrite.action == "address").values(payload={}))
        s.execute(update(TmsWrite).where(TmsWrite.conversation_id.in_(ids), TmsWrite.status.in_(("pending", "dead"))).values(status="expired"))
        s.execute(delete(Note).where(Note.conversation_id.in_(ids)))
        s.flush()
        s.execute(delete(Credential).where(Credential.id.not_in(
            select(Conversation.credential_id).where(Conversation.credential_id.is_not(None)))))  # keys nobody needs any more

    def audit(self, s, by: str, action: str, target: str = "", detail: str = "") -> None:
        """In the same transaction as what was done, so neither can be there without the other."""
        s.add(AuditLog(at=self._now(), who=by or SHARED, action=action, target=target[:100], detail=detail[:300]))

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
            iso = lambda moment: utc(moment).astimezone(UTC).isoformat()  # PostgreSQL hands times back in its own zone
            return [{"at": iso(e.at), "event": e.type, "detail": e.detail, **({"source": e.source} if e.source else {}),
                     **({"said_at": iso(e.said_at)} if e.said_at else {})} for e in rows]

    @staticmethod
    def _now() -> datetime:
        return dates.now().astimezone(UTC)

    def _say(self, s, c: Conversation, text: str, template: dict | None = None, sender: str = "agent") -> None:
        """The web chat reads it from here. For WhatsApp it waits here until channel.py has sent it."""
        waits = c.channel == "whatsapp"
        s.add(Message(conversation_id=c.id, sender=sender, text=text, at=self._now(), delivery="new" if waits else "",
                      template=template if waits else None))
        c.updated_at = self._now()
        s.flush()

    def _event(self, s, c: Conversation, kind: str, detail: str = "", source: str = "", said_at: datetime | None = None) -> None:
        s.add(Event(awb=c.awb, conversation_id=c.id, type=kind, detail=detail[:200], at=self._now(), source=source, said_at=said_at))

    @staticmethod
    def _agent_texts(s, conversation_id: str) -> list[str]:
        return list(s.scalars(select(Message.text).where(
            Message.conversation_id == conversation_id, Message.sender == "agent").order_by(Message.id)))
