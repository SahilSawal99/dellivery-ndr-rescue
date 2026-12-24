"""Starting, stopping and hanging: what the server does when things around it do not behave."""
import re
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError

from app import background
from app.config import Settings
from app.db import Database
from app.main import create_app
from tests.test_conversations import Chat, clean_database

ROOT = Path(__file__).parent.parent


@pytest.fixture
def chat(tmp_path):
    return Chat(tmp_path)


def test_a_server_that_is_stopped_ends_its_job_first(chat, monkeypatch):
    began, done = threading.Event(), []

    def slow_job():
        began.set()
        time.sleep(0.4)
        done.append("the whole job")
        return 0
    monkeypatch.setattr(background, "WORKER_SECONDS", 0.01)
    monkeypatch.setattr(chat.service, "finish_pending_writes", slow_job)
    with TestClient(create_app(Settings("http://tms", "sqlite://", False, 60, True), service=chat.service)):
        assert began.wait(5)
    assert done  # not cut off
    count = len(done)
    time.sleep(0.1)
    assert len(done) == count  # and nothing goes on afterwards


def test_a_job_that_never_ends_does_not_hold_up_the_stop():
    stop = threading.Event()
    thread = threading.Thread(target=stop.wait, daemon=True, name="stuck")
    thread.start()
    started = time.monotonic()
    assert background.finish([thread], 0.2) is False and time.monotonic() - started < 1
    stop.set()


def test_a_statement_that_hangs_is_ended(tmp_path):
    db = clean_database(tmp_path)
    if db.engine.dialect.name != "postgresql":
        pytest.skip("SQLite has no statements that wait. CI runs this on PostgreSQL")
    impatient = Database(db.engine.url.render_as_string(hide_password=False), create_tables=False, patience=0.3)
    started = time.monotonic()
    with pytest.raises(OperationalError), impatient.session() as s:
        s.execute(text("SELECT pg_sleep(20)"))
    assert time.monotonic() - started < 5
    with impatient.session() as s:
        assert s.scalar(select(1)) == 1  # the next one works
    impatient.engine.dispose()


def test_a_database_that_is_away_is_reported_and_the_server_still_says_that_it_lives(chat, monkeypatch):
    web = TestClient(create_app(Settings("http://tms", "sqlite://", False, 60, False), service=chat.service))

    def away():
        raise OperationalError("SELECT 1", {}, Exception("postgresql://user:secret@host is away"))
    monkeypatch.setattr(chat.service, "stuck_writes", away)
    answer = web.get("/ready")
    assert answer.status_code == 503 and "secret" not in answer.text and web.get("/health").status_code == 200


def test_every_setting_is_explained_in_the_example_file():
    """A setting that nobody knows of is a setting that is wrong in production."""
    used = set(re.findall(r'(?:getenv|_number|_flag)\(\s*"([A-Z_]+)"', (ROOT / "app/config.py").read_text()))
    explained = set(re.findall(r"^#? ?([A-Z_]+)=", (ROOT / ".env.example").read_text(), re.M))
    by_the_host = {"RENDER_EXTERNAL_URL"}
    assert len(used) > 35 and used - by_the_host <= explained, used - by_the_host - explained


def test_the_example_file_holds_no_real_secret():
    for name, value in re.findall(r"^([A-Z_]*(?:KEY|SECRET|TOKEN|PASSWORD|KEYS|TOTP))=(.*)$", (ROOT / ".env.example").read_text(), re.M):
        assert value in ("", "change-me", "ndr-desk-demo"), name


def test_the_consoles_scripts_do_not_overwrite_each_other():
    """They share one space for names. The same `function` twice is no error, and the later one silently wins."""
    named = [name for file in sorted((ROOT / "app/static").glob("console*.js"))
             for name in re.findall(r"^(?:async )?(?:function|const|let) (\w+)", file.read_text(encoding="utf-8"), re.M)]
    assert len(named) > 100 and not {name for name in named if named.count(name) > 1}


def test_the_plan_for_production_is_safe_and_holds_no_secret():
    plan = (ROOT / "render.production.yaml").read_text()
    fixed = dict(re.findall(r'key: (\w+), value: "?([^"} ]+)"?', plan))
    asked = set(re.findall(r"key: (\w+), (?:sync: false|generateValue: true)", plan))
    assert fixed == {"APP_ENV": "production", "EVAL_HOOKS_ENABLED": "false", "SAMPLE_DATA": "false", "MAX_AUTO_CONTACTS": "50", "AUTO_STOP": "true",
                     "WHATSAPP_CONSENT_REQUIRED": "true", "RETENTION_DAYS": "90"}
    assert {"DATABASE_URL", "TMS_BASE_URL", "TMS_API_KEY", "APP_SECRET", "CREDENTIAL_KEYS", "OPS_USERS", "OPS_TOTP", "PILOT_BRAND",
            "PILOT_BASELINE_PERCENT", "ALERT_URL", "WHATSAPP_TOKEN", "WHATSAPP_APP_SECRET"} <= asked
    explained = set(re.findall(r"^#? ?([A-Z_]+)=", (ROOT / ".env.example").read_text(), re.M))
    assert (asked | set(fixed)) <= explained
