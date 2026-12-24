"""
One booking is one booking, and nobody is told about one that does not exist. Each test is a way in
which that could go wrong: lost answers, two people at once, changes behind our back, restarts.
"""
import threading
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import bookings, dates
from app.config import Settings
from app.db import Conversation, TmsWrite
from app.desk import Desk, NotAllowed, Taken
from app.main import create_app
from app.tms import RateLimiter
from tests.test_conversations import ADDRESS, TUE, Chat, set_time

WED = "2026-12-23"
GONE = {"status": "NDR", "next_attempt": None}


@pytest.fixture
def chat(tmp_path):
    return Chat(tmp_path)


def book(chat, wish="tomorrow evening", faults=()):
    chat.says(wish)
    chat.tms.faults = list(faults)
    said = chat.says("yes")
    chat.tms.faults = []
    return said


def writes(chat):
    with chat.service.db.session() as s:
        return list(s.scalars(select(TmsWrite).order_by(TmsWrite.id)))


def states(chat):
    return [bookings.state_of(w) for w in writes(chat)]


def saved(chat):
    with chat.service.db.session() as s:
        return s.get(Conversation, chat.id)


def events(chat):
    return [e["event"] for e in chat.service.timeline(chat.awb)]


def customer_sees(chat):
    config = Settings("http://tms", "sqlite://", False, 60, False, app_secret="s")
    return TestClient(create_app(config, service=chat.service)).get("/api/chat", headers=chat.link).json()["booked"]


def news(chat):
    chat.service._look_up_outcome(chat.id, "webhook")


# -- the states ---------------------------------------------------------------------------------

def test_every_stored_status_has_exactly_one_state():
    of = lambda status, **more: bookings.state_of(TmsWrite(status=status, attempts=more.get("attempts", 0), tried_at=more.get("tried_at")))
    assert [of("pending"), of("pending", attempts=1), of("ok"), of("rejected"), of("expired"), of("dead"), of("replaced"), of("cancelled")] == [
        "REQUESTED", "PROCESSING", "CONFIRMED", "FAILED", "FAILED", "NEEDS_HUMAN", "REPLACED", "CANCELLED"]


def test_a_booking_is_processing_from_the_moment_it_is_sent(chat):
    seen = []
    real = chat.client.write

    def write(*args):
        seen.extend(states(chat))
        return real(*args)
    chat.client.write = write
    book(chat)
    assert seen == ["PROCESSING"] and states(chat) == ["CONFIRMED"]


def test_the_desk_sees_each_change_with_its_state_and_key(chat):
    book(chat, faults=["lost"] * 7)
    change, = Desk(chat.service).conversation(chat.id)["changes"]
    assert (change["what"], change["state"], change["wish"], change["tries"]) == ("reattempt", "PROCESSING", f"{TUE} evening", 1)
    assert change["key"] == writes(chat)[0].idempotency_key and "ReadTimeout" in change["problem"]


def test_a_confirmed_booking_is_never_called_a_delivery(chat):
    book(chat)
    figures = Desk(chat.service).metrics()
    assert (figures["rescued"], figures["delivered"]) == (1, 0) and "TMS_REATTEMPT_OK" in events(chat) and "PARCEL_DELIVERED" not in events(chat)


# -- the TMS is slow, wrong or silent --------------------------------------------------------------

def test_the_booking_succeeded_and_the_answer_was_lost(chat):
    said = book(chat, faults=["lost"] * 7)
    assert "not confirmed" in said and customer_sees(chat) is None and states(chat) == ["PROCESSING"]
    chat.service.finish_pending_writes()
    assert states(chat) == ["CONFIRMED"] and chat.count("REATTEMPT_SCHEDULED") == 1
    assert customer_sees(chat)["date"] == TUE and "booked" in chat.agent_texts[-1]


@pytest.mark.parametrize("faults", [["500"], ["429"], ["lost"], ["500", "429", "lost", "500"]])
def test_an_error_that_passes_is_one_booking(chat, faults):
    assert "booked" in book(chat, faults=faults) and chat.count("REATTEMPT_SCHEDULED") == 1 and states(chat) == ["CONFIRMED"]


def test_a_day_without_an_answer_needs_a_human_and_keeps_its_key(chat, monkeypatch):
    chat.says("wednesday evening")
    chat.tms.faults = ["500"] * 500
    chat.says("yes")
    for hour in range(15, 40):
        set_time(monkeypatch, 2026, 12, 21 + hour // 24, hour % 24)
        chat.service.finish_pending_writes()
    row, = writes(chat)
    assert bookings.state_of(row) == "NEEDS_HUMAN" and chat.status == "needs_desk" and customer_sees(chat) is None
    chat.tms.faults = []
    desk = Desk(chat.service)
    desk.decide("writes", str(row.id), again=True)
    chat.service.finish_pending_writes()
    assert states(chat) == ["CONFIRMED"] and writes(chat)[0].idempotency_key == row.idempotency_key and chat.count("REATTEMPT_SCHEDULED") == 1


# -- more than one at a time ------------------------------------------------------------------------

def together(*jobs):
    ready, found = threading.Barrier(len(jobs)), []

    def run(job):
        ready.wait()
        try:
            found.append(job() or "done")
        except (NotAllowed, Taken) as exc:
            found.append(type(exc).__name__)
    threads = [threading.Thread(target=run, args=(job,)) for job in jobs]
    [t.start() for t in threads]
    [t.join(30) for t in threads]
    return sorted(found)


def test_two_operators_book_the_same_parcel_at_once(chat):
    desk, day = Desk(chat.service), dates.today() + timedelta(days=1)
    assert together(lambda: desk.take_over(chat.id, "asha"), lambda: desk.take_over(chat.id, "ravi")) == ["Taken", "done"]
    owner = saved(chat).assigned_to
    other = {"asha": "ravi", "ravi": "asha"}[owner]
    assert together(lambda: desk.act(chat.id, "reattempt", day, "evening", owner), lambda: desk.act(chat.id, "reattempt", day, "morning", other)) == [
        "Taken", "done"]
    assert chat.booked == (TUE, "evening") and chat.count("REATTEMPT_SCHEDULED") == 1


def test_one_operator_clicks_twice(chat):
    desk, day = Desk(chat.service), dates.today() + timedelta(days=1)
    desk.take_over(chat.id, "asha")
    book_it = lambda: desk.act(chat.id, "reattempt", day, "evening", "asha")
    assert together(book_it, book_it, book_it) == ["NotAllowed", "NotAllowed", "done"] and chat.count("REATTEMPT_SCHEDULED") == 1


def test_the_customer_changes_their_mind_while_the_first_booking_is_unclear(chat):
    book(chat, faults=["lost"] * 7)
    chat.says("no, wednesday morning please")
    chat.says("yes")
    assert chat.booked == (WED, "morning") and states(chat) == ["REPLACED", "CONFIRMED"]
    chat.service.finish_pending_writes()  # the old wish must not come back
    assert chat.booked == (WED, "morning") and customer_sees(chat)["date"] == WED


def test_several_messages_while_one_is_worked_on(chat):
    chat.says("tomorrow evening")
    together(*[lambda text=text: chat.says(text) for text in ("yes", "yes", "haan", "ok")])
    assert chat.count("REATTEMPT_SCHEDULED") == 1 and states(chat) == ["CONFIRMED"]


def test_the_slot_closes_between_the_question_and_the_yes(chat, monkeypatch):
    said = chat.says("today evening")
    assert "correct" in said
    set_time(monkeypatch, 2026, 12, 21, 23)
    said = chat.says("yes")
    assert "Done" not in said and chat.booked is None and customer_sees(chat) is None


# -- changes behind our back -----------------------------------------------------------------------

def test_somebody_cancels_our_booking(chat):
    book(chat)
    chat.shipment.update(GONE)
    news(chat)
    c = saved(chat)
    assert customer_sees(chat) is None and c.outcome == "" and c.status == "needs_desk" and c.priority == "high" and c.resolved_at is None
    assert "BOOKING_CANCELLED" in events(chat) and states(chat) == ["CANCELLED"]
    assert Desk(chat.service).metrics()["rescued"] == 0


def test_somebody_moves_our_booking(chat):
    book(chat)
    chat.shipment["next_attempt"] = {"date": WED, "slot": "morning"}
    news(chat)
    c = saved(chat)
    assert customer_sees(chat)["date"] == WED and c.outcome == "booked" and c.status == "needs_desk" and c.desk_reason == "changed_elsewhere"
    line = next(e for e in chat.service.timeline(chat.awb) if e["event"] == "BOOKING_MOVED")
    assert line["detail"] == f"was {TUE} evening, now {WED} morning" and line["source"] == "webhook"


def test_somebody_returns_a_parcel_that_we_had_booked(chat):
    book(chat)
    chat.shipment.update(status="RTO_CONFIRMED", next_attempt=None)
    news(chat)
    c = saved(chat)
    assert customer_sees(chat) is None and c.outcome == "returned" and c.state["done"] == ["rto"] and "BOOKING_RETURNED" in events(chat)
    chat.says("tomorrow evening")
    chat.says("yes")
    assert chat.booked is None  # a returned parcel is not booked again by a chat


def test_the_same_news_twice_is_one_change(chat):
    book(chat)
    chat.shipment.update(GONE)
    news(chat)
    news(chat)
    assert events(chat).count("BOOKING_CANCELLED") == 1


def test_the_same_slot_again_after_a_cancellation_is_a_new_booking(chat):
    """The old key would only bring back the old yes, and the customer would wait for nobody."""
    book(chat)
    chat.shipment.update(GONE)
    news(chat)
    assert "booked" in book(chat) and chat.booked == (TUE, "evening") and states(chat) == ["CANCELLED", "CONFIRMED"]
    first, second = writes(chat)
    assert first.idempotency_key != second.idempotency_key


def test_a_cancellation_we_have_not_heard_of_yet_does_not_fake_a_booking(chat):
    book(chat)
    chat.shipment.update(GONE)
    with chat.service._lock(chat.id):
        results = chat.service._write(saved(chat), [("reattempt", {"date": TUE, "slot": "evening", "note": "again"})])
    assert results[0].outcome == "ok" and chat.booked == (TUE, "evening") and states(chat) == ["CANCELLED", "CONFIRMED"]


def test_a_cancellation_is_found_without_any_webhook(chat, monkeypatch):
    book(chat, wish="wednesday evening")
    chat.shipment.update(GONE)
    assert chat.service.check_outcomes() == 0  # just confirmed, so not asked again at once
    set_time(monkeypatch, 2026, 12, 21, 16, 30)
    assert chat.service.check_outcomes() == 1 and customer_sees(chat) is None


def test_a_slow_answer_from_before_our_new_booking_changes_nothing(chat, monkeypatch):
    book(chat)
    old = dict(chat.shipment, next_attempt={"date": TUE, "slot": "evening"})
    book(chat, wish="change it to wednesday morning")
    assert chat.booked == (WED, "morning")
    real, answers = chat.client.get_shipment, [old]
    monkeypatch.setattr(chat.client, "get_shipment", lambda awb: answers.pop() if answers else real(awb))
    news(chat)
    assert customer_sees(chat)["date"] == WED and "BOOKING_MOVED" not in events(chat)


def test_our_own_unclear_change_is_settled_before_anything_else_is_believed(chat):
    book(chat)
    chat.says("change it to wednesday morning")
    chat.tms.faults = ["lost"] * 7
    chat.says("yes")
    chat.tms.faults = []
    news(chat)  # the TMS already shows Wednesday, because of us
    assert "BOOKING_MOVED" not in events(chat)
    chat.service.finish_pending_writes()
    news(chat)
    assert customer_sees(chat)["date"] == WED and "BOOKING_MOVED" not in events(chat) and states(chat)[-1] == "CONFIRMED"


def test_a_colleague_who_has_the_case_keeps_it(chat):
    book(chat)
    Desk(chat.service).take_over(chat.id, "asha")
    chat.shipment.update(GONE)
    news(chat)
    c = saved(chat)
    assert (c.status, c.assigned_to) == ("human", "asha") and "BOOKING_CANCELLED" in events(chat)


def test_stop_said_to_the_courier_counts_for_us(chat):
    book(chat)
    chat.shipment["opted_out"] = True
    news(chat)
    assert chat.status == "opted_out" and chat.says("hello") == ""


def test_the_tms_is_silent_while_somebody_changed_it(chat):
    book(chat)
    chat.shipment.update(GONE)
    chat.tms.faults = ["500"] * 7
    with pytest.raises(Exception, match="attempts"):
        news(chat)
    chat.tms.faults = []
    assert customer_sees(chat)["date"] == TUE  # not known, so nothing is changed; the next look finds it


# -- restarts and copies ----------------------------------------------------------------------------

def test_the_server_restarts_in_the_middle_of_a_booking(chat, monkeypatch):
    chat.says("tomorrow evening")
    real = chat.service._send

    def dies_after_sending(c, row):
        chat.client.write(row.awb, row.action, row.payload, row.idempotency_key)
        raise SystemExit
    monkeypatch.setattr(chat.service, "_send", dies_after_sending)
    with pytest.raises(SystemExit):
        chat.says("yes")
    monkeypatch.setattr(chat.service, "_send", real)
    assert states(chat) == ["PROCESSING"] and chat.count("REATTEMPT_SCHEDULED") == 1
    chat.service.finish_pending_writes()
    assert states(chat) == ["CONFIRMED"] and chat.count("REATTEMPT_SCHEDULED") == 1


def test_every_step_of_a_booking_is_in_the_records(chat):
    desk = Desk(chat.service)
    desk.take_over(chat.id, "asha")
    desk.act(chat.id, "reattempt", dates.today() + timedelta(days=1), "evening", "asha")
    chat.shipment.update(GONE)
    news(chat)
    assert [e for e in events(chat) if "REATTEMPT" in e or "BOOKING" in e] == ["DESK_ASKED_FOR_REATTEMPT", "TMS_REATTEMPT_OK", "BOOKING_CANCELLED"]
    assert [(a["who"], a["action"]) for a in desk.audit_log()][::-1] == [("asha", "DESK_TOOK_OVER"), ("asha", "REATTEMPT_ASKED")]


# -- a parcel that is closed. The real TMS accepts a booking for one (evals/tms_contract.py) ---------

@pytest.mark.parametrize("status, now", [("RTO_CONFIRMED", "returned"), ("DELIVERED", "delivered")])
def test_a_parcel_that_was_closed_meanwhile_is_not_booked(chat, status, now):
    chat.says("tomorrow evening")
    chat.shipment["status"] = status
    said = chat.says("yes")
    assert "booked" not in said and "person" in said
    assert chat.booked is None and chat.count("REATTEMPT_SCHEDULED") == 0
    assert not [path for method, path in chat.tms.requests if method == "POST"], "nothing was sent"
    assert saved(chat).status == "needs_desk" and saved(chat).desk_reason == "changed_elsewhere" and saved(chat).outcome == now
    assert states(chat) == ["FAILED"] and "TMS_CHANGE_NOT_SENT" in events(chat)


def test_the_desk_cannot_book_it_either(chat):
    desk = Desk(chat.service)
    desk.take_over(chat.id)
    chat.shipment["status"] = "RTO_CONFIRMED"
    with pytest.raises(NotAllowed, match="returned already"):
        desk.act(chat.id, "reattempt", day=dates.bookable_days()[1], slot="evening")
    assert chat.count("REATTEMPT_SCHEDULED") == 0


def test_a_return_of_a_returned_parcel_is_simply_done(chat):
    chat.says("cancel the order")
    chat.shipment["status"] = "RTO_CONFIRMED"
    chat.says("yes")
    assert states(chat) == ["CONFIRMED"] and saved(chat).status == "resolved"


def test_a_tms_that_cannot_be_read_leaves_the_change_saved_and_unsent(chat):
    said = book(chat, faults=["500"] * 7)  # every try to look at the parcel
    assert "not confirmed yet" in said and chat.booked is None
    assert not [path for method, path in chat.tms.requests if method == "POST"]
    chat.service.finish_pending_writes()
    assert chat.count("REATTEMPT_SCHEDULED") == 1 and states(chat) == ["CONFIRMED"]


def test_a_parcel_closed_while_the_change_waited_is_not_booked_later(chat):
    book(chat, faults=["500"] * 7)
    chat.shipment["status"] = "RTO_CONFIRMED"
    chat.service.finish_pending_writes()
    assert chat.count("REATTEMPT_SCHEDULED") == 0 and states(chat) == ["FAILED"] and saved(chat).outcome == "returned"


# -- a key near its limit: 30 requests a minute. One look less there, and never one too few ------------

def busy(chat):
    """60 of 100 are used: busy, and still nobody has to wait."""
    chat.client._limiter = RateLimiter(100)
    for _ in range(60):
        chat.client._limiter.wait_time(chat.client._clock())


def later(chat, seconds):
    now = chat.client._clock
    chat.client._clock = lambda: now() + seconds


def requests(chat):
    names = {"A1": "look", "ndr": "ndr", "411021": "pincode"}
    return [names.get(last := path.split("/")[-1], last) for _, path in chat.tms.requests]


def test_a_quiet_key_looks_before_every_change(chat):
    book(chat)
    assert requests(chat) == ["ndr", "look", "look", "reattempt"]


def test_a_busy_key_does_not_look_twice_within_two_minutes(chat):
    busy(chat)
    assert "booked" in book(chat) and chat.booked == (TUE, "evening")
    assert requests(chat) == ["ndr", "look", "reattempt"]


def test_a_new_address_and_a_booking_on_a_busy_key(tmp_path):
    chat = Chat(tmp_path, "ADDRESS_ISSUE")
    busy(chat)
    chat.says(ADDRESS, "yes", "tomorrow evening", "yes")
    assert requests(chat) == ["ndr", "look", "pincode", "address", "reattempt"]
    assert chat.shipment["address"]["pincode"] == "411021" and chat.booked == (TUE, "evening")


@pytest.mark.parametrize("status", ["RTO_CONFIRMED", "DELIVERED"])
def test_a_busy_key_looks_again_when_the_last_look_is_old(chat, status):
    chat.says("tomorrow evening")
    later(chat, 121)
    busy(chat)
    chat.shipment["status"] = status
    assert "booked" not in chat.says("yes") and chat.booked is None
    assert requests(chat) == ["ndr", "look", "look"] and states(chat) == ["FAILED"]


def test_a_busy_key_looks_again_when_the_last_look_said_closed(chat):
    chat.says("tomorrow evening")
    chat.shipment["status"] = "RTO_CONFIRMED"
    chat.client.get_shipment(chat.awb)
    busy(chat)
    assert "booked" not in chat.says("yes") and chat.count("REATTEMPT_SCHEDULED") == 0


def test_a_parcel_that_we_send_back_ourselves_is_not_booked_on_a_busy_key(chat):
    busy(chat)
    chat.says("cancel the order", "yes")
    assert chat.count("RTO_CONFIRMED") == 1 and requests(chat) == ["ndr", "look", "rto"]
    result, = chat.service._write(saved(chat), [("reattempt", {"date": TUE, "slot": "evening", "note": ""})])
    assert (result.outcome, result.code) == ("rejected", "PARCEL_CLOSED") and chat.count("REATTEMPT_SCHEDULED") == 0
