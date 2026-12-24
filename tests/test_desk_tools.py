"""What the desk can do for a customer beyond booking, how fast we reach people, and who is told when something breaks."""
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select, update

from app import dates
from app.brands import STANDARD
from app.db import AuditLog, Conversation, Message
from app.desk import Desk, NotAllowed
from app.monitor import to_chat
from app.replies import LANGUAGES
from app.sample import Samples
from app.service import SAMPLE
from tests.test_conversations import Chat
from tests.test_desk_work import case, web

HOME = {"line1": "12 Park Street", "landmark": "City Mall", "pincode": "560001"}


@pytest.fixture
def chat(tmp_path):
    return Chat(tmp_path)


@pytest.fixture
def desk(chat):
    return Desk(chat.service, sla_minutes=60)


def last(chat):
    return case(chat)["messages"][-1]["text"]


def alerts(desk):
    with desk.db.session() as s:
        return [(a.who, a.action, a.detail) for a in s.scalars(select(AuditLog).where(AuditLog.action.like("ALERT%")).order_by(AuditLog.id))]


# -- correcting an address ---------------------------------------------------------------------

def test_the_desk_corrects_an_address_and_the_customer_is_told(chat, desk):
    desk.take_over(chat.id, "ritu")
    desk.act(chat.id, "address", by="ritu", address=HOME)
    assert chat.count("ADDRESS_UPDATED") == 1
    assert {key: chat.shipment["address"][key] for key in HOME} == HOME and chat.shipment["address"]["city"]
    assert "address" in case(chat)["done"] and HOME["line1"] in case(chat)["new_address"]
    assert "address is updated" in last(chat)
    with desk.db.session() as s:
        assert s.get(Conversation, chat.id).resolved_at is None  # a new address alone does not bring the parcel
        logged = s.scalars(select(AuditLog)).all()
    assert "ADDRESS_ASKED" in {a.action for a in logged}
    assert not any("Park Street" in a.detail for a in logged)


@pytest.mark.parametrize("change", [{"pincode": "12345"}, {"pincode": "012345"}, {"pincode": ""}, {"line1": ""}, {"line1": "12"}, {"line1": None}])
def test_an_address_that_cannot_be_right_is_not_sent(chat, desk, change):
    desk.take_over(chat.id)
    with pytest.raises(NotAllowed, match="pincode of 6 digits"):
        desk.act(chat.id, "address", address=HOME | change)
    assert chat.count("ADDRESS_UPDATED") == 0


def test_not_where_the_courier_does_not_go(chat, desk):
    desk.take_over(chat.id)
    with pytest.raises(NotAllowed, match="does not deliver to 999999"):
        desk.act(chat.id, "address", address=HOME | {"pincode": "999999"})
    assert chat.count("ADDRESS_UPDATED") == 0 and not case(chat)["pending_writes"]


def test_an_address_needs_the_case_first(chat, desk):
    with pytest.raises(NotAllowed, match="Take over"):
        desk.act(chat.id, "address", address=HOME)


# -- switching to online payment -----------------------------------------------------------------

def test_the_desk_switches_to_online_payment_once(chat, desk):
    desk.take_over(chat.id)
    desk.act(chat.id, "prepaid")
    assert "prepaid" in case(chat)["done"]
    with pytest.raises(NotAllowed, match="already pay online"):
        desk.act(chat.id, "prepaid")


def test_not_for_a_brand_that_does_not_offer_it(chat, desk):
    brand = case(chat)["brand"]
    desk.set_brand(brand, STANDARD.tone, list(LANGUAGES), [a for a in agent_actions(desk, brand) if a != "prepaid"])
    desk.take_over(chat.id)
    assert "prepaid" not in case(chat)["may"]
    with pytest.raises(NotAllowed, match="does not offer online payment"):
        desk.act(chat.id, "prepaid")


def agent_actions(desk, brand):
    return next(b["actions"] for b in desk.brands()["brands"] if b["name"] == brand)


def test_nothing_more_once_the_order_goes_back(chat, desk):
    desk.take_over(chat.id)
    desk.act(chat.id, "rto")
    for action, more in (("address", {"address": HOME}), ("prepaid", {})):
        with pytest.raises(NotAllowed, match="already going back"):
            desk.act(chat.id, action, **more)


def test_both_over_the_web_and_only_by_who_may(chat):
    path = f"/api/ops/conversations/{chat.id}/actions"
    agent_, viewer = web(chat, "anil", "long-password-1"), web(chat, "vera", "long-password-0")
    assert agent_.post(f"/api/ops/conversations/{chat.id}/take-over").status_code == 200
    assert viewer.post(path, json={"action": "address", "address": HOME}).status_code == 403
    assert agent_.post(path, json={"action": "address"}).status_code in (409, 422)
    assert agent_.post(path, json={"action": "address", "address": HOME}).status_code == 200
    assert agent_.post(path, json={"action": "prepaid"}).status_code == 200
    assert {"address", "prepaid"} <= set(case(chat)["done"])


# -- how fast customers hear from us -----------------------------------------------------------------

def failed_before(desk, chat, minutes):
    with desk.db.session() as s:
        c, first = s.get(Conversation, chat.id), s.scalar(select(Message).where(Message.conversation_id == chat.id).order_by(Message.id))
        c.failed_at = first.at - timedelta(minutes=minutes)
        c.created_at = c.failed_at


@pytest.mark.parametrize("minutes, percent", [(4, 100.0), (30, 100.0), (31, 0.0)])
def test_the_30_minutes_are_measured_from_the_door(chat, desk, minutes, percent):
    failed_before(desk, chat, minutes)
    assert desk.metrics()["speed"] == {"counted": 1, "within": 30, "median_minutes": float(minutes), "in_time_percent": percent}


def test_what_failed_before_we_were_switched_on_does_not_count(chat, desk):
    with desk.db.session() as s:
        c = s.get(Conversation, chat.id)
        c.failed_at = c.created_at - timedelta(days=2)
    assert desk.metrics()["speed"] == {"counted": 0, "within": 30, "median_minutes": None, "in_time_percent": None}


def test_the_sample_shows_both(chat, desk):
    Samples(chat.service.db, chat.service.vault).refresh()
    speed = desk.metrics(SAMPLE)["speed"]
    with desk.db.session() as s:  # as an older version wrote them
        s.execute(update(Conversation).where(Conversation.source == SAMPLE).values(failed_at=None))
    assert desk.metrics(SAMPLE)["speed"]["counted"] == 0
    assert Samples(chat.service.db, chat.service.vault).refresh()[0] > 50 and desk.metrics(SAMPLE)["speed"] == speed
    assert Samples(chat.service.db, chat.service.vault).refresh() == (0, 0)
    assert speed["counted"] > 50 and 80 < speed["in_time_percent"] < 100 and speed["median_minutes"] < 5


# -- the list -----------------------------------------------------------------------------------------

def test_the_list_can_be_longer_or_shorter(chat):
    client = web(chat)
    for n in range(4):
        chat.service.start(chat.tms.add(f"B{n}"), "k")
    short = client.get("/api/ops/conversations?limit=2").json()
    assert (len(short["conversations"]), short["total"]) == (2, 5)
    assert len(client.get("/api/ops/conversations?limit=1000").json()["conversations"]) == 5
    assert [client.get(f"/api/ops/conversations?limit={n}").status_code for n in (0, 1001, "x")] == [422] * 3


# -- alerts --------------------------------------------------------------------------------------------

def test_an_alert_is_told_once_and_once_more_when_it_is_over(chat, desk, monkeypatch):
    told, now = [], {"alerts": []}
    monkeypatch.setattr(desk, "system", lambda: now)
    desk.watch(told.append)
    now["alerts"] = ["3 customers have waited too long for a person"]
    desk.watch(told.append)
    now["alerts"] = ["4 customers have waited too long for a person"]
    desk.watch(told.append)
    Desk(chat.service).watch(told.append)  # after a restart, with nothing wrong
    desk.watch(told.append)
    assert told == ["3 customers have waited too long for a person", "Over: customers have waited too long for a person",
                    "4 customers have waited too long for a person"]
    assert [a[:2] for a in alerts(desk)] == [("server", "ALERT"), ("server", "ALERT_OVER"), ("server", "ALERT")]


def test_an_alert_that_could_not_be_sent_is_sent_later(desk, monkeypatch):
    monkeypatch.setattr(desk, "system", lambda: {"alerts": ["The TMS fails often"]})

    def down(_):
        raise RuntimeError("no answer")
    with pytest.raises(RuntimeError):
        desk.watch(down)
    told = []
    desk.watch(told.append)
    assert told == ["The TMS fails often"] and len(alerts(desk)) == 1


def test_a_late_case_becomes_an_alert(chat, desk, monkeypatch):
    chat.says("i want to talk to a person")
    later = dates.now() + timedelta(minutes=61)
    monkeypatch.setattr(dates, "now", lambda: later)
    told = []
    desk.watch(told.append)
    assert told == ["1 customers have waited too long for a person"]


def test_the_team_chat_gets_plain_text_and_its_address_stays_secret():
    seen = []
    to_chat("https://chat.example/hook/secret", httpx.MockTransport(lambda r: seen.append(r.read()) or httpx.Response(200)))("The TMS fails often")
    assert seen == [b'{"text":"NDR desk: The TMS fails often"}']
    for answer in (httpx.Response(404), None):
        def reply(request, answer=answer):
            if answer is None:
                raise httpx.ConnectError("no route to chat.example/hook/secret")
            return answer
        with pytest.raises(RuntimeError) as failed:
            to_chat("https://chat.example/hook/secret", httpx.MockTransport(reply))("x")
        assert "secret" not in str(failed.value) and failed.value.__suppress_context__


# -- what cannot be read ----------------------------------------------------------------------------------

def test_a_voice_message_is_answered_and_the_third_goes_to_a_person(chat):
    for kind in ("audio", "image"):
        assert chat.service.receive(chat.id, "", kind) and chat.status == "waiting"
    chat.service.receive(chat.id, "", "audio")
    assert chat.status == "needs_desk"


def test_a_place_on_the_map_goes_to_a_person_at_once(chat):
    chat.service.receive(chat.id, "", "location")
    assert chat.status == "needs_desk"


def test_the_list_goes_on_page_by_page_without_a_gap_or_a_repeat(chat):
    for n in range(6):
        chat.tms.add(f"B{n}")
        chat.service.start(f"B{n}", "k")
    ritu = web(chat, "ritu", "long-password-2")
    pages = [ritu.get(f"/api/ops/conversations?limit=3&skip={skip}").json() for skip in (0, 3, 6, 9)]
    found = [c["awb"] for page in pages for c in page["conversations"]]
    assert sorted(found) == ["A1", *(f"B{n}" for n in range(6))] and {page["total"] for page in pages} == {7}
    assert ritu.get("/api/ops/conversations?skip=-1").status_code == 422
