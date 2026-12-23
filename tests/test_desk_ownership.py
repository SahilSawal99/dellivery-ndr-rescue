"""Two people at one desk: who has a case, what they note, how urgent it is, how it ended, and what was given up."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app import dates
from app.db import AuditLog, Conversation, Event, Message, Note, TmsWrite, WebhookEvent
from app.desk import Desk, NotAllowed, Taken
from app.service import GIVE_UP, QUICK_TRIES, NotFound
from tests.test_conversations import Chat, set_time
from tests.test_desk_work import web


@pytest.fixture
def chat(tmp_path):
    return Chat(tmp_path)


@pytest.fixture
def desk(chat):
    return Desk(chat.service)


@pytest.fixture
def case(chat):
    chat.says("i want to talk to a person")
    return chat.id


def later(monkeypatch, **time):
    moment = dates.now() + timedelta(**time)
    monkeypatch.setattr(dates, "now", lambda: moment)


def audit(desk, action):
    return [(a["who"], a["detail"]) for a in desk.audit_log() if a["action"] == action]


# -- whose case it is ---------------------------------------------------------------------------

def test_of_two_at_the_same_moment_one_gets_it_and_the_other_hears_who(chat, desk, case):
    def take(name):
        try:
            return desk.take_over(case, name) or name
        except Taken as exc:
            return exc.owner
    with ThreadPoolExecutor(2) as pool:
        said = set(pool.map(take, ("anil", "ritu")))
    assert said == {desk.conversation(case)["assigned_to"]} and len(audit(desk, "DESK_TOOK_OVER")) == 1


def test_a_case_is_taken_from_a_colleague_only_on_purpose(chat, desk, case):
    anil, ritu = web(chat, "anil", "long-password-1"), web(chat, "ritu", "long-password-2")
    path = f"/api/ops/conversations/{case}/take-over"
    assert anil.post(path).json()["assigned_to"] == "anil"
    refused = ritu.post(path)
    assert refused.status_code == 409 and refused.json() == {"detail": "anil has this conversation.", "owner": "anil"}
    assert ritu.post(path, json={"take_from": "somebody"}).status_code == 409  # it changed hands meanwhile
    assert ritu.post(path, json={"take_from": "anil"}).json()["assigned_to"] == "ritu"
    assert audit(desk, "DESK_TOOK_OVER") == [("ritu", "from anil"), ("anil", "")]
    assert anil.post(path).json()["owner"] == "ritu"


def test_only_its_owner_works_on_a_case(chat, desk, case):
    desk.take_over(case, "anil")
    before = len(chat.agent_texts)
    for step in (lambda: desk.send(case, "hello", by="ritu"), lambda: desk.act(case, "rto", by="ritu"),
                 lambda: desk.hand_back(case, "ritu"), lambda: desk.resolve(case, "ritu")):
        with pytest.raises(Taken, match="anil has"):
            step()
    assert len(chat.agent_texts) == before and chat.status == "human" and desk.conversation(case)["done"] == []


def test_somebody_who_was_given_a_case_is_asked_for_too(chat, desk, case):
    desk.assign(case, "anil", ["anil", "ritu"], "ritu")
    with pytest.raises(Taken):
        desk.take_over(case, "ritu")
    desk.take_over(case, "anil")
    desk.hand_back(case, "anil")
    assert desk.conversation(case)["assigned_to"] == ""


def test_the_agent_is_silent_while_a_person_has_it_and_goes_on_after(chat, desk, case):
    desk.take_over(case, "anil")
    assert chat.says("tomorrow evening", "yes") == "" and chat.booked is None
    desk.hand_back(case, "anil")
    chat.says("tomorrow evening")
    assert chat.booked is None  # the yes from before is not used
    chat.says("yes")
    assert chat.booked and chat.count("REATTEMPT_SCHEDULED") == 1


# -- how urgent -------------------------------------------------------------------------------

def test_who_waits_for_a_person_comes_first(chat, desk, monkeypatch):
    silent, _ = chat.service.start(chat.tms.add("B1"), "k")
    asks, _ = chat.service.start(chat.tms.add("C1"), "k")
    with chat.service.db.session() as s:
        chat.service.to_desk(s, s.get(Conversation, silent), "no reply after one reminder")
    set_time(monkeypatch, 2026, 12, 21, 10, 5)
    chat.service.receive(asks, "i want to talk to a person")
    order = lambda: [c["id"] for c in desk.conversations()["conversations"][:2]]
    assert order() == [asks, silent]
    desk.set_priority(asks, "normal", "ritu")
    assert order() == [silent, asks]  # the longest waiting
    desk.set_priority(silent, "high", "ritu")
    assert order() == [silent, asks] and audit(desk, "PRIORITY_CHANGED") == [("ritu", "high"), ("ritu", "normal")]
    with pytest.raises(NotAllowed):
        desk.set_priority(asks, "highest")


# -- notes --------------------------------------------------------------------------------------

def test_a_note_is_for_colleagues_only(chat, desk, case):
    anil, vera = web(chat, "anil", "long-password-1"), web(chat, "vera", "long-password-0")
    path = f"/api/ops/conversations/{case}/notes"
    assert vera.post(path, json={"text": "x"}).status_code == 403
    assert [(n["who"], n["text"]) for n in anil.post(path, json={"text": " calls back at six "}).json()["notes"]] == [("anil", "calls back at six")]
    assert "calls back" not in anil.get("/api/chat", headers=chat.link).text
    assert audit(desk, "NOTE_ADDED") == [("anil", "")]  # who and when, not what
    chat.service.forget(case)
    with chat.service.db.session() as s:
        assert not s.scalars(select(Note)).all()


# -- how it ended ---------------------------------------------------------------------------------

def test_how_a_case_ended_is_counted(chat, desk, case):
    anil = web(chat, "anil", "long-password-1")
    anil.post(f"/api/ops/conversations/{case}/take-over")
    path = f"/api/ops/conversations/{case}/resolve"
    assert anil.post(path, json={"resolution": "magic"}).status_code == 422
    assert anil.post(path, json={"resolution": "brand_takes_over"}).json()["resolution"] == "brand_takes_over"
    figures = desk.metrics()["desk"]
    assert (figures["resolutions"], figures["open"]) == ({"brand_takes_over": 1}, 0)
    assert audit(desk, "DESK_RESOLVED") == [("anil", "brand takes over")]
    chat.says("i want to talk to a person")
    assert desk.conversation(case)["resolution"] == "" and desk.metrics()["desk"]["open"] == 1  # it came back


def test_without_a_word_the_tms_says_how_it_ended(chat, desk, case):
    desk.take_over(case)
    desk.act(case, "rto")
    desk.resolve(case)
    assert desk.conversation(case)["resolution"] == "returned"


# -- a write that never gets an answer ---------------------------------------------------------------

def unanswered(chat):
    chat.says("tomorrow evening")
    chat.tms.faults = ["lost"] + ["500"] * 100_000
    chat.says("yes")


def the_write(chat):
    with chat.service.db.session() as s:
        return s.scalars(select(TmsWrite).order_by(TmsWrite.id.desc())).first()


def give_up(chat, monkeypatch):
    for _ in range(QUICK_TRIES):
        chat.service.finish_pending_writes()
    later(monkeypatch, hours=GIVE_UP.total_seconds() / 3600 + 1)
    chat.service.finish_pending_writes()


def test_after_the_first_tries_it_is_asked_less_often(chat, monkeypatch):
    unanswered(chat)
    for _ in range(QUICK_TRIES + 5):
        chat.service.finish_pending_writes()
    assert the_write(chat).attempts == QUICK_TRIES
    later(monkeypatch, minutes=11)
    chat.service.finish_pending_writes()
    assert the_write(chat).attempts == QUICK_TRIES + 1 and the_write(chat).status == "pending"


def test_after_a_day_a_person_decides(chat, desk, monkeypatch):
    unanswered(chat)
    give_up(chat, monkeypatch)
    row = the_write(chat)
    assert (row.status, chat.status, desk.conversation(chat.id)["desk_reason"]) == ("dead", "needs_desk", "tms_down")
    assert any("given up" in text for text in desk.system()["alerts"]) and desk.system()["writes"]["given_up"] == 1
    tried = len(chat.tms.requests)
    chat.service.finish_pending_writes()
    assert len(chat.tms.requests) == tried  # nobody asks any more
    [listed] = desk.given_up()["writes"]
    assert (listed["what"], listed["awb"]) == ("reattempt", chat.awb)

    chat.tms.faults = []
    desk.decide("writes", listed["id"], again=True, by="ritu")
    chat.service.finish_pending_writes()
    after = the_write(chat)
    assert (after.status, after.idempotency_key) == ("ok", row.idempotency_key) and chat.count("REATTEMPT_SCHEDULED") == 1
    assert desk.given_up()["writes"] == [] and audit(desk, "TRIED_AGAIN") == [("ritu", "reattempt")]
    with pytest.raises(NotFound):
        desk.decide("writes", listed["id"], again=True)


def test_the_same_wish_after_giving_up_uses_the_old_key(chat, monkeypatch):
    """The first try did arrive; only its answer was lost. A second key would book it twice."""
    chat.says("day after tomorrow evening")
    chat.tms.faults = ["lost"] + ["500"] * 100_000
    chat.says("yes")
    give_up(chat, monkeypatch)
    key = the_write(chat).idempotency_key
    chat.tms.faults = []
    chat.says("tomorrow evening", "yes")  # the same day, now that a day has passed
    assert (the_write(chat).status, the_write(chat).idempotency_key) == ("ok", key) and chat.count("REATTEMPT_SCHEDULED") == 1


def test_it_can_be_set_aside(chat, desk, monkeypatch):
    unanswered(chat)
    give_up(chat, monkeypatch)
    desk.decide("writes", desk.given_up()["writes"][0]["id"], again=False, by="ritu")
    assert the_write(chat).status == "replaced" and audit(desk, "SET_ASIDE") == [("ritu", "reattempt")]


def test_a_broken_key_is_no_refusal(chat):
    chat.says("tomorrow evening")
    route = chat.tms._route
    chat.tms._route = lambda _: (401, {"error": {"code": "UNAUTHORIZED"}})
    chat.says("yes")
    assert the_write(chat).status == "pending"
    chat.tms._route = route
    chat.service.finish_pending_writes()
    assert the_write(chat).status == "ok" and chat.booked


def test_one_broken_conversation_does_not_stop_the_others(chat, monkeypatch):
    other, _ = chat.service.start(chat.tms.add("B1"), "k")
    for each in (chat.id, other):
        chat.tms.faults = []
        chat.service.receive(each, "tomorrow evening")
        chat.tms.faults = ["500"] * 7
        chat.service.receive(each, "yes")
    chat.tms.faults = []
    send = chat.service._send
    monkeypatch.setattr(chat.service, "_send", lambda c, row: 1 / 0 if c.id == chat.id else send(c, row))
    assert chat.service.finish_pending_writes() == 1 and chat.tms.shipments["B1"]["next_attempt"]


def test_a_failed_webhook_can_be_tried_again(chat, desk):
    chat.tms.add("B1")
    with chat.service.db.session() as s:
        s.add(WebhookEvent(id="w1", kind="ndr.created", awb="B1", status="failed", attempts=5, problem="KeyError",
                           received_at=chat.service._now() - timedelta(minutes=1), done_at=None))
    assert [n["id"] for n in desk.given_up()["webhooks"]] == ["w1"]
    desk.decide("webhooks", "w1", again=True, by="ritu")
    chat.service.work_on_news("k")
    with chat.service.db.session() as s:
        assert s.get(WebhookEvent, "w1").status == "done" and s.scalars(select(Conversation).where(Conversation.awb == "B1")).one()


def test_the_list_is_for_people_who_may_act(chat):
    vera = web(chat, "vera", "long-password-0")
    assert vera.get("/api/ops/given-up").json() == {"writes": [], "webhooks": []}
    assert vera.post("/api/ops/given-up/writes/1/again").status_code == 403
    for item in ("999", "x", "9" * 30):
        assert web(chat, "anil", "long-password-1").post(f"/api/ops/given-up/writes/{item}/again").status_code == 404


def test_a_growing_queue_is_an_alarm(chat, desk):
    with chat.service.db.session() as s:
        s.add(WebhookEvent(id="w1", kind="ndr.created", awb="B1", status="new", attempts=0, problem="",
                           received_at=chat.service._now() - timedelta(minutes=11), done_at=None))
        s.add(Message(conversation_id=chat.id, sender="agent", text="x", at=chat.service._now() - timedelta(minutes=11), delivery="new"))
    said = desk.system()["alerts"]
    assert "Webhooks that have waited too long: 1" in said and "WhatsApp messages to customers that have waited too long: 1" in said
    assert not any("from customers" in text for text in said)


# -- figures ---------------------------------------------------------------------------------------

def test_the_figures_are_counted_from_what_is_stored(chat, desk):
    chat.says("tomorrow evening", "yes")
    asks, _ = chat.service.start(chat.tms.add("B1"), "k")
    chat.service.receive(asks, "i want to talk to a person")
    returned, _ = chat.service.start(chat.tms.add("C1"), "k")
    for text in ("i never ordered this", "yes"):
        chat.service.receive(returned, text)
    chat.service.start(chat.tms.add("D1"), "k")
    with chat.service.db.session() as s:
        s.execute(update(Conversation).where(Conversation.id == asks).values(ai_cost_usd=0.0004))
    m = Desk(chat.service).metrics()  # as after a restart
    assert (m["received"], m["contacted"], m["replied_percent"]) == (4, 4, 75.0)
    assert (m["agent_resolved"], m["agent_resolved_percent"], m["handed_to_desk_percent"], m["returned_percent"]) == (2, 50.0, 25.0, 25.0)
    assert (m["reattempts_booked"], m["delivered"], m["cost_per_delivered"]) == (1, 0, None)  # a booking is no delivery
    assert m["ai_cost_usd"] == {"total": 0.0004, "per_conversation": 0.0001} and m["tms_writes"]["ok"] == 2
    assert m["average_minutes_to_resolve"] is not None and set(m["basis"]) == {"rescued", "delivered", "returned", "cost", "ai_cost_usd"}
    with chat.service.db.session() as s:
        assert s.scalars(select(AuditLog)).all() == [] and s.scalars(select(Event)).first()


def test_a_case_goes_only_to_somebody_who_can_work_on_it(chat, case):
    anil = web(chat, "anil", "long-password-1")
    assert anil.get("/api/ops/me").json()["workers"] == ["anil", "ritu", "shared login"]
    assert anil.post(f"/api/ops/conversations/{case}/assign", json={"to": "vera"}).status_code == 409  # she only reads
