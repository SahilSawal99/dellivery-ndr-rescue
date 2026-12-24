"""
Do we agree with the other side about what is said between us?

The TMS: the table was seen to be true in the real sandbox (python -m evals.tms_contract), and here the
pretend TMS has to agree with every line of it. WhatsApp: Meta's own examples, as its documentation
prints them, go through our real reader and client. That is not a test of the real WhatsApp, which needs an account.
"""
import hashlib
import hmac
import json
from pathlib import Path

import httpx
import pytest

from app import whatsapp
from app.tms import RateLimiter, TmsClient
from evals.fake_tms import FakeTms
from evals.fake_whatsapp import SECRET
from evals.tms_contract import CHECKS, Shop
from tests.test_whatsapp import HOOK, Line

META = json.loads(Path(__file__).with_name("meta_examples.json").read_text(encoding="utf-8"))
NUMBER, PERSON = "106540352242922", "US.13491208655302741918"


@pytest.mark.parametrize("check", CHECKS, ids=lambda check: check.what)
def test_the_pretend_tms_agrees_with_the_sandbox(check):
    tms = TmsClient("http://tms", "k", transport=FakeTms().transport, limiter=RateLimiter(10_000), sleep=lambda _: None)
    assert check.ask(Shop(tms)) == check.expected


# -- WhatsApp ---------------------------------------------------------------------------------------------

def read(name):
    [item] = whatsapp.read(json.dumps(META[name]).encode(), NUMBER)
    return item


@pytest.mark.parametrize("name, words", [("text", "Does it come in another color?"), ("button_reply", "Cancel"), ("template_button", "Unsubscribe")])
def test_metas_examples_of_a_customers_message_are_read(name, words):
    item = read(name)
    assert isinstance(item, whatsapp.Received) and (item.kind, item.text) == ("text", words)
    assert item.phone == "16505551234" and item.user == PERSON and item.id.startswith("wamid.")
    assert bool(item.reply_to) == (name != "text")


@pytest.mark.parametrize("name, code", [("sent", 0), ("delivered", 0), ("failed", 131049)])
def test_metas_examples_of_a_status_are_read(name, code):
    item = read(name)
    assert isinstance(item, whatsapp.Status) and (item.status, item.code) == (name, code)
    assert item.user == ("" if name == "failed" else PERSON)


def client(status, name):
    return whatsapp.Client("t", NUMBER, transport=httpx.MockTransport(lambda _: httpx.Response(status, json=META[name])))


def test_metas_example_of_an_accepted_message_gives_its_id():
    assert client(200, "accepted").send("919876543210", whatsapp.text("hi")) == META["accepted"]["messages"][0]["id"]


def test_metas_example_of_a_rate_limit_means_later_and_not_never():
    with pytest.raises(whatsapp.NotSent, match="130429"):
        client(400, "refused").send("919876543210", whatsapp.text("hi"))


def test_a_message_has_the_fields_that_meta_asks_for():
    seen = []

    def answer(request):
        seen.append((request.method, request.url.path, json.loads(request.content), request.headers["authorization"]))
        return httpx.Response(200, json=META["accepted"])
    whatsapp.Client("t", NUMBER, transport=httpx.MockTransport(answer)).send("9876543210", whatsapp.text("hi"), "7.abc")
    assert seen == [("POST", f"/{whatsapp.Client.__init__.__defaults__[0]}/{NUMBER}/messages", {
        "messaging_product": "whatsapp", "recipient_type": "individual", "to": "+919876543210", "biz_opaque_callback_data": "7.abc",
        "type": "text", "text": {"preview_url": False, "body": "hi"}}, "Bearer t")]


def test_metas_example_goes_through_the_signed_webhook(tmp_path):
    line, body = Line(tmp_path), json.dumps(META["text"]).encode()
    signature = "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
    assert line.web.post(HOOK, content=body, headers={"X-Hub-Signature-256": signature}).status_code == 200
    assert line.web.post(HOOK, content=body + b" ", headers={"X-Hub-Signature-256": signature}).status_code == 401
    assert line.phone.sent == []  # it is about another number than ours, from a stranger
