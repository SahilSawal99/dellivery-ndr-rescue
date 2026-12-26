"""
What we say has to be what the TMS really has. Each test is a way in which we once booked twice, said "booked" about
nothing, or changed a parcel after STOP: found on 26 December by an agent whose only job was to break this.
"""
import httpx
import pytest
from sqlalchemy import select

from app import bookings, dates
from app.db import TmsWrite
from app.desk import Desk
from tests.test_conversations import ADDRESS, THU, TUE, WED, Chat

DOWN, LOST = ["500"] * 7, ["lost"] * 7  # the TMS fails, or does it and we never hear of it, more often than we try


@pytest.fixture
def chat(tmp_path):
    return lambda *a, **k: Chat(tmp_path, *a, **k)


def says(c, *texts, faults=()):
    """The last message meets a TMS with these faults."""
    c.says(*texts[:-1])
    c.tms.faults = list(faults)
    said = c.says(texts[-1])
    c.tms.faults = []
    return said


def rows(c):
    with c.service.db.session() as s:
        return [(w.action, bookings.state_of(w)) for w in s.scalars(select(TmsWrite).order_by(TmsWrite.id))]


def second_parcel(c, reason="CUSTOMER_NOT_REACHABLE"):
    """Another parcel of the same person, in a chat of its own."""
    return c.service.start(c.tms.add("B2", reason), "k")[0]


def write_to(c, conversation_id, text, faults=()):
    c.tms.faults = list(faults)
    said = " ".join(c.service.receive(conversation_id, text))
    c.tms.faults = []
    return said


def changes(c, awb="A1"):
    return [e["event"] for e in c.tms.shipments[awb]["timeline"] if e["event"] != "DELIVERY_FAILED"]


# -- one booking ------------------------------------------------------------------------------

def test_a_slot_that_the_courier_booked_by_phone_is_not_booked_again(chat):
    c = chat()
    c.says("tomorrow evening")
    c.tms._apply(c.shipment, "reattempt", {"date": TUE, "slot": "evening"})
    assert "booked for Tuesday 22 Dec, evening" in c.says("yes")
    assert c.count("REATTEMPT_SCHEDULED") == 1


def test_nor_by_the_desk(chat):
    c = chat()
    c.tms._apply(c.shipment, "reattempt", {"date": TUE, "slot": "evening"})
    desk = Desk(c.service)
    desk.take_over(c.id)
    desk.act(c.id, "reattempt", dates.date.fromisoformat(TUE), "evening")
    assert c.count("REATTEMPT_SCHEDULED") == 1


def test_back_to_a_slot_whose_answer_was_lost_is_still_one_booking(chat):
    c = chat()
    says(c, "tomorrow evening", "yes", faults=LOST)       # the TMS has it, and we do not know
    says(c, "wednesday morning", "yes", faults=DOWN)      # never arrived
    assert "booked for Tuesday 22 Dec, evening" in c.says("no, tomorrow evening", "yes")
    c.service.finish_pending_writes()
    assert c.booked == (TUE, "evening") and c.count("REATTEMPT_SCHEDULED") == 1


# -- never "booked" when it is not --------------------------------------------------------------

@pytest.mark.parametrize("now", [
    {"status": "NDR", "next_attempt": None}, {"status": "REATTEMPT_SCHEDULED", "next_attempt": {"date": WED, "slot": "morning"}},
    {"status": "RTO_CONFIRMED", "next_attempt": None}])
def test_a_booking_that_was_undone_before_we_heard_of_it_is_not_called_booked(chat, now):
    """The answer to a repeated key is the first answer. By now the parcel may be somewhere else."""
    c = chat()
    says(c, "tomorrow evening", "yes", faults=LOST)
    c.shipment.update(now)
    c.service.finish_pending_writes()
    assert "booked for Tuesday" not in c.agent_texts[-1] and c.status == "needs_desk"
    assert rows(c)[0][1] != "CONFIRMED"


@pytest.mark.parametrize("answer", [
    {"status": "REATTEMPT_SCHEDULED", "next_attempt": {"date": WED, "slot": "morning"}}, {"status": "NDR", "next_attempt": None},
    {"error": {"code": "BAD_DATE"}}, {}, [], None, "ok"])
def test_a_success_that_does_not_show_our_booking_is_none(chat, answer):
    c = chat()
    c.says("tomorrow evening")
    real = c.tms._route
    c.tms._route = lambda request: (200, answer) if request.method == "POST" else real(request)
    assert "Done" not in c.says("yes") and ("reattempt", "CONFIRMED") not in rows(c)


def test_after_an_unclear_change_we_ask_again_instead_of_remembering(chat):
    c = chat()
    c.says("tomorrow evening", "yes")
    says(c, "change it to thursday afternoon", "yes", faults=LOST)
    assert c.booked == (THU, "afternoon")
    assert "Is this correct" in c.says("no sorry, tomorrow evening")  # and not "it is booked for Tuesday"
    assert "booked for Tuesday 22 Dec, evening" in c.says("yes") and c.booked == (TUE, "evening")


@pytest.mark.parametrize("status, content", [
    (200, b"null"), (200, b"[]"), (200, b"<html>"), (422, b'{"error": "invalid slot"}'), (422, b'["bad"]'), (400, b"null"), (404, b"<html>")])
def test_an_answer_in_another_form_breaks_nothing(chat, status, content):
    c = chat()
    c.says("tomorrow evening")
    real = c.tms._handle
    c.client._http._transport.handler = lambda request: httpx.Response(status, content=content) if request.method == "POST" else real(request)
    said = c.says("yes")
    assert said and "Done" not in said


# -- an address and a booking -------------------------------------------------------------------

@pytest.mark.parametrize("status", ["RTO_CONFIRMED", "DELIVERED"])
def test_a_booking_that_waited_for_the_address_is_not_made_for_a_parcel_that_is_gone(chat, status):
    c = chat("ADDRESS_ISSUE")
    says(c, ADDRESS + ", tomorrow evening", "yes", faults=LOST)
    c.shipment.update(status=status, next_attempt=None)
    c.service.finish_pending_writes()
    assert "REATTEMPT_SCHEDULED" not in changes(c) and c.shipment["status"] == status


# -- after STOP -----------------------------------------------------------------------------------

def test_nothing_that_waited_for_another_parcel_is_done_after_stop(chat):
    c = chat()
    other = second_parcel(c)
    write_to(c, other, "tomorrow evening")
    write_to(c, other, "yes", faults=DOWN)
    c.says("STOP")
    c.service.finish_pending_writes()
    assert changes(c, "B2") in ([], ["OPTED_OUT"]) and c.tms.shipments["B2"]["next_attempt"] is None


def test_not_even_an_address(chat):
    c = chat()
    other = second_parcel(c, "ADDRESS_ISSUE")
    write_to(c, other, ADDRESS)
    write_to(c, other, "yes", faults=DOWN)
    c.says("STOP")
    c.service.finish_pending_writes()
    assert "ADDRESS_UPDATED" not in changes(c, "B2")


class Killed(BaseException):
    """The server is stopped in the middle, as a new version does."""


def test_stop_counts_although_the_server_dies_while_it_tells_the_tms(chat, monkeypatch):
    c = chat()
    c.says("tomorrow evening")

    def die(*_, **__):
        raise Killed

    with monkeypatch.context() as patch:
        patch.setattr(c.client, "write", die)
        with pytest.raises(Killed):
            c.says("STOP")
    assert c.status == "opted_out" and not c.shipment["opted_out"]  # saved, and the TMS hears of it from the next server
    c.service.finish_pending_writes()
    assert c.shipment["opted_out"] and c.says("hello") == ""
