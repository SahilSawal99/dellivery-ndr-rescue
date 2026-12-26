"""Changing the TMS so that nothing happens twice, and finding out what became of a change whose answer was lost."""
import logging
from collections.abc import Callable
from datetime import date, timedelta
from functools import partial

from sqlalchemy import func, select, update

from . import agent, dates
from .agent import NEEDS_DESK, RESOLVED, WAITING, Order, WriteResult
from .core import BOOKED, BY_POLLING, BY_WRITE, DELIVERED, RETURNED, SHOWN_AS, TMS_STATUS, Core, _said_at
from .db import (
    Conversation,
    TmsWrite,
    utc,
)
from .shared import Busy, LockLost
from .tms import TmsClient, TmsRejected, TmsUnavailable

log = logging.getLogger(__name__)
# A write that is not confirmed: tried on every run at first, then slowly, and after a day a person decides (Desk.dead_letters).
QUICK_TRIES, SLOWLY, GIVE_UP = 10, timedelta(minutes=10), timedelta(hours=24)
# What became of a change, in words that say what we really know. Worked out from what is stored, never set by hand.
REQUESTED, PROCESSING, CONFIRMED, FAILED, NEEDS_HUMAN, REPLACED, CANCELLED = STATES = (
    "REQUESTED",  # saved, and not sent yet
    "PROCESSING",  # sent, and the TMS has not said what became of it
    "CONFIRMED",  # the TMS accepted it. Not a delivery
    "FAILED",  # the TMS refused it, or its time was over
    "NEEDS_HUMAN",  # a day without an answer: a person decides
    "REPLACED",  # the customer chose something else before it was confirmed
    "CANCELLED",  # it was confirmed, and somebody undid it in the TMS
)
SEND_ORDER = ("opt_out", "address", "prepaid", "reattempt", "rto")  # a booking to the wrong address would only fail again


def _decision(payload: dict) -> dict:
    """What was decided, without the remark about who decided it."""
    return {k: v for k, v in payload.items() if k not in ("note", "reason")}


def _shows(row: TmsWrite, shipment: dict) -> bool:
    """Is the parcel as this change wants it?"""
    wanted, address = row.payload, shipment.get("address")
    return {"reattempt": lambda: shipment.get("next_attempt") == {"date": wanted["date"], "slot": wanted["slot"]},
            "rto": lambda: shipment.get("status") == "RTO_CONFIRMED",
            "address": lambda: isinstance(address, dict) and all(address.get(key) == wanted[key] for key in ("line1", "pincode")),
            "prepaid": lambda: str(shipment.get("payment_mode", "")).startswith("PREPAID"),
            "opt_out": lambda: bool(shipment.get("opted_out"))}[row.action]()


def state_of(row: TmsWrite) -> str:
    if row.status == "pending":
        return PROCESSING if row.tried_at or row.attempts else REQUESTED
    return {"ok": CONFIRMED, "rejected": FAILED, "expired": FAILED, "dead": NEEDS_HUMAN, "replaced": REPLACED, "cancelled": CANCELLED}[row.status]


class Bookings(Core):
    @staticmethod
    def _pincode_check(tms: TmsClient) -> Callable[[str], bool]:
        def check(pincode: str) -> bool:
            try:
                return tms.is_serviceable(pincode)
            except TmsUnavailable:
                return True  # the address write checks it again
        return check

    def _write(self, c: Conversation, writes: list[tuple[str, dict]]) -> list[WriteResult]:
        """
        Save every write first, then send them in order, stopping at a failure.

        Each new decision gets a new key, because the TMS answers a reused key
        with the old result. But the same decision as last time gets its old key
        again: we may have crashed, or lost the response, after the TMS did it.
        That is what keeps one booking one booking.
        """
        undone = self._undone(c, writes)
        with self.db.session() as s:
            s.execute(update(TmsWrite).where(TmsWrite.id.in_(undone)).values(status="cancelled"))
            last = {w.action: w for w in self._writes_of(s, c.id, "pending", "ok", "dead")}  # given up is still not known to have failed
            unfinished = {a: w for a, w in last.items() if w.status != "ok" and a != "opt_out"}
            rows = []
            for action, payload in writes:
                old = last.get(action)
                if old and _decision(old.payload) == _decision(payload):
                    if old.tried_at is None and not old.attempts:
                        old.payload = payload  # never sent, so the note for the courier can still change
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
            s.add_all(rows)
        return self._send_all(c, rows)

    def _undone(self, c: Conversation, writes: list[tuple[str, dict]]) -> list[int]:
        """
        Changes that the TMS had confirmed and that somebody has undone there since. Asked for
        again they need a new key: the old one would only repeat the old answer, and we would
        tell the customer about a booking that does not exist.
        """
        with self.db.session() as s:
            last = {w.action: w for w in self._writes_of(s, c.id, "pending", "ok", "dead")}
        found = []
        for action, payload in writes:
            old = last.get(action)
            if old and old.status == "ok" and _decision(old.payload) == _decision(payload):
                try:
                    if self._already_done(c, old) is None:
                        found.append(old.id)
                except (TmsRejected, TmsUnavailable):
                    pass  # not known, so nothing changes: the same key is the safe choice
        return found

    def _send_all(self, c: Conversation, rows: list[TmsWrite]) -> list[WriteResult]:
        rows, results, seen = sorted(rows, key=lambda w: SEND_ORDER.index(w.action)), [], None
        for n, row in enumerate(rows):
            if seen is None and row.action != "opt_out" and row.tried_at is None:  # those that may have arrived were settled first
                over, seen = self._over(c, [r for r in rows[n:] if r.action != "opt_out" and r.tried_at is None])
                if over:
                    return results + over
            self._still_wanted(c, row)
            with self.db.session() as s:  # before it is sent: after a crash we must know that it may have arrived
                s.execute(update(TmsWrite).where(TmsWrite.id == row.id, TmsWrite.status == "pending").values(tried_at=self._now()))
            if row.action == "reattempt" and row.tried_at is None and _shows(row, seen):  # by phone, or by an earlier try of ours
                result = self._store(c, row, WriteResult(row.action, "ok", row.payload, seen))
            else:
                result = self._send(c, row)
            results.append(result)
            if result.outcome == "rejected":
                with self.db.session() as s:  # never book a slot for an address that was refused
                    s.execute(update(TmsWrite).where(TmsWrite.id.in_([r.id for r in rows]),
                                                     TmsWrite.status == "pending").values(status="replaced"))
            if result.outcome != "ok":
                break
        return results

    def _still_wanted(self, c: Conversation, row: TmsWrite) -> None:
        """
        Asked before every single try. Between two of them another server may have taken this chat over and booked
        something else, or the customer said STOP in another chat. Then ours must not arrive after that.
        """
        self.locks.check(c.id)
        with self.db.session() as s:
            if s.scalar(select(TmsWrite.status).where(TmsWrite.id == row.id)) == "replaced":
                raise LockLost(c.id)

    def _over(self, c: Conversation, new: list[TmsWrite]) -> tuple[list[WriteResult], dict]:
        """
        Is there still a parcel to change, and how does it look? The TMS takes a booking for one that is already
        going back, and a second one for the same slot (evals/tms_contract.py). So before a change is sent for the
        first time, look. A TMS that cannot be read cannot be written to either: the change stays saved.
        """
        if self._open_a_moment_ago(c):
            return [], {}
        try:
            shipment = self._tms_of(c).get_shipment(c.awb)
        except TmsUnavailable as exc:
            return [self._not_confirmed(new[0], str(exc), sent=False)], {}
        except TmsRejected:
            return [], {}  # the change will hear the same, and says it better
        status = str(shipment.get("status") or "")
        now, wishes_return = TMS_STATUS.get(status), all(row.action == "rto" for row in new)
        if now != DELIVERED and (now != RETURNED or wishes_return):
            return [], shipment
        with self.db.session() as s:
            s.execute(update(TmsWrite).where(TmsWrite.id.in_([row.id for row in new])).values(status="rejected", problem="PARCEL_CLOSED"))
            said_at = _said_at(shipment, *SHOWN_AS[now])
            self._event(s, c, "TMS_CHANGE_NOT_SENT", now, BY_POLLING, said_at)
            self._set_outcome(s, s.get(Conversation, c.id), now, BY_POLLING, said_at)
        return [WriteResult(new[-1].action, "rejected", new[-1].payload, {"parcel": now}, "PARCEL_CLOSED")], shipment

    def _open_a_moment_ago(self, c: Conversation) -> bool:
        """
        On a key that is near its limit one more look makes a customer wait, so there our look of the last two
        minutes will do. On a quiet key it never does, nor for a parcel that is booked or closed, nor after a
        change of ours that nobody confirmed: it may have arrived since we looked.
        """
        tms = self._tms_of(c)
        if tms.heard_lately(c.awb) != "NDR" or c.outcome in (DELIVERED, RETURNED) or not tms.busy():
            return False
        with self.db.session() as s:
            return not any(row.tried_at for row in self._writes_of(s, c.id, "pending", "dead", "replaced"))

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
                response = self._tms_of(c).write(row.awb, row.action, row.payload, row.idempotency_key, partial(self._still_wanted, c, row))
                result = WriteResult(row.action, "ok", row.payload, response)
                if row.action in ("reattempt", "rto") and not self._is_there(c, row, response):
                    if not _shows(row, response):
                        return self._not_confirmed(row, "the answer does not show it")
                    result, status = WriteResult(row.action, "rejected", row.payload, code="UNDONE_SINCE"), "cancelled"
        except TmsRejected as exc:
            if exc.status in (401, 403):  # that is about our key, and no answer to what the customer wants
                return self._not_confirmed(row, f"the TMS refused our key: {exc.status}")
            result = WriteResult(row.action, "rejected", row.payload, code=exc.code)
            if exc.code != "OPTED_OUT" and (shipment := self._already_done(c, row, quietly=True)):
                result = WriteResult(row.action, "ok", row.payload, shipment)
        except TmsUnavailable as exc:
            return self._not_confirmed(row, str(exc))
        return self._store(c, row, result, status)

    def _is_there(self, c: Conversation, row: TmsWrite, answer: dict) -> bool:
        """
        Nobody hears "booked" for a booking that is not there. A first answer shows it. For a key that was used before
        the TMS repeats its old answer, also if somebody has cancelled or moved the booking since: then we look.
        """
        used_before = row.status == "pending" and (row.tried_at is not None or row.attempts)
        return _shows(row, answer) if _shows(row, answer) and not used_before else self._already_done(c, row) is not None

    def _store(self, c: Conversation, row: TmsWrite, result: WriteResult, status: str = "") -> WriteResult:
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

    def _not_confirmed(self, row: TmsWrite, problem: str, sent: bool = True) -> WriteResult:
        log.warning("TMS write %s for %s not confirmed: %s", row.action, row.awb, problem)
        with self.db.session() as s:
            s.execute(update(TmsWrite).where(TmsWrite.id == row.id).values(
                attempts=TmsWrite.attempts + 1, problem=problem[:60], **({"tried_at": self._now()} if sent else {})))
        return WriteResult(row.action, "unknown", row.payload)  # stays pending

    @staticmethod
    def _too_late(row: TmsWrite) -> bool:
        """A booking that waited so long for the TMS that its time is over."""
        if row.action != "reattempt":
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
        return shipment if _shows(row, shipment) else None

    # -- changes that were not confirmed ----------------------------------------------------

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
