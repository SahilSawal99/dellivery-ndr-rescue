"""What keeps the service safe and debuggable in real use: logs, limits, logins, migrations, old data."""
import json
import logging
import threading
from datetime import timedelta

import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException, Request
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select, text, update
from sqlalchemy.exc import IntegrityError

from app import migrate
from app.auth import Auth
from app.background import _every
from app.config import Settings
from app.db import Base, Conversation, Database, Message, OptOut, TmsWrite
from app.desk import Desk, NotAllowed
from app.limits import Limit, caller
from app.logs import JsonFormatter
from app.main import create_app
from app.service import NotFound
from tests.test_conversations import Chat

USERS = "fatima=long-password-1, ritu=long-password-2"


@pytest.fixture
def chat(tmp_path):
    return Chat(tmp_path)


def server(chat, **settings):
    config = Settings("http://tms", "sqlite://", True, 60, False, tms_api_key="k", app_secret="s", **settings)
    return TestClient(create_app(config, service=chat.service), raise_server_exceptions=False)


# -- logs -------------------------------------------------------------------------

def lines(caplog):
    return [json.loads(JsonFormatter().format(r)) for r in caplog.records]


def test_the_log_never_shows_a_chat_link(chat, caplog):
    with caplog.at_level(logging.INFO), server(chat) as web:
        key = chat.link
        web.get("/api/chat", headers=key)
        web.get(f"/chat/{chat.id}")
        web.post("/api/ops/sign-in", json={"password": "x"})
    logged = lines(caplog)
    assert {"/api/chat", "/chat/{old}"} <= {line.get("route") for line in logged}
    ours = [line for line in logged if line["logger"].startswith("app")]
    assert ours and chat.id not in json.dumps(ours) and key["X-Chat-Key"] not in json.dumps(ours)


def test_an_unexpected_error_gives_a_reference_that_is_in_the_log(chat, caplog, monkeypatch):
    def broken(*_):
        raise RuntimeError("no luck for 9876543210")
    monkeypatch.setattr(chat.service, "receive", broken)
    with server(chat) as web:
        answer = web.post("/api/chat/messages", json={"text": "hi"}, headers=chat.link)
    reference = answer.headers["x-request-id"]
    assert answer.status_code == 500 and reference in answer.json()["detail"] and "luck" not in answer.text
    failure = next(r for r in caplog.records if r.exc_info)
    text = JsonFormatter().format(failure)
    assert "RuntimeError" in text and "[PHONE]" in text and "9876543210" not in text


def test_a_database_error_does_not_log_what_the_customer_wrote(chat):
    with pytest.raises(IntegrityError) as error, chat.service.db.session() as s:
        s.add(Message(conversation_id=chat.id, sender="customer", text="my secret address", at=None))
    failed = logging.LogRecord("x", logging.ERROR, "", 0, "request failed", (), (error.type, error.value, error.tb))
    logged = JsonFormatter().format(failed)
    assert "my secret address" not in logged and "IntegrityError" in logged and "test_production.py" in logged


# -- limits -------------------------------------------------------------------------

def test_a_limit_lets_calls_through_again_later():
    now = [0.0]
    limit = Limit(2, 60, clock=lambda: now[0])
    limit.check("a"), limit.check("a"), limit.check("b")
    with pytest.raises(HTTPException) as refused:
        limit.check("a")
    assert refused.value.status_code == 429 and refused.value.headers["Retry-After"] == "61"
    now[0] = 60.0
    limit.check("a")


def test_one_chat_cannot_flood_the_server(chat):
    chat.says("STOP")  # opted out: stored, but not answered, so this is quick
    with server(chat) as web:
        links = chat.link, chat.link  # a second link to the same chat gives no second allowance
        codes = [web.post("/api/chat/messages", json={"text": "x"}, headers=links[n % 2]).status_code for n in range(61)]
    assert codes[:60] == [200] * 60 and codes[60] == 429


def test_one_caller_cannot_flood_it_through_many_chats(chat):
    with server(chat) as web:
        codes = {web.post(f"/api/eval/conversations/{n:032x}/messages", json={"text": "x"}).status_code for n in range(301)}
    assert codes == {404, 429}


def test_unknown_chats_leave_nothing_in_memory(chat):
    before = len(chat.service.locks.here)
    with server(chat) as web:
        assert web.post("/api/chat/messages", json={"text": "x"}, headers={"X-Chat-Key": "a" * 16_000}).status_code == 404
        assert web.post(f"/api/eval/conversations/{'0' * 32}/messages", json={"text": "x"}).status_code == 404
    assert len(chat.service.locks.here) == before


def test_the_test_hooks_cannot_use_up_every_thread(chat, monkeypatch):
    monkeypatch.setattr("app.api.evaluation.HOOKS_AT_ONCE", 1)
    inside, leave = threading.Event(), threading.Event()

    def slow_start(*_, **__):
        inside.set()
        leave.wait(10)
        return "id", []

    monkeypatch.setattr(chat.service, "start", slow_start)
    body = {"awb": "A1", "tms_api_key": "k"}
    with server(chat) as web:
        first = threading.Thread(target=web.post, args=("/api/eval/conversations",), kwargs={"json": body})
        first.start()
        assert inside.wait(10)
        assert web.post("/api/eval/conversations", json=body).status_code == 429
        assert web.get("/api/chat", headers=chat.link).status_code == 200  # customers are still served
        leave.set()
        first.join()
        assert web.post("/api/eval/conversations", json=body).status_code == 200


@pytest.mark.parametrize("body, code", [
    ('{"text": "tomorrow evening\\u0000"}', 200), ('{"text": "tomorrow evening \\ud83d"}', 422),  # a NUL, and half an emoji
    ('{"text": "\\u0000 "}', 422), ('{"text": 1e999}', 422), ("{", 422)])
def test_strange_input_is_never_a_server_error(chat, body, code):
    with server(chat) as web:
        answer = web.post("/api/chat/messages", content=body, headers={"Content-Type": "application/json", **chat.link})
    assert answer.status_code == code


@pytest.mark.parametrize("on_render, header, expected", [
    (True, "203.0.113.9", "203.0.113.9"), (False, "203.0.113.9", "10.0.0.1"),  # elsewhere anyone can send this header
    (True, "2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"), (True, None, "10.0.0.1")])
def test_who_is_calling(monkeypatch, on_render, header, expected):
    monkeypatch.setenv("RENDER", "true") if on_render else monkeypatch.delenv("RENDER", raising=False)
    headers = [(b"cf-connecting-ip", header.encode())] if header else []
    assert caller(Request({"type": "http", "headers": headers, "client": ("10.0.0.1", 1)})) == expected


# -- logins --------------------------------------------------------------------------

def test_each_person_has_a_login_and_their_name_is_kept(chat):
    with server(chat, ops_password="shared-demo", ops_users=USERS) as web:
        assert web.get("/api/ops/sign-in").json() == {"names": True, "demo_password": None}
        assert web.post("/api/ops/sign-in", json={"name": "fatima", "password": "long-password-2"}).status_code == 401
        assert web.post("/api/ops/sign-in", json={"name": "Fatima", "password": "long-password-1"}).status_code == 200
        base = f"/api/ops/conversations/{chat.id}"
        web.post(f"{base}/take-over")
        web.post(f"{base}/messages", json={"text": "Hello"})
        timeline = web.post(f"{base}/actions", json={"action": "rto"}).json()["timeline"]
    assert [e["event"] for e in timeline if e["detail"] == "by fatima"] == ["DESK_TOOK_OVER", "DESK_WROTE", "DESK_ASKED_FOR_RETURN"]


def test_a_name_in_a_cookie_cannot_be_swapped():
    auth = Auth("", "secret", USERS)
    cookie = auth.sign_in("long-password-1", "fatima")
    assert auth.who(cookie) == "fatima"
    assert auth.who(cookie.replace("fatima", "ritu")) is None and auth.who(cookie.removesuffix(".fatima")) is None
    assert Auth("", "secret", "ritu=long-password-2").who(cookie) is None  # fatima left


def test_guessing_locks_out_the_guesser_not_the_desk():
    auth = Auth("right", "secret")
    for _ in range(10):
        auth.sign_in("wrong", caller="stranger")
    assert auth.too_many_tries("stranger") and not auth.too_many_tries("desk")


def test_guessing_from_very_many_addresses_is_stopped_too():
    auth = Auth("right", "secret")
    for n in range(300):
        auth.sign_in("wrong", caller=f"stranger {n}")
    assert auth.too_many_tries("one more")


@pytest.mark.parametrize("users", ["fatima", "fatima=short", "Fatima Khan=long-password-1", "a.b=long-password-1"])
def test_a_badly_written_user_list_stops_the_server(users):
    with pytest.raises(ValueError):
        Auth("", "secret", users)


# -- database ---------------------------------------------------------------------------

def shape(db):
    found = inspect(db.engine)
    return {t: sorted(c["name"] for c in found.get_columns(t)) for t in found.get_table_names() if t != "alembic_version"}


def test_migrations_build_the_same_tables_as_the_code(tmp_path):
    db = Database(f"sqlite:///{tmp_path}/new.db", create_tables=False)
    migrate.upgrade(db)
    migrate.upgrade(db)  # every start runs it
    assert shape(db) == {t.name: sorted(c.name for c in t.columns) for t in Base.metadata.sorted_tables}


def test_a_database_from_before_migrations_keeps_its_data(tmp_path):
    db = Database(f"sqlite:///{tmp_path}/old.db", create_tables=False)
    config = Config()
    config.set_main_option("script_location", str(migrate.Path(migrate.__file__).parent / "migrations"))
    with db.engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "0001")
        connection.execute(text("DROP TABLE alembic_version"))
    with db.session() as s:
        s.add(OptOut(phone_hash="x", at=Chat(tmp_path).service._now()))
    migrate.upgrade(db)
    with db.session() as s:
        assert s.get(OptOut, "x")
    assert "alembic_version" in inspect(db.engine).get_table_names()


def test_after_a_rollback_the_older_version_starts_on_the_newer_tables(tmp_path):
    db = Database(f"sqlite:///{tmp_path}/newer.db", create_tables=False)
    migrate.upgrade(db)
    with db.engine.begin() as connection:
        connection.execute(text("UPDATE alembic_version SET version_num = '9999'"))
        connection.execute(text("ALTER TABLE conversations ADD COLUMN from_the_future VARCHAR(10) NOT NULL DEFAULT ''"))
    migrate.upgrade(db)
    with db.session() as s:
        s.add(OptOut(phone_hash="x", at=Chat(tmp_path).service._now()))
    with db.engine.begin() as connection:
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar() == "9999"  # for the next version to go on from
        connection.execute(text("ALTER TABLE notes DROP COLUMN who"))
    with pytest.raises(RuntimeError, match="9999.*notes.*who"):
        migrate.upgrade(db)


def test_a_real_database_needs_a_real_secret():
    with pytest.raises(RuntimeError, match="APP_SECRET"):
        create_app(Settings("http://tms", "postgresql+psycopg://nowhere/x", False, 60, False))


def test_only_one_server_runs_a_background_job(chat):
    db, runs = chat.service.db, []
    with db.only_one("reminders") as first, db.only_one("reminders") as second, db.only_one("polling") as other:
        assert first and other
        assert second == (db.engine.dialect.name == "sqlite")  # SQLite is for one server anyway
    with db.only_one("reminders") as again:
        assert again
    stop = threading.Event()

    def job():
        runs.append(1)
        if len(runs) == 1:
            raise RuntimeError("the first run fails")
        stop.set()
    _every(0, stop, "test", None, db, job)
    assert len(runs) == 2  # a failure does not end the job


# -- monitoring ------------------------------------------------------------------------------

def test_ready_reports_a_write_that_is_stuck(chat):
    with server(chat) as web:
        assert web.get("/ready").status_code == 200
        with chat.service.db.session() as s:
            s.add(TmsWrite(conversation_id=chat.id, awb="A1", action="rto", payload={}, created_at=chat.service._now() - timedelta(hours=2)))
        assert web.get("/ready").status_code == 503


# -- old personal data ----------------------------------------------------------------------------

def test_old_conversations_lose_their_personal_data_but_not_their_result(tmp_path):
    chat = Chat(tmp_path, "ADDRESS_ISSUE", remark="gate closed, sai krupa society")
    chat.says("flat 12 sai krupa society, near ganesh mandir, 411001", "yes", "tomorrow evening", "yes")
    desk, service = Desk(chat.service), chat.service
    before, link = desk.metrics(), chat.link
    assert service.forget_old(90) == 0
    with service.db.session() as s:
        s.execute(update(Conversation).values(updated_at=service._now() - timedelta(days=91)))
    assert service.forget_old(90) == 1 and service.forget_old(90) == 0

    with service.db.session() as s:
        stored = " ".join(str(v) for table in (Conversation, Message, TmsWrite) for row in s.scalars(select(table))
                          for v in vars(row).values()).lower()
    assert not any(private in stored for private in ("sai krupa", "ganesh", "civil lines", "'test'", "'person'"))
    after = desk.metrics()
    assert after["rescued"] == before["rescued"] == 1 and after["cost"] == before["cost"]
    with pytest.raises(NotFound):
        service.receive(chat.id, "hello?")
    with pytest.raises(NotAllowed):
        desk.take_over(chat.id)
    with server(chat) as web:
        assert web.get("/api/chat", headers=link).status_code == 404


def test_stop_is_remembered_after_the_conversation_is_forgotten(chat):
    chat.says("STOP")
    with chat.service.db.session() as s:
        s.execute(update(Conversation).values(updated_at=chat.service._now() - timedelta(days=91)))
    chat.service.forget_old(90)
    chat.tms.add("B2")  # the same phone number
    assert chat.service.start("B2", "k")[1] == []
