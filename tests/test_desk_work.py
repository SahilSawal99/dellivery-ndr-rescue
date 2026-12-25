"""The desk's work: whose case it is, how long it waits, who may do what, what is written down, and which brands we have."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import Settings
from app.db import Conversation
from app.desk import Desk, NotAllowed
from app.escalation import reason_of
from app.main import DEMO_PASSWORD, create_app
from app.service import NotFound
from tests.test_conversations import Chat, set_time

USERS = "vera:viewer=long-password-0,anil:agent=long-password-1,ritu=long-password-2"


@pytest.fixture
def chat(tmp_path):
    return Chat(tmp_path)


@pytest.fixture
def desk(chat):
    return Desk(chat.service, sla_minutes=60)


def web(chat, name="", password="shared-password", over="http", **settings):
    config = Settings("http://tms", "sqlite://", False, 60, False, tms_api_key="k", app_secret="s",
                      **{"ops_password": "shared-password", "ops_users": USERS, **settings})
    client = TestClient(create_app(config, service=chat.service), base_url=f"{over}://testserver")
    assert client.post("/api/ops/sign-in", json={"name": name, "password": password}).status_code == 200
    return client


def case(chat):
    return Desk(chat.service).conversation(chat.id)


# -- how long a case waits ----------------------------------------------------------------

def test_the_clock_runs_from_the_desk_to_a_person(chat, desk, monkeypatch):
    chat.says("i want to talk to a person")
    c = case(chat)
    assert (c["status"], c["desk_reason"], c["due_at"]) == ("needs_desk", "wants_person", "2026-12-21T05:30:00+00:00")
    assert desk.metrics()["desk"]["late_now"] == 0 and desk.conversations(only="late")["total"] == 0
    set_time(monkeypatch, 2026, 12, 21, 11, 30)
    assert desk.metrics()["desk"]["late_now"] == 1 and desk.conversations(only="late")["total"] == 1
    desk.take_over(chat.id, "anil")
    figures = desk.metrics()["desk"]
    assert (figures["late_now"], figures["on_time_percent"], figures["median_wait_minutes"]) == (0, 0.0, 90.0)
    assert figures["reasons"] == {"wants_person": 1} and case(chat)["due_at"] is None


def test_an_answer_in_time_counts_as_one(chat, desk, monkeypatch):
    chat.says("i want to talk to a person")
    set_time(monkeypatch, 2026, 12, 21, 10, 20)
    desk.take_over(chat.id)
    assert desk.metrics()["desk"]["on_time_percent"] == 100.0


def test_a_case_that_solves_itself_is_not_late(chat, desk, monkeypatch):
    chat.says("i want to talk to a person", "tomorrow evening", "yes")
    set_time(monkeypatch, 2026, 12, 21, 15)
    assert chat.status == "resolved" and desk.metrics()["desk"]["cases"] == 0


@pytest.mark.parametrize("note, code", [
    ("not understood three times", "not_understood"), ("Return: this brand wants a person to do it", "brand_setting"),
    ("asked: exchange", "question"), ("asks for a language that we do not write", "language"),
    ("the TMS refused it: BAD_SLOT", "tms_refused"), ("the TMS did not answer, trying again", "tms_down"),
    ("the TMS gave no payment link", "no_link"),
    ("no reply after one reminder", "no_reply"),
    ("went quiet halfway", "went_quiet"), ("wrote after the booked time", "after_booking"), ("wants a call before the delivery", "after_booking"),
    ("wants it given to nobody else", "after_booking"), ("wants change at the door", "after_booking"),
    ("wants it left with somebody", "after_booking"), ("complains about the courier, who kept money", "complaint"),
    ("says it is already paid", "claim"), ("?", "other")])
def test_every_note_has_a_reason(note, code):
    assert reason_of(note) == code


# -- whose case it is ------------------------------------------------------------------------

def test_a_case_can_be_given_to_somebody(chat, desk):
    chat.says("i want to talk to a person")
    client = web(chat, "anil", "long-password-1")
    assert client.get("/api/ops/me").json()["people"] == ["anil", "ritu", "vera", "shared login"]
    given = client.post(f"/api/ops/conversations/{chat.id}/assign", json={"to": "ritu"}).json()
    assert given["assigned_to"] == "ritu" and given["due_at"]  # the clock goes on until ritu takes it
    assert given["timeline"][-1]["detail"] == "to ritu by anil"
    assert client.get("/api/ops/conversations?only=mine").json()["total"] == 0
    assert web(chat, "ritu", "long-password-2").get("/api/ops/conversations?only=mine").json()["total"] == 1
    assert client.post(f"/api/ops/conversations/{chat.id}/assign", json={"to": "nobody we know"}).status_code == 409


def test_who_takes_a_case_has_it_until_they_hand_it_back(chat, desk):
    desk.take_over(chat.id, "anil")
    assert case(chat)["assigned_to"] == "anil"
    desk.hand_back(chat.id, "anil")
    assert case(chat)["assigned_to"] == ""
    with pytest.raises(NotAllowed):
        desk.assign(chat.id, "anil", ["anil"])  # the agent has it


# -- who may do what ---------------------------------------------------------------------------

BRAND = {"name": "Snitch", "tone": "formal", "languages": ["en"], "actions": []}


@pytest.mark.parametrize("name, password, codes", [
    ("vera", "long-password-0", [200, 403, 403, 403, 403]), ("anil", "long-password-1", [200, 200, 403, 403, 403]),
    ("ritu", "long-password-2", [200, 200, 200, 200, 200]), ("", "shared-password", [200, 200, 200, 200, 200])])
def test_each_role_may_do_its_part(chat, name, password, codes):
    client, base = web(chat, name, password), f"/api/ops/conversations/{chat.id}"
    assert [client.get(base).status_code, client.post(f"{base}/take-over").status_code, client.post("/api/ops/brands", json=BRAND).status_code,
            client.get("/api/ops/audit").status_code, client.post(f"{base}/delete-personal-data").status_code] == codes


def test_the_public_demo_login_deletes_nothing(chat):
    client = web(chat, "", DEMO_PASSWORD, ops_password=DEMO_PASSWORD)
    assert client.get("/api/ops/me").json()["may_delete"] is False
    assert client.post(f"/api/ops/conversations/{chat.id}/delete-personal-data").status_code == 403 and not case(chat)["forgotten"]


def test_a_role_nobody_knows_stops_the_server(chat):
    with pytest.raises(ValueError, match="roles viewer, agent, admin"):
        web(chat, ops_users="anil:boss=long-password-1")


# -- what is written down --------------------------------------------------------------------------

def test_the_audit_log_says_who_did_what_and_nothing_about_the_customer(chat, desk):
    client, base = web(chat, "ritu", "long-password-2"), f"/api/ops/conversations/{chat.id}"
    client.post("/api/ops/sign-in", json={"name": "ritu", "password": "a wrong one"})
    client.post(f"{base}/take-over")
    client.post(f"{base}/messages", json={"text": "Hello Test, your flat is 302?"})
    client.post(f"{base}/actions", json={"action": "reattempt", "date": "2026-12-22", "slot": "evening"})
    client.post("/api/ops/brands", json=BRAND)
    entries = client.get("/api/ops/audit").json()["entries"]
    assert [(e["who"], e["action"], e["target"], e["detail"]) for e in entries] == [
        ("ritu", "BRAND_CHANGED", "Snitch", "tone, languages, what the agent may do"), ("ritu", "REATTEMPT_ASKED", chat.awb, "2026-12-22 evening"),
        ("ritu", "MESSAGE_SENT", chat.awb, ""), ("ritu", "DESK_TOOK_OVER", chat.awb, ""), ("ritu", "SIGN_IN_FAILED", "", ""),
        ("ritu", "SIGNED_IN", "", "")]
    older = client.get(f"/api/ops/audit?before={entries[1]['id']}").json()["entries"]
    assert older == entries[2:]


def test_what_failed_is_not_written_down_as_done(chat, desk):
    with pytest.raises(NotFound):
        desk.set_brand("Nobody", "formal", ["en"], [])
    with pytest.raises(NotAllowed):
        desk.send(chat.id, "hello")  # not taken over
    assert desk.audit_log() == []


# -- one customer's data --------------------------------------------------------------------------

def test_a_customer_can_be_forgotten_at_once(chat, desk):
    chat.says("tomorrow evening", "yes")
    before = desk.metrics()
    desk.forget(chat.id, "ritu")
    after = desk.metrics()
    c = case(chat)
    assert c["forgotten"] and c["name"] == "" and {m["text"] for m in c["messages"]} == {"[deleted]"}
    assert (after["rescued"], after["outcomes"]) == (before["rescued"], before["outcomes"])
    assert desk.audit_log()[0]["action"] == "PERSONAL_DATA_DELETED"
    with pytest.raises(NotFound):
        desk.forget(chat.id)


def test_not_while_the_tms_has_not_answered(chat, desk):
    chat.says("tomorrow evening")
    chat.tms.faults = ["lost"] * 7
    chat.says("yes")
    with pytest.raises(NotAllowed):
        desk.forget(chat.id)


# -- adding and removing brands ------------------------------------------------------------------------

def names(desk, active=True):
    return [b["name"] for b in desk.brands()["brands"] if b["active"] is active]


def test_a_brand_can_be_added_set_up_and_deleted(desk):
    assert desk.add_brand("  Mokobara   Bags ", "ritu") == "Mokobara Bags"
    desk.set_brand("Mokobara Bags", "formal", ["en"], [])
    assert names(desk) == ["Mokobara Bags", "Snitch"]
    desk.remove_brand("Mokobara Bags")
    assert names(desk) == ["Snitch"] and names(desk, False) == []  # it had no customers, so nothing is left of it


@pytest.mark.parametrize("name", ["snitch", "", "   ", "<b>x</b>", "x" * 61, "a\nb<", "=1+1"])
def test_a_bad_or_known_name_is_refused(desk, name):
    with pytest.raises(NotAllowed):
        desk.add_brand(name)


def test_a_removed_brand_contacts_nobody_new(chat, desk):
    desk.set_brand("Snitch", "formal", ["en"], [])
    desk.remove_brand("Snitch", "ritu")
    assert names(desk) == [] and names(desk, False) == ["Snitch"]
    chat.tms.add("B1")
    chat.tms.add("B2", brand="Wakefit")
    chat.service.poll_ndrs("k")
    with chat.service.db.session() as s:
        assert set(s.scalars(select(Conversation.awb))) == {chat.awb, "B2"}
    chat.says("tomorrow evening", "yes")
    assert chat.booked  # the open conversation goes on
    desk.add_brand("SNITCH", "ritu")  # back, with its old settings
    assert next(b for b in desk.brands()["brands"] if b["name"] == "Snitch")["tone"] == "formal"
    chat.service.poll_ndrs("k")
    with chat.service.db.session() as s:
        assert "B1" in set(s.scalars(select(Conversation.awb)))
    assert [e["action"] for e in desk.audit_log()][:2] == ["BRAND_ADDED", "BRAND_REMOVED"]


def test_a_test_customer_can_be_of_any_brand_on_the_list(chat, desk):
    desk.add_brand("Mokobara")
    client = web(chat)
    made = client.post("/api/ops/test-shipments", json={"reason": "COD_NOT_READY", "language": "en", "brand": "Mokobara"}).json()
    assert client.get(f"/api/ops/conversations/{made['id']}").json()["brand"] == "Mokobara"
    assert client.post("/api/ops/test-shipments", json={"reason": "COD_NOT_READY", "language": "en", "brand": "Nobody"}).status_code == 409


def test_a_delivery_counts_only_when_the_tms_says_so(chat, desk, monkeypatch):
    chat.says("tomorrow evening", "yes")
    m = desk.metrics()
    assert (m["rescued"], m["outcomes"]["booked"], m["delivered"], m["cost_per_delivered"]) == (1, 1, 0, None)
    set_time(monkeypatch, 2026, 12, 22, 19)
    chat.shipment["status"] = "DELIVERED"
    chat.service.check_outcomes()
    m = desk.metrics()
    assert (m["outcomes"]["booked"], m["delivered"], m["delivered_percent"]) == (0, 1, 100.0) and m["cost_per_delivered"]
    assert desk.dashboard()["groups"]["brand"][0]["delivered"] == 1


def test_old_audit_entries_go_after_a_year(chat, desk, monkeypatch):
    desk.take_over(chat.id)
    set_time(monkeypatch, 2027, 12, 20, 10)
    chat.service.forget_old(90)
    assert len(desk.audit_log()) == 1
    set_time(monkeypatch, 2027, 12, 22, 10)
    chat.service.forget_old(90)
    assert desk.audit_log() == []
