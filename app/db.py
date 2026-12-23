"""Tables. Times are stored in UTC."""
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, create_engine, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


class Base(DeclarativeBase):
    type_annotation_map = {dict: JSON, datetime: DateTime(timezone=True)}


def new_id() -> str:
    return uuid.uuid4().hex


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    awb: Mapped[str] = mapped_column(String(64), index=True)
    ndr_id: Mapped[str] = mapped_column(String(64), index=True)
    source: Mapped[str] = mapped_column(String(10), index=True)  # "pilot", or "test" from the test hooks
    # Needed to finish writes later. Never logged and never returned by the API.
    tms_api_key: Mapped[str] = mapped_column(String(200))
    phone_hash: Mapped[str] = mapped_column(String(64), index=True)
    order: Mapped[dict]
    state: Mapped[dict]
    language: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(20), index=True)
    created_at: Mapped[datetime]
    customer_replied_at: Mapped[datetime | None]
    reminded_at: Mapped[datetime | None]
    resolved_at: Mapped[datetime | None]
    updated_at: Mapped[datetime] = mapped_column(index=True)

    @property
    def forgotten(self) -> bool:
        """Its personal data was deleted (Service.forget_old), so the chat is over."""
        return not self.tms_api_key


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    sender: Mapped[str] = mapped_column(String(10))  # customer, agent, desk
    text: Mapped[str] = mapped_column(Text)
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
    status: Mapped[str] = mapped_column(String(12), index=True, default="pending")  # ok, rejected, replaced, expired
    created_at: Mapped[datetime]


class Event(Base):
    """The shipment's timeline. Details never contain a name, phone or street."""
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    awb: Mapped[str] = mapped_column(String(64), index=True)
    conversation_id: Mapped[str | None] = mapped_column(String(32))
    type: Mapped[str] = mapped_column(String(40))
    detail: Mapped[str] = mapped_column(String(200), default="")
    at: Mapped[datetime]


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


class OptOut(Base):
    __tablename__ = "opt_outs"
    phone_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    at: Mapped[datetime]


class Database:
    def __init__(self, url: str, create_tables: bool = True) -> None:
        """Tests let this create the tables. The server uses migrate.py instead, which can also change them."""
        options = {"connect_args": {"timeout": 30}} if url.startswith("sqlite") else {"pool_pre_ping": True, "max_overflow": 15}
        # hide_parameters: a database error must not print a customer's message into the log
        self.engine = create_engine(url, hide_parameters=True, **options)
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
