"""Tables. Times are stored in UTC."""
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, create_engine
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
    status: Mapped[str] = mapped_column(String(12), index=True, default="pending")  # ok, rejected, replaced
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


class OptOut(Base):
    __tablename__ = "opt_outs"
    phone_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    at: Mapped[datetime]


class Database:
    def __init__(self, url: str) -> None:
        options = {"connect_args": {"timeout": 30}} if url.startswith("sqlite") else {"pool_pre_ping": True}
        self.engine = create_engine(url, **options)
        self._sessions = sessionmaker(self.engine, expire_on_commit=False)
        Base.metadata.create_all(self.engine)

    @contextmanager
    def session(self):
        """Commits at the end, rolls back on an error."""
        with self._sessions.begin() as s:
            yield s


def utc(value: datetime) -> datetime:
    """SQLite hands back times without a zone; they are UTC."""
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
