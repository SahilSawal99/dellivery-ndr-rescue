"""Tables. Times are stored in UTC."""
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, create_engine, event, func, select, true
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


class Base(DeclarativeBase):
    type_annotation_map = {dict: JSON, datetime: DateTime(timezone=True)}


def new_id() -> str:
    return uuid.uuid4().hex


def now() -> datetime:
    return datetime.now(UTC)


def upsert(s, table):
    """An INSERT that can say what to do when the row is already there. Both databases can, each with its own class."""
    return (postgresql if s.get_bind().dialect.name == "postgresql" else sqlite).insert(table)


class Credential(Base):
    """A TMS key, encrypted (vault.py). Never logged and never returned by the API."""
    __tablename__ = "credentials"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)  # a keyed hash, to find it again
    master: Mapped[str] = mapped_column(String(40))  # the name of the master key that locks data_key
    data_key: Mapped[str] = mapped_column(String(200))
    secret: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime]


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    awb: Mapped[str] = mapped_column(String(64), index=True)
    ndr_id: Mapped[str] = mapped_column(String(64), index=True)
    source: Mapped[str] = mapped_column(String(10), index=True)  # "pilot", or "test" from the test hooks
    # Its TMS key, needed to finish writes later: a row in credentials. None once the personal data was deleted.
    credential_id: Mapped[str | None] = mapped_column(ForeignKey("credentials.id"), index=True)
    phone_hash: Mapped[str] = mapped_column(String(64), index=True)
    order: Mapped[dict]
    state: Mapped[dict]
    language: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(20), index=True)
    channel: Mapped[str] = mapped_column(String(10), default="web", server_default="web")  # or "whatsapp" (channel.py)
    user_hash: Mapped[str] = mapped_column(String(64), default="", server_default="", index=True)  # WhatsApp's own id for them, hashed
    window_closed_at: Mapped[datetime | None]  # WhatsApp told us then that only templates may be sent
    failed_at: Mapped[datetime | None]  # when the courier stood at the door, as the TMS says
    created_at: Mapped[datetime]
    customer_replied_at: Mapped[datetime | None]
    reminded_at: Mapped[datetime | None]
    resolved_at: Mapped[datetime | None]
    # What became of the parcel, which is not the same as what became of the chat: service.OUTCOMES, or "" for nothing yet.
    outcome: Mapped[str] = mapped_column(String(20), default="", server_default="", index=True)
    outcome_at: Mapped[datetime | None]
    outcome_checked_at: Mapped[datetime | None]
    # For the desk (escalation.py): who has the case, why it came, when, and when a person took it.
    assigned_to: Mapped[str] = mapped_column(String(30), default="", server_default="")
    desk_reason: Mapped[str] = mapped_column(String(20), default="", server_default="")
    desk_since: Mapped[datetime | None]
    desk_answered_at: Mapped[datetime | None]
    priority: Mapped[str] = mapped_column(String(10), default="normal", server_default="normal")  # or "high"
    resolution: Mapped[str] = mapped_column(String(20), default="", server_default="")  # how a person ended it: escalation.RESOLUTIONS
    tms_status: Mapped[str] = mapped_column(String(40), default="", server_default="")  # the TMS's own word, also one we do not know
    ai_cost_usd: Mapped[float] = mapped_column(default=0.0, server_default="0")  # what the AI model's provider charged for this chat
    updated_at: Mapped[datetime] = mapped_column(index=True)

    @property
    def forgotten(self) -> bool:
        """Its personal data was deleted (Service.forget_old), so the chat is over."""
        return self.credential_id is None


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    sender: Mapped[str] = mapped_column(String(10))  # customer, agent, desk
    text: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime]
    # Only on WhatsApp (channel.py). Empty for the web chat, which has nothing to send.
    delivery: Mapped[str] = mapped_column(String(10), default="", server_default="", index=True)  # channel.ORDER, or "failed"
    wamid: Mapped[str | None] = mapped_column(String(200), index=True)  # WhatsApp's id for it
    template: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))  # what to send when 24 hours have passed since they wrote
    sent_at: Mapped[datetime | None]


class Note(Base):
    """What the desk writes for itself. Never shown to the customer or to an AI model."""
    __tablename__ = "notes"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    who: Mapped[str] = mapped_column(String(30))
    text: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime]


class ChatLink(Base):
    """A key to one customer's web chat (links.py). Only its hash is kept."""
    __tablename__ = "chat_links"
    key_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    created_at: Mapped[datetime]
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]
    created_by: Mapped[str] = mapped_column(String(30))


class Incoming(Base):
    """A customer's message from WhatsApp, or the news that one of ours failed. Its text is emptied once it is answered."""
    __tablename__ = "incoming"
    id: Mapped[str] = mapped_column(String(220), primary_key=True)  # WhatsApp's id, so a copy is stored once
    phone_hash: Mapped[str] = mapped_column(String(64), index=True)
    user_hash: Mapped[str] = mapped_column(String(64))
    reply_to: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20))
    text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), index=True)  # new, done, skipped, failed
    attempts: Mapped[int]
    at: Mapped[datetime]


class TmsWrite(Base):
    """
    Saved BEFORE the TMS is called, with its idempotency key. If we crash or
    give up halfway, the background job repeats it with the same key, so it is
    completed at most once.
    """
    __tablename__ = "tms_writes"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    awb: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(20))
    payload: Mapped[dict]
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True, default=new_id)
    status: Mapped[str] = mapped_column(String(12), index=True, default="pending")  # ok, rejected, replaced, expired, dead (given up)
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")  # pending after one or more: we do not know if the TMS did it
    problem: Mapped[str] = mapped_column(String(60), default="", server_default="")
    tried_at: Mapped[datetime | None]
    created_at: Mapped[datetime]


class WebhookEvent(Base):
    """What the TMS told us by itself (webhooks.py). Only the parcel's number is kept."""
    __tablename__ = "webhook_events"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    kind: Mapped[str] = mapped_column(String(40))
    awb: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(12), index=True, default="new")  # done, skipped, failed
    attempts: Mapped[int] = mapped_column(default=0)
    problem: Mapped[str] = mapped_column(String(60), default="")
    received_at: Mapped[datetime]
    done_at: Mapped[datetime | None]


class Event(Base):
    """The shipment's timeline. Only ever added to. Details never contain a name, phone or street."""
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    awb: Mapped[str] = mapped_column(String(64), index=True)
    conversation_id: Mapped[str | None] = mapped_column(String(32))
    type: Mapped[str] = mapped_column(String(40))
    detail: Mapped[str] = mapped_column(String(200), default="")
    at: Mapped[datetime]  # when we wrote it down
    source: Mapped[str] = mapped_column(String(10), default="", server_default="")  # who said so, for news about the parcel: service.SOURCES
    said_at: Mapped[datetime | None]  # when it happened, as the TMS says


class AuditLog(Base):
    """Who did what in the console. Only ever added to. Never holds what a customer said, or who they are."""
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    at: Mapped[datetime] = mapped_column(index=True)
    who: Mapped[str] = mapped_column(String(30))
    action: Mapped[str] = mapped_column(String(40))
    target: Mapped[str] = mapped_column(String(100), default="")
    detail: Mapped[str] = mapped_column(String(300), default="")


class BrandSettings(Base):
    """One brand's choices (brands.py). No row: the standard ones."""
    __tablename__ = "brand_settings"
    brand: Mapped[str] = mapped_column(String(100), primary_key=True)
    tone: Mapped[str] = mapped_column(String(10))
    languages: Mapped[list] = mapped_column(JSON)
    actions: Mapped[list] = mapped_column(JSON)
    answers: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")  # its business rules, as in brands.tidy()
    notes: Mapped[str] = mapped_column(Text, default="", server_default="")  # for the AI model
    changed_at: Mapped[datetime]
    changed_by: Mapped[str] = mapped_column(String(30), default="")  # empty for the shared login
    active: Mapped[bool] = mapped_column(default=True, server_default=true())  # False: removed, so nobody new is contacted for it


class OptOut(Base):
    __tablename__ = "opt_outs"
    phone_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    at: Mapped[datetime]


class Consent(Base):
    """This person agreed to be written to on WhatsApp (consent.py). No row: we do not know of a yes, so there is none."""
    __tablename__ = "consents"
    phone_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    source: Mapped[str] = mapped_column(String(60))  # where they said it
    agreed_at: Mapped[datetime]
    recorded_at: Mapped[datetime]
    recorded_by: Mapped[str] = mapped_column(String(30))


class Claim(Base):
    """
    Which conversation has this? One row for each NDR, and one for each parcel that
    was greeted and has not answered yet. The primary key is what stops two servers
    from writing to the same customer twice.
    """
    __tablename__ = "claims"
    name: Mapped[str] = mapped_column(String(220), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(String(32))
    at: Mapped[datetime]


class SessionMark(Base):
    """A session that was ended, or a one-time code that was used (sessions.py)."""
    __tablename__ = "session_marks"
    name: Mapped[str] = mapped_column(String(80), primary_key=True)
    at: Mapped[float] = mapped_column(index=True)


class Switch(Base):
    """Something that people turn on and off while the server runs. For now only the agent's pause (pilot.py)."""
    __tablename__ = "switches"
    name: Mapped[str] = mapped_column(String(20), primary_key=True)
    on: Mapped[bool]
    reason: Mapped[str] = mapped_column(String(200))
    by: Mapped[str] = mapped_column(String(30))
    at: Mapped[datetime]


class Incident(Base):
    """Something that went wrong with a customer, and what came of it (pilot.py). A person writes it down."""
    __tablename__ = "incidents"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    awb: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(20))
    note: Mapped[str] = mapped_column(Text)
    stopped: Mapped[bool]  # did it pause the agent?
    by: Mapped[str] = mapped_column(String(30))
    at: Mapped[datetime]
    closed_at: Mapped[datetime | None]
    closed_by: Mapped[str] = mapped_column(String(30), default="", server_default="")
    finding: Mapped[str] = mapped_column(Text, default="", server_default="")


class Lease(Base):
    """A lock that ends by itself (shared.py)."""
    __tablename__ = "leases"
    name: Mapped[str] = mapped_column(String(120), primary_key=True)
    token: Mapped[str] = mapped_column(String(32))
    until: Mapped[float]


class RateLimit(Base):
    """The moments of the latest calls (shared.py)."""
    __tablename__ = "rate_limits"
    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    calls: Mapped[list] = mapped_column(JSON)
    paused_until: Mapped[float]
    at: Mapped[float]


class Counter(Base):
    """How often something happened in one hour (monitor.py)."""
    __tablename__ = "counters"
    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    hour: Mapped[datetime] = mapped_column(primary_key=True)
    count: Mapped[int]


class Database:
    def __init__(self, url: str, create_tables: bool = True, patience: float = 30) -> None:
        """
        Tests let this create the tables. The server uses migrate.py instead, which can also change them.
        `patience`: how many seconds one statement may take. A database that hangs must not hold a customer for ever.
        """
        options = {"connect_args": {"timeout": patience}} if url.startswith("sqlite") else {
            "pool_pre_ping": True, "max_overflow": 15, "pool_recycle": 1800,
            "connect_args": {"connect_timeout": 10, "keepalives_idle": 30, "keepalives_interval": 10, "keepalives_count": 3}}
        # hide_parameters: a database error must not print a customer's message into the log
        self.engine = create_engine(url, hide_parameters=True, **options)
        if self.engine.dialect.name == "postgresql":
            @event.listens_for(self.engine, "connect")
            def limit(connection, _) -> None:  # as a statement, because a connection pooler may refuse it as an option
                connection.execute(f"SET statement_timeout = {int(1000 * patience)}")
                connection.commit()
        self._sessions = sessionmaker(self.engine, expire_on_commit=False)
        if create_tables:
            Base.metadata.create_all(self.engine)

    @contextmanager
    def session(self):
        """Commits at the end, rolls back on an error."""
        with self._sessions.begin() as s:
            yield s

    @contextmanager
    def only_one(self, job: str):
        """
        Yields True for one server at a time. During a deploy the old and the new
        server overlap for a moment, and both would send the same reminder.
        PostgreSQL drops the lock by itself if the server dies.
        """
        if self.engine.dialect.name != "postgresql":
            yield True
            return
        with self.engine.begin() as connection:
            yield connection.scalar(select(func.pg_try_advisory_xact_lock(func.hashtext(job))))


def utc(value: datetime) -> datetime:
    """SQLite hands back times without a zone; they are UTC."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value
