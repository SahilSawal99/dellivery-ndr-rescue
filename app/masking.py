"""Removes personal data from text before it reaches a log or an AI provider."""
import hashlib
import hmac
import logging
import os
import re
from typing import Iterable

PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
KEY = re.compile(r"(?i)bearer\s+\S+")


def mask(text: str, known: Iterable[str] = ()) -> str:
    """`known` is this customer's own data (name, street), which no pattern could spot."""
    text = KEY.sub("Bearer [KEY]", EMAIL.sub("[EMAIL]", PHONE.sub("[PHONE]", text)))
    for value in sorted((v for v in known if v and len(v) > 2), key=len, reverse=True):
        text = re.sub(re.escape(value), "[PERSONAL]", text, flags=re.I)
    return text


def hash_phone(phone: str) -> str:
    """
    Recognise an opted-out number without storing it. Keyed, because there are
    few enough phone numbers to try them all against a plain hash.
    """
    digits = re.sub(r"\D", "", phone)[-10:]
    return hmac.new(os.getenv("APP_SECRET", "local-development").encode(), digits.encode(), hashlib.sha256).hexdigest()


class MaskingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg, record.args = mask(record.getMessage()), ()
        return True
