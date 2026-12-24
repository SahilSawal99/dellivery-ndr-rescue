"""Forgetting personal data, by age or because a customer asks for it, and catching up after a restore."""
from collections.abc import Sequence
from contextlib import ExitStack
from datetime import timedelta

from sqlalchemy import delete, func, or_, select, update

from . import agent
from .agent import CLOSED, HUMAN, NEEDS_DESK, OPTED_OUT, WAITING
from .core import BOOKED, DELETED, RETURNED, SAMPLE, Core, NotFound, Unconfirmed
from .db import (
    AuditLog,
    Consent,
    Conversation,
    Credential,
    Event,
    Incident,
    Incoming,
    Message,
    Note,
    TmsWrite,
    WebhookEvent,
)
from .tms import TmsRejected, TmsUnavailable


class Retention(Core):
    def catch_up(self, days: int = 14) -> dict[str, int]:
        """
        After a restore: the backup does not know what happened after it was made. A booking we have
        forgotten would be made twice, and somebody who said STOP would hear from us again. The TMS
        still knows both, so ask it about every conversation of the last days before the server starts.
        """
        with self.db.session() as s:
            recent = s.scalars(select(Conversation.id).where(
                Conversation.updated_at > self._now() - timedelta(days=days), Conversation.credential_id.is_not(None),
                Conversation.source != SAMPLE, Conversation.status != OPTED_OUT).order_by(Conversation.updated_at.desc())).all()
        found = {"asked": len(recent), "stopped": 0, "to_desk": 0, "unknown": 0}
        for conversation_id in recent:
            with self._lock(conversation_id):
                with self.db.session() as s:
                    c = s.get(Conversation, conversation_id)
                try:
                    shipment = self._tms_of(c).get_shipment(c.awb)
                except (TmsRejected, TmsUnavailable):
                    found["unknown"] += 1
                    continue
                with self.db.session() as s:
                    c = s.get(Conversation, conversation_id)
                    booked, returned = shipment.get("next_attempt"), shipment["status"] == "RTO_CONFIRMED"
                    waiting = self._writes_of(s, c.id, "pending")  # these are finished with their old keys, as always
                    known = [c.state["booked"], *({"date": w.payload["date"], "slot": w.payload["slot"]} for w in waiting if w.action == "reattempt")]
                    sent_back = returned and "rto" not in c.state["done"] and all(w.action != "rto" for w in waiting)
                    if shipment.get("opted_out"):
                        self._stopped_elsewhere(s, c)
                        found["stopped"] += 1
                    elif sent_back or (booked and booked not in known):
                        # What was open in the backup is history: neither a yes nor a saved write may bring it back.
                        c.state = {**agent.new_state(), "booked": booked, "done": ["rto"] if returned else []}
                        for old in waiting:
                            old.status = "replaced"
                        c.status, c.updated_at = NEEDS_DESK, self._now()
                        self._event(s, c, "CONVERSATION_NEEDS_DESK", note := "the TMS knows more than our backup")
                        self._escalated(c, note)
                        self._set_outcome(s, c, RETURNED if returned else BOOKED)
                        found["to_desk"] += 1
        return found

    def forget_old(self, days: int, queue_days: int = 10, audit_days: int = 365) -> int:
        """
        Remove personal data from conversations untouched for this many days:
        what was said, names, addresses, and the TMS key. What is left (reason,
        outcome, times) keeps the metrics right. Opt-outs are kept for ever, as
        a keyed hash, because STOP has no end date.
        """
        cutoff = self._now() - timedelta(days=days)
        with self.db.session() as s:
            old = s.scalars(select(Conversation).where(
                Conversation.updated_at < cutoff, Conversation.credential_id.is_not(None), Conversation.source != SAMPLE)).all()
            self._forget(s, old)
            s.execute(delete(AuditLog).where(AuditLog.at < self._now() - timedelta(days=audit_days)))
            s.execute(delete(WebhookEvent).where(WebhookEvent.received_at < cutoff))
            s.execute(delete(Incoming).where(Incoming.at < self._now() - timedelta(days=queue_days)))
        return len(old)

    def forget(self, conversation_id: str, by: str = "") -> None:
        """
        The same for one customer, now, because they asked for it: all their chats, and what
        waits in the WhatsApp queues. The sandbox gives every test the same phone number, so
        a test is deleted alone.

        Their locks are held meanwhile, so nobody is answering them or booking for them.
        Raises Unconfirmed while the TMS has not said what became of a change.
        """
        with self.db.session() as s:
            c = s.get(Conversation, conversation_id)
        if c is None or c.forgotten:
            raise NotFound(conversation_id)
        people = [person for person in (c.phone_hash, c.user_hash) if person and c.source == "pilot"]
        with ExitStack() as locks:
            for person in people:
                locks.enter_context(self._lock(f"whatsapp:{person}"))  # as channel.work does: first the person, then the chat
            with self.db.session() as s:
                same = or_(Conversation.phone_hash.in_(people), Conversation.user_hash.in_(people))
                ids = sorted({c.id, *(s.scalars(select(Conversation.id).where(
                    same, Conversation.source == "pilot", Conversation.credential_id.is_not(None))) if people else ())})
            for each in ids:
                locks.enter_context(self._lock(each))
            with self.db.session() as s:
                if s.scalar(select(func.count(TmsWrite.id)).where(TmsWrite.conversation_id.in_(ids), TmsWrite.status == "pending")):
                    raise Unconfirmed
                theirs = [s.get(Conversation, each) for each in ids]
                if people:
                    sent = select(Message.wamid).where(Message.conversation_id.in_(ids), Message.wamid.is_not(None))
                    s.execute(delete(Incoming).where(or_(
                        Incoming.phone_hash.in_(people), Incoming.user_hash.in_(people), Incoming.reply_to.in_(sent))))
                    s.execute(delete(Consent).where(Consent.phone_hash.in_(people)))
                self._forget(s, theirs)
                for each in theirs:
                    self.audit(s, by, "PERSONAL_DATA_DELETED", each.awb)
            if self.channel:
                self.channel.forget(c.phone_hash)

    def _forget(self, s, old: Sequence[Conversation]) -> None:
        """
        What stays: the parcel's number, brand, item, amount, city, reason, times and outcome, for the
        figures and for disputes with the courier. And the hash of a number that said STOP, in opt_outs.
        """
        for c in old:
            c.credential_id, c.phone_hash, c.user_hash = None, "", ""
            c.order = {**c.order, "name": "", "surname": "", "line1": "", "pincode": "", "remark": ""}
            c.state = {**agent.new_state(), "done": c.state["done"], "booked": c.state["booked"]}
            if c.status in (WAITING, NEEDS_DESK, HUMAN):
                c.status, c.desk_since = CLOSED, c.desk_since if c.desk_answered_at else None
        ids = [c.id for c in old]
        s.execute(update(Message).where(Message.conversation_id.in_(ids)).values(text=DELETED, template=None, wamid=None))
        s.execute(update(Message).where(Message.conversation_id.in_(ids), Message.delivery.in_(("new", "sending"))).values(delivery="failed"))
        s.execute(update(Event).where(Event.conversation_id.in_(ids), Event.type.like("TMS_ADDRESS%")).values(detail=""))  # it named the pincode
        self.links.forget(s, ids)
        s.execute(update(TmsWrite).where(TmsWrite.conversation_id.in_(ids), TmsWrite.action == "address").values(payload={}))
        s.execute(update(TmsWrite).where(TmsWrite.conversation_id.in_(ids), TmsWrite.status.in_(("pending", "dead"))).values(status="expired"))
        s.execute(delete(Note).where(Note.conversation_id.in_(ids)))
        s.execute(update(Incident).where(Incident.conversation_id.in_(ids)).values(note="", finding=""))  # that it happened stays
        s.flush()
        s.execute(delete(Credential).where(Credential.id.not_in(
            select(Conversation.credential_id).where(Conversation.credential_id.is_not(None)))))  # keys nobody needs any more
