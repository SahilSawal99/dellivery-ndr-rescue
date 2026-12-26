"""
What a person on call needs to see: is the TMS slow, does the AI fail, do webhooks
arrive, is anything stuck. Shown on the console's System page.

Counts are kept in memory and added to the database twice a minute, one row for
each figure and hour, so a busy server costs no more than a quiet one, and
the figures of several servers add up. A crash loses half a minute of them.
"""
import logging
import threading
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import delete, func, select

from . import dates
from .db import Counter, Database, WebhookEvent, upsert

log = logging.getLogger(__name__)


def to_chat(url: str, transport: httpx.BaseTransport | None = None) -> Callable[[str], None]:
    """Posts {"text": ...}, which Slack, Google Chat, Mattermost and others understand. The address is a secret, so it is never logged."""
    def tell(text: str) -> None:
        try:
            with httpx.Client(timeout=10, transport=transport) as http:
                http.post(url, json={"text": f"NDR desk: {text}"}).raise_for_status()
        except (httpx.HTTPError, httpx.InvalidURL) as exc:
            raise RuntimeError(f"the alert could not be sent: {type(exc).__name__}") from None
    return tell


STEPS = (250, 500, 1000, 2000, 5000, 10_000, 100_000)  # milliseconds: how the times are grouped
KEPT = timedelta(days=30)
ENOUGH, TOO_MANY = 20, 0.2  # calls in an hour before we judge, and the share of them that may fail
A_FEW = 5  # when each one of them failed


class Monitor:
    def __init__(self, db: Database) -> None:
        self._db, self._lock = db, threading.Lock()
        self._new: dict[tuple[str, datetime], int] = defaultdict(int)
        self._alerts: set[str] = set()

    def count(self, name: str, times: int = 1) -> None:
        hour = dates.now().astimezone(UTC).replace(minute=0, second=0, microsecond=0)
        if times:
            with self._lock:
                self._new[name, hour] += times

    def timed(self, name: str, ok: bool, ms: float) -> None:
        """One call to somebody else's server: did it work, and how long did it take?"""
        self.count(f"{name}_{'ok' if ok else 'failed'}")
        self.count(f"{name}_ms_{next((step for step in STEPS if ms <= step), STEPS[-1])}")

    def save(self) -> None:
        with self._lock:
            new, self._new = self._new, defaultdict(int)
        if not new:
            return
        try:
            with self._db.session() as s:
                for (name, hour), count in sorted(new.items()):
                    s.execute(upsert(s, Counter).values(name=name, hour=hour, count=count).on_conflict_do_update(
                        index_elements=[Counter.name, Counter.hour], set_={"count": Counter.count + count}))
        except Exception:
            with self._lock:  # not lost: they go with the next round
                for key, count in new.items():
                    self._new[key] += count
            raise

    def forget_old(self) -> None:
        with self._db.session() as s:
            s.execute(delete(Counter).where(Counter.hour < dates.now().astimezone(UTC) - KEPT))

    # -- reading ------------------------------------------------------------------------

    def figures(self, hours: int = 24) -> dict[str, Any]:
        since = dates.now().astimezone(UTC) - timedelta(hours=hours)
        with self._db.session() as s:
            sums = select(Counter.name, func.sum(Counter.count)).where(Counter.hour > since).group_by(Counter.name)
            totals = defaultdict(int, s.execute(sums).all())
            inbox = dict(s.execute(select(WebhookEvent.status, func.count()).where(
                WebhookEvent.received_at > since).group_by(WebhookEvent.status)).all())
            newest = s.scalar(select(func.max(WebhookEvent.received_at)))
        ai = self._calls(totals, "ai") | {"suspicious": totals["suspicious"], "own_reader": totals["own_reader"]}
        whatsapp = self._calls(totals, "whatsapp") | {"unanswered": totals["whatsapp_unanswered"]}
        return {"errors": totals["server_error"], "tms": self._calls(totals, "tms"), "ai": ai, "whatsapp": whatsapp,
                "webhooks": {"accepted": sum(inbox.values()), "refused": totals["webhook_refused"], "repeated": totals["webhook_repeated"],
                             "waiting": inbox.get("new", 0), "failed": inbox.get("failed", 0), "newest": newest}}

    @staticmethod
    def _calls(totals: dict[str, int], name: str) -> dict[str, Any]:
        ok, failed = totals[f"{name}_ok"], totals[f"{name}_failed"]
        return {"calls": ok + failed, "failed": failed, "failed_percent": round(100 * failed / (ok + failed), 1) if ok + failed else None,
                "typical_ms": _within(totals, name, 0.5), "slowest_ms": _within(totals, name, 0.95)}

    def alerts(self, *, stuck_writes: int, late_cases: int, outreach_stuck: bool, ai_paused: bool, given_up: int = 0,
               slow: dict[str, int] | None = None, paused: bool = False, no_backup: bool = False) -> list[str]:
        """What somebody should look at now, in plain words. A new one is also written to the log, for the host's alarms."""
        now = self.figures(hours=1)
        found = [text for text, wrong in {
            f"{stuck_writes} changes have waited over an hour for the TMS": stuck_writes,
            f"Changes that were given up after a day without an answer: {given_up}": given_up,
            **{f"{what}: {count}": count for what, count in (slow or {}).items()},
            "The TMS fails often: more than 1 in 5 calls in the last hour": _bad(now["tms"]) or now["tms"]["failed"] == now["tms"]["calls"] >= A_FEW,
            "The AI model fails often. Our own reader takes over": ai_paused or _bad(now["ai"]),
            "WhatsApp fails often. Has the token ended?": _bad(now["whatsapp"], enough=A_FEW),
            f"{now['whatsapp']['unanswered']} WhatsApp messages from customers could not be answered": now["whatsapp"]["unanswered"],
            f"{now['webhooks']['failed']} webhooks could not be worked on. Polling still finds those parcels": now["webhooks"]["failed"],
            "The agent is paused. It contacts and answers nobody by itself": paused,
            "Our own server had unexpected errors in the last hour. The log names them": now["errors"],
            "No checked backup of the database in the last day and a half": no_backup,
            "New failed deliveries could not be read for over an hour": outreach_stuck,
            f"{late_cases} customers have waited too long for a person": late_cases,
        }.items() if wrong]
        kinds = {" ".join(word for word in text.split() if not word.isdigit()) for text in found}
        for text in kinds - self._alerts:
            log.error("ALERT: %s", text)
        self._alerts = kinds
        return found


def _bad(calls: dict[str, Any], enough: int = ENOUGH) -> bool:
    return calls["calls"] >= enough and calls["failed"] / calls["calls"] > TOO_MANY


def _within(totals: dict[str, int], name: str, share: float) -> int | None:
    """This share of the calls took no longer than so many milliseconds (one of STEPS)."""
    counts = [totals[f"{name}_ms_{step}"] for step in STEPS]
    so_far, wanted = 0, share * sum(counts)
    for step, count in zip(STEPS, counts, strict=True):
        so_far += count
        if count and so_far >= wanted:
            return step
    return None
