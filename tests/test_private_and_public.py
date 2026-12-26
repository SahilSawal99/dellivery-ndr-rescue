"""What may leave this server, and what the outside may do to it: numbers in words, promises in a brand's rules, the test hooks, logs and dates."""
import json
import logging
import sys

import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from starlette.requests import ClientDisconnect

from app.brands import tidy
from app.config import Settings
from app.db import Conversation
from app.logs import JsonFormatter
from app.main import create_app
from app.masking import is_private
from app.monitor import Monitor
from app.tms import TmsError
from tests.test_conversations import Chat, clean_database, set_time


@pytest.fixture
def chat(tmp_path):
    return Chat(tmp_path)


@pytest.fixture
def web(chat):
    config = Settings("http://tms", "sqlite://", True, 60, False, tms_api_key="k", ops_password="right", app_secret="s")
    with TestClient(create_app(config, service=chat.service)) as client:
        yield client


# -- a phone number in words never goes to an AI ----------------------------------------------------

@pytest.mark.parametrize("text", [
    "ninety eight seventy six fifty four thirty two ten", "it is ninety eight, then double seven six", "nine eight, then seven, six and five",
    "atthanve chhihattar chauvan battis das", "अट्ठानवे छिहत्तर चौवन बत्तीस दस", 
    "தொண்ணூத்தெட்டு எழுபத்தாறு அம்பத்து நாலு முப்பத்திரண்டு", "ettu ezhu aaru anju naalu"])
def test_a_number_said_in_pairs_stays_here(text):
    assert is_private(text)


@pytest.mark.parametrize("text", [
    "ek do din ruk jao", "kal shaam ko bhej do, ghar pe de do, call kar do, ek baar bata do", "come at ten or eleven", "naalu maniku vaanga",
    "main kisan hu, makaan paas hai, dukaan band hai"])
def test_and_other_messages_do_not(text):
    assert not is_private(text)


# -- a brand's own rules --------------------------------------------------------------------------------

@pytest.mark.parametrize("says", [
    "We deliver free", "No extra charge for that", "You get cashback", "Use our coupon", "You get 10% off",
    "डिलीवरी मुफ़्त है", "डिलीवरी फ्री है", "டெலிவரி இலவசம்"])
def test_a_rule_that_promises_something_for_nothing_is_refused(says):
    with pytest.raises(ValueError, match="Nobody may promise"):
        tidy([{"asks": ["gift wrap"], "says": {"en": says}}], "Snitch")


@pytest.mark.parametrize("says", ["Feel free to open the box first.", "It is one free size for all.", "Our soap is paraben-free."])
def test_but_free_has_other_meanings(says):
    assert tidy([{"asks": ["gift wrap"], "says": {"en": says}}], "Snitch")


# -- the hooks for the contest's tests ------------------------------------------------------------------

def test_the_test_hooks_cannot_write_into_a_real_customers_chat(web, chat):
    say = {"text": "tomorrow evening"}
    assert web.post(f"/api/eval/conversations/{chat.id}/messages", json=say).status_code == 404 and chat.agent_texts == [chat.opening[0]]
    chat.tms.add("T1")
    started = web.post("/api/eval/conversations", json={"awb": "T1", "tms_api_key": "k"}).json()
    assert web.post(f"/api/eval/conversations/{started['conversation_id']}/messages", json=say).json()["messages"]


# -- the web ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("path", [
    "metrics?since=0001-01-01", "dashboard?until=9999-12-31", "cases?since=0001-01-01", "audit?before=99999999999999", "audit?before=-1"])
def test_a_date_or_number_that_no_database_can_hold_is_refused(web, path):
    web.post("/api/ops/sign-in", json={"password": "right"})
    assert web.get(f"/api/ops/{path}").status_code == 422


def test_a_caller_who_hangs_up_is_no_error_of_ours(web, chat, monkeypatch):
    async def gone(_):
        raise ClientDisconnect
        yield

    monkeypatch.setattr(Request, "stream", gone)
    assert web.post("/api/try", json={"texts": ["hi"]}).status_code == 499
    chat.service.monitor.save()
    assert chat.service.monitor.figures()["errors"] == 0


def test_when_the_test_tms_is_down_the_console_says_what_to_do_instead(web, chat):
    web.post("/api/ops/sign-in", json={"password": "right"})
    chat.tms.faults = ["500"] * 9
    answer = web.post("/api/ops/test-shipments", json={"brand": "", "reason": "ADDRESS_ISSUE", "language": "en"})
    assert answer.status_code == 502 and "sample conversations" in answer.json()["detail"]


def test_a_tms_that_answers_nothing_is_noticed_after_five_calls(tmp_path):
    monitor = Monitor(clean_database(tmp_path))
    quiet = {"stuck_writes": 0, "late_cases": 0, "outreach_stuck": False, "ai_paused": False}
    for calls, noticed in ((4, False), (1, True)):
        for _ in range(calls):
            monitor.timed("tms", False, 100)
        monitor.save()
        assert any("The TMS fails" in text for text in monitor.alerts(**quiet)) == noticed


# -- the log -------------------------------------------------------------------------------------------------

def logged(error):
    try:
        try:
            raise error
        except Exception as first:
            words = "while reading 12, " + "MG Road"  # the log shows the line of code, which holds no customer's words
            raise RuntimeError(words) from first
    except RuntimeError:
        return json.loads(JsonFormatter().format(logging.LogRecord("app", logging.ERROR, "", 0, "failed", (), sys.exc_info())))["error"]


def test_an_error_in_the_log_says_where_and_what_but_not_what_the_customer_wrote():
    text = logged(ValueError("invalid literal for int(): 'my flat is 12, " + "MG Road'"))
    assert "MG Road" not in text and "ValueError" in text and "RuntimeError" in text and "test_private_and_public.py" in text


def test_our_own_errors_keep_their_words():
    assert "unreadable response" in logged(TmsError("unreadable response"))


# -- who may not want any more messages ------------------------------------------------------------------------

def test_no_reminder_for_somebody_who_may_have_meant_stop(chat, monkeypatch):
    """They were asked whether they mean STOP, and said nothing. A person decides, and nothing more is sent."""
    chat.says("leave me alone")
    before = len(chat.agent_texts)
    set_time(monkeypatch, 2026, 12, 21, 13)
    chat.service.send_due_reminders()
    with chat.service.db.session() as s:
        c = s.get(Conversation, chat.id)
        assert (c.status, c.desk_reason) == ("needs_desk", "messages")
    assert len(chat.agent_texts) == before
