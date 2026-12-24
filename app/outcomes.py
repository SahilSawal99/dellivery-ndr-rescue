"""What became of the parcel. The TMS is asked, and only its own answer counts."""
import logging
import re
from datetime import timedelta

from sqlalchemy import func, or_, select

from . import dates
from .core import BOOKED, BY_POLLING, BY_WEBHOOK, FAILED_AGAIN, ON_ITS_WAY, SAMPLE, SHOWN_AS, TMS_STATUS, Core, NotFound, _said_at
from .db import (
    Conversation,
    WebhookEvent,
    upsert,
)
from .shared import Busy
from .tms import TmsRejected, TmsUnavailable
from .webhooks import News

log = logging.getLogger(__name__)
OUTCOME_EVERY, OUTCOME_DAYS, OUTCOMES_A_RUN = timedelta(minutes=30), 10, 3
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
            told = re.sub(r"[^A-Z0-9_]", "_", str(shipment.get("status") or "NONE").upper())[:40]
            outcome = TMS_STATUS.get(told, "")
            if outcome == FAILED_AGAIN and not self._failed_after_booking(shipment):
                outcome = ""  # the failure that we wrote to them about
            with self.db.session() as s:
                c = s.get(Conversation, conversation_id)
                if told not in TMS_STATUS and told != c.tms_status:
                    log.warning("the TMS has a status we do not know: %s", told)
                    self._event(s, c, "PARCEL_STATUS_UNKNOWN", told, source, _said_at(shipment, told))
                c.tms_status = told
                self._set_outcome(s, c, outcome, source, _said_at(shipment, *SHOWN_AS.get(outcome, ())))

    @staticmethod
    def _failed_after_booking(shipment: dict) -> bool:
        events = [e.get("event") for e in shipment.get("timeline") or []]
        return "REATTEMPT_SCHEDULED" in events and "DELIVERY_FAILED" in events[events.index("REATTEMPT_SCHEDULED"):]

    def check_outcomes(self) -> int:
        """From the booked day on, ask what happened: a few parcels a minute, each every half hour, for ten days."""
        booked_for = Conversation.state["booked"]["date"].as_string()
        with self.db.session() as s:
            ids = s.scalars(select(Conversation.id).where(
                Conversation.source == "pilot", Conversation.outcome.in_((BOOKED, ON_ITS_WAY)), Conversation.credential_id.is_not(None),
                booked_for <= dates.today().isoformat(), booked_for >= (dates.today() - timedelta(days=OUTCOME_DAYS)).isoformat(),
                or_(Conversation.outcome_checked_at.is_(None), Conversation.outcome_checked_at < self._now() - OUTCOME_EVERY),
            ).order_by(Conversation.outcome_checked_at).limit(OUTCOMES_A_RUN)).all()
        for conversation_id in ids:
            self._look_up_outcome(conversation_id, BY_POLLING)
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
