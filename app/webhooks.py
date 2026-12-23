"""
News from the TMS: POST /v1/webhooks there registers our address, and it then
sends "ndr.created". The client warned us that it sometimes drops events, so
polling goes on beside it (Service.poll_ndrs).

* Nothing in a webhook is believed. We take the parcel's number from it, and ask
  the TMS itself what happened. So a forged one can at most make us look.
* It is stored first and answered at once; the background job does the work. One
  that fails is tried again, and one that comes twice is stored once.
* The TMS signs nothing today. So its address holds a long secret part. Once it
  can sign, set TMS_WEBHOOK_SECRET, and only signed ones are accepted.
"""
import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from typing import Any

TOLERANCE = 5 * 60  # seconds; an old one that is sent again by somebody else is refused


def secret_part(app_secret: str) -> str:
    return hmac.new(app_secret.encode(), b"webhook address", hashlib.sha256).hexdigest()[:40]


def sign(secret: str, body: bytes, at: float | None = None) -> str:
    """The header we expect, "t=<unix time>,v1=<HMAC-SHA256 of time.body>", as many services send it."""
    moment = str(int(time.time() if at is None else at))
    return f"t={moment},v1={hmac.new(secret.encode(), moment.encode() + b'.' + body, hashlib.sha256).hexdigest()}"


def is_signed(secret: str, body: bytes, header: str) -> bool:
    moment = dict(part.split("=", 1) for part in header.split(",") if "=" in part).get("t", "")
    if not moment.isascii() or not moment.isdigit() or abs(time.time() - int(moment)) > TOLERANCE:
        return False
    return hmac.compare_digest(sign(secret, body, int(moment)).encode(), header.replace(" ", "").encode())


@dataclass(frozen=True)
class News:
    id: str  # the same for the same news, however often it is sent
    kind: str
    awb: str


def read(body: bytes) -> News:
    """Raises ValueError if it names no parcel. The docs do not show the format, so the usual ones are understood."""
    try:
        told: Any = json.loads(body)
    except ValueError:
        raise ValueError("not JSON") from None
    if not isinstance(told, dict):
        raise ValueError("not an object")
    inside = next((told[key] for key in ("data", "ndr", "payload", "shipment") if isinstance(told.get(key), dict)), told)
    awb = str(inside.get("awb") or told.get("awb") or "")
    if not awb or len(awb) > 64 or not awb.replace("-", "").replace("_", "").isalnum():
        raise ValueError(f"no awb; it has {sorted(map(str, told))[:10]}")
    kind = str(told.get("event") or told.get("type") or "ndr.created")[:40]
    given = told.get("event_id") or told.get("id") or ""
    same = f"{kind}:{awb}:{inside.get('ndr_id') or ''}:{given}" if given or inside.get("ndr_id") else body.decode(errors="replace")
    return News(hashlib.sha256(same.encode()).hexdigest(), kind, awb)
