"""
Joins WhatsApp to the conversations.

In:   a webhook is stored first and answered at once. Then `work` hands each message
      to the same Service.receive that the web chat uses. A copy is stored once.
Out:  Service writes its messages to the database as always. `send_waiting` sends the
      ones that wait. A message is claimed before it is sent, and one whose answer got
      lost is never sent twice, because Meta has no key that would stop a copy. It carries
      a reference of ours, so Meta's later news still tells us what became of it.

The customer's number is not stored. It is known from the message they just sent, and
otherwise the TMS is asked for it.
"""
import hmac
import logging
import threading
from collections import OrderedDict
from datetime import datetime, timedelta

from sqlalchemy import func, or_, select, update

from . import whatsapp
from .agent import HUMAN, NEEDS_DESK, OPTED_OUT, WAITING, Order, suggestions
from .db import Conversation, Incoming, Message, OptOut, upsert, utc
from .masking import hash_phone, hash_user
from .service import Service
from .shared import Busy
from .tms import TmsError
from .understand import understand

log = logging.getLogger(__name__)
WHATSAPP = "whatsapp"
WINDOW = timedelta(hours=23, minutes=50)  # Meta's is 24 hours. A little less, so that we are never just too late
TRIES = 5
PHONE_KEPT = timedelta(days=1)
TOO_OLD = timedelta(hours=2)  # a message that could not be sent for this long is no answer any more
STUCK = timedelta(minutes=5)
ORDER = ["new", "sending", "unknown", "sent", "delivered", "read"]  # news can come in the wrong order; it only ever moves forward


class WhatsApp:
    def __init__(self, service: Service, client: whatsapp.Client, phone_id: str, may_write_to: str) -> None:
        """`may_write_to`: the numbers we may write to, or "everyone"."""
        self.service, self.db, self._client, self._phone_id = service, service.db, client, phone_id
        self._everyone = may_write_to.strip().lower() == "everyone"
        self._allowed = {whatsapp.digits(n) for n in may_write_to.split(",") if whatsapp.digits(n)} if not self._everyone else set()
        self._phones: OrderedDict[str, tuple[str, datetime]] = OrderedDict()  # in memory only, and for a day at most
        self._guard = threading.Lock()

    def may_write_to(self, phone: str) -> bool:
        number = whatsapp.digits(phone)
        return len(number) >= 11 and (self._everyone or number in self._allowed)

    def remember(self, phone: str) -> None:
        with self._guard:
            self._phones[key := hash_phone(phone)] = phone, self.service._now()
            self._phones.move_to_end(key)
            while len(self._phones) > 5000:
                self._phones.popitem(last=False)

    def forget(self, phone_hash: str) -> None:
        with self._guard:
            self._phones.pop(phone_hash, None)

    def _phone_of(self, phone_hash: str) -> str | None:
        with self._guard:
            phone, since = self._phones.get(phone_hash, (None, None))
            if phone and since < self.service._now() - PHONE_KEPT:
                del self._phones[phone_hash]
                return None
            return phone

    def work_and_send(self) -> None:
        self.work()
        self.send_waiting()

    # -- in ------------------------------------------------------------------------------

    def take(self, body: bytes) -> int:
        """Store what a signed webhook says. Returns how much of it was new."""
        new = 0
        for item in whatsapp.read(body, self._phone_id):
            if isinstance(item, whatsapp.Status):
                self._recognise(item)
            if isinstance(item, whatsapp.Status) and item.status != "failed":
                self._note(item)
                continue
            failed = isinstance(item, whatsapp.Status)
            row = {"id": (f"{item.id}:failed" if failed else item.id)[:220], "user_hash": hash_user(item.user), "at": self.service._now(),
                   "kind": "failed" if failed else item.kind[:20], "text": str(item.code) if failed else item.text[:1000],
                   "phone_hash": "" if failed or not item.phone else hash_phone(item.phone),
                   "reply_to": item.id if failed else item.reply_to[:200]}
            if not failed and item.phone:
                self.remember(item.phone)
            with self.db.session() as s:
                stored = upsert(s, Incoming).values(**row, status="new", attempts=0).on_conflict_do_nothing().returning(Incoming.id)
                new += s.execute(stored).first() is not None
        return new

    def _recognise(self, item: whatsapp.Status) -> None:
        """
        News of a message whose id we do not have: the answer to our sending was lost, or it is slower
        than this news. Our own reference says which one it is. From here on Meta's id finds it.
        """
        number = item.reference.partition(".")[0]
        if number.isdecimal() and len(number) < 10 and hmac.compare_digest(item.reference.encode(), _reference(int(number)).encode()):
            with self.db.session() as s:
                ours = (Message.id == int(number), Message.wamid.is_(None), Message.delivery.in_(("sending", "unknown")))
                s.execute(update(Message).where(*ours).values(wamid=item.id))

    def _note(self, item: whatsapp.Status) -> None:
        with self.db.session() as s:
            s.execute(update(Message).where(Message.wamid == item.id, Message.delivery.in_(ORDER[:ORDER.index(item.status)])).values(
                delivery=item.status))
            if item.user:  # they may hide their number later, and then this is all we have to know them by
                s.execute(update(Conversation).where(Conversation.user_hash == "", Conversation.id.in_(
                    select(Message.conversation_id).where(Message.wamid == item.id))).values(user_hash=hash_user(item.user)))

    def work(self) -> int:
        """Answer the messages that wait, each customer's in the order they came."""
        with self.db.session() as s:
            waiting = s.execute(select(Incoming.id, Incoming.phone_hash, Incoming.user_hash).where(Incoming.status == "new").order_by(
                Incoming.at, Incoming.id).limit(200)).all()
        done, busy = 0, set()
        for key, phone, user in waiting:
            person = phone or user or key[:64]
            if person in busy:
                continue
            try:
                with self.service._lock(f"whatsapp:{person}", patience=1):
                    done += self._answer(key)
            except Busy:
                busy.add(person)  # another server has them; the rest of their messages must wait their turn
            except Exception:
                log.exception("a WhatsApp message could not be answered")
                busy.add(person)
        return done

    def _answer(self, key: str) -> bool:
        with self.db.session() as s:
            row = s.get(Incoming, key)
            if row.status != "new":
                return False
            row.attempts += 1
            c = self._conversation_of(s, row)
            if row.attempts > TRIES:
                self.service.monitor.count("whatsapp_unanswered")
                if c and row.kind != "failed":  # they wait for an answer, so a person has to give it
                    self.service.write_down(s, c.id, row.text, row.kind, row.id[:200])
                    if c.status not in (HUMAN, NEEDS_DESK, OPTED_OUT):
                        self.service.to_desk(s, c, "WhatsApp: we could not work on their message")
                row.status, row.text = "failed", ""
                return False
            conversation_id, kind, words = c and c.id, row.kind, row.text
            if c is None and kind == "text" and row.phone_hash and understand(words).stop and s.get(OptOut, row.phone_hash) is None:
                s.add(OptOut(phone_hash=row.phone_hash, at=self.service._now()))  # STOP counts from anybody, at any time
            elif c is not None and row.user_hash and not c.user_hash:
                c.user_hash = row.user_hash
        if conversation_id and kind == "failed":
            self._undeliverable(conversation_id, self._failed(row.reply_to, int(words)))
        elif conversation_id:
            self.service.receive(conversation_id, words, kind, key[:200], lambda s: self._finished(s, key, "done"))
            return True
        with self.db.session() as s:
            self._finished(s, key, "done" if conversation_id else "skipped")
        return True

    @staticmethod
    def _finished(s, key: str, status: str) -> None:
        s.execute(update(Incoming).where(Incoming.id == key).values(status=status, text=""))  # the conversation has it now

    @staticmethod
    def _conversation_of(s, row: Incoming) -> Conversation | None:
        """The one they answered. Otherwise the one where somebody spoke last, as in any chat."""
        ours = select(Conversation).where(Conversation.channel == WHATSAPP, Conversation.credential_id.is_not(None))
        answered = ours.join(Message, Message.conversation_id == Conversation.id).where(Message.wamid == row.reply_to)
        if row.reply_to and (c := s.scalars(answered).first()):
            return c
        same = [column == value for column, value in ((Conversation.phone_hash, row.phone_hash), (Conversation.user_hash, row.user_hash)) if value]
        return s.scalars(ours.where(or_(*same)).order_by(Conversation.updated_at.desc()).limit(1)).first() if same else None

    # -- out -----------------------------------------------------------------------------

    def send_waiting(self) -> int:
        with self.db.session() as s:
            s.execute(update(Message).where(Message.delivery == "sending", Message.sent_at < self.service._now() - STUCK).values(delivery="unknown"))
            waiting = s.execute(select(Message.id, Message.conversation_id).where(Message.delivery == "new").order_by(Message.id).limit(200)).all()
        sent, blocked = 0, set()
        for message_id, conversation_id in waiting:
            if conversation_id in blocked:
                continue  # their messages must arrive in order
            try:
                sent += self._send(message_id, conversation_id)
            except (whatsapp.NotSent, TmsError) as exc:
                log.warning("a WhatsApp message has to wait: %s", exc)
                blocked.add(conversation_id)
                with self.db.session() as s:
                    m = s.get(Message, message_id)
                    m.delivery = "failed" if utc(m.at) < self.service._now() - TOO_OLD else "new"
        return sent

    def _send(self, message_id: int, conversation_id: str) -> bool:
        with self.db.session() as s:
            earlier = select(Message.id).where(
                Message.conversation_id == conversation_id, Message.id < message_id, Message.delivery.in_(("new", "sending")))
            if s.scalar(earlier.limit(1)) or not s.execute(update(Message).where(Message.id == message_id, Message.delivery == "new").values(
                    delivery="sending", sent_at=self.service._now()).returning(Message.id)).first():
                return False  # another server has it
            m, c = s.get(Message, message_id), s.get(Conversation, conversation_id)
            wrote_since = s.scalar(select(Message.id).where(
                Message.conversation_id == c.id, Message.sender == "customer", Message.id > m.id).limit(1))
            if c.forgotten or (c.status == OPTED_OUT and (wrote_since or m.sender != "agent")):
                m.delivery = "failed"  # after STOP, only the answer to the STOP goes out
                return False
            newest = s.scalar(select(func.max(Message.id)).where(Message.conversation_id == c.id)) == m.id
            order = Order(**c.order)
            answers = suggestions(order, c.state, c.status, c.language, self.service.rules(s, order)) if newest and m.sender == "agent" else None
            if self.window_open(s, c):
                content = whatsapp.text(m.text, answers)
            else:
                content = m.template or whatsapp.template("update", c.language, order.brand, m.text)
            phone, awb, credential = self._phone_of(c.phone_hash), c.awb, c.credential_id
        if phone is None:
            ndr = self.service.tms(self.service.vault.open(credential)).get_ndr(awb)
            phone = ((ndr or {}).get("customer") or {}).get("phone") or ""
            if hash_phone(phone) != c.phone_hash or not self.may_write_to(phone):
                self._undeliverable(conversation_id, self._failed(None, 131026, message_id))
                return False
            self.remember(phone)
        result, wamid, code = "sent", None, 0
        try:
            wamid = self._client.send(phone, content, _reference(message_id))
        except whatsapp.Unknown as exc:
            log.warning("WhatsApp did not say whether a message was sent: %s", exc)
            result = "unknown"
        except whatsapp.Refused as exc:
            if exc.code == whatsapp.WINDOW_CLOSED and content["type"] != "template":
                with self.db.session() as s:  # Meta's clock and ours differ
                    s.execute(update(Message).where(Message.id == message_id).values(
                        delivery="new", template=whatsapp.template("update", c.language, order.brand, m.text)))
                    s.execute(update(Conversation).where(Conversation.phone_hash == c.phone_hash).values(window_closed_at=self.service._now()))
                return False
            result, code = "failed", exc.code
        with self.db.session() as s:
            s.execute(update(Message).where(Message.id == message_id, Message.delivery == "sending").values(  # not if it was deleted meanwhile
                delivery=result, wamid=wamid))
        if result == "failed":
            self._undeliverable(conversation_id, whatsapp.WHY.get(code, f"WhatsApp refused it ({code})"))
        return result == "sent"

    def window_open(self, s, c: Conversation) -> bool:
        """Has this person written to us in the last 24 hours, about any parcel?"""
        wrote, closed = s.execute(select(func.max(Conversation.customer_replied_at), func.max(Conversation.window_closed_at)).where(
            Conversation.phone_hash == c.phone_hash, Conversation.channel == WHATSAPP)).one()
        return bool(wrote) and utc(wrote) > self.service._now() - WINDOW and not (closed and utc(closed) >= utc(wrote))

    # -- it did not arrive ------------------------------------------------------------------

    def _failed(self, wamid: str | None, code: int, message_id: int = 0) -> str:
        with self.db.session() as s:
            s.execute(update(Message).where(Message.wamid == wamid if wamid else Message.id == message_id).values(delivery="failed"))
        return whatsapp.WHY.get(code, f"WhatsApp could not deliver it ({code})")

    def _undeliverable(self, conversation_id: str, why: str) -> None:
        """Do not wait an hour for an answer that cannot come. A person can still phone them."""
        with self.service._lock(conversation_id), self.db.session() as s:
            c = s.get(Conversation, conversation_id)
            self.service._event(s, c, "WHATSAPP_FAILED", why)
            if c.status == WAITING:
                self.service.to_desk(s, c, f"WhatsApp: {why}")


def _reference(message_id: int) -> str:
    """Our number for a message, sealed: another server with the same phone number could have a message with this number too."""
    return f"{message_id}.{hash_user(f'message {message_id}')[:16]}"


def make(service: Service, client: whatsapp.Client, phone_id: str, may_write_to: str) -> WhatsApp:
    """Switch it on for this service."""
    service.channel = WhatsApp(service, client, phone_id, may_write_to)
    return service.channel
