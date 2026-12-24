"""The charts of the dashboard: each part of them opens a list of exactly the cases it counted."""
from collections import Counter
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.charts import ENOUGH, MOST_DAYS, PICKS, STAGES, Case, Charts
from app.config import Settings
from app.db import Conversation
from app.desk import Desk
from app.main import create_app
from app.sample import Samples
from tests.test_conversations import Chat, set_time

MONDAY = date(2026, 12, 21)


@pytest.fixture
def chat(tmp_path):
    return Chat(tmp_path, brand="Snitch", pincode="411001")


@pytest.fixture
def desk(chat):
    return Desk(chat.service)


def more(chat, awb, *texts, **ndr):
    chat.tms.add(awb, **ndr)
    found, _ = chat.service.start(awb, "k")
    for text in texts:
        chat.service.receive(found, text)
    return found


def change(chat, conversation_id, **values):
    with chat.service.db.session() as s:
        for name, value in values.items():
            setattr(s.get(Conversation, conversation_id), name, value)
        s.commit()


def parts(board):
    """Every part of every chart: what a click on it picks, and the number it shows."""
    charts = board["charts"]
    for day in charts["days"]:
        yield [("day", f"{day['from']}..{day['to']}")], sum(day["stages"].values())
        yield from (([("day", f"{day['from']}..{day['to']}"), ("stage", name)], n) for name, n in day["stages"].items())
    yield from (([("reply", one["name"])], one["customers"]) for one in charts["replies"])
    yield from (([("time", when)], n) for when, n in charts["times"].items())
    for by, groups in board["groups"].items():
        for group in groups:
            yield [(by, group["name"])], group["customers"]
            yield from (([(by, group["name"]), ("stage", name)], n) for name, n in charts["groups"][by][group["name"]].items())
    yield from (([("why", name)], n) for name, n in board["metrics"]["desk"]["reasons"].items())


def test_every_number_in_a_chart_is_the_length_of_its_list(chat, desk):
    Samples(chat.service.db, chat.service.vault).refresh()
    board = desk.dashboard("demo")
    cases = desk._cases("demo")
    shown = list(parts(board))
    assert len(shown) > 300 and sum(n > 0 for _, n in shown) > 150
    for picks, number in shown:
        assert sum(all(one.fits(*pick) for pick in picks) for one in cases) == number, picks
    for picks, number in shown[::25]:  # and the list itself says the same
        found = desk.cases("demo", picks=picks, limit=200)
        assert found["total"] == number == len(found["cases"])
    for one in board["charts"]["stands_out"]:
        picks = [tuple(pick.split(":", 1)) for pick in one["pick"]]
        if one["kind"] in ("silent", "failed_again"):
            assert desk.cases("demo", picks=picks)["total"] == one["customers"]
    assert {one["kind"] for one in board["charts"]["stands_out"]} >= {"speed", "silent", "failed_again"}


def test_each_case_stands_in_one_place_and_a_booking_is_no_delivery(chat, desk, monkeypatch):
    chat.says("tomorrow evening", "yes")
    arrived, again = (more(chat, awb, "tomorrow evening", "yes") for awb in ("B1", "B3"))
    sent_back, open_, silent = more(chat, "B2", "cancel my order", "yes"), more(chat, "B4"), more(chat, "B5")
    change(chat, silent, status="closed")
    assert {one.id: one.stage for one in desk._cases("pilot")} == {
        chat.id: "booked", arrived: "booked", sent_back: "returned", again: "booked", open_: "open", silent: "ended"}
    set_time(monkeypatch, 2026, 12, 22, 20)
    chat.tms.shipments["B1"]["status"] = "DELIVERED"
    chat.service.check_outcomes()
    change(chat, again, outcome="failed_again", status="resolved")
    now = {one.id: one.stage for one in desk._cases("pilot")}
    assert now[arrived] == "delivered" and now[chat.id] == "booked" and now[again] == "ended"
    stages = Counter(now.values())
    assert desk.dashboard()["charts"]["groups"]["brand"]["Snitch"] == {name: stages[name] for name in STAGES}
    assert sum(stages.values()) == desk.metrics()["received"]


def test_days_are_days_in_india_with_the_empty_ones_between(chat, desk, monkeypatch):
    set_time(monkeypatch, 2026, 12, 24, 0, 5)  # still the 23rd in UTC
    more(chat, "B1")
    days = desk.dashboard()["charts"]["days"]
    assert [day["from"] for day in days] == ["2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24"]
    assert [sum(day["stages"].values()) for day in days] == [1, 0, 0, 1]
    assert all(day["from"] == day["to"] for day in days)
    assert desk.dashboard("pilot", "Nobody's brand")["charts"]["days"] == []
    assert len(desk.dashboard(until=MONDAY + timedelta(days=30))["charts"]["days"]) == 4  # not into the future


def case(n=0, **known):
    return Case(**{"id": str(n), "day": MONDAY, "stage": "delivered", "reason": "ADDRESS_ISSUE", "language": "en",
                   "brand": "Plum", "city": "Pune", "pincode": "411001", "reply": "5", "time": "0-5",
                   "why": "", "outcome": "delivered", "minutes": 4.0, "order": (3, 0), **known})


def test_many_days_become_weeks_from_monday(monkeypatch):
    set_time(monkeypatch, 2027, 3, 3, 12)
    cases = [case(1, day=date(2026, 12, 23)), case(2, day=date(2026, 12, 28)), case(3, day=date(2027, 3, 3))]
    weeks = Charts._by_day(cases, None)
    assert (len(weeks), weeks[0]["from"], weeks[0]["to"], weeks[-1]["from"]) == (11, "2026-12-21", "2026-12-27", "2027-03-01")
    assert sum(sum(week["stages"].values()) for week in weeks) == 3
    for week in weeks:
        assert sum(one.fits("day", f"{week['from']}..{week['to']}") for one in cases) == sum(week["stages"].values())
    just_days = Charts._by_day([case(day=date(2027, 3, 3) - timedelta(days=MOST_DAYS - 1))], None)
    assert len(just_days) == MOST_DAYS and just_days[0]["from"] == just_days[0]["to"]


def test_nothing_stands_out_with_few_cases_or_a_small_difference():
    assert Charts._stands_out([]) == []
    few = [case(n, brand="Plum" if n % 2 else "Snitch", stage="delivered" if n % 2 else "ended") for n in range(ENOUGH - 1)]
    assert Charts._stands_out(few) == []
    even = [case(n, brand="Plum" if n % 2 else "Snitch", stage="delivered" if n % 4 < 2 else "ended") for n in range(80)]
    assert [one["kind"] for one in Charts._stands_out(even)] == ["speed"]


def test_a_clear_difference_stands_out_and_open_cases_are_no_failure():
    cases = [case(n, brand="Plum", stage="ended", outcome="") for n in range(30)] + [case(n, brand="Snitch") for n in range(30)]
    worst, best = (one for one in Charts._stands_out(cases) if one["kind"] == "gap")
    assert (worst["name"], worst["percent"], worst["others_percent"], worst["customers"], worst["pick"]) == ("Plum", 0, 100, 30, ["brand:Plum"])
    assert (best["name"], best["percent"]) == ("Snitch", 100)
    still_open = [case(n, brand="Plum", stage="open", outcome="") for n in range(30)] + cases[30:]
    assert not [one for one in Charts._stands_out(still_open) if one["kind"] == "gap"]


def test_who_waits_for_a_person_comes_first_and_the_urgent_before_them(chat, desk):
    later = more(chat, "B1", "tomorrow evening", "yes", brand="Plum")
    urgent = more(chat, "B2", "I want to talk to a person", brand="Plum")
    found = desk.cases()
    assert found["total"] == 3 and found["cases"][0]["id"] == urgent and {c["id"] for c in found["cases"]} == {chat.id, later, urgent}
    assert found["cases"][0]["story"]["next"].startswith("Take it over and write to them. Answer by ")
    assert [c["id"] for c in desk.cases(limit=1)["cases"]] == [urgent] and desk.cases(limit=1)["total"] == 3
    assert desk.cases(brand="Snitch")["total"] == 1 and desk.cases(until=MONDAY - timedelta(days=1))["total"] == 0


def test_the_list_over_the_web(chat, desk):
    config = Settings("http://tms", "sqlite://", False, 60, False, app_secret="s", ops_password="right",
                      ops_users="vera:viewer=a-long-password-1")
    web = TestClient(create_app(config, service=chat.service))
    assert web.get("/api/ops/cases").status_code == 401
    assert web.post("/api/ops/sign-in", json={"name": "vera", "password": "a-long-password-1"}).status_code == 200
    found = web.get("/api/ops/cases", params={"pick": ["stage:open", "brand:Snitch"]})
    assert found.status_code == 200 and found.json()["total"] == 1 and found.json()["cases"][0]["story"]["text"].startswith("On ")
    assert "phone" not in found.text and web.get("/api/ops/cases", params={"pick": "brand:A: b"}).json()["total"] == 0
    for wrong in ("stage", "stage:", "password:x", ":x", "id:1", "fits:1", "minutes:4", "city:\0", "city:" + "x" * 200):
        assert web.get("/api/ops/cases", params={"pick": wrong}).status_code == 422, wrong
    assert web.get("/api/ops/cases", params={"pick": ["stage:open"] * (len(PICKS) + 1)}).status_code == 422
    assert web.get("/api/ops/cases", params={"limit": 201}).status_code == 422
    for harmless in ("day:yesterday", "day:..", "time:9-99", "reason:'; drop table conversations"):
        assert web.get("/api/ops/cases", params={"pick": harmless}).json()["total"] == 0
