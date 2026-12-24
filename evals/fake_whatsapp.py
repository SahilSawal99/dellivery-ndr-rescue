"""
A pretend WhatsApp (Meta's Cloud API), for tests: it refuses what the real one
refuses, says what became of each message by signed webhook, and lets a test write
as the customer. Made from Meta's documentation, not from the real service.

`faults` is a list used up one for each request: "down" (no connection), "lost" (it
was sent, but the answer never came), "500", "busy" (too many messages), "expired" (token).
"""
import hashlib
import hmac
import json
from datetime import timedelta

import httpx

from app import dates, whatsapp

SECRET, PHONE_ID, VERIFY = "the app secret", "1055", "a word we chose"


class FakeWhatsApp:
    def __init__(self) -> None:
        self.approved = {(t["name"], t["language"]): t["components"][0]["text"] for t in whatsapp.templates()}
        self.sent: list[dict] = []  # everything that reached a phone, copies included
        self.faults: list[str] = []
        self.no_whatsapp: set[str] = set()  # accepted first, and reported as failed later
        self._wrote: dict[str, object] = {}
        self._count = 0

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self._handle)

    def texts(self, phone: str = "919876543210") -> list[str]:
        return [m["text"] for m in self.sent if m["to"] == phone]

    def _handle(self, request: httpx.Request) -> httpx.Response:
        fault = self.faults.pop(0) if self.faults else None
        if fault == "down":
            raise httpx.ConnectError("no connection", request=request)
        if fault == "500":
            return httpx.Response(500, text="oops")
        if fault == "busy":
            return _error(400, 130429)
        if fault == "expired" or request.headers.get("authorization") != "Bearer token":
            return _error(401, 190)
        body = json.loads(request.content)
        to = body["to"].removeprefix("+")
        if not request.url.path.endswith(f"/{PHONE_ID}/messages") or body.get("messaging_product") != "whatsapp" or not to.isdigit():
            return _error(400, 100)
        text, buttons = self._text(body)
        if text is None:
            return _error(400, buttons)
        if body["type"] != "template" and not self._open(to):
            return _error(400, whatsapp.WINDOW_CLOSED)
        self._count += 1
        message = {"id": f"wamid.out{self._count}", "to": to, "text": text, "type": body["type"], "buttons": buttons,
                   "reference": body.get("biz_opaque_callback_data")}
        self.sent.append(message)
        if fault == "lost":
            raise httpx.ReadTimeout("the answer was lost", request=request)
        return httpx.Response(200, json={"messaging_product": "whatsapp", "messages": [{"id": message["id"]}]})

    def _open(self, phone: str) -> bool:
        return phone in self._wrote and dates.now() - self._wrote[phone] < timedelta(hours=24)

    def _text(self, body: dict) -> tuple[str | None, object]:
        if body["type"] == "text":
            words = body["text"]["body"]
            return (words, []) if 0 < len(words) <= 4096 else (None, 100)
        if body["type"] == "interactive":
            part = body["interactive"]
            titles = [b["reply"]["title"] for b in part["action"]["buttons"]]
            fits = 0 < len(titles) <= 3 and len(set(titles)) == len(titles) and all(0 < len(t) <= 20 for t in titles)
            return (part["body"]["text"], titles) if fits and len(part["body"]["text"]) <= 1024 else (None, 100)
        t = body["template"]
        words = self.approved.get((t["name"], t["language"]["code"]))
        if words is None:
            return None, 132001
        values = [p["text"] for p in t["components"][0]["parameters"]]
        if any(not v or "\n" in v or "    " in v for v in values) or f"{{{{{len(values)}}}}}" not in words or f"{{{{{len(values) + 1}}}}}" in words:
            return None, 132000
        for n, value in enumerate(values, 1):
            words = words.replace(f"{{{{{n}}}}}", value)
        return words, []

    # -- what it tells us. Each returns the body and the headers of a webhook. ------------------

    def says(self, *texts: str, phone: str = "919876543210", id: str = "", user: str = "", reply_to: str = "", tap: bool = False,
             **other: dict) -> tuple[bytes, dict[str, str]]:
        """The customer writes one message for each text, or something else, e.g. audio={"id": "1"}."""
        if phone:
            self._wrote[phone] = dates.now()
        made = []
        for part in [*texts, *other.items()]:
            self._count += 1
            m = {"id": id or f"wamid.in{self._count}", "timestamp": "1", "context": {"id": reply_to} if reply_to else None,
                 "from": phone, "from_user_id": user}
            m = {key: value for key, value in m.items() if value}
            if isinstance(part, tuple):
                m |= {"type": part[0], part[0]: part[1]}
            elif tap:
                m |= {"type": "interactive", "interactive": {"type": "button_reply", "button_reply": {"id": "answer-0", "title": part}}}
            else:
                m |= {"type": "text", "text": {"body": part}}
            made.append(m)
        return signed({"messages": made})

    def reports(self, message: dict, status: str, code: int = 0, user: str = "") -> tuple[bytes, dict[str, str]]:
        report = {"id": message["id"], "status": status, "timestamp": "1", "recipient_id": message["to"]}
        if message.get("reference"):
            report["biz_opaque_callback_data"] = message["reference"]
        if code:
            report["errors"] = [{"code": code, "title": "no"}]
        if user:
            report["recipient_user_id"] = user
        return signed({"statuses": [report]})


def signed(value: dict, phone_id: str = PHONE_ID, secret: str = SECRET) -> tuple[bytes, dict[str, str]]:
    value = {"messaging_product": "whatsapp", "metadata": {"phone_number_id": phone_id}, **value}
    body = json.dumps({"object": "whatsapp_business_account", "entry": [{"id": "1", "changes": [{"field": "messages", "value": value}]}]}).encode()
    return body, {"X-Hub-Signature-256": "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()}


def _error(status: int, code: object) -> httpx.Response:
    return httpx.Response(status, json={"error": {"message": "no", "code": code}})
