"""WhatsApp, against a pretend one (evals/fake_whatsapp.py): signed webhooks in, messages and templates out."""
import json
import threading
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import channel, whatsapp
from app.config import Settings
from app.db import Conversation, Database, Incoming, Message, OptOut
from app.desk import Desk, NotAllowed
from app.main import create_app
from app.replies import LANGUAGES
from app.service import Service
from app.tms import RateLimiter, TmsClient
from evals.fake_tms import FakeTms
from evals.fake_whatsapp import PHONE_ID, SECRET, VERIFY, FakeWhatsApp, signed
from tests.test_conversations import TUE, clean_database, set_time

HOOK = "/api/webhooks/whatsapp"
PHONE = "919876543210"  # of everybody in the pretend TMS


class Line:
    """The app with WhatsApp switched on, and the phone at the other end."""

    def __init__(self, tmp_path, allowed="everyone"):
        self.tms, self.phone = FakeTms(), FakeWhatsApp()
        self.db = clean_database(tmp_path)
        self.service, self.channel = self.server(allowed)
        config = Settings("http://tms", "sqlite://", True, 60, False, tms_api_key="k", app_secret="s", ops_password="shared-password",
                          whatsapp_token="token", whatsapp_phone_number_id=PHONE_ID, whatsapp_app_secret=SECRET, whatsapp_verify_token=VERIFY)
        self.web = TestClient(create_app(config, service=self.service))
        self.desk = Desk(self.service)

    def server(self, allowed="everyone"):
        """One more server on the same database."""
        tms = TmsClient("http://tms", "k", transport=self.tms.transport, limiter=RateLimiter(10_000), sleep=lambda _: None)
        service = Service(self.db, lambda _: tms, timedelta(hours=1))
        return service, channel.make(service, whatsapp.Client("token", PHONE_ID, transport=self.phone.transport), PHONE_ID, allowed)

    def fails(self, awb="A1", **ndr):
        """A delivery fails, and the customer is contacted."""
        self.tms.add(awb, **ndr)
        found, _ = self.service.start(awb, "k")
        self.channel.send_waiting()
        return found

    def post(self, webhook):
        body, headers = webhook
        return self.web.post(HOOK, content=body, headers=headers)

    def says(self, *texts, **how):
        """Returns what the phone shows as answer."""
        before = len(self.phone.sent)
        assert self.post(self.phone.says(*texts, **how)).json() == {"ok": True}
        return " ".join(m["text"] for m in self.phone.sent[before:])

    def get(self, conversation_id):
        with self.db.session() as s:
            return s.get(Conversation, conversation_id)

    def messages(self):
        with self.db.session() as s:
            return list(s.scalars(select(Message).order_by(Message.id)))


@pytest.fixture
def line(tmp_path):
    return Line(tmp_path)


# -- a whole conversation ----------------------------------------------------------------------

def test_from_the_failed_delivery_to_a_booking(line):
    chat = line.fails()
    first = line.phone.sent[0]
    assert first["type"] == "template" and first["to"] == PHONE
    assert first["text"] == line.messages()[0].text  # the customer reads what the desk sees
    assert "Tuesday 22 Dec" in line.says("tomorrow evening")
    assert line.phone.sent[-1]["buttons"], "the likely answers are buttons"
    assert "booked" in line.says(line.phone.sent[-1]["buttons"][0], tap=True)
    assert line.tms.shipments["A1"]["next_attempt"] == {"date": TUE, "slot": "evening"}
    assert line.get(chat).status == "resolved" and {m.delivery for m in line.messages() if m.sender == "agent"} == {"sent"}


@pytest.mark.parametrize("language", ["en", "hi", "ta", None])
def test_the_template_says_the_same_as_the_console(line, language):
    line.fails(language=language)
    assert line.phone.texts() == [line.messages()[0].text]


def test_two_messages_in_one_webhook_are_answered_in_order(line):
    line.fails()
    line.says("tomorrow evening", "yes")
    assert len(line.tms.events("A1", "REATTEMPT_SCHEDULED")) == 1


def test_every_template_keeps_metas_rules():
    names = [(t["name"], t["language"]) for t in whatsapp.templates()]
    assert len(set(names)) == len(names) == 5 * len(LANGUAGES)
    for t in whatsapp.templates():
        body = t["components"][0]
        assert len(body["text"]) <= 1024 and not body["text"].startswith("{{") and not body["text"].endswith("}}")
        assert body["text"].count("{{") == len(body["example"]["body_text"][0]) and "{name}" not in body["text"]


# -- who may be written to -----------------------------------------------------------------------

@pytest.mark.parametrize("allowed", ["", "919999999999", "everyone else"])
def test_nobody_is_messaged_who_is_not_on_the_list(tmp_path, allowed):
    line = Line(tmp_path, allowed)
    chat = line.fails()
    assert line.phone.sent == [] and line.get(chat).channel == "web"


@pytest.mark.parametrize("allowed", ["+91 98765 43210", "919999999999, 9876543210"])
def test_a_number_on_the_list_may_be_written_in_any_form(tmp_path, allowed):
    line = Line(tmp_path, allowed)
    line.fails()
    assert len(line.phone.sent) == 1


def test_tests_never_reach_a_phone(line):
    line.tms.add("T1")
    started = line.web.post("/api/eval/conversations", json={"awb": "T1", "tms_api_key": "k"}).json()
    line.channel.send_waiting()
    assert started["messages"] and line.phone.sent == [] and line.get(started["conversation_id"]).channel == "web"


# -- the webhook ---------------------------------------------------------------------------------

def test_meta_can_check_that_the_address_is_ours(line):
    ask = {"hub.mode": "subscribe", "hub.verify_token": VERIFY, "hub.challenge": "1158201444"}
    answer = line.web.get(HOOK, params=ask)
    assert (answer.status_code, answer.text) == (200, "1158201444") and answer.headers["content-type"].startswith("text/plain")
    assert line.web.get(HOOK, params={**ask, "hub.verify_token": "guess"}).status_code == 403


def test_only_what_meta_signed_is_believed(line):
    line.fails()
    body, headers = line.phone.says("tomorrow evening")
    for wrong in ({}, {"X-Hub-Signature-256": "sha256=" + "0" * 64}, {"X-Hub-Signature-256": "é"}):
        assert line.web.post(HOOK, content=body, headers={k: v.encode() for k, v in wrong.items()}).status_code == 401
    assert line.web.post(HOOK, content=body + b" ", headers=headers).status_code == 401
    assert len(line.phone.sent) == 1


def test_a_copy_is_answered_once(line):
    line.fails()
    webhook = line.phone.says("tomorrow evening")
    [line.post(webhook) for _ in range(3)]
    assert len(line.phone.sent) == 2 and sum(m.sender == "customer" for m in line.messages()) == 1


def test_a_message_for_another_number_is_not_ours(line):
    line.fails()
    message = {"id": "x", "from": PHONE, "type": "text", "text": {"body": "tomorrow evening"}}
    assert line.post(signed({"messages": [message]}, phone_id="999")).status_code == 200
    assert len(line.phone.sent) == 1


@pytest.mark.parametrize("value", [{}, {"messages": None}, {"messages": [None, 5, {"type": "text"}]}, {"statuses": [{"status": "new", "id": "1"}]}])
def test_what_we_do_not_know_is_no_error(line, value):
    assert line.post(signed(value)).status_code == 200


def test_a_big_batch_is_taken(line):
    line.fails()
    big = line.phone.says(*["x" * 900] * 150)
    assert len(big[0]) > 100_000 and line.post(big).status_code == 200
    assert line.web.post("/api/ops/sign-in", content=b"x" * 100_000).status_code == 413  # only here


def test_without_whatsapp_there_is_no_such_address(tmp_path):
    service = Service(clean_database(tmp_path), lambda _: None, timedelta(hours=1))
    web = TestClient(create_app(Settings("http://tms", "sqlite://", False, 60, False, app_secret="s"), service=service))
    assert web.get(HOOK).status_code == 404 and web.get("/ready").json()["whatsapp"] == "off"


def test_half_a_setup_is_refused(tmp_path):
    service = Service(clean_database(tmp_path), lambda _: None, timedelta(hours=1))
    with pytest.raises(RuntimeError, match="WHATSAPP_APP_SECRET"):
        create_app(Settings("http://tms", "sqlite://", False, 60, False, app_secret="s", whatsapp_token="t"), service=service)


# -- when their side has a problem --------------------------------------------------------------

@pytest.mark.parametrize("fault", ["down", "busy", "expired"])
def test_what_surely_did_not_go_out_is_sent_later_and_once(line, fault):
    line.phone.faults = [fault]
    line.fails()
    assert line.phone.sent == [] and line.messages()[0].delivery == "new"
    line.channel.send_waiting()
    line.channel.send_waiting()
    assert len(line.phone.sent) == 1


@pytest.mark.parametrize("fault, arrived", [("lost", 1), ("500", 0)])
def test_without_an_answer_it_is_never_sent_twice(line, fault, arrived):
    line.phone.faults = [fault]
    line.fails()
    line.channel.send_waiting()
    assert len(line.phone.sent) == arrived and line.messages()[0].delivery == "unknown"


def test_an_old_answer_is_not_sent_any_more(line, monkeypatch):
    line.phone.faults = ["down"]
    line.fails()
    set_time(monkeypatch, 2026, 12, 21, 12, 30)
    line.phone.faults = ["down"]
    line.channel.send_waiting()
    assert line.messages()[0].delivery == "failed"


def test_a_later_message_waits_for_the_one_before_it(line):
    line.fails()
    line.phone.faults = ["down"]
    assert line.says("tomorrow evening") == ""
    said = line.says("no, Thursday morning")
    assert said.index("22 Dec") < said.index("24 Dec")


def test_a_crash_while_sending_is_not_repaired_by_a_second_copy(line, monkeypatch):
    line.fails()
    with line.db.session() as s:
        s.execute(Message.__table__.update().values(delivery="sending", sent_at=line.service._now()))
    set_time(monkeypatch, 2026, 12, 21, 10, 10)
    line.channel.send_waiting()
    assert len(line.phone.sent) == 1 and line.messages()[0].delivery == "unknown"


def test_several_servers_answer_and_send_once(line):
    others = [line.server()[1] for _ in range(3)]
    line.tms.add("A1")
    line.service.start("A1", "k")
    for each in others:
        each.remember(PHONE)
    run = lambda job: [t.join() for t in [threading.Thread(target=job, args=(each,)) for each in [line.channel, *others]] if not t.start()]
    run(lambda each: each.send_waiting())
    assert len(line.phone.sent) == 1
    line.channel.take(line.phone.says("tomorrow evening")[0])
    run(lambda each: each.work_and_send())
    line.channel.work_and_send()
    assert len(line.phone.sent) == 2


# -- 24 hours after their last message -------------------------------------------------------------

def test_after_a_day_only_a_template_goes_out(line, monkeypatch):
    chat = line.fails()
    line.says("i want to talk to a person")
    line.desk.take_over(chat)
    line.desk.send(chat, "We found it.\nIt comes tomorrow.")
    line.channel.send_waiting()
    assert line.phone.sent[-1]["type"] == "text"
    set_time(monkeypatch, 2026, 12, 22, 11)
    line.desk.send(chat, "We found it.\nIt comes tomorrow.")
    line.channel.send_waiting()
    assert line.phone.sent[-1]["type"] == "template" and "We found it. It comes tomorrow." in line.phone.sent[-1]["text"]


def test_when_metas_clock_says_too_late_a_template_follows(line):
    chat = line.fails()
    line.says("i want to talk to a person")
    line.phone._wrote.clear()
    line.desk.take_over(chat)
    line.desk.send(chat, "It comes tomorrow.")
    line.channel.send_waiting()
    line.channel.send_waiting()
    assert line.phone.sent[-1]["type"] == "template" and len(line.phone.sent) == 3
    assert "Tuesday" in line.says("tomorrow evening") or line.get(chat).status == "human"


def test_the_one_reminder_is_a_template(line, monkeypatch):
    line.fails()
    set_time(monkeypatch, 2026, 12, 21, 11, 1)
    line.service.send_due_reminders()
    line.channel.send_waiting()
    assert line.phone.sent[-1]["type"] == "template" and line.phone.sent[-1]["text"] == line.messages()[-1].text


# -- STOP ------------------------------------------------------------------------------------------

def test_stop_is_answered_once_and_then_there_is_silence(line):
    chat = line.fails()
    assert line.says("STOP")
    assert line.get(chat).status == "opted_out" and line.tms.shipments["A1"]["opted_out"]
    sent = len(line.phone.sent)
    line.says("hello?")
    line.fails("A2")
    assert len(line.phone.sent) == sent


def test_nothing_that_waited_goes_out_after_stop(line):
    line.fails()
    line.phone.faults = ["down"]
    line.says("tomorrow evening")
    answer = line.says("STOP")
    assert "22 Dec" not in answer and answer


def test_stop_from_somebody_we_never_wrote_to_counts(line):
    line.says("STOP")
    with line.db.session() as s:
        assert s.scalars(select(OptOut)).one()
    line.fails()
    assert line.phone.sent == []


def test_a_stranger_gets_no_answer(line):
    assert line.says("hello, who is this?", phone="918888888888") == ""
    with line.db.session() as s:
        row = s.scalars(select(Incoming)).one()
        assert (row.status, row.text) == ("skipped", "")


# -- it did not arrive -----------------------------------------------------------------------------

def test_a_number_without_whatsapp_goes_to_a_person_at_once(line):
    chat = line.fails()
    line.post(line.phone.reports(line.phone.sent[0], "failed", 131026))
    c = line.desk.conversation(chat)
    assert (c["status"], c["desk_reason"], c["messages"][0]["delivery"]) == ("needs_desk", "undelivered", "failed")
    assert "cannot get WhatsApp messages" in c["timeline"][-1]["detail"]


def test_ticks_only_move_forward(line):
    chat = line.fails()
    now = lambda: line.desk.conversation(chat)["messages"][0]["delivery"]
    for news, shown in (("delivered", "delivered"), ("sent", "delivered"), ("read", "read"), ("delivered", "read")):
        line.post(line.phone.reports(line.phone.sent[0], news))
        assert now() == shown


# -- what we cannot read ----------------------------------------------------------------------------

def test_a_voice_message_is_asked_for_in_writing_and_the_third_goes_to_a_person(line):
    chat = line.fails()
    answer = line.says(audio={"id": "9"})
    assert "only read text" in answer and "morning, afternoon or evening" in answer
    line.says(image={"id": "9"})
    assert line.get(chat).status == "waiting"
    line.says(audio={"id": "9"})
    assert line.get(chat).status == "needs_desk"
    assert "[audio]" in [m.text for m in line.messages()]


def test_a_place_on_the_map_goes_to_a_person(line):
    chat = line.fails(reason="ADDRESS_ISSUE")
    assert line.says(location={"latitude": 18.5, "longitude": 73.8, "name": "Home"})
    assert line.get(chat).status == "needs_desk" and any("Home 18.5 73.8" in m.text for m in line.messages())


def test_words_under_a_photo_are_read(line):
    line.fails()
    assert "22 Dec" in line.says(image={"id": "9", "caption": "tomorrow evening"})


def test_a_thumbs_up_is_no_answer(line):
    line.fails()
    assert line.says(reaction={"message_id": "1", "emoji": "👍"}) == ""


# -- which parcel ------------------------------------------------------------------------------------

def test_with_two_parcels_an_answer_goes_to_the_message_it_replies_to(line):
    first, second = line.fails("A1"), line.fails("A2")
    line.says("tomorrow evening", "yes", reply_to=line.phone.sent[0]["id"])
    assert line.tms.shipments["A1"]["next_attempt"] and not line.tms.shipments["A2"]["next_attempt"]
    assert line.get(first).status == "resolved" and line.get(second).status == "waiting"


def test_somebody_who_hides_their_number_is_known_by_their_id(line):
    line.fails()
    line.post(line.phone.reports(line.phone.sent[0], "sent", user="IN.123"))
    line.post(line.phone.says("tomorrow evening", phone="", user="IN.123"))
    assert any(m.text == "tomorrow evening" for m in line.messages())


# -- private things -----------------------------------------------------------------------------------

def test_the_number_is_stored_nowhere_and_never_logged(line, caplog):
    line.fails()
    line.phone.faults = ["down"]
    line.says("tomorrow evening", "yes", user="IN.123")
    with line.db.engine.connect() as connection:
        from app.db import Base
        everything = json.dumps([list(map(str, row)) for table in Base.metadata.sorted_tables for row in connection.execute(table.select())])
    for secret in ("9876543210", "IN.123"):
        assert secret not in everything and secret not in caplog.text


def test_another_server_asks_the_tms_for_the_number(line):
    line.fails()
    line.phone.faults = ["down"]
    line.says("tomorrow evening")
    _, other = line.server()
    assert other.send_waiting() == 1 and "22 Dec" in line.phone.texts()[-1]


def test_nobody_can_write_in_a_whatsapp_chat_through_the_web(line):
    chat = line.fails()
    assert line.web.post(f"/api/chat/{chat}/messages", json={"text": "tomorrow evening"}).status_code in (404, 405)
    with pytest.raises(NotAllowed, match="needs no link"):
        line.desk.make_link(chat)


def test_old_words_are_deleted_with_the_rest(line):
    chat = line.fails()
    line.says("i want to talk to a person")
    line.service.forget(chat)
    assert {m.text for m in line.messages()} == {"[deleted]"} and all(m.template is None for m in line.messages())
    assert line.says("hello?") == ""


def test_the_database_is_the_one_the_models_say(tmp_path):
    assert {"channel", "user_hash", "failed_at"} <= {c.name for c in Conversation.__table__.columns}
    Database(f"sqlite:///{tmp_path}/x.db")


# -- the server dies halfway -----------------------------------------------------------------------

def test_a_server_that_dies_after_answering_does_not_answer_again(line, monkeypatch):
    """Its last step was saved together with the answer, so there is nothing left to repeat."""
    chat = line.fails()
    receive = line.service.receive

    def dies_after(*args, **more):
        receive(*args, **more)
        raise SystemExit
    monkeypatch.setattr(line.channel, "work_and_send", lambda: None)
    line.post(line.phone.says("tomorrow evening"))
    with monkeypatch.context() as broken:
        broken.setattr(line.service, "receive", dies_after)
        with pytest.raises(SystemExit):
            line.channel.work()
    before = len(line.messages())
    assert line.channel.work() == 0 and len(line.messages()) == before and line.get(chat).state["awaiting"]


def test_a_server_that_dies_before_answering_leaves_one_copy_and_one_booking(line, monkeypatch):
    chat = line.fails()
    line.says("tomorrow evening")
    monkeypatch.setattr(line.channel, "work_and_send", lambda: None)
    line.post(line.phone.says("yes"))
    with monkeypatch.context() as broken:
        broken.setattr(line.service, "_save", lambda *_: 1 / 0)  # after the TMS was told
        line.channel.work()
    assert line.channel.work() == 1
    line.channel.send_waiting()
    assert [m.text for m in line.messages() if m.sender == "customer"] == ["tomorrow evening", "yes"]
    assert len(line.tms.events("A1", "REATTEMPT_SCHEDULED")) == 1 and line.get(chat).status == "resolved"
    assert sum("booked for" in m["text"] for m in line.phone.sent) == 1


def test_a_message_we_cannot_work_on_goes_to_a_person_with_its_words(line, monkeypatch):
    chat = line.fails()
    monkeypatch.setattr(line.service, "_save", lambda *_: 1 / 0)
    line.says("tomorrow evening")
    for _ in range(6):
        line.channel.work()
    c = line.get(chat)
    assert (c.status, c.desk_reason, c.priority) == ("needs_desk", "unanswered", "high")
    assert [m.text for m in line.messages() if m.sender == "customer"] == ["tomorrow evening"]


# -- what became of a message whose answer was lost -------------------------------------------------

@pytest.mark.parametrize("status", ["sent", "delivered", "read"])
def test_an_unclear_message_is_cleared_up_by_metas_news(line, status):
    line.phone.faults = ["lost"]
    line.fails()
    assert line.messages()[0].delivery == "unknown" and line.messages()[0].wamid is None
    line.post(line.phone.reports(line.phone.sent[0], status))
    first = line.messages()[0]
    assert first.delivery == status and first.wamid == line.phone.sent[0]["id"] and len(line.phone.sent) == 1


def test_an_unclear_message_that_failed_goes_to_a_person(line):
    line.phone.faults = ["lost"]
    chat = line.fails()
    line.post(line.phone.reports(line.phone.sent[0], "failed", 131026))
    assert line.messages()[0].delivery == "failed" and line.get(chat).status == "needs_desk"


@pytest.mark.parametrize(("status", "code", "becomes"), [("delivered", 0, "delivered"), ("failed", 131026, "failed")])
def test_news_that_is_faster_than_the_answer_is_not_lost(line, monkeypatch, status, code, becomes):
    client, real = line.channel._client, line.channel._client.send

    def send(*args):
        found = real(*args)
        line.post(line.phone.reports(line.phone.sent[-1], status, code))  # Meta's webhook overtakes its own answer
        return found
    monkeypatch.setattr(client, "send", send)
    chat = line.fails()
    assert line.messages()[0].delivery == becomes and line.get(chat).status == ("needs_desk" if code else "waiting")


@pytest.mark.parametrize("reference", ["1", "1.", "1.0000000000000000", "999999999999.x", "x", "-1.0", ""])
def test_a_reference_that_is_not_ours_matches_nothing(line, reference):
    line.phone.faults = ["lost"]
    line.fails()
    line.post(line.phone.reports({**line.phone.sent[0], "reference": reference}, "delivered"))
    assert line.messages()[0].delivery == "unknown"


def test_the_desk_is_told_of_messages_that_stay_unclear(line, monkeypatch):
    line.phone.faults = ["lost"]
    line.fails()
    assert not any("nobody has confirmed" in text for text in line.desk.system()["alerts"])
    set_time(monkeypatch, 2026, 12, 21, 10, 20)
    assert any("nobody has confirmed: 1" in text for text in line.desk.system()["alerts"])
