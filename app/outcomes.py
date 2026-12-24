"""What became of the parcel. The TMS is asked, and only its own answer counts."""
import logging
import re
from datetime import timedelta

from sqlalchemy import and_, case, func, or_, select

from . import agent, dates
from .agent import HUMAN, NEEDS_DESK, OPTED_OUT
from .core import BOOKED, BY_POLLING, BY_WEBHOOK, FAILED_AGAIN, ON_ITS_WAY, RETURNED, SAMPLE, SHOWN_AS, TMS_STATUS, Core, NotFound, _said_at
from .db import (
    Conversation,
    WebhookEvent,
    upsert,
)
from .shared import Busy
from .tms import TmsRejected, TmsUnavailable
from .webhooks import News

log = logging.getLogger(__name__)
OUTCOME_EVERY, BEFORE_EVERY, OUTCOME_DAYS, OUTCOMES_A_RUN = timedelta(minutes=30), timedelta(hours=6), 10, 3
NEWS_AGE, NEWS_TRIES = timedelta(seconds=10), 5


class Outcomes(Core):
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
            if self._changed_elsewhere(c, shipment):
                self._accept_change(conversation_id, source)
                return
            told = re.sub(r"[^A-Z0-9_]", "_", str(shipment.get("status") or "NONE").upper())[:40]
            outcome = TMS_STATUS.get(told, "")
            if outcome == FAILED_AGAIN and not self._failed_after_booking(shipment):
                outcome = ""  # the failure that we wrote to them about
            with self.db.session() as s:
                c = s.get(Conversation, conversation_id)
                if shipment.get("opted_out") and c.status != OPTED_OUT:
                    self._stopped_elsewhere(s, c)
                if told not in TMS_STATUS and told != c.tms_status:
                    log.warning("the TMS has a status we do not know: %s", told)
                    self._event(s, c, "PARCEL_STATUS_UNKNOWN", told, source, _said_at(shipment, told))
                c.tms_status = told
                self._set_outcome(s, c, outcome, source, _said_at(shipment, *SHOWN_AS.get(outcome, ())))

    def _changed_elsewhere(self, c: Conversation, shipment: dict) -> str:
        """What somebody did to our booking in the TMS, past us: "moved", "cancelled", "returned", or nothing."""
        booked, now, status = c.state["booked"], shipment.get("next_attempt"), shipment.get("status")
        if status == "RTO_CONFIRMED" and "rto" not in c.state["done"]:
            return "returned"
        if not booked:
            return ""
        if status == "REATTEMPT_SCHEDULED" and now and any(now.get(part) != booked[part] for part in ("date", "slot")):
            return "moved"
        return "cancelled" if status == "NDR" and not now and not self._failed_after_booking(shipment) else ""

    def _accept_change(self, conversation_id: str, source: str) -> None:
        """
        The TMS is right, whatever we told the customer. They must not go on seeing a booking that is gone,
        so our own copy is corrected and a person hears of it.

        Asked again while nobody else works on this conversation: the first answer may be older than a
        booking that we made a moment ago. And a change of ours that waits for its answer is settled first.
        """
        with self._lock(conversation_id, patience=5):
            with self.db.session() as s:
                c = s.get(Conversation, conversation_id)
                if self._writes_of(s, c.id, "pending"):
                    return
            shipment = self._tms_of(c).get_shipment(c.awb)
            change = self._changed_elsewhere(c, shipment)
            if not change:
                return
            with self.db.session() as s:
                c = s.get(Conversation, conversation_id)
                self.locks.check(c.id, s)
                before, now = c.state["booked"], shipment.get("next_attempt") if change == "moved" else None
                for write in self._writes_of(s, c.id, "ok"):
                    if write.action == "reattempt":
                        write.status = "cancelled"  # no booking of ours any more, and its key is used up
                done = {*c.state["done"]} - {"reattempt"} | {"moved": {"reattempt"}, "returned": {"rto"}}.get(change, set())
                kept = {key: c.state[key] for key in ("saved_address",) if key in c.state}
                c.state = {**agent.new_state(), **kept, "done": sorted(done), "booked": now and {"date": now["date"], "slot": now["slot"]}}
                words = lambda slot: f"{slot['date']} {slot['slot']}" if slot else "nothing"
                # From the booked day on a return is how the delivery ended, and nothing was undone.
                ended = change == "returned" and (before is None or before["date"] <= dates.today().isoformat())
                what = f"was {words(before)}" + (f", now {words(now)}" if now else "")
                self._event(s, c, "PARCEL_RETURNED" if ended else f"BOOKING_{change.upper()}", what, source,
                            _said_at(shipment, *{"returned": ("RTO_CONFIRMED",), "moved": ("REATTEMPT_SCHEDULED",)}.get(change, ())))
                c.tms_status, c.outcome_checked_at = str(shipment.get("status"))[:40], self._now()
                c.outcome, c.outcome_at = {"moved": BOOKED, "returned": RETURNED}.get(change, ""), self._now()
                if change == "cancelled":
                    c.resolved_at = None  # what we had solved is open again
                if shipment.get("opted_out") and c.status != OPTED_OUT:
                    self._stopped_elsewhere(s, c)
                elif not ended and c.status not in (OPTED_OUT, HUMAN, NEEDS_DESK):
                    self.to_desk(s, c, f"changed in the TMS: the booking was {change}")

    @staticmethod
    def _failed_after_booking(shipment: dict) -> bool:
        events = [e.get("event") for e in shipment.get("timeline") or []]
        return "REATTEMPT_SCHEDULED" in events and "DELIVERY_FAILED" in events[events.index("REATTEMPT_SCHEDULED"):]

    def check_outcomes(self) -> int:
        """
        Ask what became of our bookings, a few parcels a minute. From the booked day on each is asked
        about every half hour, for ten days. Before that day every six hours: somebody may have
        moved or cancelled it, and the TMS does not promise to tell us.
        """
        booked_for, today, asked = Conversation.state["booked"]["date"].as_string(), dates.today().isoformat(), Conversation.outcome_checked_at
        with self.db.session() as s:
            ids = s.scalars(select(Conversation.id).where(
                Conversation.source == "pilot", Conversation.outcome.in_((BOOKED, ON_ITS_WAY)), Conversation.credential_id.is_not(None),
                booked_for >= (dates.today() - timedelta(days=OUTCOME_DAYS)).isoformat(),
                or_(asked.is_(None), asked < self._now() - BEFORE_EVERY, and_(booked_for <= today, asked < self._now() - OUTCOME_EVERY)),
            ).order_by(case((booked_for <= today, 0), else_=1), asked).limit(OUTCOMES_A_RUN)).all()
        for conversation_id in ids:
            try:
                self._look_up_outcome(conversation_id, BY_POLLING)
            except Busy:
                continue  # somebody is writing in this chat; next time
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
            with self.db.session() as s:
                if self.held_back or self.paused(s):
                    return "skipped"  # polling finds it again once the agent goes on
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
