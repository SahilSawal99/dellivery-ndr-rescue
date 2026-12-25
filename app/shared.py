"""
What several servers must agree on: who works on a conversation, and how many
calls were made. Kept in the database, so there is no second service to run.

Locks are leases. A server that works on something owns it for LEASE seconds and
says every BEAT seconds that it is still there. If it dies, the lease ends and
another server goes on. All times come from the database's clock, because two
servers' own clocks differ.
"""
import hashlib
import hmac
import logging
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from weakref import WeakSet, WeakValueDictionary

from sqlalchemy import Float, cast, delete, func, literal_column, select, update

from .db import Database, Lease, RateLimit, new_id, upsert
from .limits import Limit
from .tms import LIMIT_PER_MINUTE, is_busy, until_a_place

log = logging.getLogger(__name__)
LEASE, BEAT = 45.0, 10.0
PATIENCE = 150.0  # one message can wait for a slow TMS twice


class Busy(Exception):
    """Another server is still working on this."""


class LockLost(Busy):
    """We were silent for so long that another server may have taken over. Stop: nothing more may be written."""


def _now(s):
    """The database's clock, in seconds."""
    if s.get_bind().dialect.name == "postgresql":
        return cast(func.extract("epoch", func.clock_timestamp()), Float)
    return literal_column("((julianday('now') - 2440587.5) * 86400.0)", Float)


class Locks:
    _all: WeakSet["Locks"] = WeakSet()
    _beating = threading.Lock()

    def __init__(self, db: Database) -> None:
        self.db = db
        # Threads of this server queue here first, so that only one of them asks the database.
        self.here: WeakValueDictionary[str, threading.Lock] = WeakValueDictionary()
        self._held: dict[str, str] = {}  # name: the token that proves it is ours
        self._guard = threading.Lock()
        Locks._all.add(self)

    @contextmanager
    def hold(self, name: str, patience: float = PATIENCE) -> Iterator[None]:
        with self._guard:
            here = self.here.setdefault(name, threading.Lock())
        with here:
            token, give_up, pause = new_id(), time.monotonic() + patience, 0.05
            while not self._take(name, token):
                if time.monotonic() > give_up:
                    raise Busy(name)
                time.sleep(pause)
                pause = min(0.5, pause * 1.5)
            self._held[name] = token
            if str(self.db.engine.url) != "sqlite://":  # one in memory (evals/) can be seen by its own thread only
                self._start_beating()
            try:
                yield
            finally:
                del self._held[name]
                try:
                    with self.db.session() as s:
                        s.execute(delete(Lease).where(Lease.name == name, Lease.token == token))
                except Exception:  # it ends by itself, and must not hide what went wrong inside
                    log.exception("a lock was not given back; it ends in %s seconds", LEASE)

    def _take(self, name: str, token: str) -> bool:
        with self.db.session() as s:
            ends = _now(s) + LEASE
            return s.scalar(upsert(s, Lease).values(name=name, token=token, until=ends).on_conflict_do_update(
                index_elements=[Lease.name], set_={"token": token, "until": ends}, where=Lease.until < _now(s)).returning(Lease.token)) == token

    def check(self, name: str, s=None) -> None:
        """
        Is it still ours? Asked before every TMS write, and inside the transaction
        that saves the result: the row stays locked until that commits, so nobody
        can take over in between.
        """
        if s is None:
            with self.db.session() as s:
                return self.check(name, s)
        if s.execute(update(Lease).where(Lease.name == name, Lease.token == self._held.get(name)).values(until=_now(s) + LEASE)).rowcount != 1:
            raise LockLost(name)

    def _renew(self) -> None:
        if tokens := list(self._held.values()):
            with self.db.session() as s:
                s.execute(update(Lease).where(Lease.token.in_(tokens)).values(until=_now(s) + LEASE))

    @classmethod
    def _start_beating(cls) -> None:
        """One thread for the whole server, started with the first lock."""
        if cls._beating.acquire(blocking=False):
            threading.Thread(target=cls._beat, daemon=True, name="leases").start()

    @classmethod
    def _beat(cls) -> None:
        while True:
            time.sleep(BEAT)
            for locks in list(cls._all):
                try:
                    locks._renew()
                except Exception:
                    log.exception("the locks could not be renewed")


class Counts:
    """Who called how often, for all servers together. Names are hashed: they hold addresses and chat links."""

    def __init__(self, db: Database, secret: str = "") -> None:
        self.db, self._secret = db, secret.encode()

    def _row(self, name: str) -> str:
        return hmac.new(self._secret or b"-", name.encode(), hashlib.sha256).hexdigest()

    @contextmanager
    def _locked(self, name: str):
        """The row, ours until the end of the transaction. An INSERT first, because that locks it on both databases."""
        with self.db.session() as s:
            row = self._row(name)
            calls, paused, now = s.execute(upsert(s, RateLimit).values(name=row, calls=[], paused_until=0.0, at=_now(s)).on_conflict_do_update(
                index_elements=[RateLimit.name], set_={"at": _now(s)}).returning(RateLimit.calls, RateLimit.paused_until, RateLimit.at)).one()
            yield calls, paused, now, lambda **new: s.execute(update(RateLimit).where(RateLimit.name == row).values(**new))

    def wait(self, name: str, count: int, seconds: float, add: bool = True, spread: int = 0) -> float:
        """Count this call and return 0, or return how many seconds until one is allowed."""
        with self._locked(name) as (calls, paused, now, save):
            calls = [t for t in calls if now - t < seconds]
            if paused > now:
                return paused - now
            if wait := until_a_place(calls, now, count, seconds, spread):
                return wait
            if add:
                save(calls=[*calls, round(now, 3)])
            return 0.0

    def busy(self, name: str, count: int, seconds: float) -> bool:
        with self.db.session() as s:
            row = s.execute(select(RateLimit.calls, RateLimit.paused_until, _now(s)).where(RateLimit.name == self._row(name))).first()
        return row is not None and is_busy(*row, count, seconds)

    def pause(self, name: str, seconds: float) -> None:
        with self._locked(name) as (_, paused, now, save):
            save(paused_until=max(paused, now + seconds))

    def forget_old(self, seconds: float = 2 * 24 * 3600) -> None:
        with self.db.session() as s:
            s.execute(delete(RateLimit).where(RateLimit.at < select(_now(s)).scalar_subquery() - seconds))
            s.execute(delete(Lease).where(Lease.until < select(_now(s)).scalar_subquery() - seconds))


class SharedLimit(Limit):
    """
    A Limit for all servers together. This server's own count comes first: a caller
    who floods us is turned away without asking the database each time.
    """

    def __init__(self, counts: Counts, name: str, count: int, seconds: float = 60) -> None:
        super().__init__(count, seconds)
        self._counts, self._name = counts, name

    def wait(self, key: str = "") -> int:
        return super().wait(key) or self._ask(key, True)

    def full(self, key: str = "") -> bool:
        return super().full(key) or bool(self._ask(key, False))

    def _ask(self, key: str, add: bool) -> int:
        seconds = self._counts.wait(f"{self._name}:{key}", self._count, self._seconds, add)
        return int(seconds) + 1 if seconds else 0


class SharedTmsLimiter:
    """The TMS's 30 requests a minute, shared by all servers that use the same key. Same methods as tms.RateLimiter."""

    def __init__(self, counts: Counts, key: str, limit: int = LIMIT_PER_MINUTE, window: float = 60.0, spread: int = 0) -> None:
        self._counts, self._name, self.limit, self.window, self.spread = counts, f"tms:{key}", limit, window, spread

    def wait_time(self, _: float) -> float:
        return self._counts.wait(self._name, self.limit, self.window, spread=self.spread)

    def busy(self, _: float) -> bool:
        return self._counts.busy(self._name, self.limit, self.window)

    def pause(self, _: float, seconds: float) -> None:
        self._counts.pause(self._name, seconds)


MakeLimit = Callable[[str, int, float], Limit]
