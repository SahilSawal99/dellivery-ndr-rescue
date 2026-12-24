"""
Who agreed to be written to on WhatsApp, and how we know.

Meta and Indian law want a yes before a business writes first. The brand collects it, for example at
checkout, and the TMS does not tell us. So somebody has to enter it here, with where it came from.
With WHATSAPP_CONSENT_REQUIRED, nobody without one is written to: their case goes to the desk, which can
phone them. Nothing here ever guesses a yes. STOP is stronger than any consent, also a later one.

Only the keyed hash of the number is stored, as for STOP.
"""
import re
from datetime import date, datetime, time
from typing import Any

from sqlalchemy import delete, func, select

from . import dates
from .db import Consent, OptOut, upsert
from .desk_core import DeskCore, NotAllowed
from .masking import hash_phone

MOST = 500  # numbers at once


class Consents(DeskCore):
    def figures(self) -> dict[str, Any]:
        with self.db.session() as s:
            return {"required": self.service.consent_required, "recorded": s.scalar(select(func.count()).select_from(Consent))}

    def record(self, numbers: list[str], source: str, agreed_on: date, by: str = "") -> dict[str, int]:
        """`source`: where they said yes, such as "checkout of Snitch". Without a place and a day it proves nothing."""
        source = " ".join(source.split())
        if len(source) < 5:
            raise NotAllowed("Say where they agreed, for example: checkout of Snitch.")
        if agreed_on > dates.today():
            raise NotAllowed("That day is in the future.")
        phones, unreadable = self._read(numbers)
        with self.db.session() as s:
            stopped = set(s.scalars(select(OptOut.phone_hash).where(OptOut.phone_hash.in_(phones))))
            for phone in sorted(phones - stopped):
                row = {"source": source[:60], "agreed_at": datetime.combine(agreed_on, time(12), dates.IST),
                       "recorded_at": self.service._now(), "recorded_by": by or "shared login"}
                s.execute(upsert(s, Consent).values(phone_hash=phone, **row).on_conflict_do_update(index_elements=[Consent.phone_hash], set_=row))
            self.service.audit(s, by, "CONSENT_RECORDED", detail=f"{len(phones - stopped)} numbers, {source[:60]}, {agreed_on}")
        return {"recorded": len(phones - stopped), "stopped": len(stopped), "unreadable": unreadable}

    def withdraw(self, numbers: list[str], by: str = "") -> dict[str, int]:
        """They took it back, without asking us to stop a chat that is going on: that is STOP."""
        phones, unreadable = self._read(numbers)
        with self.db.session() as s:
            gone = s.execute(delete(Consent).where(Consent.phone_hash.in_(phones))).rowcount
            self.service.audit(s, by, "CONSENT_WITHDRAWN", detail=f"{gone} numbers")
        return {"withdrawn": gone, "unreadable": unreadable}

    @staticmethod
    def _read(numbers: list[str]) -> tuple[set[str], int]:
        """Indian mobile numbers, written in any way. One that cannot be read is counted, never shown or logged."""
        given = [re.sub(r"[\s()+-]", "", number) for number in numbers if number.strip()]
        good = [number for number in given if re.fullmatch(r"(?:0|91)?[6-9]\d{9}", number)]
        return {hash_phone(number) for number in good}, len(given) - len(good)
