"""The made-up customers of the demo: real enough to show the console, and never mixed up with real ones."""
import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import dates
from app.config import Settings
from app.db import Conversation, Event, Message
from app.desk import Desk, NotAllowed
from app.main import create_app
from app.sample import Samples
from app.service import NotFound
from tests.test_conversations import Chat, set_time


@pytest.fixture
def chat(tmp_path):
    chat = Chat(tmp_path)
    chat.samples = Samples(chat.service.db, chat.service.vault)
    chat.desk = Desk(chat.service)
    return chat


def count(chat, table=Conversation):
    with chat.service.db.session() as s:
        return s.scalar(select(func.count()).select_from(table))


def test_they_fill_the_console(chat):
    written, _ = chat.samples.refresh()
    m = chat.desk.metrics("demo")
    assert m["contacted"] == written > 150 and m["replied"] < m["contacted"]
    assert m["status"]["needs_desk"] == 3 and m["desk"]["late_now"] == 1  # three wait now, one of them for too long
    assert 0 < m["delivered"] < m["rescued"] and m["outcomes"]["failed_again"]
    assert {g["name"] for g in chat.desk.dashboard("demo")["groups"]["language"]} == {"en", "hinglish", "hi", "ta"}


@pytest.mark.parametrize("day", range(14))
def test_dates_in_the_chats_fit_any_day(chat, monkeypatch, day):
    set_time(monkeypatch, 2027, 1, 4 + day, 15, 20)
    chat.samples.refresh()
    with chat.service.db.session() as s:
        texts = list(s.execute(select(Message.text, Message.at).join(Conversation).where(Conversation.source == "demo")))
        assert s.scalar(select(func.max(Message.at)).join(Conversation).where(Conversation.source == "demo"))
        latest = s.scalars(select(Event.at).join(Conversation, Event.conversation_id == Conversation.id).where(Conversation.source == "demo")).all()
    assert not [t for t, _ in texts if re.search(r"\{-?\d|\bNone\b", t)]
    assert max(at.replace(tzinfo=dates.now().tzinfo) if at.tzinfo is None else at for at in latest) <= dates.now()  # nothing from the future
    names = [("Monday", 0), ("Tuesday", 1), ("Wednesday", 2), ("Thursday", 3), ("Friday", 4), ("Saturday", 5)]
    for text, _ in texts:
        for name, weekday, number, month in ((n, w, *m) for n, w in names for m in re.findall(rf"{n} (\d+) (Dec|Jan)", text)):
            year = 2026 if month == "Dec" else 2027
            assert dates.now().replace(year=year, month=12 if month == "Dec" else 1, day=int(number)).weekday() == weekday, (name, text)


def test_a_second_look_writes_only_what_changed(chat, monkeypatch):
    chat.samples.refresh()
    before = count(chat, Message)
    assert chat.samples.refresh() == (0, 0) and count(chat, Message) == before
    set_time(monkeypatch, 2026, 12, 21, 16, 5)
    written, removed = chat.samples.refresh()
    assert 7 <= written < 60 and removed == 0  # what is open moved on, parcels left, and new customers came
    set_time(monkeypatch, 2026, 12, 22, 16, 5)
    assert chat.samples.refresh()[1] > 7  # the oldest day is gone


def test_each_has_a_pincode_also_if_an_older_version_wrote_them(chat):
    chat.samples.refresh()
    places = [group["name"] for group in chat.desk.dashboard("demo")["groups"]["pincode"]]
    assert len(places) > 5 and all(re.fullmatch(r"\d{6}", place) for place in places)
    with chat.service.db.session() as s:
        for c in s.scalars(select(Conversation).where(Conversation.source == "demo").limit(3)):
            c.order = {key: value for key, value in c.order.items() if key != "pincode"}
    assert chat.samples.refresh() == (3, 0) and chat.samples.refresh() == (0, 0)


def test_they_are_never_mixed_up_with_real_customers(chat):
    before = [chat.desk.metrics(), chat.desk.metrics("test"), chat.desk.brands()]
    chat.samples.refresh()
    assert [chat.desk.metrics(), chat.desk.metrics("test"), chat.desk.brands()] == before
    asked = len(chat.tms.requests)
    chat.service.send_due_reminders()
    chat.service.check_outcomes()
    chat.service.finish_pending_writes()
    assert len(chat.tms.requests) == asked and chat.samples.refresh() == (0, 0)


def test_nobody_can_change_them(chat):
    chat.samples.refresh()
    waiting = chat.desk.conversations(source="demo", status="needs_desk")["conversations"][0]["id"]
    for change in (lambda: chat.desk.take_over(waiting), lambda: chat.desk.assign(waiting, "x", ["x"]), lambda: chat.desk.send(waiting, "hello"),
                   lambda: chat.desk.resolve(waiting)):
        with pytest.raises(NotAllowed, match="made up"):
            change()
    with pytest.raises(NotFound):
        chat.service.receive(waiting, "hello")


def test_only_the_demo_shows_them(chat):
    config = lambda on: Settings("http://tms", "sqlite://", False, 60, True, app_secret="s", ops_password="p", sample_data=on)
    chat.samples.refresh()
    with TestClient(create_app(config(False), service=chat.service)) as client:
        client.post("/api/ops/sign-in", json={"password": "p"})
        assert client.get("/api/ops/me").json()["sample"] is False
        for _ in range(100):
            if client.get("/api/ops/metrics?source=demo").json()["contacted"] == 0:
                break
        assert count(chat) == 1  # an old demo was cleaned up


def test_the_latest_activity_is_the_latest(chat):
    chat.samples.refresh()
    latest = [entry["at"] for entry in chat.desk.dashboard("demo")["activity"]]
    assert len(latest) == 5 and latest == sorted(latest, reverse=True)
