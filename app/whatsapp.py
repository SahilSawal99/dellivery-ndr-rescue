"""
WhatsApp, through Meta's Cloud API: what we send, what comes back, and the
templates. No database here; channel.py joins this to the conversations.

Written from Meta's documentation (developers.facebook.com, read on 23 December
2026) and tested against a pretend WhatsApp, evals/fake_whatsapp.py. It has never
talked to the real one: that needs a verified business account.

    python -m app.whatsapp      # prints the templates that Meta has to approve
"""
import hashlib
import hmac
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx

from .replies import FORMAL, LANGUAGES, TEXT, say

URL = "https://graph.facebook.com"
BUTTONS, BUTTON_LETTERS, BUTTON_BODY, BODY = 3, 20, 1024, 4096  # Meta's limits
CODES = {"en": "en", "hinglish": "en", "hi": "hi", "ta": "ta"}  # Meta has no Hinglish, so those templates have a name of their own
AGAIN = {130429, 131056, 131000, 131016, 80007}  # too fast, or their side has a problem: try again later
WINDOW_CLOSED = 131047
WHY = {131026: "this number cannot get WhatsApp messages", 130403: "the customer blocked us", 131050: "the customer stopped our messages",
       132001: "this template is not approved"}
UPDATE = {
    "en": "An update about your {brand} order: {text} Reply here if you want to change something.",
    "hinglish": "Aapke {brand} order ki jaankari: {text} Kuch badalna ho to yahan reply karein.",
    "hi": "आपके {brand} ऑर्डर की जानकारी: {text} कुछ बदलना हो तो यहाँ जवाब दें।",
    "ta": "உங்கள் {brand} ஆர்டர் பற்றிய தகவல்: {text} ஏதாவது மாற்ற வேண்டுமானால் இங்கே பதில் அனுப்புங்கள்."}


# -- sending ----------------------------------------------------------------------

class NotSent(Exception):
    """It surely did not go out. Trying again later is safe."""


class Unknown(Exception):
    """No answer. It may have arrived, and Meta has no idempotency key, so it is never sent again by itself."""


class Refused(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(WHY.get(code, f"WhatsApp refused it ({code})"))
        self.code = code


class Client:
    def __init__(self, token: str, phone_id: str, version: str = "v27.0", *, transport: httpx.BaseTransport | None = None,
                 watch: Callable[[bool, float], None] = lambda ok, ms: None) -> None:
        self._http = httpx.Client(base_url=f"{URL}/{version}/{phone_id}", headers={"Authorization": f"Bearer {token}"},
                                  timeout=httpx.Timeout(15, connect=5), transport=transport)
        self._watch = watch

    def send(self, phone: str, content: dict[str, Any], reference: str = "") -> str:
        """
        Returns WhatsApp's id for the message. "Accepted" is not "delivered": that comes later, by webhook.
        Meta repeats our `reference` in that news, so a message whose answer was lost can still be recognised.
        """
        body = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": f"+{digits(phone)}", **content}
        if reference:
            body["biz_opaque_callback_data"] = reference
        started = datetime.now(UTC)
        spent = lambda: (datetime.now(UTC) - started).total_seconds() * 1000
        try:
            response = self._http.post("/messages", json=body)
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout) as exc:
            self._watch(False, spent())
            raise NotSent(type(exc).__name__) from None
        except httpx.TransportError as exc:
            self._watch(False, spent())
            raise Unknown(type(exc).__name__) from None
        try:
            answer = response.json()
        except ValueError:
            answer = {}
        code = (answer.get("error") or {}).get("code") if isinstance(answer, dict) else None
        self._watch(response.status_code < 500 and response.status_code not in (401, 403, 429), spent())
        if response.status_code < 300:
            try:
                return answer["messages"][0]["id"]
            except (KeyError, IndexError, TypeError):
                raise Unknown("an answer without an id") from None
        if response.status_code >= 500 and code is None:
            raise Unknown(f"HTTP {response.status_code}")
        if code in AGAIN or response.status_code in (401, 429):  # 401: our token has ended, and somebody has to renew it
            raise NotSent(f"HTTP {response.status_code}, code {code}")
        raise Refused(code if isinstance(code, int) else response.status_code)


def digits(phone: str) -> str:
    """With the country code, and without a plus: the TMS has Indian numbers of 10 digits."""
    only = re.sub(r"\D", "", phone).lstrip("0")
    return f"91{only}" if len(only) == 10 else only


def text(words: str, answers: list[str] | None = None) -> dict[str, Any]:
    """A plain message. With buttons for the likely answers, if there are few and short enough."""
    if answers and len(answers) <= BUTTONS and all(len(a) <= BUTTON_LETTERS for a in answers) and len(words) <= BUTTON_BODY:
        buttons = [{"type": "reply", "reply": {"id": f"answer-{n}", "title": a}} for n, a in enumerate(answers)]
        return {"type": "interactive", "interactive": {"type": "button", "body": {"text": words}, "action": {"buttons": buttons}}}
    return {"type": "text", "text": {"preview_url": False, "body": words[:BODY]}}


def template(name: str, language: str, *values: object, tone: str = "friendly") -> dict[str, Any]:
    """The only thing that may be sent to somebody who has not written in the last 24 hours."""
    formal, hinglish = tone == "formal" and name != "update", language == "hinglish"
    full = f"ndr_{name}{'_formal' * formal}{'_hinglish' * hinglish}"
    words = [{"type": "text", "text": " ".join(str(value).split()) or "-"} for value in values]  # Meta refuses line breaks and empty ones
    return {"type": "template", "template": {"name": full, "language": {"code": CODES[language]},
                                             "components": [{"type": "body", "parameters": words}]}}


def templates() -> list[dict[str, Any]]:
    """Each template with an example, in the form that Meta's "create a template" call takes."""
    found = []
    for language in LANGUAGES:
        for tone, texts in (("friendly", TEXT), ("formal", TEXT | FORMAL)):
            opening = f"{texts['hello'][language]} {{question}} {TEXT['opt_out_hint'][language]}"
            question = say("ask_CUSTOMER_NOT_REACHABLE", language)
            example = dict(name="Asha", brand="Snitch", item="Kurta", amount="399")
            found.append(_shape("opening", language, tone, opening, **example, question=question))
            found.append(_shape("reminder", language, tone, texts["reminder"][language], brand="Snitch"))
        found.append(_shape("update", language, "friendly", UPDATE[language], brand="Snitch", text=say("tms_down", language)))
    return found


def _shape(kind: str, language: str, tone: str, words: str, /, **example: str) -> dict[str, Any]:
    order = sorted(example, key=lambda key: words.index("{" + key + "}"))  # {{1}} is whatever comes first in this language
    for n, key in enumerate(order, 1):
        words = words.replace("{" + key + "}", f"{{{{{n}}}}}")
    made = template(kind, language, tone=tone)["template"]
    return {"name": made["name"], "language": made["language"]["code"], "category": "UTILITY",
            "components": [{"type": "BODY", "text": words, "example": {"body_text": [[example[key] for key in order]]}}]}


def opening(language: str, tone: str, question: str, **values: object) -> dict[str, Any]:
    words = (FORMAL if tone == "formal" else TEXT)["hello"][language]
    order = sorted(values, key=lambda key: words.index("{" + key + "}"))
    return template("opening", language, *(values[key] for key in order), question, tone=tone)


# -- what comes back -----------------------------------------------------------------

@dataclass(frozen=True)
class Received:
    """A message from a customer. `kind` is "text", or what it is that we cannot read."""
    id: str
    phone: str  # empty if they hide it behind a username
    user: str  # WhatsApp's own id for this person and our business
    kind: str
    text: str
    reply_to: str = ""  # the message of ours that they answered, if they said so


@dataclass(frozen=True)
class Status:
    id: str
    status: str  # sent, delivered, read, failed
    user: str
    code: int = 0
    reference: str = ""  # what we gave the message when we sent it


def is_signed(secret: str, body: bytes, header: str) -> bool:
    good = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return bool(secret) and hmac.compare_digest(good.encode(), header.encode())


def read(body: bytes, phone_id: str) -> list[Received | Status]:
    """Everything in one webhook that is about our number. What we do not know is left out, never an error: Meta would send it for 7 days."""
    found: list[Received | Status] = []
    try:
        values = [change["value"] for entry in json.loads(body)["entry"] for change in entry["changes"] if change.get("field") == "messages"]
    except (ValueError, KeyError, TypeError, AttributeError):
        return []
    for value in values:
        try:
            if value["metadata"]["phone_number_id"] != phone_id:
                continue
        except (KeyError, TypeError):
            continue
        for item, make in [*((m, _received) for m in value.get("messages") or []), *((s, _status) for s in value.get("statuses") or [])]:
            try:
                found += [one] if (one := make(item)) else []
            except (KeyError, TypeError, AttributeError, IndexError, ValueError):
                continue
    return found


def _received(m: dict[str, Any]) -> Received | None:
    kind, inside, words = m["type"], m.get(m["type"]) or {}, ""
    if kind in ("reaction", "sticker", "system", "ephemeral", "order"):
        return None  # a thumbs-up on an old message answers nothing
    if kind == "text":
        words = inside["body"]
    elif kind == "button":  # a quick answer below a template
        kind, words = "text", inside["text"]
    elif kind == "interactive":
        kind, words = "text", (inside.get("button_reply") or inside["list_reply"])["title"]
    elif inside.get("caption"):
        kind, words = "text", inside["caption"]
    elif kind == "location":  # for the person who takes the case
        words = " ".join(str(inside[part]) for part in ("name", "address", "latitude", "longitude") if inside.get(part))
    return Received(m["id"], str(m.get("from") or ""), str(m.get("from_user_id") or ""), kind, words, str((m.get("context") or {}).get("id") or ""))


def _status(s: dict[str, Any]) -> Status | None:
    if s["status"] not in ("sent", "delivered", "read", "failed"):
        return None
    errors = s.get("errors") or [{}]
    return Status(s["id"], s["status"], str(s.get("recipient_user_id") or ""), int(errors[0].get("code") or 0),
                  str(s.get("biz_opaque_callback_data") or ""))


if __name__ == "__main__":
    print(json.dumps(templates(), ensure_ascii=False, indent=2))
