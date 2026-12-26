"""What every part of the service stands on: the database, the TMS clients, the locks, and writing things down."""
import logging
import threading
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from . import dates
from .agent import NEEDS_DESK, OPTED_OUT, Order
from .brands import STANDARD, Answer, Rules
from .db import (
    AuditLog,
    BrandSettings,
    Claim,
    Conversation,
    Database,
    Event,
    Message,
    OptOut,
    Switch,
    TmsWrite,
    upsert,
    utc,
)
from .escalation import HIGH, NORMAL, URGENT, reason_of
from .links import Links
from .monitor import Monitor
from .reader import Reader
from .shared import Counts, Locks, SharedLimit
from .tms import TmsClient
from .vault import Vault

log = logging.getLogger(__name__)
SHARED = "shared login"
SAMPLE = "demo"  # the source of made-up customers (sample.py): shown in the console, and left alone by everything else
DELETED = "[deleted]"
BOOKED, ON_ITS_WAY, DELIVERED, FAILED_AGAIN, RETURNED = OUTCOMES = ("booked", "out_for_delivery", "delivered", "failed_again", "returned")
# The TMS's words for them. The sandbox only ever shows the first three; the others are our guess (docs/discovery.md).
TMS_STATUS = {"REATTEMPT_SCHEDULED": BOOKED, "RTO_CONFIRMED": RETURNED, "NDR": FAILED_AGAIN,
              "OUT_FOR_DELIVERY": ON_ITS_WAY, "DELIVERED": DELIVERED}
SOURCES = BY_WRITE, BY_WEBHOOK, BY_POLLING = ("our_write", "webhook", "polling")  # how we came to ask. The answer is always the TMS's own
SHOWN_AS = {BOOKED: ("REATTEMPT_SCHEDULED",), RETURNED: ("RTO_CONFIRMED",), FAILED_AGAIN: ("DELIVERY_FAILED",),
            ON_ITS_WAY: ("OUT_FOR_DELIVERY",), DELIVERED: ("DELIVERED",)}  # in the TMS's timeline


def _moment(told: object) -> datetime | None:
    """A time from the TMS, or nothing if it is not one."""
    try:
        moment = datetime.fromisoformat(str(told))
        return moment.astimezone(UTC) if moment.tzinfo else moment.replace(tzinfo=UTC)
    except ValueError:
        return None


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


class Core:
    def __init__(self, db: Database, make_tms: Callable[[str], TmsClient], reminder_after: timedelta, reader: Reader | None = None,
                 vault: Vault | None = None, counts: Counts | None = None, monitor: Monitor | None = None, link_days: int = 7) -> None:
        self.db, self._make_tms, self.reminder_after, self.reader = db, make_tms, reminder_after, reader
        self.vault, self.counts, self.locks = vault or Vault(db), counts or Counts(db), Locks(db)
        self._clients: dict[str, TmsClient] = {}
        self._guard = threading.Lock()
        self._backlog_page: int | None = None
        self._last_page = 0
        self._bad_ndrs: dict[str, int] = {}  # how often one could not be read, so that it is not tried on every run for ever
        self.outreach = "off"  # for /ready
        self.consent_required = False  # WhatsApp only to people whose yes is recorded (consent.py)
        self.held_back = False  # in production, until everything a pilot needs is there (pilot.py): nobody new is contacted
        self.only_brand = ""  # a pilot begins with one brand (PILOT_BRAND)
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

    def paused(self, s) -> bool:
        """Has somebody stopped the agent (pilot.py)?"""
        return bool((row := s.get(Switch, "agent paused")) and row.on)

    # -- the desk, and STOP ---------------------------------------------------------------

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
            self._opt_out_saved(s, other)

    def _opt_out_saved(self, s, c: Conversation) -> None:
        """From now on nothing else is sent for this parcel, also not what still waited for the TMS. Only that they said STOP."""
        s.execute(update(TmsWrite).where(TmsWrite.conversation_id == c.id, TmsWrite.action != "opt_out",
                                         TmsWrite.status.in_(("pending", "dead"))).values(status="replaced"))
        s.add(TmsWrite(conversation_id=c.id, awb=c.awb, action="opt_out", payload={}, created_at=self._now()))

    def _stopped_elsewhere(self, s, c: Conversation) -> None:
        """They told the brand or the courier to stop, and the TMS knows it. That counts for us too."""
        c.status, c.updated_at, c.desk_since = OPTED_OUT, self._now(), None
        self._event(s, c, "CONVERSATION_OPTED_OUT", "the TMS says so")
        if c.source == "pilot":
            self._stop_other_chats(s, c)

    def _set_outcome(self, s, c: Conversation, outcome: str, source: str = "", said_at: datetime | None = None) -> None:
        c.outcome_checked_at = self._now()
        if outcome and outcome != c.outcome:
            c.outcome, c.outcome_at = outcome, self._now()
            if outcome in (ON_ITS_WAY, DELIVERED, FAILED_AGAIN):  # the others already have a line of their own
                self._event(s, c, f"PARCEL_{outcome.upper()}", source=source, said_at=said_at)
