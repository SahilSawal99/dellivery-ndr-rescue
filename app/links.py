"""
Links to a customer's chat.

* The key in a link is 256 random bits, made for the link alone. We keep only its
  hash, so a copy of the database opens no chat.
* It stands behind the # of the address. Browsers never send that part, so it is in
  no log, no proxy and no Referer. The page hands it over in a header.
* It ends by itself after some days, when the desk revokes it, and when the
  customer's data is deleted.
"""
import hashlib
import secrets
from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select, update

from .db import ChatLink, Database, utc

DAYS = 7


class NoLink(Exception):
    """Nobody made this key."""


class LinkEnded(Exception):
    """It was a good link once: expired or revoked."""


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()  # no salt: nobody can guess 256 random bits


class Links:
    def __init__(self, db: Database, now: Callable[[], datetime], days: int = DAYS) -> None:
        self._db, self._now, self.days = db, now, days

    def make(self, s, conversation_id: str, by: str = "") -> tuple[str, datetime]:
        """A new key, shown this once, and when it ends. Links that were made before stay good."""
        key, ends = secrets.token_urlsafe(32), self._now() + timedelta(days=self.days)
        s.add(ChatLink(key_hash=_hash(key), conversation_id=conversation_id, created_at=self._now(), expires_at=ends, created_by=by))
        return key, ends

    def open(self, key: str) -> str:
        """The conversation that this key opens."""
        with self._db.session() as s:
            link = s.get(ChatLink, _hash(key)) if 0 < len(key) <= 100 else None
        if link is None:
            raise NoLink
        if link.revoked_at or utc(link.expires_at) <= self._now():
            raise LinkEnded
        return link.conversation_id

    def revoke(self, s, conversation_id: str) -> int:
        return s.execute(update(ChatLink).where(ChatLink.conversation_id == conversation_id, ChatLink.revoked_at.is_(None),
                                                ChatLink.expires_at > self._now()).values(revoked_at=self._now())).rowcount

    def count(self, s, conversation_id: str) -> int:
        """How many still open this chat?"""
        return s.scalar(select(func.count()).select_from(ChatLink).where(
            ChatLink.conversation_id == conversation_id, ChatLink.revoked_at.is_(None), ChatLink.expires_at > self._now()))

    @staticmethod
    def forget(s, conversation_ids: list[str]) -> None:
        s.execute(delete(ChatLink).where(ChatLink.conversation_id.in_(conversation_ids)))
