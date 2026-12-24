"""The figures: counted from what is stored, for the chosen days and brand, and never better than the truth."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.desk import Desk
from app.main import create_app
from tests.test_conversations import Chat, set_time

MONDAY = date(2026, 12, 21)


@pytest.fixture
def chat(tmp_path):
    return Chat(tmp_path, brand="Snitch", pincode="411001")


def more(chat, awb, *texts, **ndr):
    chat.tms.add(awb, **ndr)
    found, _ = chat.service.start(awb, "k")
    for text in texts:
        chat.service.receive(found, text)
    return found


def test_nothing_yet_is_no_result_and_no_error(chat):
    board = Desk(chat.service).dashboard("pilot", "A brand without customers")
    m = board["metrics"]
    assert (m["received"], m["contacted"], m["delivered"], m["replied_percent"], m["delivered_percent"]) == (0, 0, 0, 0, 0)
    assert m["cost_per_delivered"] is None and m["recovery"]["median_hours"] is None and m["speed"]["in_time_percent"] is None
    assert board["groups"]["pincode"] == [] and set(board["now"].values()) == {0}


def test_days_are_days_in_india_and_both_ends_count(chat, monkeypatch):
    set_time(monkeypatch, 2026, 12, 22, 0, 5)  # still Monday in UTC
    more(chat, "B1")
    set_time(monkeypatch, 2026, 12, 23, 23, 55)
    more(chat, "B2")
    count = lambda since=None, until=None: Desk(chat.service).metrics("pilot", "", since, until)["received"]
    day = lambda n: MONDAY + timedelta(days=n)
    assert [count(day(n), day(n)) for n in range(4)] == [1, 1, 1, 0]
    assert (count(), count(day(1)), count(None, day(1)), count(day(2), day(0))) == (3, 2, 2, 0)


def test_a_brand_sees_only_its_own_figures(chat):
    chat.says("tomorrow evening", "yes")
    more(chat, "P1", "hello", brand="Plum")
    snitch, plum = (Desk(chat.service).dashboard("pilot", name) for name in ("Snitch", "Plum"))
    assert (snitch["metrics"]["rescued"], plum["metrics"]["rescued"]) == (1, 0)
    assert (snitch["now"]["booked"], plum["now"]["booked"], plum["now"]["with_agent"]) == (1, 0, 1)
    assert [g["name"] for g in plum["groups"]["brand"]] == ["Plum"] and all(e["brand"] == "Plum" for e in plum["activity"])
    assert sum(plum["metrics"]["tms_writes"].values()) == 0


def test_a_booking_that_was_cancelled_is_no_longer_counted(chat):
    chat.says("tomorrow evening", "yes")
    chat.shipment.update(status="NDR", next_attempt=None)
    chat.service._look_up_outcome(chat.id, "polling")
    m = Desk(chat.service).metrics()
    assert m["rescued"] == 0 and m["tms_writes"]["cancelled"] == 1 and m["outcomes"]["booked"] == 0


def test_who_got_it_there_the_agent_alone_or_with_a_person(chat, monkeypatch):
    desk = Desk(chat.service)
    chat.says("tomorrow evening", "yes")
    helped = more(chat, "B1")
    desk.take_over(helped, "asha")
    desk.act(helped, "reattempt", MONDAY + timedelta(days=1), "evening", "asha")
    more(chat, "B2")
    set_time(monkeypatch, 2026, 12, 22, 20)
    chat.tms.shipments["B1"]["status"] = "DELIVERED"
    chat.service.check_outcomes()
    found = desk.metrics()["recovery"]
    assert found["agent_alone"] == {"customers": 2, "booked": 1, "delivered": 0}
    assert found["with_a_person"] == {"customers": 1, "booked": 1, "delivered": 1} and found["median_hours"] == 34


def test_results_by_place(chat):
    more(chat, "B1", pincode="411001")
    more(chat, "B2", pincode="400013", city="Mumbai")
    groups = Desk(chat.service).dashboard()["groups"]
    assert [(g["name"], g["customers"]) for g in groups["pincode"]] == [("411001", 2), ("400013", 1)]
    assert [(g["name"], g["customers"]) for g in groups["city"]] == [("Pune", 2), ("Mumbai", 1)]


def test_a_pincode_goes_with_the_rest_of_the_address(chat):
    chat.service.forget(chat.id)
    c = Desk(chat.service).conversation(chat.id)
    assert c["order"]["pincode"] == "" and Desk(chat.service).dashboard()["groups"]["pincode"][0]["name"] == "Not known"


def test_what_waits_now(chat, monkeypatch):
    chat.says("I want to talk to a person")
    more(chat, "B1", "tomorrow evening")
    more(chat, "B2", "tomorrow evening", "yes")
    now = lambda: Desk(chat.service).dashboard("pilot", "", MONDAY - timedelta(days=9), MONDAY - timedelta(days=8))["now"]  # the days do not matter
    assert now() == {"pending": 2, "needs_desk": 1, "urgent": 1, "at_risk": 0, "replied": 3, "with_agent": 1, "with_people": 1,
                     "booked": 1, "delivered": 0}
    set_time(monkeypatch, 2026, 12, 21, 10, 46)
    assert now()["at_risk"] == 1
    Desk(chat.service).take_over(chat.id, "asha")
    assert (now()["at_risk"], now()["urgent"], now()["with_people"]) == (0, 0, 1)


@pytest.mark.parametrize(("only", "expected"), [("open", 2), ("urgent", 1), ("risk", 1), ("late", 0), ("replied", 3), ("people", 1)])
def test_each_figure_opens_its_own_list(chat, monkeypatch, only, expected):
    chat.says("I want to talk to a person")
    more(chat, "B1", "tomorrow evening")
    more(chat, "B2", "tomorrow evening", "yes")
    set_time(monkeypatch, 2026, 12, 21, 10, 50)
    assert Desk(chat.service).conversations(only=only)["total"] == expected
    assert Desk(chat.service).conversations(outcome="booked")["total"] == 1


# -- the desk works on many at once -------------------------------------------------------------------

def test_many_cases_go_to_one_person_and_those_that_cannot_are_named(chat):
    desk = Desk(chat.service)
    cases = [more(chat, f"C{n}", "I want to talk to a person") for n in range(3)]
    busy = more(chat, "D1", "tomorrow evening")  # still with the agent
    found = desk.assign_many([*cases, cases[0], busy, "0" * 32], "ritu", ["ritu"], "fatima")
    assert found["assigned"] == cases and [x["id"] for x in found["not_assigned"]] == [busy, "0" * 32]
    assert desk.conversations(only="mine", by="ritu")["total"] == 3
    assert [a["action"] for a in desk.audit_log()] == ["DESK_ASSIGNED"] * 3


def test_the_addresses_take_the_filters(chat):
    config = Settings("http://tms", "sqlite://", False, 60, False, app_secret="s", ops_password="shared-password")
    web = TestClient(create_app(config, service=chat.service))
    web.post("/api/ops/sign-in", json={"password": "shared-password"})
    ask = lambda **params: web.get("/api/ops/dashboard", params=params)
    assert ask(since="2026-12-21", until="2026-12-21").json()["metrics"]["received"] == 1
    assert ask(since="2026-12-22").json()["metrics"]["received"] == 0
    assert ask(since="yesterday").status_code == 422 and ask(source="demo").status_code == 200
    assert web.post("/api/ops/conversations/assign-many", json={"ids": ["x"], "to": ""}).status_code == 422
    assert web.post("/api/ops/conversations/assign-many", json={"ids": ["0" * 32] * 101, "to": ""}).status_code == 422
