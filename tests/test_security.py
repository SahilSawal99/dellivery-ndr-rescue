"""Sessions, one-time codes, who may do what, and what never leaves the server. Written to break in, not to show that it works."""
import re
import time

import pytest
from fastapi.testclient import TestClient

from app import auth as auth_module
from app.auth import Auth, CodeNeeded, one_time_code
from app.config import BadSettings, Settings, problems
from app.main import create_app
from app.sessions import Sessions
from tests.test_conversations import Chat, clean_database

SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
USERS = "fatima=long-password-1,ritu:agent=long-password-2,karan:viewer=long-password-3"
PASSWORDS = {"fatima": "long-password-1", "ritu": "long-password-2", "karan": "long-password-3"}


@pytest.fixture
def chat(tmp_path):
    return Chat(tmp_path)


def site(chat, **more):
    more = {"ops_users": USERS, "app_secret": "s"} | more
    return create_app(Settings("http://tms", "sqlite://", False, 60, False, **more), service=chat.service)


def browser(app, name="", password="", **more):
    """https, because the cookie is only sent back over it in production."""
    web = TestClient(app, base_url="https://testserver")
    found = web.post("/api/ops/sign-in", json={"name": name, "password": password or PASSWORDS.get(name, ""), **more})
    web.signed_in = found
    return web


def cookie(web):
    return web.cookies.get("ops_session")


# -- sessions -----------------------------------------------------------------------------------------

def test_after_signing_out_a_copy_of_the_cookie_is_worth_nothing(chat):
    app = site(chat)
    web, stolen = browser(app, "fatima"), TestClient(app)
    stolen.cookies.set("ops_session", cookie(web))
    assert stolen.get("/api/ops/me").status_code == 200
    web.post("/api/ops/sign-out", json={})
    assert stolen.get("/api/ops/me").status_code == 401


def test_signing_out_ends_only_this_session(chat):
    app = site(chat)
    here, phone = browser(app, "fatima"), browser(app, "fatima")
    assert cookie(here) != cookie(phone)
    here.post("/api/ops/sign-out", json={})
    assert here.get("/api/ops/me").status_code == 401 and phone.get("/api/ops/me").status_code == 200


def test_signing_out_everywhere_ends_all_of_one_persons_sessions(chat):
    app = site(chat)
    here, phone, colleague = browser(app, "fatima"), browser(app, "fatima"), browser(app, "ritu")
    assert here.post("/api/ops/sign-out-everywhere", json={"name": "fatima"}).status_code == 200
    assert [w.get("/api/ops/me").status_code for w in (here, phone, colleague)] == [401, 401, 200]
    assert browser(app, "fatima").get("/api/ops/me").status_code == 200  # a new sign-in works at once


def test_an_admin_ends_a_colleagues_sessions_and_an_agent_cannot(chat):
    app = site(chat)
    admin, agent, viewer = (browser(app, name) for name in PASSWORDS)
    assert agent.post("/api/ops/sign-out-everywhere", json={"name": "fatima"}).status_code == 403
    assert admin.post("/api/ops/sign-out-everywhere", json={"name": "nobody"}).status_code == 404
    assert admin.post("/api/ops/sign-out-everywhere", json={"name": "karan"}).status_code == 200
    assert viewer.get("/api/ops/me").status_code == 401 and agent.get("/api/ops/me").status_code == 200


def test_a_visitor_of_the_demo_cannot_sign_the_others_out(chat):
    app = site(chat, ops_users="", ops_password="ndr-desk-demo")
    one, other = (browser(app, password="ndr-desk-demo") for _ in range(2))
    assert one.post("/api/ops/sign-out-everywhere", json={"name": ""}).status_code == 403
    one.post("/api/ops/sign-out", json={})
    assert other.get("/api/ops/me").status_code == 200


def test_an_ended_session_is_ended_on_every_server(tmp_path):
    db = clean_database(tmp_path)
    first, second = (Auth("", "secret", USERS, sessions=Sessions(db)) for _ in range(2))
    made = first.sign_in(PASSWORDS["ritu"], "ritu")
    assert second.who(made) == "ritu"
    first.sign_out(made)
    assert second.who(made) is None


@pytest.mark.parametrize("change", [
    lambda c: c.replace("ritu", "fatima"), lambda c: str(int(c[:10]) + 9999) + c[10:], lambda c: c[:-6] + "x" + c[-5:],
    lambda c: c[:14] + ("0" if c[14] != "0" else "1") + c[15:],
    lambda c: c.split(".")[0], lambda c: "", lambda c: "." * 9, lambda c: c + ".x", lambda c: "9" * 5000])
def test_a_changed_cookie_is_no_cookie(tmp_path, change):
    auth = Auth("", "secret", USERS, sessions=Sessions(clean_database(tmp_path)))
    made = auth.sign_in(PASSWORDS["ritu"], "ritu")
    assert auth.who(made) == "ritu" and auth.who(change(made)) is None


@pytest.mark.parametrize("env", ["production", "demo"])
def test_the_cookie_is_hidden_from_scripts_and_other_sites(chat, env):
    header = browser(site(chat, app_env=env), "fatima").signed_in.headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=strict" in header and "secure" in header


def test_in_production_the_cookie_is_secure_even_if_a_proxy_forgets_to_say_https(chat):
    web = TestClient(site(chat, app_env="production"), base_url="http://testserver")
    assert "secure" in web.post("/api/ops/sign-in", json={"name": "fatima", "password": PASSWORDS["fatima"]}).headers["set-cookie"].lower()


# -- one-time codes ----------------------------------------------------------------------------------

@pytest.mark.parametrize(("moment", "code"), [(59, "94287082"), (1111111109, "07081804"), (1234567890, "89005924"), (2000000000, "69279037")])
def test_the_codes_are_those_of_the_standard(moment, code):
    """The examples of RFC 6238, appendix B. It prints 8 digits, the apps show the last 6."""
    assert one_time_code("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ", moment // 30) == code[2:]


def now_code(offset=0):
    return one_time_code(SECRET, int(time.time()) // 30 + offset)


def test_with_a_code_the_password_alone_is_not_enough(chat):
    app = site(chat, ops_totp=f"fatima={SECRET}")
    without = browser(app, "fatima").signed_in
    assert without.status_code == 401 and without.json()["code"] is True and "set-cookie" not in without.headers
    assert browser(app, "fatima", code="000000").signed_in.status_code == 401
    assert browser(app, "fatima", code=now_code()).signed_in.status_code == 200
    assert browser(app, "ritu").signed_in.status_code == 200  # she has none


def test_a_wrong_password_does_not_tell_that_there_is_a_code(chat):
    app = site(chat, ops_totp=f"fatima={SECRET}")
    wrong = browser(app, "fatima", "a-wrong-password", code=now_code()).signed_in
    assert wrong.status_code == 401 and "code" not in wrong.json()


def test_a_code_counts_once(chat):
    app = site(chat, ops_totp=f"fatima={SECRET}")
    code = now_code()
    assert [browser(app, "fatima", code=code).signed_in.status_code for _ in range(2)] == [200, 401]


def test_a_code_of_a_slow_phone_counts_and_an_old_one_does_not(tmp_path, monkeypatch):
    monkeypatch.setattr(auth_module.time, "time", lambda: 1_800_000_010.0)
    auth = Auth("", "secret", USERS, sessions=Sessions(clean_database(tmp_path)), codes=f"fatima={SECRET}")
    step = 1_800_000_010 // 30
    assert auth.sign_in(PASSWORDS["fatima"], "fatima", code=one_time_code(SECRET, step - 1))
    with pytest.raises(CodeNeeded):
        auth.sign_in(PASSWORDS["fatima"], "fatima", code=one_time_code(SECRET, step - 2))


def test_codes_cannot_be_guessed(chat):
    app = site(chat, ops_totp=f"fatima={SECRET}")
    answers = [browser(app, "fatima", code=f"{n:06d}").signed_in.status_code for n in range(12)]
    assert answers[:10] == [401] * 10 and answers[10:] == [429, 429]


@pytest.mark.parametrize("codes", ["fatima=short", f"stranger={SECRET}", "fatima", "fatima=not base 32 at all 0189!!"])
def test_a_broken_setting_for_codes_stops_the_server_and_repeats_no_secret(codes):
    with pytest.raises(ValueError, match="OPS_TOTP") as found:
        Auth("", "secret", USERS, codes=codes)
    assert codes.partition("=")[2] not in str(found.value) or "=" not in codes


# -- who may do what ----------------------------------------------------------------------------------

CHANGES = [("post", "/api/ops/automation", {"paused": True}, "admin"), ("post", "/api/ops/incidents/1/close", {"finding": "x"}, "admin"),
           ("post", "/api/ops/brands", {"name": "x", "tone": "formal", "languages": ["en"], "actions": []}, "admin"),
           ("post", "/api/ops/brands/add", {"name": "x"}, "admin"), ("post", "/api/ops/brands/remove", {"name": "x"}, "admin"),
           ("get", "/api/ops/audit", None, "admin"), ("post", "/api/ops/conversations/{id}/delete-personal-data", {}, "admin"),
           ("post", "/api/ops/conversations/assign-many", {"ids": ["0" * 32], "to": ""}, "agent"),
           ("post", "/api/ops/conversations/{id}/incident", {"kind": "complaint"}, "agent"),
           *[("post", f"/api/ops/conversations/{{id}}/{step}", body, "agent") for step, body in (
               ("messages", {"text": "hi"}), ("actions", {"action": "rto"}), ("assign", {"to": ""}), ("chat-link", {}), ("revoke-links", {}),
               ("notes", {"text": "x"}), ("priority", {"priority": "high"}), ("take-over", {}), ("hand-back", {}), ("resolve", {}))]]


@pytest.mark.parametrize(("method", "path", "body", "needs"), CHANGES)
def test_a_role_below_is_refused_and_nobody_gets_in_without_signing_in(chat, method, path, body, needs):
    app = site(chat)
    below = {"admin": "ritu", "agent": "karan"}[needs]
    ask = lambda web: web.request(method, path.format(id=chat.id), json=body).status_code
    assert ask(TestClient(app)) == 401 and ask(browser(app, below)) == 403


def test_every_console_address_needs_a_sign_in(chat):
    """Also those that somebody adds later: the list is taken from the server itself."""
    app = site(chat)
    web, open_to_all = TestClient(app), {("GET", "/api/ops/sign-in"), ("POST", "/api/ops/sign-in")}
    paths = app.openapi()["paths"]
    asked = {(method.upper(), path) for path in paths for method in paths[path] if path.startswith("/api/ops/")} - open_to_all
    assert len(asked) > 25
    for method, path in asked:
        real = re.sub(r"\{[^}]+\}", "1", path)
        assert web.request(method, real, json={}).status_code == 401, (method, path)


def test_another_website_cannot_use_a_signed_in_browser(chat):
    web = browser(site(chat), "fatima")
    for headers in ({"Origin": "https://evil.example"}, {"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}):
        assert web.post("/api/ops/automation", json={"paused": True}, headers=headers).status_code == 403
    assert web.get("/api/ops/me").json()["paused"] is None


@pytest.mark.parametrize("name", ["status", "reason", "language", "brand", "search"])
def test_a_nul_is_refused_before_the_database_sees_it(chat, name):
    web = browser(site(chat), "fatima")
    assert web.get("/api/ops/conversations", params={name: "a\x00"}).status_code == 422
    assert web.get("/api/ops/dashboard", params={"brand": "\x00"}).status_code == 422
    assert web.post("/api/ops/brands/remove", json={"name": "\x00"}).status_code == 422


@pytest.mark.parametrize("text", ["' OR 1=1 --", "%", "_", "\\", "'; DROP TABLE conversations; --", "\x00", "phone:", "phone:' OR ''='"])
def test_a_search_is_only_ever_text(chat, text):
    web = browser(site(chat), "fatima")
    found = web.get("/api/ops/conversations", params={"search": text})
    assert found.status_code in (200, 422) and (found.status_code == 422 or found.json()["total"] == 0)
    assert web.get("/api/ops/conversations").json()["total"] == 1


# -- what must not come out -----------------------------------------------------------------------------

def test_an_unexpected_error_tells_nothing_and_raises_an_alert(chat, monkeypatch):
    web = TestClient(site(chat), raise_server_exceptions=False, base_url="https://testserver")
    web.post("/api/ops/sign-in", json={"name": "fatima", "password": PASSWORDS["fatima"]})
    monkeypatch.setattr(type(chat.service), "timeline", lambda *_: (_ for _ in ()).throw(RuntimeError("password=hunter2 at /srv/app/x.py")))
    answer = web.get(f"/api/ops/conversations/{chat.id}")
    assert answer.status_code == 500 and "hunter2" not in answer.text and "/srv" not in answer.text and "Reference" in answer.json()["detail"]
    chat.service.monitor.save()
    assert any("unexpected errors" in text for text in web.get("/api/ops/system").json()["alerts"])


def test_no_answer_of_the_console_holds_a_secret_or_a_number(chat):
    web = browser(site(chat, tms_api_key="the-tms-key", ops_totp=f"karan={SECRET}", openrouter_api_key=""), "fatima")
    pages = [web.get(p).text for p in ("/api/ops/me", "/api/ops/system", "/api/ops/audit", "/api/ops/dashboard", "/api/ops/pilot",
                                       "/api/ops/conversations", f"/api/ops/conversations/{chat.id}", "/openapi.json", "/ready")]
    for secret in ("9876543210", "the-tms-key", SECRET, *PASSWORDS.values()):
        assert not any(secret in page for page in pages)


def test_phone_search_finds_the_customer_and_leaves_no_trace_of_the_number(chat, caplog):
    web = browser(site(chat), "karan")
    key = web.post("/api/ops/phone-key", json={"phone": "+91 98765 43210"}).json()["key"]
    assert "98765" not in key and web.get("/api/ops/conversations", params={"search": key}).json()["total"] == 1
    other = web.post("/api/ops/phone-key", json={"phone": "9876543211"}).json()["key"]
    assert web.get("/api/ops/conversations", params={"search": other}).json()["total"] == 0
    assert web.post("/api/ops/phone-key", json={"phone": "98765"}).status_code == 422
    assert "98765" not in caplog.text


# -- settings of production -----------------------------------------------------------------------------

def production(**more):
    good = dict(app_env="production", ops_users=USERS, ops_totp="fatima=JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP",
                app_secret="x" * 40, credential_keys="2027=k")
    return Settings("https://tms", "postgresql+psycopg://db/x", False, 60, True, **good | more)


def test_a_good_production_starts():
    assert problems(production()) == []


@pytest.mark.parametrize("wrong", [{"app_secret": "change-me"}, {"app_secret": "short"}, {"credential_keys": ""}, {"ops_password": "ndr-desk-demo"},
                                   {"ops_users": ""}, {"sample_data": True}])
def test_production_does_not_start_with_the_settings_of_the_demo(wrong):
    found = problems(production(**wrong))
    assert len(found) == 1 and "x" * 40 not in found[0]
    from app.config import refuse_bad
    with pytest.raises(BadSettings):
        refuse_bad(production(**wrong))
