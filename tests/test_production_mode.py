"""What this server refuses to be in production, and requests from other websites."""
from dataclasses import replace

import pytest

from app import config, logs
from app.background import Pace, _every
from app.config import BadSettings, Settings, problems
from app.main import create_app
from tests.test_conversations import Chat
from tests.test_desk_work import web

GOOD = Settings("https://tms", "postgresql+psycopg://x/y", False, 60, True, "production",
                ops_users="ritu=long-password-2,omar:viewer=long-password-3",
                ops_totp="ritu=JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP",
                app_secret="a" * 40, credential_keys="2027=x")


@pytest.fixture
def chat(tmp_path):
    return Chat(tmp_path)


def test_a_proper_setup_starts():
    assert problems(GOOD) == []


@pytest.mark.parametrize("wrong, named", [
    ({"app_secret": "local-development"}, "APP_SECRET"), ({"app_secret": "change-me"}, "APP_SECRET"), ({"app_secret": "short"}, "APP_SECRET"),
    ({"ops_password": "ndr-desk-demo"}, "OPS_PASSWORD"), ({"ops_users": ""}, "OPS_USERS"), ({"credential_keys": ""}, "CREDENTIAL_KEYS"),
    ({"database_url": "sqlite:///ndr.db"}, "DATABASE_URL"), ({"sample_data": True}, "SAMPLE_DATA"),
    ({"ops_totp": ""}, "OPS_TOTP"), ({"ops_users": "ritu=long-password-2,sam:admin=long-password-4"}, "OPS_TOTP"),
    ({"ops_users": "ritu=ndr-desk-demo"}, "OPS_USERS"), ({"whatsapp_token": "meta-token-1"}, "WHATSAPP_CONSENT_REQUIRED"),
    ({"eval_hooks_enabled": True}, "EVAL_HOOKS_ENABLED"), ({"tms_base_url": "http://tms"}, "TMS_BASE_URL")])
def test_production_does_not_start_with(wrong, named):
    bad = replace(GOOD, **wrong)
    [text] = problems(bad)
    assert named in text and not any(str(value) in text for value in wrong.values() if isinstance(value, str) and value)
    with pytest.raises(BadSettings, match=named):
        create_app(bad)


def test_the_hooks_can_be_allowed_on_purpose():
    assert problems(replace(GOOD, eval_hooks_enabled=True, eval_hooks_in_production=True)) == []


@pytest.mark.parametrize("env, expected", [
    ({}, "development"), ({"DATABASE_URL": "postgres://x/y"}, "production"),
    ({"DATABASE_URL": "postgres://x/y", "OPS_PASSWORD": "ndr-desk-demo"}, "demo"),
    ({"DATABASE_URL": "postgres://x/y", "APP_ENV": "Demo"}, "demo"), ({"APP_ENV": "production"}, "production")])
def test_a_real_database_means_production_unless_told_otherwise(monkeypatch, env, expected):
    for name in ("DATABASE_URL", "OPS_PASSWORD", "APP_ENV"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    assert config.load().app_env == expected


@pytest.mark.parametrize("name, value", [("APP_ENV", "prod"), ("RETENTION_DAYS", "ninety"), ("DESK_SLA_MINUTES", "0"),
                                         ("MESSAGE_PRICE_RS", "nan"), ("MAX_AUTO_CONTACTS", "-1")])
def test_a_setting_that_makes_no_sense_stops_the_start(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(BadSettings, match=name) as error:
        config.load()
    assert value not in str(error.value).replace(name, "").split()


def test_in_production_there_are_no_docs_hooks_or_test_deliveries(chat):
    ritu = web(chat, "ritu", "long-password-2", app_env="production", over="https")  # its cookie is only sent back over https
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert ritu.get(path).status_code == 404
    assert ritu.post("/api/eval/conversations", json={"awb": "A1", "tms_api_key": "k"}).status_code in (404, 405)
    assert ritu.post("/api/ops/test-shipments", json={"reason": "COD_NOT_READY", "language": "en"}).status_code == 409
    assert ritu.get("/api/ops/me").json()["can_try"] is False
    assert ritu.get("/api/ops/sign-in").json()["demo_password"] is None


# -- other websites -------------------------------------------------------------------------------

@pytest.mark.parametrize("headers, expected", [
    ({}, 200), ({"Origin": "http://testserver", "Sec-Fetch-Site": "same-origin"}, 200), ({"Origin": "https://evil.example"}, 403),
    ({"Sec-Fetch-Site": "cross-site"}, 403), ({"Sec-Fetch-Site": "same-site"}, 403), ({"Origin": "null"}, 403)])
def test_another_website_cannot_press_our_buttons(chat, headers, expected):
    ritu = web(chat, "ritu", "long-password-2")
    assert ritu.post(f"/api/ops/conversations/{chat.id}/take-over", headers=headers).status_code == expected


def test_another_website_may_not_read_us(chat):
    ritu = web(chat, "ritu", "long-password-2")
    for path in ("/api/ops/me", "/api/chat", "/health"):
        assert not [name for name in ritu.get(path, headers={"Origin": "https://evil.example"}).headers if name.startswith("access-control")]
    assert ritu.options("/api/ops/me", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}).status_code == 405


def test_every_run_of_a_job_has_its_own_id():
    import threading
    stop, ids = threading.Event(), []

    def job():
        ids.append(logs.request_id.get())
        if len(ids) == 2:
            stop.set()
    thread = threading.Thread(target=_every, args=(0.01, stop, "job", Pace(False), None, job))
    thread.start()
    thread.join(5)
    assert len(set(ids)) == 2 and all(i.startswith("job-") for i in ids)
