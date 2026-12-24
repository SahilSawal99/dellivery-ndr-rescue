"""
What signing in has to remember: sessions that were ended, and one-time codes that were used.

The cookie itself is not stored (auth.py). Here is only the list of those that no longer
count, so signing out also ends a copy of the cookie that somebody else might have.
"""
import time

from sqlalchemy import delete, select

from .db import Database, SessionMark, upsert

KEPT = 24 * 3600  # longer than any session lasts


class Sessions:
    def __init__(self, db: Database) -> None:
        self._db = db

    def end(self, session: str) -> None:
        self._mark(f"one:{session}")

    def end_all(self, name: str) -> None:
        """Every session of this person that began until now, on every computer."""
        self._mark(f"all:{name}")

    def ended(self, session: str, name: str, began: float) -> bool:
        with self._db.session() as s:
            marks = dict(s.execute(select(SessionMark.name, SessionMark.at).where(SessionMark.name.in_((f"one:{session}", f"all:{name}")))).all())
        return f"one:{session}" in marks or marks.get(f"all:{name}", 0) >= began

    def first_use(self, name: str, step: int) -> bool:
        """Is this one-time code new? Whoever looked over their shoulder cannot use it again."""
        with self._db.session() as s:
            return s.scalar(upsert(s, SessionMark).values(name=f"code:{name}:{step}", at=time.time()).on_conflict_do_nothing().returning(
                SessionMark.name)) is not None

    def forget_old(self) -> None:
        with self._db.session() as s:
            s.execute(delete(SessionMark).where(SessionMark.at < time.time() - KEPT))

    def _mark(self, name: str) -> None:
        now = time.time()
        with self._db.session() as s:
            s.execute(upsert(s, SessionMark).values(name=name, at=now).on_conflict_do_update(index_elements=[SessionMark.name], set_={"at": now}))
