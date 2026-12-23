"""Who can open a customer's chat, and what is left of a customer after deletion."""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app import dates, main
from app.config import Settings
from app.db import AuditLog, Base, ChatLink, Conversation, Incoming, Message, OptOut
from app.desk import Desk, NotAllowed
from app.links import LinkEnded, NoLink
from app.main import create_app
from tests.test_conversations import Chat
from tests.test_desk_work import web as console
from tests.test_whatsapp import PHONE, Line


@pytest.fixture
def chat(tmp_path):
    return Chat(tmp_path)


@pytest.fixture
def line(tmp_path):
    return Line(tmp_path)


def customer(chat):
    return TestClient(create_app(Settings("http://tms", "sqlite://", False, 60, False, app_secret="s"), service=chat.service))


def later(monkeypatch, **time):
    moment = dates.now() + timedelta(**time)
    monkeypatch.setattr(dates, "now", lambda: moment)


def everything(db):
    """Every value in every table, as one text."""
    with db.engine.connect() as c:
        return "\n".join(f"{t.name}: {row}" for t in Base.metadata.sorted_tables for row in c.execute(t.select()))


# -- links -----------------------------------------------------------------------------------------

def test_only_a_hash_of_the_key_is_kept(chat):
    made = Desk(chat.service).make_link(chat.id, "ritu")
    address, _, key = made["link"].partition("#")
    assert address == "/chat" and len(key) >= 43 and made["links"] == 1
    assert key not in everything(chat.service.db) and chat.service.links.open(key) == chat.id
    assert Desk(chat.service).make_link(chat.id)["link"] != made["link"]


def test_an_expired_link_neither_shows_nor_sends(chat, monkeypatch):
    key, web = chat.link, customer(chat)
    assert web.get("/api/chat", headers=key).status_code == 200
    later(monkeypatch, days=6, hours=23)
    assert web.get("/api/chat", headers=key).status_code == 200
    later(monkeypatch, hours=2)
    before = len(chat.agent_texts)
    for answer in (web.get("/api/chat", headers=key), web.post("/api/chat/messages", json={"text": "tomorrow evening"}, headers=key)):
        assert answer.status_code == 410 and "Test" not in answer.text and "has ended" in answer.json()["detail"]
    assert len(chat.agent_texts) == before


def test_a_revoked_link_neither_shows_nor_sends_and_a_new_one_works(chat):
    first, second, web, desk = chat.link, chat.link, customer(chat), Desk(chat.service)
    assert desk.revoke_links(chat.id, "ritu") == 2 and desk.revoke_links(chat.id) == 0
    for key in (first, second):
        assert web.get("/api/chat", headers=key).status_code == 410
        assert web.post("/api/chat/messages", json={"text": "tomorrow evening"}, headers=key).status_code == 410
    assert web.get("/api/chat", headers=chat.link).status_code == 200
    assert [(a["who"], a["action"]) for a in desk.audit_log()] == [("ritu", "CHAT_LINKS_REVOKED")]


def test_customer_a_cannot_reach_customer_b(chat):
    other, _ = chat.service.start(chat.tms.add("B1", brand="Plum"), "k")
    web, mine = customer(chat), chat.link
    assert web.get("/api/chat", headers=mine).json()["brand"] == "Snitch"
    for address in (f"/api/chat/{other}", f"/api/chat/{other}/messages", f"/api/chat?conversation_id={other}"):
        answer = web.get(address, headers=mine)
        assert "Plum" not in answer.text
    web.post(f"/api/chat/messages?conversation_id={other}", json={"text": "STOP", "conversation_id": other}, headers=mine)
    with chat.service.db.session() as s:
        assert not s.scalars(select(Message).where(Message.conversation_id == other, Message.sender == "customer")).all()
    for guess in (other, chat.id, "", "x" * 43):  # an id is no key
        assert web.get("/api/chat", headers={"X-Chat-Key": guess}).status_code == 404


def test_guessing_is_stopped_but_a_customer_at_the_same_address_is_not(chat):
    web, good = customer(chat), chat.link
    codes = [web.get("/api/chat", headers={"X-Chat-Key": f"{n}" * 43}).status_code for n in range(main.WRONG_LINKS + 3)]
    assert codes == [404] * main.WRONG_LINKS + [429] * 3
    assert web.post("/api/chat/messages", json={"text": "x"}, headers={"X-Chat-Key": "z"}).status_code == 429
    assert web.get("/api/chat", headers=good).status_code == 200


def test_the_answers_are_never_kept_or_passed_on(chat):
    answer = customer(chat).get("/api/chat", headers=chat.link)
    assert answer.headers["cache-control"] == "no-store" and answer.headers["referrer-policy"] == "no-referrer"
    assert "access-control-allow-origin" not in customer(chat).get("/api/chat", headers={"Origin": "https://evil.example", **chat.link}).headers


def test_only_the_desk_makes_and_ends_links(chat):
    agent, viewer, stranger = console(chat, "anil", "long-password-1"), console(chat, "vera", "long-password-0"), customer(chat)
    for step in ("chat-link", "revoke-links"):
        path = f"/api/ops/conversations/{chat.id}/{step}"
        assert (stranger.post(path).status_code, viewer.post(path).status_code, agent.post(path).status_code) == (401, 403, 200)


def test_no_link_to_what_was_deleted(chat):
    chat.service.forget(chat.id)
    with pytest.raises(NotAllowed, match="deleted"):
        Desk(chat.service).make_link(chat.id)


# -- deletion ----------------------------------------------------------------------------------------

def gone(service, *private):
    """None of it is anywhere in the database."""
    left = everything(service.db)
    for value in private:
        assert value and value not in left, f"{value!r} is still there: {[row[:200] for row in left.splitlines() if value in row]}"


def test_the_phone_number_is_in_no_table(line):
    """Unless the customer types it into the chat themselves."""
    line.fails()
    for text in ("tomorrow evening", "yes", "STOP"):
        line.says(text)
    assert "Test" in everything(line.db) and PHONE[-10:] not in everything(line.db)


def test_after_a_finished_conversation_nothing_personal_is_left(chat):
    chat.says("flat 12 sai krupa society, near ganesh mandir, 411045", "yes", "tomorrow evening", "yes")
    with chat.service.db.session() as s:
        phone = s.get(Conversation, chat.id).phone_hash
    key, web, desk = chat.link["X-Chat-Key"], customer(chat), Desk(chat.service)
    desk.forget(chat.id, "ritu")
    gone(chat.service, "sai krupa", "ganesh", "411045", "Civil Lines", "Test", "Person", "tomorrow evening", phone)
    for ask in (lambda h: web.get("/api/chat", headers=h), lambda h: web.post("/api/chat/messages", json={"text": "hi"}, headers=h)):
        assert ask({"X-Chat-Key": key}).status_code == 404  # an old link
    seen = desk.conversation(chat.id)
    assert seen["forgotten"] and seen["name"] == "" and {m["text"] for m in seen["messages"]} == {"[deleted]"}
    with chat.service.db.session() as s:
        log = s.scalars(select(AuditLog).where(AuditLog.action == "PERSONAL_DATA_DELETED")).one()
    assert (log.who, log.target, log.detail) == ("ritu", chat.awb, "")  # that it was done, by whom, for which parcel


def test_all_chats_of_the_person_go_together(chat):
    other, _ = chat.service.start(chat.tms.add("B1"), "k")
    test, _ = chat.service.start(chat.tms.add("C1"), "k", source="test")  # the same number, as all of the sandbox's tests
    chat.service.forget(chat.id)
    with chat.service.db.session() as s:
        assert [s.get(Conversation, each).forgotten for each in (chat.id, other, test)] == [True, True, False]
    chat.service.forget(test)
    gone(chat.service, "Test")


def test_messages_that_wait_to_be_sent_are_never_sent(line):
    line.tms.add("A1")
    chat, _ = line.service.start("A1", "k")  # its first message still waits
    line.service.forget(chat)
    line.channel.send_waiting()
    assert line.phone.sent == [] and line.messages()[0].delivery == "failed"
    gone(line.service, "Test")


def test_messages_that_wait_to_be_answered_are_deleted(line, monkeypatch):
    chat = line.fails()
    monkeypatch.setattr(line.channel, "work_and_send", lambda: None)  # the server is busy
    line.post(line.phone.says("my new address is 9 Rose Lane"))
    assert "Rose Lane" in everything(line.db)
    line.service.forget(chat)
    gone(line.service, "Rose Lane")
    assert line.channel.work() == 0 and len(line.phone.sent) == 1


def test_what_failed_is_deleted_too(line, monkeypatch):
    chat = line.fails()
    with monkeypatch.context() as broken:
        broken.setattr(line.service, "receive", lambda *_: 1 / 0)
        line.says("my new address is 9 Rose Lane")
        for _ in range(6):
            line.channel.work()
    with line.db.session() as s:
        row = s.scalars(select(Incoming)).one()
        assert (row.status, row.text) == ("failed", "")  # no text stays in a queue that gave up
        phone = row.phone_hash
    line.service.forget(chat)
    gone(line.service, phone, "Rose Lane")


def test_a_status_that_comes_after_the_deletion_brings_nothing_back(line):
    chat = line.fails()
    wamid = line.messages()[0].wamid
    line.service.forget(chat)
    line.post(line.phone.reports({"id": wamid, "to": PHONE}, "delivered"))
    line.says("hello?")
    gone(line.service, "hello?", wamid)
    assert line.channel._phone_of(line.get(chat).phone_hash) is None


def test_no_reminder_after_the_deletion(chat, monkeypatch):
    chat.service.forget(chat.id)
    later(monkeypatch, hours=3)
    assert chat.service.send_due_reminders() == 0 and chat.status == "closed"


def test_stop_outlives_the_deletion(chat):
    chat.says("STOP")
    chat.service.forget(chat.id)
    again, texts = chat.service.start(chat.tms.add("B1"), "k")
    assert texts == []
    with chat.service.db.session() as s:
        assert len(s.scalars(select(OptOut)).all()) == 1


def test_each_kind_of_data_has_its_own_time(line, monkeypatch):
    line.fails()
    line.says("hello")
    with line.db.session() as s:
        line.service.audit(s, "ritu", "SIGNED_IN")
    counts = lambda: tuple(sum(row.startswith(f"{table}: ") for row in everything(line.db).splitlines()) for table in ("incoming", "audit_log"))
    assert counts() == (1, 1)
    later(monkeypatch, days=4)
    line.service.forget_old(90, queue_days=3, audit_days=5)
    assert counts() == (0, 1)
    later(monkeypatch, days=2)
    line.service.forget_old(90, queue_days=3, audit_days=5)
    assert counts() == (0, 0)


def test_the_number_is_kept_in_memory_for_a_day_at_most(line, monkeypatch):
    chat = line.fails()
    phone = line.get(chat).phone_hash
    assert line.channel._phone_of(phone)
    later(monkeypatch, hours=25)
    assert line.channel._phone_of(phone) is None and PHONE not in everything(line.db)


def test_unknown_and_ended_links_are_told_apart_in_code(chat):
    key = chat.link["X-Chat-Key"]
    with chat.service.db.session() as s:
        s.execute(update(ChatLink).values(expires_at=chat.service._now()))
    with pytest.raises(LinkEnded):
        chat.service.links.open(key)
    with pytest.raises(NoLink):
        chat.service.links.open(key + "x")
