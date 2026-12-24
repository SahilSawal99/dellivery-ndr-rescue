"""What the parts of the desk share: why something is not allowed, and who may change a conversation."""
from datetime import UTC, datetime

from .agent import HUMAN, OPTED_OUT
from .costs import Prices
from .db import Conversation, utc
from .service import SAMPLE, SHARED, NotFound, Service


class NotAllowed(Exception):
    """The desk asked for something that must not happen. The text is shown to them."""


class Taken(NotAllowed):
    """A colleague has this case. Whoever still wants it has to name them, so that nobody takes one by accident."""

    def __init__(self, owner: str) -> None:
        super().__init__(f"{owner} has this conversation.")
        self.owner = owner


class NeedsConfirmation(Exception):
    """Allowed, but the desk has to say they are sure."""


class DeskCore:
    def __init__(self, service: Service, prices: Prices = Prices(), sla_minutes: int = 60) -> None:
        self.service, self.db, self.prices, self.sla = service, service.db, prices, sla_minutes

    @staticmethod
    def _must_be_ours(c: Conversation, by: str) -> None:
        if c.status == OPTED_OUT:
            raise NotAllowed("This customer opted out. Nobody may message them.")
        if c.status != HUMAN:
            raise NotAllowed("Take over the conversation first.")
        if c.assigned_to not in ("", by or SHARED):
            raise Taken(c.assigned_to)

    def _get_to_change(self, s, conversation_id: str) -> Conversation:
        c = self._get(s, conversation_id)
        if c.source == SAMPLE:
            raise NotAllowed("This customer is made up, so nothing can be changed here. Use “Try as a customer” to work on a real conversation.")
        return c

    @staticmethod
    def _get(s, conversation_id: str) -> Conversation:
        c = s.get(Conversation, conversation_id)
        if c is None:
            raise NotFound(conversation_id)
        return c


def iso(value: datetime) -> str:
    return utc(value).astimezone(UTC).isoformat()  # PostgreSQL hands times back in its own zone
