"""The ops console: who may use it, takeover, the desk's own actions, metrics and polling."""
import re
import threading
import time
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from app import background, dates, main
from app.auth import Auth
from app.config import Settings, load
from app.costs import Prices
from app.desk import Desk, NeedsConfirmation, NotAllowed
from app.main import Pace, create_app, stay_awake
from tests.test_conversations import TUE, WED, Chat


@pytest.fixture
def chat(tmp_path):
    return Chat(tmp_path)


@pytest.fixture
def desk(chat):
    return Desk(chat.service)


@pytest.fixture
def web(chat):
    config = Settings("http://tms", "sqlite://", False, 60, False, tms_api_key="k", ops_password="right", app_secret="s")
    with TestClient(create_app(config, service=chat.service)) as client:
        yield client


def day(text):
    return date.fromisoformat(text)


# -- who may use it ------------------------------------------------------------

def test_every_console_endpoint_needs_a_sign_in(web, chat):
    for method, path in [("GET", "/conversations"), ("GET", "/metrics"), ("GET", "/dashboard"), ("GET", f"/conversations/{chat.id}"),
                         ("POST", f"/conversations/{chat.id}/messages"), ("POST", f"/conversations/{chat.id}/actions"),
                         ("POST", f"/conversations/{chat.id}/take-over"), ("POST", "/test-shipments")]:
        assert web.request(method, "/api/ops" + path, json={}).status_code == 401, path


def test_signing_in(web):
    assert web.post("/api/ops/sign-in", json={"password": "wrong"}).status_code == 401
    cookie = web.post("/api/ops/sign-in", json={"password": "right"}).headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert web.get("/api/ops/conversations").json()["total"] == 1


def test_guessing_the_password_is_stopped(web):
    codes = [web.post("/api/ops/sign-in", json={"password": f"guess{n}"}).status_code for n in range(12)]
    assert codes[9:] == [401, 429, 429]


def test_a_cookie_cannot_be_forged_or_extended(monkeypatch):
    auth = Auth("right", "secret")
    cookie = auth.sign_in("right")
    expires, signature = cookie.split(".")
    assert auth.valid(cookie)
    assert not auth.valid(f"{int(expires) + 999}.{signature}")
    assert not Auth("changed", "secret").valid(cookie)
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + 13 * 3600)
    assert not auth.valid(cookie)


def test_without_a_password_the_console_stays_closed():
    auth = Auth("", "secret")
    assert auth.sign_in("") is None and not auth.valid("1.x") and not auth.enabled


# -- takeover ---------------------------------------------------------------------

def test_the_agent_is_silent_while_the_desk_has_it(chat, desk):
    desk.take_over(chat.id)
    desk.send(chat.id, "Hello, this is Fatima from the delivery desk.")
    assert chat.says("tomorrow evening") == ""
    assert chat.booked is None
    desk.hand_back(chat.id)
    chat.says("tomorrow evening", "yes")
    assert chat.booked == (TUE, "evening")


def test_stop_still_works_while_the_desk_has_it(chat, desk):
    desk.take_over(chat.id)
    assert "opted out" in chat.says("STOP")
    assert chat.shipment["opted_out"]
    for action in (lambda: desk.send(chat.id, "wait"), lambda: desk.take_over(chat.id), lambda: desk.act(chat.id, "rto")):
        with pytest.raises(NotAllowed, match="opted out"):
            action()


def test_the_desk_must_take_over_before_writing(chat, desk):
    with pytest.raises(NotAllowed, match="Take over"):
        desk.send(chat.id, "hi")
    with pytest.raises(NotAllowed, match="Take over"):
        desk.act(chat.id, "reattempt", day(TUE), "evening")


def test_the_desk_is_warned_before_promising_money(chat, desk):
    desk.take_over(chat.id)
    with pytest.raises(NeedsConfirmation):
        desk.send(chat.id, "I can give you 10% discount")
    desk.send(chat.id, "Sorry, no discount is possible", sure=True)
    assert desk.conversation(chat.id)["messages"][-1]["sender"] == "desk"


# -- the desk's own writes ------------------------------------------------------------

def test_the_desk_books_once_even_if_the_response_is_lost(chat, desk):
    desk.take_over(chat.id)
    chat.tms.faults = ["lost"]
    desk.act(chat.id, "reattempt", day(TUE), "evening")
    with pytest.raises(NotAllowed, match="already booked"):
        desk.act(chat.id, "reattempt", day(TUE), "evening")
    assert chat.booked == (TUE, "evening") and chat.count("REATTEMPT_SCHEDULED") == 1


def test_the_desk_cannot_book_a_sunday(chat, desk):
    desk.take_over(chat.id)
    with pytest.raises(NotAllowed):
        desk.act(chat.id, "reattempt", day("2026-12-27"), "evening")


def test_the_agent_knows_what_the_desk_booked(chat, desk):
    desk.take_over(chat.id)
    desk.act(chat.id, "reattempt", day(WED), "morning")
    desk.hand_back(chat.id)
    assert "Wednesday 23 Dec, morning" in chat.says("Wednesday morning")
    assert chat.count("REATTEMPT_SCHEDULED") == 1


# -- list and metrics --------------------------------------------------------------------

def test_thanks_to_the_desk_never_confirms_what_the_agent_had_asked(tmp_path):
    c = Chat(tmp_path, "CUSTOMER_REFUSED")
    desk = Desk(c.service)
    c.says("cancel it")
    desk.take_over(c.id)
    desk.act(c.id, "reattempt", day(TUE), "evening")
    desk.resolve(c.id)
    assert desk.conversation(c.id)["suggestions"] == []  # there was still a button "Yes, correct"
    assert c.agent_texts[-1] == "Done. Your delivery is booked for Tuesday 22 Dec, evening."  # the customer hears of it
    c.says("ok thank you")
    assert c.shipment["status"] == "REATTEMPT_SCHEDULED" and c.booked == (TUE, "evening")


def test_filters_and_people_first(chat, desk):
    chat.tms.add("B2", "ADDRESS_ISSUE", "ta", brand="Plum")
    other, _ = chat.service.start("B2", "k")
    chat.says("I want to talk to a person")
    assert [c["awb"] for c in desk.conversations()["conversations"]] == ["A1", "B2"]
    assert desk.conversations(status="needs_desk")["total"] == 1
    assert desk.conversations(brand="Plum")["conversations"][0]["id"] == other
    assert desk.conversations(reason="ADDRESS_ISSUE", language="ta")["total"] == 1
    assert desk.conversations(search="b2")["total"] == 1
    assert desk.conversations(source="test")["total"] == 0


def test_the_longest_waiting_case_is_on_top(chat, desk, monkeypatch):
    for n in range(3):
        monkeypatch.setattr(dates, "now", lambda n=n: datetime(2026, 12, 21, 11 + n, 0, tzinfo=dates.IST))
        i, _ = chat.service.start(chat.tms.add(f"W{n}"), "k")
        chat.service.receive(i, "I want to talk to a person")
    assert [c["awb"] for c in desk.conversations()["conversations"]] == ["W0", "W1", "W2", "A1"]


def test_metrics_count_a_rescue_only_when_it_is_booked_and_not_returned(chat, desk):
    ids = [chat.id]
    for awb in ("B2", "B3", "B4"):
        chat.tms.add(awb)
        ids.append(chat.service.start(awb, "k")[0])
    say = chat.service.receive
    for text in ("tomorrow evening", "yes"):
        say(ids[0], text)
        say(ids[1], text)
    for text in ("cancel it", "yes"):
        say(ids[1], text)
        say(ids[2], text)
    m = desk.metrics()
    assert (m["contacted"], m["replied"], m["resolved"], m["rescued"], m["returned"]) == (4, 3, 3, 1, 2)
    assert m["rescued_percent"] == 25.0


def test_cost_per_rescue(chat, desk):
    assert desk.metrics()["cost"]["per_rescue"] is None  # nothing rescued yet: no figure, not zero
    chat.says("tomorrow evening", "yes")  # greeting, question, booked: 3 messages
    chat.tms.add("B2")
    other, _ = chat.service.start("B2", "k")  # a 4th message
    chat.service.receive(other, "I want to talk to a person")  # the 5th, and a case for the desk
    desk.take_over(other)  # the same case, so not counted twice
    desk.send(other, "Hello, how can I help?")  # the 6th
    m = desk.metrics()
    assert (m["messages_sent"], m["handed_to_desk"], m["rescued"]) == (6, 1, 1)
    assert m["cost"] == {"running": 0.87, "desk_time": 17.5, "per_rescue": 0.87, "per_rescue_with_desk": 18.37}
    assert desk.metrics("test")["cost"]["running"] == 0


def test_the_dashboard_splits_the_same_totals(chat, desk):
    chat.says("tomorrow evening", "yes")
    chat.tms.add("B2", "CUSTOMER_REFUSED", "ta", brand="Plum")
    other, _ = chat.service.start("B2", "k")
    for text in ("cancel it", "yes"):
        chat.service.receive(other, text)
    board = desk.dashboard()
    assert board["groups"]["reason"] == [
        {"name": "CUSTOMER_NOT_REACHABLE", "customers": 1, "replied": 1, "rescued": 1, "delivered": 0, "returned": 0},
        {"name": "CUSTOMER_REFUSED", "customers": 1, "replied": 1, "rescued": 0, "delivered": 0, "returned": 1}]
    for groups in board["groups"].values():
        for total, part in (("contacted", "customers"), ("replied", "replied"), ("rescued", "rescued"), ("returned", "returned")):
            assert sum(g[part] for g in groups) == board["metrics"][total]
    assert [(a["event"], a["brand"]) for a in board["activity"]] == [("TMS_RTO_OK", "Plum"), ("TMS_REATTEMPT_OK", "Snitch")]
    assert board["activity"][0]["conversation_id"] == other
    assert desk.dashboard("test")["activity"] == [] and desk.dashboard("test")["groups"]["brand"] == []


def test_prices_come_from_the_settings(monkeypatch):
    monkeypatch.setenv("MESSAGE_PRICE_RS", "0.2")
    assert load().prices == Prices(message=0.2)


# -- the customer's page ------------------------------------------------------------------------

def test_the_customer_page_shows_the_chat_and_nothing_private(web, chat):
    page = web.get("/api/chat", headers=chat.link)
    assert "Test" in page.json()["messages"][0]["text"]
    assert not any(secret in page.text for secret in ("9876543210", "Civil Lines", "tms_api_key", chat.awb))
    sent = web.post("/api/chat/messages", json={"text": "tomorrow evening"}, headers=chat.link).json()
    assert sent["messages"][-2]["from"] == "customer" and "confirm" in sent["messages"][-1]["text"]
    assert web.get("/api/chat", headers={"X-Chat-Key": "unknown"}).status_code == 404


def test_pages_forbid_foreign_scripts_and_huge_bodies(web, chat):
    assert "default-src 'self'" in web.get("/console").headers["content-security-policy"]
    url = "/api/chat/messages"
    assert web.post(url, content=b"x" * 70_000).status_code == 413
    assert web.post(url, content=iter([b"x" * 50_000] * 3)).status_code == 413


def test_a_request_streamed_without_a_length_is_accepted(web, chat):
    parts = iter([b'{"text": "tomorrow', b' evening"}'])
    sent = web.post("/api/chat/messages", content=parts, headers={"content-type": "application/json", **chat.link})
    assert sent.status_code == 200 and "confirm" in sent.json()["messages"][-1]["text"]


# -- polling --------------------------------------------------------------------------------------

def test_polling_contacts_the_newest_first_and_nobody_twice(chat):
    for n in range(119):
        chat.tms.add(f"N{n:03}")
    service = chat.service
    assert service.poll_ndrs("k", per_run=5) == 5
    contacted = {c["awb"] for c in Desk(service).conversations()["conversations"]} - {"A1"}
    assert contacted == {"N118", "N117", "N116", "N115", "N114"}
    chat.tms.add("FRESH")
    service.poll_ndrs("k", per_run=1)
    assert Desk(service).conversations(search="FRESH")["total"] == 1
    for _ in range(8):  # a round that finds a finished page contacts nobody and moves to an older one
        service.poll_ndrs("k", per_run=50, max_contacts=1000)
    assert Desk(service).conversations()["total"] == 121


def test_polling_stops_at_the_contact_limit(chat):
    for n in range(30):
        chat.tms.add(f"N{n}")
    assert chat.service.poll_ndrs("k", per_run=10, max_contacts=4) == 3
    assert chat.service.poll_ndrs("k", per_run=10, max_contacts=4) == 0


def test_one_bad_record_does_not_stop_the_polling(chat):
    for n in range(20):
        chat.tms.add(f"P{n}")
    del chat.tms.ndrs["P15"]["customer"]["phone"], chat.tms.shipments["P10"]
    for _ in range(5):
        chat.service.poll_ndrs("k")
    assert Desk(chat.service).metrics()["contacted"] == 19  # of 21


def test_many_new_ones_at_once_are_all_contacted(chat):
    for n in range(199):
        chat.tms.add(f"P{n}")
    for _ in range(30):
        chat.service.poll_ndrs("k", max_contacts=1000)
    for n in range(60):
        chat.tms.add(f"Q{n}")
    for _ in range(12):
        chat.service.poll_ndrs("k", max_contacts=1000)
    assert Desk(chat.service).metrics()["contacted"] == 260


def test_ready_says_when_customers_are_no_longer_looked_for(web, chat, monkeypatch):
    chat.service.poll_ndrs("k")
    assert web.get("/ready").json()["outreach"] == "on"
    chat.service.poll_ndrs("k", max_contacts=1)
    assert web.get("/ready").json()["outreach"] == "limit reached"
    chat.service.poll_ndrs("k")
    monkeypatch.setattr(dates, "now", lambda: datetime(2026, 12, 21, 11, 30, tzinfo=dates.IST))
    assert web.get("/ready").status_code == 503


def test_what_others_do_through_the_test_hooks_stays_out_of_the_pilot(chat, desk):
    chat.tms.add("B2")
    for awb in ("A1", "B2"):
        chat.service.start(awb, "another key", source="test")
    assert [e["event"] for e in desk.conversation(chat.id)["timeline"]] == ["NDR_RECEIVED", "CUSTOMER_CONTACTED"]
    assert chat.service.poll_ndrs("k") == 1  # B2 is still ours to contact


def test_a_poll_leaves_room_for_customers(chat):
    for n in range(200):
        chat.tms.add(f"N{n}")
    chat.tms.requests.clear()
    chat.service.poll_ndrs("k")
    assert len(chat.tms.requests) <= 13


# -- a database that may sleep ----------------------------------------------------------------------

def runs_in_a_day(sleepy, used_at=()):
    now = [0.0]
    pace, runs = Pace(sleepy, clock=lambda: now[0]), 0
    for _ in range(24 * 120):
        now[0] += 30
        if now[0] in used_at:
            pace.used()
        runs += pace.due("job")
    return runs


def test_background_jobs_let_a_sleepy_database_sleep():
    assert runs_in_a_day(sleepy=False) == 24 * 120
    assert runs_in_a_day(sleepy=True) < 80
    assert runs_in_a_day(sleepy=True, used_at=(36_000,)) > runs_in_a_day(sleepy=True) + 25  # busy again once used


def test_health_checks(web):
    assert web.get("/health").json() == {"status": "ok"}
    assert web.get("/ready").json()["status"] == "ready"


def test_it_keeps_itself_awake_only_until_the_date():
    """Tests run on 21 December 2026."""
    visited = []
    visit = lambda url, timeout: visited.append(url)
    assert stay_awake("https://x.example", "2026-12-21", visit)
    assert not stay_awake("https://x.example", "2026-12-20", visit)
    assert not stay_awake("", "2026-12-31", visit) and not stay_awake("https://x.example", "", visit)
    assert visited == ["https://x.example/health"]


@pytest.mark.parametrize("hour, awake", [(0, False), (7, False), (8, True), (23, True)])
def test_it_sleeps_at_night_to_save_free_hours(monkeypatch, hour, awake):
    monkeypatch.setattr(dates, "now", lambda: datetime(2026, 12, 21, hour, 30, tzinfo=dates.IST))
    assert stay_awake("https://x.example", "2026-12-31", lambda url, timeout: None) is awake


@pytest.mark.parametrize("nights_until, awake", [("2026-12-21", True), ("2026-12-20", False), ("", False)])
def test_it_stays_awake_at_night_too_until_the_results(monkeypatch, nights_until, awake):
    monkeypatch.setattr(dates, "now", lambda: datetime(2026, 12, 21, 3, 0, tzinfo=dates.IST))
    visit = lambda url, timeout: None
    assert stay_awake("https://x.example", "2026-12-31", visit, nights_until=nights_until) is awake
    assert not stay_awake("https://x.example", "2026-12-20", visit, nights_until="2026-12-31")


def test_staying_awake_does_not_wake_the_database(chat, monkeypatch):
    """The lock that the other jobs take would do that every 10 minutes, and its free hours are limited."""
    visited, asked = threading.Event(), []
    monkeypatch.setattr(background, "AWAKE_SECONDS", 0.01)
    monkeypatch.setattr(background, "stay_awake", lambda *_, **__: visited.set())
    monkeypatch.setattr(chat.service.db, "only_one", asked.append)
    with TestClient(create_app(Settings("http://tms", "sqlite://", False, 60, False), service=chat.service)):
        assert visited.wait(5)
    assert not asked


def test_an_order_is_returned_only_once(chat, desk):
    """Two quick clicks, or two people at the desk."""
    desk.take_over(chat.id)
    desk.act(chat.id, "rto")
    for again in (lambda: desk.act(chat.id, "rto"), lambda: desk.act(chat.id, "reattempt", date(2026, 12, 23), "evening")):
        with pytest.raises(NotAllowed, match="already going back"):
            again()
    assert chat.count("RTO_CONFIRMED") == 1 and chat.count("REATTEMPT_SCHEDULED") == 0


def test_searching_by_awb_or_name(chat, desk):
    found = lambda text: desk.conversations(search=text)["total"]
    assert found(chat.awb.lower()) == found("TEST") == 1
    assert found("nobody") == found("%") == 0


@pytest.mark.parametrize("address", ["/console", "/chat/" + "a" * 32])
def test_a_reload_loads_nothing_twice(web, address):
    page = web.get(address)
    files = re.findall(r'(?:src|href)="(/static/[^"]+)"', page.text)
    assert page.headers["cache-control"] == "no-cache" and len(files) >= 5
    for file in files:  # a new version has a new address, so the browser may keep the old one for good
        answer = web.get(file)
        assert answer.status_code == 200 and "immutable" in answer.headers["cache-control"], file
        assert file.endswith(".woff2") or f"?v={main.VERSION}" in file
    again = web.get(address, headers={"If-None-Match": page.headers["etag"]})
    assert (again.status_code, again.text) == (304, "")
    assert "content-security-policy" in page.headers
    assert web.get("/static/console.js?v=old").headers["cache-control"] == "no-cache"
    assert web.get("/api/ops/me").headers["cache-control"] == "no-store"


def test_the_page_and_its_script_name_the_same_things():
    page = (main.STATIC / "console.html").read_text(encoding="utf-8")
    scripts = re.findall(r'src="/static/(console[\w-]*\.js)"', page)
    assert sorted(scripts) == sorted(f.name for f in main.STATIC.glob("console*.js"))  # each part is loaded, and once
    assert scripts[-1] == "console.js"  # it starts the page, so everything else has to be there
    script = "\n".join((main.STATIC / name).read_text(encoding="utf-8") for name in scripts)
    there = set(re.findall(r'\bid="([\w-]+)"', page)) | set(re.findall(r'\bid: "([\w-]+)"', script))
    assert set(re.findall(r'\$\("([\w-]+)"\)', script)) <= there
