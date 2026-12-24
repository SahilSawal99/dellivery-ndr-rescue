"""Writes whose answer was lost, news from the TMS, and what became of the parcel. A booking is not a delivery."""
import json
import time
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app import webhooks
from app.config import Settings
from app.db import Conversation, TmsWrite, WebhookEvent
from app.main import create_app
from tests.test_conversations import Chat, set_time


@pytest.fixture
def chat(tmp_path):
    return Chat(tmp_path)


def book(chat, faults=()):
    chat.says("tomorrow evening")
    chat.tms.faults = list(faults)
    said = chat.says("yes")
    chat.tms.faults = []
    return said


def row(chat, table=TmsWrite):
    with chat.service.db.session() as s:
        return s.scalars(select(table).order_by(table.id.desc())).first()


def outcome(chat):
    with chat.service.db.session() as s:
        return s.get(Conversation, chat.id).outcome


# -- a write whose answer was lost ----------------------------------------------------------

def test_a_lost_answer_is_cleared_up_with_the_same_key(chat):
    book(chat, ["lost"] * 7)
    before = row(chat)
    assert (before.status, before.attempts) == ("pending", 1) and "ReadTimeout" in before.problem and outcome(chat) == ""
    chat.service.finish_pending_writes()
    after = row(chat)
    assert (after.status, after.attempts, after.idempotency_key) == ("ok", 2, before.idempotency_key)
    assert chat.count("REATTEMPT_SCHEDULED") == 1 and outcome(chat) == "booked"


def test_a_booking_that_arrived_is_found_even_after_its_day(chat, monkeypatch):
    book(chat, ["lost"] * 7)
    set_time(monkeypatch, 2026, 12, 23, 10)
    chat.service.finish_pending_writes()
    assert row(chat).status == "ok" and chat.count("REATTEMPT_SCHEDULED") == 1
    assert [method for method, _ in chat.tms.requests[-1:]] == ["GET"]  # looked, and did not send again


def test_a_booking_that_never_arrived_expires_and_the_customer_hears_of_it(chat, monkeypatch):
    book(chat, ["500"] * 7)
    set_time(monkeypatch, 2026, 12, 23, 10)
    chat.service.finish_pending_writes()
    assert row(chat).status == "expired" and chat.booked is None and outcome(chat) == ""
    assert chat.status != "resolved" and "booked for" not in chat.agent_texts[-1]


def test_a_refusal_of_something_already_done_counts_as_done(chat):
    """Say the TMS forgot the key, and refuses to do the same twice."""
    book(chat, ["lost"] * 7)
    chat.tms._by_key.clear()
    chat.tms._apply = lambda *_: (422, {"error": {"code": "ALREADY", "message": ""}})
    chat.service.finish_pending_writes()
    assert row(chat).status == "ok" and chat.count("REATTEMPT_SCHEDULED") == 1


def test_a_real_refusal_stays_one(chat):
    chat.says("tomorrow evening")
    chat.tms._apply = lambda *_: (422, {"error": {"code": "NO_COURIER", "message": ""}})
    chat.says("yes")
    assert (row(chat).status, row(chat).problem, chat.status) == ("rejected", "NO_COURIER", "needs_desk")


# -- what became of the parcel ----------------------------------------------------------------

def test_a_booking_is_only_a_booking(chat):
    book(chat)
    assert (chat.status, outcome(chat)) == ("resolved", "booked")
    assert chat.service.check_outcomes() == 0  # its day has not come, and we have just heard from the TMS


@pytest.mark.parametrize("status, expected", [
    ("OUT_FOR_DELIVERY", "out_for_delivery"), ("DELIVERED", "delivered"), ("RTO_CONFIRMED", "returned"), ("SOMETHING_NEW", "booked")])
def test_from_that_day_on_the_tms_says_what_happened(chat, monkeypatch, status, expected):
    book(chat)
    set_time(monkeypatch, 2026, 12, 22, 19)
    chat.shipment["status"] = status
    assert chat.service.check_outcomes() == 1 and outcome(chat) == expected
    assert chat.status == "resolved"  # the chat and the parcel are two things
    assert chat.service.check_outcomes() == 0  # not again for half an hour


def test_a_second_failure_is_not_a_success(chat, monkeypatch):
    book(chat)
    set_time(monkeypatch, 2026, 12, 22, 21)
    chat.shipment["status"] = "NDR"
    chat.shipment["timeline"].append({"event": "DELIVERY_FAILED"})
    chat.service.check_outcomes()
    assert outcome(chat) == "failed_again"
    assert "PARCEL_FAILED_AGAIN" in [e["event"] for e in chat.service.timeline(chat.awb)]


def test_a_new_ndr_for_a_booked_parcel_means_it_failed_again(chat):
    book(chat)
    second, said = chat.service.start(chat.awb, "k", ndr={**chat.tms.ndrs[chat.awb], "ndr_id": "NDR-second"}, once=True)
    assert second != chat.id and said and outcome(chat) == "failed_again"


def test_a_tms_that_is_down_changes_nothing(chat, monkeypatch):
    book(chat)
    set_time(monkeypatch, 2026, 12, 22, 21)
    chat.tms.faults = ["500"] * 50
    with pytest.raises(Exception, match="failed after"):
        chat.service.check_outcomes()
    assert outcome(chat) == "booked"


# -- webhooks -----------------------------------------------------------------------------------

def server(chat, **settings):
    config = Settings("http://tms", "sqlite://", True, 60, False, tms_api_key="k", app_secret="s", **settings)
    return TestClient(create_app(config, service=chat.service), raise_server_exceptions=False)


URL = f"/api/webhooks/tms/{webhooks.secret_part('s')}"


def work(chat):
    """Ten seconds later."""
    with chat.service.db.session() as s:
        s.execute(update(WebhookEvent).values(
            received_at=chat.service._now() - timedelta(minutes=1)))
    return chat.service.work_on_news("k")


def chats_of(chat, awb):
    with chat.service.db.session() as s:
        return list(s.scalars(select(Conversation).where(Conversation.awb == awb)))


def news(awb="B2", **more):
    return {"event": "ndr.created", "data": {"ndr_id": f"NDR-{awb}", "awb": awb}, **more}


def test_a_webhook_starts_the_conversation(chat):
    chat.tms.add("B2")
    assert server(chat).post(URL, json=news()).json() == {"new": True}
    assert not chats_of(chat, "B2")  # answered first, worked on later
    work(chat)
    assert len(chats_of(chat, "B2")) == 1 and row(chat, WebhookEvent).status == "done"


def test_the_same_webhook_twice_is_one_conversation(chat):
    chat.tms.add("B2")
    client = server(chat)
    assert [client.post(URL, json=news()).json()["new"] for _ in range(3)] == [True, False, False]
    work(chat)
    client.post(URL, json=news(id="sent again under another number"))
    work(chat)
    assert len(chats_of(chat, "B2")) == 1


@pytest.mark.parametrize("first", ["webhook", "polling"])
def test_webhook_and_polling_together_make_one_conversation(chat, first):
    chat.tms.add("B2")
    server(chat).post(URL, json=news())
    jobs = [lambda: work(chat), lambda: chat.service.poll_ndrs("k")]
    for job in jobs if first == "webhook" else reversed(jobs):
        job()
    assert len(chats_of(chat, "B2")) == 1


def test_a_dropped_webhook_is_made_up_for_by_polling(chat):
    chat.tms.add("B2")
    chat.service.poll_ndrs("k")
    assert len(chats_of(chat, "B2")) == 1


def test_nothing_in_a_webhook_is_believed(chat):
    book(chat)
    server(chat).post(URL, json={"event": "shipment.delivered", "awb": chat.awb, "status": "DELIVERED"})
    work(chat)
    assert outcome(chat) == "booked"  # the TMS itself says so
    server(chat).post(URL, json=news("MADE-UP"))
    work(chat)
    assert not chats_of(chat, "MADE-UP")


def test_real_news_about_a_booked_parcel_is_looked_up(chat):
    book(chat)
    chat.shipment["status"] = "DELIVERED"
    server(chat).post(URL, json={"event": "shipment.updated", "awb": chat.awb})
    work(chat)
    assert outcome(chat) == "delivered"


def test_a_webhook_is_tried_again_and_then_given_up(chat):
    chat.tms.add("B2")
    server(chat).post(URL, json=news())
    chat.tms.faults = ["500"] * 7
    work(chat)
    assert (row(chat, WebhookEvent).status, row(chat, WebhookEvent).attempts) == ("new", 1)
    work(chat)
    assert row(chat, WebhookEvent).status == "done" and len(chats_of(chat, "B2")) == 1
    chat.tms.add("B3")
    server(chat).post(URL, json=news("B3"))
    chat.tms.faults = ["500"] * 100
    [work(chat) for _ in range(6)]
    with chat.service.db.session() as s:
        assert [(e.status, e.attempts) for e in s.scalars(select(WebhookEvent).where(WebhookEvent.awb == "B3"))] == [("failed", 5)]


@pytest.mark.parametrize("body", [b"", b"no json", b"[]", b"{}", b'{"awb": "../../ndr"}', b'{"awb": 7.5}', b"\xff\xfe"])
def test_an_unreadable_webhook_is_refused(chat, body):
    assert server(chat).post(URL, content=body).status_code == 422 and row(chat, WebhookEvent) is None


def test_only_the_secret_address_works(chat):
    assert server(chat).post("/api/webhooks/tms/guess", json=news()).status_code == 404
    assert row(chat, WebhookEvent) is None


def test_with_a_signing_secret_only_signed_webhooks_count(chat):
    client, body = server(chat, tms_webhook_secret="shared"), json.dumps(news()).encode()
    send = lambda header, content=body: client.post(URL, content=content, headers={"X-Webhook-Signature": header}).status_code
    assert send("") == send("t=1,v1=00") == send(webhooks.sign("another secret", body)) == 401
    assert send(webhooks.sign("shared", body, time.time() - 3600)) == 401  # an old one, recorded and sent again
    assert send(webhooks.sign("shared", body), body.replace(b"B2", b"B3")) == 401
    assert send(webhooks.sign("shared", body)) == 202


# -- who said so, and when -----------------------------------------------------------------------

def last_event(chat, kind):
    return next(e for e in reversed(chat.service.timeline(chat.awb)) if e["event"] == kind)


def test_each_status_has_its_source_and_the_tmss_own_time(chat, monkeypatch):
    chat.says("tomorrow evening")
    apply = chat.tms._apply

    def with_time(shipment, action, body):
        done = apply(shipment, action, body)
        shipment["timeline"][-1]["at"] = "2026-12-21T04:31:00.000Z"
        return done
    chat.tms._apply = with_time
    chat.says("yes")
    booked = last_event(chat, "TMS_REATTEMPT_OK")
    assert (booked["source"], booked["said_at"]) == ("our_write", "2026-12-21T04:31:00+00:00")
    set_time(monkeypatch, 2026, 12, 22, 19)
    chat.shipment["status"] = "OUT_FOR_DELIVERY"
    chat.shipment["timeline"].append({"event": "OUT_FOR_DELIVERY", "at": "2026-12-22T10:00:00.000Z"})
    chat.service.check_outcomes()
    assert last_event(chat, "PARCEL_OUT_FOR_DELIVERY") | {"at": ""} == {
        "at": "", "event": "PARCEL_OUT_FOR_DELIVERY", "detail": "", "source": "polling", "said_at": "2026-12-22T10:00:00+00:00"}
    chat.shipment["status"] = "DELIVERED"  # without a time: then we do not make one up
    server(chat).post(URL, json={"event": "shipment.updated", "id": "1", "awb": chat.awb})
    work(chat)
    delivered = last_event(chat, "PARCEL_DELIVERED")
    assert delivered["source"] == "webhook" and "said_at" not in delivered


def test_an_unknown_status_stays_unknown_and_is_written_down_once(chat, monkeypatch):
    book(chat)
    chat.shipment["status"] = "Held at <hub>"
    for hour in (19, 20, 21):
        set_time(monkeypatch, 2026, 12, 22, hour)
        chat.service.check_outcomes()
    lines = [e["detail"] for e in chat.service.timeline(chat.awb) if e["event"] == "PARCEL_STATUS_UNKNOWN"]
    assert lines == ["HELD_AT__HUB_"] and outcome(chat) == "booked"


def test_news_that_comes_twice_or_in_the_wrong_order_changes_nothing(chat, monkeypatch):
    book(chat)
    set_time(monkeypatch, 2026, 12, 22, 19)
    chat.shipment["status"] = "DELIVERED"
    client = server(chat)
    for number, kind in enumerate(("shipment.delivered", "shipment.delivered", "shipment.out_for_delivery")):  # the older one last
        client.post(URL, json={"event": kind, "id": str(number), "awb": chat.awb})
        work(chat)
    events = [e["event"] for e in chat.service.timeline(chat.awb)]
    assert outcome(chat) == "delivered" and events.count("PARCEL_DELIVERED") == 1 and "PARCEL_OUT_FOR_DELIVERY" not in events


def test_a_slow_old_answer_does_not_replace_a_newer_one(chat, monkeypatch):
    """Two servers ask at the same moment, and the first answer arrives last."""
    import threading
    book(chat)
    set_time(monkeypatch, 2026, 12, 22, 19)
    chat.shipment["status"] = "OUT_FOR_DELIVERY"
    asked, go_on = threading.Event(), threading.Event()
    tms, real = chat.service.tms("k"), chat.service.tms("k").get_shipment

    def slow_once(awb):
        answer = real(awb)
        if not asked.is_set():
            asked.set()
            go_on.wait(5)
        return answer
    monkeypatch.setattr(tms, "get_shipment", slow_once)
    first = threading.Thread(target=chat.service._look_up_outcome, args=(chat.id, "polling"))
    first.start()
    asked.wait(5)
    chat.shipment["status"] = "DELIVERED"
    second = threading.Thread(target=chat.service._look_up_outcome, args=(chat.id, "webhook"))
    second.start()
    second.join(0.3)
    go_on.set()
    first.join(5)
    second.join(5)
    assert outcome(chat) == "delivered"
