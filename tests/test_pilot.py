"""Stopping the agent, incidents, one brand first, and a report that does not flatter."""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Conversation
from app.desk import NotAllowed
from app.main import create_app
from app.pilot import KINDS, STOPS, Pilot
from tests.test_conversations import Chat, set_time


@pytest.fixture
def chat(tmp_path):
    return Chat(tmp_path)


@pytest.fixture
def pilot(chat):
    return Pilot(chat.service)


def status(chat, conversation_id=None):
    with chat.service.db.session() as s:
        return s.get(Conversation, conversation_id or chat.id).status


# -- paused -------------------------------------------------------------------------------------

def test_paused_it_contacts_nobody_new_and_goes_on_later(chat, pilot):
    chat.tms.add("B1")
    pilot.pause("the holidays", "fatima")
    assert chat.service.poll_ndrs("k") == 0 and chat.service.outreach == "paused" and not chat.service.outreach_is_stuck()
    pilot.resume("fatima")
    assert chat.service.poll_ndrs("k") == 1 and pilot.paused() is None


def test_paused_nobody_is_reminded(chat, pilot, monkeypatch):
    pilot.pause("x")
    set_time(monkeypatch, 2026, 12, 21, 12)
    assert chat.service.send_due_reminders() == 0
    pilot.resume()
    assert chat.service.send_due_reminders() == 1


def test_paused_a_customer_is_passed_to_a_person_and_told_once(chat, pilot):
    chat.says("tomorrow evening")
    pilot.pause("x")
    assert "person" in chat.says("yes") and chat.booked is None and chat.status == "needs_desk"
    assert chat.says("hello?") == "" and chat.count("REATTEMPT_SCHEDULED") == 0
    pilot.resume()
    chat.says("yes")  # an old yes confirms nothing after the pause
    assert chat.booked is None


def test_paused_stop_still_counts(chat, pilot):
    pilot.pause("x")
    chat.says("STOP")
    assert chat.status == "opted_out" and chat.shipment["opted_out"]


def test_paused_an_unclear_booking_is_still_cleared_up(chat, pilot):
    chat.says("tomorrow evening")
    chat.tms.faults = ["lost"] * 7
    chat.says("yes")
    chat.tms.faults = []
    pilot.pause("x")
    assert chat.service.finish_pending_writes() == 1 and chat.count("REATTEMPT_SCHEDULED") == 1


def test_paused_the_contests_tests_go_on(chat, pilot):
    chat.tms.add("T1")
    test, _ = chat.service.start("T1", "other key", source="test")
    pilot.pause("x")
    chat.service.receive(test, "tomorrow evening")
    assert "booked" in " ".join(chat.service.receive(test, "yes"))


def test_the_pause_holds_on_every_server_and_after_a_restart(chat, pilot):
    pilot.pause("x")
    with chat.service.db.session() as s:
        assert type(chat.service)(chat.service.db, lambda _: chat.client, timedelta(hours=1)).paused(s)


# -- incidents -----------------------------------------------------------------------------------

@pytest.mark.parametrize("kind", KINDS)
def test_a_serious_incident_stops_the_agent_and_a_complaint_does_not(chat, pilot, kind):
    assert pilot.report(chat.id, kind, "they phoned us", "ritu") is (kind in STOPS)
    assert bool(pilot.paused()) is (kind in STOPS) and pilot.incidents()["counts"][kind] == 1


def test_it_goes_on_only_when_every_serious_incident_was_looked_into(chat, pilot):
    pilot.report(chat.id, "wrong_booking")
    pilot.report(chat.id, "privacy")
    for incident in pilot.incidents()["latest"]:
        with pytest.raises(NotAllowed, match="still open"):
            pilot.resume()
        pilot.close(incident["id"], "a typing mistake of ours, corrected by phone", "fatima")
    assert pilot.paused()  # closing them is not the same as going on
    pilot.resume("fatima")
    assert pilot.paused() is None and pilot.incidents()["open"] == 0


def test_an_incident_in_a_test_stops_nothing(chat, pilot):
    chat.tms.add("T1")
    test, _ = chat.service.start("T1", "other key", source="test")
    assert pilot.report(test, "wrong_booking") is False and pilot.paused() is None and pilot.incidents("test")["open"] == 1


def test_what_was_written_about_a_customer_goes_with_their_data(chat, pilot):
    pilot.report(chat.id, "privacy", "Test Person of 108, Civil Lines saw it")
    chat.service.forget(chat.id, "fatima")
    left, = pilot.incidents()["latest"]
    assert left["note"] == "" and left["kind"] == "privacy"


# -- one brand first ------------------------------------------------------------------------------

def test_a_pilot_begins_with_one_brand(chat):
    chat.tms.add("B1", brand="Plum")
    chat.tms.add("B2", brand="Snitch")
    chat.service.only_brand = "Plum"
    assert chat.service.poll_ndrs("k") == 1
    with chat.service.db.session() as s:
        assert sorted(c.order["brand"] for c in s.query(Conversation)) == ["Plum", "Snitch"]  # Snitch is the chat of this test


# -- the report ------------------------------------------------------------------------------------

def card(chat, **more):
    web = TestClient(create_app(Settings("http://tms", "sqlite://", False, 60, False, app_secret="s", ops_password="shared-password", **more),
                                service=chat.service))
    web.post("/api/ops/sign-in", json={"password": "shared-password"})
    return web.get("/api/ops/pilot").json()


def test_without_the_figure_from_before_nobody_claims_to_be_better(chat):
    assert (card(chat)["baseline_percent"], card(chat)["better_by"]) == (None, None)


def test_bookings_alone_are_no_result_yet(chat):
    chat.says("tomorrow evening", "yes")
    found = card(chat, pilot_baseline_percent="35")
    assert found["known_results"] == 0 and found["delivered_percent"] is None and found["better_by"] is None and found["cost_per_delivered"] is None


def test_with_a_verified_delivery_there_is_a_comparison(chat, monkeypatch):
    chat.says("tomorrow evening", "yes")
    set_time(monkeypatch, 2026, 12, 22, 19)
    chat.shipment["status"] = "DELIVERED"
    chat.service.check_outcomes()
    found = card(chat, pilot_baseline_percent="35")
    assert found["delivered_percent"] == 100 and found["better_by"] == 65 and found["median_hours_to_delivery"] == 33


def test_the_demo_login_can_neither_stop_the_agent_nor_report_in_the_pilot(chat):
    config = Settings("http://tms", "sqlite://", False, 60, False, app_secret="s", ops_password="ndr-desk-demo")
    web = TestClient(create_app(config, service=chat.service))
    web.post("/api/ops/sign-in", json={"password": "ndr-desk-demo"})
    assert web.post("/api/ops/automation", json={"paused": True}).status_code == 403
    assert web.post(f"/api/ops/conversations/{chat.id}/incident", json={"kind": "privacy"}).status_code == 403
    assert web.get("/api/ops/me").json()["may_pause"] is False
