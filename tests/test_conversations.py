"""Whole conversations through the real service, against the fake TMS."""
import json
import logging
import os
import re
import threading
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import dates
from app.config import Settings
from app.db import Base, Conversation, Database
from app.desk import Desk, NotAllowed
from app.logs import JsonFormatter
from app.main import create_app
from app.masking import mask
from app.replies import TEXT
from app.service import Service
from app.tms import RateLimiter, TmsClient
from evals.fake_tms import FakeTms

TUE, WED, THU = "2026-12-22", "2026-12-23", "2026-12-24"
ADDRESS = "Flat 302, Shanti Apartments, near SBI ATM, 411021"


OPEN: list[Database] = []


def clean_database(tmp_path) -> Database:
    """SQLite by default. TEST_DATABASE_URL runs the same tests on PostgreSQL, wiping it each time."""
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        return Database(f"sqlite:///{tmp_path}/t.db")
    while OPEN:
        OPEN.pop().engine.dispose()  # or the tests together hold more connections than PostgreSQL allows
    OPEN.append(db := Database(url))
    with db.engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(table.delete())
    return db


class Chat:
    def __init__(self, tmp_path, reason="CUSTOMER_NOT_REACHABLE", **ndr):
        self.tms = FakeTms()
        self.awb = self.tms.add("A1", reason, **ndr)
        self.client = TmsClient("http://tms", "k", transport=self.tms.transport,
                                limiter=RateLimiter(10_000), sleep=lambda _: None)
        self.service = Service(clean_database(tmp_path), lambda _: self.client, timedelta(hours=1))
        self.id, self.opening = self.service.start(self.awb, "k")

    def says(self, *texts):
        for text in texts:
            replies = self.service.receive(self.id, text)
        return " ".join(replies)

    @property
    def link(self):
        """The header of somebody who opens a new link to this chat."""
        with self.service.db.session() as s:
            return {"X-Chat-Key": self.service.links.make(s, self.id)[0]}

    @property
    def shipment(self):
        return self.tms.shipments[self.awb]

    @property
    def agent_texts(self):
        with self.service.db.session() as s:
            return self.service._agent_texts(s, self.id)

    @property
    def status(self):
        with self.service.db.session() as s:
            return s.get(Conversation, self.id).status

    @property
    def booked(self):
        n = self.shipment["next_attempt"]
        return n and (n["date"], n["slot"])

    def count(self, event):
        return len(self.tms.events(self.awb, event))


@pytest.fixture
def chat(tmp_path):
    return lambda *a, **k: Chat(tmp_path, *a, **k)


def set_time(monkeypatch, *when):
    monkeypatch.setattr(dates, "now", lambda: datetime(*when, tzinfo=dates.IST))


# -- booking ----------------------------------------------------------------

def test_nothing_is_written_before_the_customer_confirms(chat):
    c = chat()
    assert "tomorrow" not in c.says("tomorrow evening")
    assert c.booked is None
    assert "booked for Tuesday 22 Dec, evening" in c.says("yes")
    assert c.booked == (TUE, "evening")


def test_day_and_slot_in_separate_messages(chat):
    c = chat()
    c.says("kal", "shaam", "haan")
    assert c.booked == (TUE, "evening")


def test_yes_twice_books_once(chat):
    c = chat()
    c.says("tomorrow evening", "yes", "yes", "ok thanks")
    assert c.count("REATTEMPT_SCHEDULED") == 1


def test_two_yes_messages_at_the_same_moment_book_once(chat):
    c = chat()
    c.says("tomorrow evening")
    threads = [threading.Thread(target=c.says, args=("yes",)) for _ in range(5)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert c.count("REATTEMPT_SCHEDULED") == 1


def test_changing_their_mind_before_confirming(chat):
    c = chat()
    c.says("tomorrow evening", "no, Thursday morning", "yes")
    assert c.booked == (THU, "morning") and c.count("REATTEMPT_SCHEDULED") == 1


def test_yes_but_with_a_change_is_confirmed_again(chat):
    c = chat()
    c.says("tomorrow evening")
    assert "morning" in c.says("yes but morning")
    assert c.booked is None
    c.says("yes")
    assert c.booked == (TUE, "morning")


def test_changing_back_after_booking_really_changes_it(chat):
    """The TMS ignores a new body under an old key, so each decision needs its own."""
    c = chat()
    c.says("tomorrow evening", "yes", "Thursday morning", "yes")
    assert c.booked == (THU, "morning")
    c.says("tomorrow evening", "yes")
    assert c.booked == (TUE, "evening")


def test_repeating_the_booked_slot_writes_nothing(chat):
    c = chat()
    c.says("tomorrow evening", "yes", "tomorrow evening", "yes")
    assert c.count("REATTEMPT_SCHEDULED") == 1


def test_no_sunday_and_nothing_beyond_three_days(chat, monkeypatch):
    set_time(monkeypatch, 2026, 12, 25, 10)  # Friday
    c = chat()
    reply = c.says("day after tomorrow evening")
    assert "cannot deliver on Sunday 27 Dec" in reply and "Monday 28 Dec" in reply
    assert "Wednesday" in c.says("Wednesday evening")
    c.says("Monday", "yes")
    assert c.booked == ("2026-12-28", "evening")


def test_a_slot_that_is_over_today_is_not_offered(chat, monkeypatch):
    set_time(monkeypatch, 2026, 12, 21, 17)
    c = chat()
    assert "already passed" in c.says("today morning")
    c.says("evening", "yes")
    assert c.booked == ("2026-12-21", "evening")


def test_any_time_offers_the_earliest(chat):
    c = chat()
    c.says("as soon as possible", "yes")
    assert c.booked == ("2026-12-21", "morning")


@pytest.mark.parametrize("text", [
    "நான் ஆர்டர் பண்ணவே இல்ல", "ஆர்டர் போடவே இல்லை", "मैंने ऑर्डर किया ही नहीं", "never placed any order", "maine order kiya hi nahi"])
@pytest.mark.parametrize("reason", ["ADDRESS_ISSUE", "CUSTOMER_NOT_REACHABLE"])
def test_never_ordered_goes_back_whatever_we_asked_about(chat, reason, text):
    c = chat(reason)
    c.says(text)
    assert c.count("RTO_CONFIRMED") == 0  # asked first
    c.says("yes")
    assert c.count("RTO_CONFIRMED") == 1


# -- address -----------------------------------------------------------------

def test_an_unserviceable_pincode_is_refused_before_writing(chat):
    c = chat("ADDRESS_ISSUE")
    c.tms.unserviceable.add("411099")
    assert "do not deliver to pincode 411099" in c.says("Flat 302, Shanti Apartments, near SBI ATM, 411099")
    c.says("411021", "yes")
    assert c.shipment["address"] == {"line1": "Flat 302, Shanti Apartments", "landmark": "SBI ATM", "city": "Pune", "pincode": "411021"}


def test_a_pincode_from_another_city_is_questioned(chat):
    c = chat("ADDRESS_ISSUE")
    assert "does not look like a Pune pincode" in c.says("Flat 302, Shanti Apartments, near SBI ATM, 560038")
    c.says("Sorry, 411021", "yes")
    assert c.shipment["address"]["pincode"] == "411021"


def test_missing_address_parts_are_asked_for_one_at_a_time(chat):
    c = chat("ADDRESS_ISSUE", remark="Address incomplete, house number missing")
    assert "landmark" in c.says("Flat 302, Shanti Apartments")
    assert "pincode" in c.says("Ganesh temple")
    assert "Ganesh temple" in c.says("411021")
    c.says("yes")
    assert c.count("ADDRESS_UPDATED") == 1


def test_address_then_a_slot(chat):
    c = chat("ADDRESS_ISSUE")
    assert "Which day" in c.says(ADDRESS, "yes")
    c.says("tomorrow evening", "yes")
    assert c.booked == (TUE, "evening") and c.count("ADDRESS_UPDATED") == 1


def test_address_and_slot_in_one_message(chat):
    c = chat("ADDRESS_ISSUE")
    c.says(ADDRESS + ". Come tomorrow evening", "yes")
    assert c.booked == (TUE, "evening") and c.shipment["address"]["pincode"] == "411021"


# -- prepaid, return, stop, abuse, promises ------------------------------------

def test_prepaid_sends_the_link_from_the_tms_then_books(chat):
    c = chat("COD_NOT_READY")
    assert "https://pay.example/A1" in c.says("can I pay online", "yes")
    c.says("kal subah", "haan")
    assert c.booked == (TUE, "morning") and c.count("PAYMENT_MODE_CHANGED") == 1


@pytest.mark.parametrize("text, yes, says", [
    ("pay online", "yes", "Our delivery desk will send you the payment link"),
    ("online pay karna hai", "haan", "Payment link aapko hamari delivery team bhejegi"),
    ("ऑनलाइन पेमेंट करना है", "हाँ", "लिंक आपको हमारी डिलीवरी टीम भेजेगी"),
    ("online-la pay panren", "aama", "லிங்க்கை எங்கள் டெலிவரி குழு அனுப்பும்")])
def test_without_a_link_from_the_tms_nobody_reads_pay_here_and_a_person_sends_it(chat, text, yes, says):
    c = chat("COD_NOT_READY")
    c.tms.gives_links = False
    said = c.says(text, yes)
    assert says in said and "Pay here" not in said and "pay karein:" not in said and "செலுத்துங்கள்:" not in said
    assert c.status == "needs_desk" and c.count("PAYMENT_MODE_CHANGED") == 1 and Desk(c.service).conversation(c.id)["desk_reason"] == "no_link"


def test_a_return_needs_a_yes_and_can_be_taken_back(chat):
    c = chat("CUSTOMER_REFUSED")
    c.says("cancel it")
    assert c.shipment["status"] == "NDR"
    c.says("no wait, don't cancel. bring it tomorrow morning", "yes")
    assert c.booked == (TUE, "morning") and c.count("RTO_CONFIRMED") == 0


def test_insisting_counts_as_confirming_a_return(chat):
    c = chat("CUSTOMER_REFUSED")
    c.says("I never ordered this", "I told you I did not order this")
    assert c.shipment["status"] == "RTO_CONFIRMED"


def test_no_booking_after_a_return(chat):
    """The TMS would accept it. The desk decides instead."""
    c = chat("CUSTOMER_REFUSED")
    assert "delivery desk" in c.says("cancel it", "yes", "actually bring it tomorrow evening")
    assert c.booked is None and c.shipment["status"] == "RTO_CONFIRMED"


def test_stop_is_confirmed_once_and_then_silent_for_ever(chat):
    c = chat()
    assert "opted out" in c.says("tomorrow evening", "STOP")
    assert c.says("yes") == "" and c.says("hello?") == ""
    assert c.shipment["opted_out"] and c.booked is None
    set_later = c.service.send_due_reminders()
    assert set_later == 0
    _, messages = c.service.start(c.awb, "k")
    assert messages == []


def test_stop_covers_the_customers_other_parcels(chat):
    c = chat()
    c.tms.add("A2")
    c.says("STOP")
    assert c.service.start("A2", "k")[1] == []
    assert c.service.start("A2", "k", source="test")[1] != []


def test_stop_in_one_chat_silences_the_chats_that_are_already_open(chat, monkeypatch):
    c = chat()
    other, _ = c.service.start(c.tms.add("B2"), "k")
    c.says("STOP")
    set_time(monkeypatch, 2026, 12, 21, 12, 0)
    assert c.service.send_due_reminders() == 0 and c.service.receive(other, "hello?") == []
    with pytest.raises(NotAllowed):
        Desk(c.service).take_over(other)
    c.service.finish_pending_writes()
    assert c.tms.shipments["B2"]["opted_out"]


def test_an_angry_customer_with_a_real_request_is_still_helped(chat):
    c = chat()
    c.says("You idiots, just come tomorrow evening", "yes")
    assert c.booked == (TUE, "evening")


def test_a_discount_is_refused_but_the_request_is_kept(chat):
    c = chat()
    assert "not able to offer discounts" in c.says("give me a discount and come tomorrow evening")
    c.says("yes")
    assert c.booked == (TUE, "evening")


def test_no_reply_ever_offers_a_refund_or_discount():
    words = re.compile(r"discount|refund|free|cashback|छूट|रिफंड|मुफ़्त|தள்ளுபடி|ரீஃபண்ட்|இலவச", re.I)
    assert {k for k, v in TEXT.items() for lang in v if words.search(v[lang])} == {"no_promise", "no_promise_short"}


# -- asking for a change without saying what ------------------------------------

def test_a_booking_can_be_changed_without_naming_a_day(chat):
    c = chat()
    c.says("tomorrow evening", "yes")
    assert "Which day" in c.says("I want to reschedule")
    c.says("Thursday morning", "yes")
    assert c.booked == (THU, "morning")


def test_dropping_a_change_keeps_the_booking(chat):
    c = chat()
    c.says("tomorrow evening", "yes", "Thursday")
    assert "already booked for Tuesday 22 Dec, evening" in c.says("no, leave it")
    assert "all set" in c.says("no")
    assert c.booked == (TUE, "evening") and c.count("REATTEMPT_SCHEDULED") == 1


def test_a_new_day_after_the_booking_keeps_the_time_unless_they_name_one(chat):
    c = chat()
    c.says("tomorrow evening", "yes")
    assert "delivery on Thursday 24 Dec, evening. Is this correct?" in c.says("make it Thursday")
    c.says("yes")
    assert c.booked == (THU, "evening") and c.count("REATTEMPT_SCHEDULED") == 2


def test_a_no_to_a_change_says_what_stays_booked(chat):
    c = chat()
    c.says("tomorrow evening", "yes", "Thursday morning")
    assert "Until then, your delivery stays booked for Tuesday 22 Dec, evening." in c.says("no")
    assert c.booked == (TUE, "evening") and c.count("REATTEMPT_SCHEDULED") == 1


def test_an_unfinished_change_is_never_called_all_set(chat):
    c = chat()
    c.says("tomorrow evening", "yes", "Thursday morning")
    assert "Please confirm: delivery on Thursday 24 Dec, morning" in c.says("my cousin knows best")
    c.says("yes")
    assert c.booked == (THU, "morning")


def test_when_will_it_come(chat):
    c = chat()
    assert "Which day and time" in c.says("when will it come?")
    c.says("tomorrow evening", "yes")
    assert "already booked for Tuesday 22 Dec, evening" in c.says("when will it come?")
    assert "Which day" in c.says("yes")  # to "would you like to change it?"


@pytest.mark.parametrize("text", ["sorry, make it morning", "subah kar do", "सुबह कर दो"])
def test_another_time_keeps_the_booked_day_and_needs_a_yes(chat, text):
    c = chat()
    c.says("Wednesday evening", "yes")
    asked = c.says(text)
    assert "23" in asked and c.booked == (WED, "evening")  # asked about that day, and nothing is changed yet
    c.says("yes" if text.startswith("s") else "हाँ")
    assert c.booked == (WED, "morning")


def test_a_shipment_that_is_already_booked_when_we_write(chat):
    c = chat()
    c.shipment["next_attempt"] = {"date": WED, "slot": "morning"}
    c.says("hello")  # so that a new conversation starts
    c.id, [opening] = c.service.start(c.awb, "k")
    assert "already booked for Wednesday 23 Dec, morning" in opening
    assert "Which day" in c.says("yes")
    c.says("Thursday morning", "yes")
    assert c.booked == (THU, "morning")


@pytest.mark.parametrize("text", ["I want to change my address", "my address is wrong"])
def test_a_new_address_is_asked_for(chat, text):
    c = chat()
    assert "house or flat number" in c.says("tomorrow evening", text)
    c.says("Flat 302, Shanti Apartments", "SBI ATM")
    assert "new address: Flat 302, Shanti Apartments" in c.says("411021")
    c.says("yes")
    assert c.shipment["address"]["pincode"] == "411021" and c.booked == (TUE, "evening")


def test_a_wrong_address_in_our_summary_is_asked_for_again(chat):
    c = chat("ADDRESS_ISSUE")
    c.says(ADDRESS)
    assert "send the house number and street" in c.says("no, that address is wrong")
    assert "new address: Flat 9, Lotus Heights, landmark City Mall" in c.says("Flat 9, Lotus Heights, near City Mall, 411021")
    assert c.count("ADDRESS_UPDATED") == 0


def test_the_same_day_again_repeats_the_question_and_not_that_we_cannot_help(chat):
    c = chat()
    assert c.says("tomorrow evening").startswith("Please confirm") and c.says("tomorrow evening").startswith("Please confirm")
    c.says("yes")
    assert c.booked == (TUE, "evening")


def test_a_discount_question_does_not_hide_what_a_yes_would_do(chat):
    c = chat()
    reply = c.says("tomorrow evening", "any discount?")
    assert "not able to offer" in reply and "Please confirm: delivery on Tuesday 22 Dec, evening" in reply


def test_do_not_cancel_is_not_a_yes_to_paying_online(chat):
    assert "Which day" in chat("COD_NOT_READY").says("don't cancel it")


def test_wanting_it_after_all_goes_to_a_person_once_it_is_on_its_way_back(chat):
    c = chat("CUSTOMER_REFUSED")
    c.says("I don't want it", "yes")
    assert "A person will look at it" in c.says("no wait, don't cancel it")
    assert c.shipment["status"] == "RTO_CONFIRMED"


def test_only_the_word_stop_stops_for_ever(chat):
    c = chat()
    c.says("tomorrow evening")
    assert c.says("leave me alone") == "Reply STOP to stop these messages."
    assert "Please confirm" in c.says("yes")  # they answer our question, not this
    c.says("yes")
    assert c.booked == (TUE, "evening") and c.count("OPTED_OUT") == 0


@pytest.mark.parametrize("text", ["STOP", "yes stop", "haan band karo", "stop messages"])
def test_leave_me_alone_then_stop(chat, text):
    c = chat()
    c.says("leave me alone", text)
    assert c.shipment["opted_out"] and c.says("hello?") == ""


def test_leave_me_alone_twice_goes_to_a_person(chat):
    c = chat()
    assert c.says("leave me alone", "ok") == "Reply STOP to stop these messages."
    assert "A person will look at it" in c.says("leave me alone")
    assert not c.shipment["opted_out"]


@pytest.mark.parametrize("start, text", [
    ([], "no"), ([], "Sunday"), (["tomorrow"], "no"), (["tomorrow"], "tomorrow"), (["change my address"], "yes")])
def test_answers_that_get_us_no_further_end_with_a_person(chat, start, text):
    c = chat()
    c.says(*start, "no" if not start else text)
    assert "A person will look at it" in c.says(text, text, text)


def test_after_a_booking_thanks_never_ends_at_the_desk_but_three_puzzles_do(chat):
    c = chat()
    c.says("tomorrow evening", "yes")
    assert all("all set" in c.says(text) for text in ("ok", "thanks", "ok thanks", "no", "👍"))
    assert "all set" in c.says("my cousin knows best") and "all set" in c.says("cousin!!")
    assert "A person will look at it" in c.says("CARD MACHINE cousin")
    assert c.booked == (TUE, "evening")


def test_three_unclear_messages_go_to_the_desk(chat):
    c = chat()
    assert "delivery desk" in c.says("tell me a joke", "who won the match", "sing a song")


@pytest.mark.parametrize("text, language", [("kal shaam ko", "hinglish"), ("कल शाम को", "hi"), ("நாளை மாலை", "ta")])
def test_it_answers_in_the_customers_language(chat, text, language):
    c = chat(language=None)
    assert "हिंदी" in c.opening[0]
    assert c.says(text).startswith(TEXT["confirm"][language].split("{")[0])


# -- when the TMS misbehaves ------------------------------------------------------

def test_during_an_outage_it_never_claims_success_and_finishes_later_once(chat):
    c = chat()
    c.says("tomorrow evening")
    c.tms.faults = ["lost"] + ["500"] * 6  # applied, but we never hear so
    reply = c.says("yes")
    assert "not confirmed" in reply and "booked" not in reply
    c.tms.faults = []
    assert c.service.finish_pending_writes() == 1
    assert c.booked == (TUE, "evening") and c.count("REATTEMPT_SCHEDULED") == 1
    assert c.service.finish_pending_writes() == 0


def test_asking_again_after_every_response_was_lost_books_once(chat):
    c = chat()
    c.says("tomorrow evening")
    c.tms.faults = ["lost"] * 7
    assert "not confirmed yet" in c.says("yes")
    assert "booked for Tuesday" in c.says("tomorrow evening", "yes")
    c.service.finish_pending_writes()
    assert c.count("REATTEMPT_SCHEDULED") == 1


@pytest.mark.parametrize("crash", ["before we saw the answer", "before we saved the chat"])
@pytest.mark.parametrize("background_first", [True, False])
def test_a_crash_during_a_booking_books_once_and_the_customer_hears_of_it(chat, monkeypatch, crash, background_first):
    c = chat()
    c.says("tomorrow evening")

    class Crash(BaseException):
        pass

    def crashing(original):
        def run(*args, **kwargs):
            original(*args, **kwargs)
            raise Crash
        return run

    with monkeypatch.context() as m:
        target, name = (c.client, "write") if crash == "before we saw the answer" else (c.service, "_send")
        m.setattr(target, name, crashing(getattr(target, name)))
        with pytest.raises(Crash):
            c.says("yes")
    if background_first:
        c.service.finish_pending_writes()
    c.says("yes")
    assert c.count("REATTEMPT_SCHEDULED") == 1 and c.booked == (TUE, "evening")
    assert any("Your delivery is booked for Tuesday 22 Dec, evening" in text for text in c.agent_texts)


def test_a_late_write_is_told_to_the_customer(chat):
    c = chat("COD_NOT_READY")
    c.says("pay online")
    c.tms.faults = ["500"] * 7
    assert "not confirmed yet" in c.says("yes")
    c.service.finish_pending_writes()
    assert "Pay here: https://pay.example/A1" in c.agent_texts[-1]


def test_a_late_write_does_not_interrupt_the_desk(chat):
    c = chat()
    c.says("tomorrow evening")
    c.tms.faults = ["500"] * 7
    c.says("yes")
    Desk(c.service).take_over(c.id)
    said = len(c.agent_texts)
    c.service.finish_pending_writes()
    assert c.booked == (TUE, "evening") and len(c.agent_texts) == said and c.status == "human"


def test_an_address_that_waited_for_the_tms_goes_before_the_booking(chat):
    c = chat("ADDRESS_ISSUE")
    c.says(ADDRESS)
    c.tms.faults = ["500"] * 7
    assert "not confirmed yet" in c.says("yes")
    c.says("tomorrow evening", "yes")
    assert c.shipment["address"]["pincode"] == "411021" and c.booked == (TUE, "evening")
    assert [e["event"] for e in c.shipment["timeline"][1:]] == ["ADDRESS_UPDATED", "REATTEMPT_SCHEDULED"]


def test_a_late_refusal_of_the_address_books_nothing_and_asks_for_another(chat):
    c = chat("ADDRESS_ISSUE")
    c.says(ADDRESS + ", tomorrow evening")
    c.tms.faults = ["500"] * 7
    c.says("yes")
    c.tms.unserviceable.add("411021")
    for _ in range(2):
        c.service.finish_pending_writes()  # the second run used to book the slot, to the old address
    assert c.booked is None and "we do not deliver to pincode 411021" in c.agent_texts[-1]


def test_a_new_decision_cancels_an_unfinished_old_one(chat):
    c = chat()
    c.says("tomorrow evening")
    c.tms.faults = ["500"] * 7
    c.says("yes")
    c.tms.faults = []
    c.says("Thursday morning", "yes")
    assert c.service.finish_pending_writes() == 0
    assert c.booked == (THU, "morning") and c.count("REATTEMPT_SCHEDULED") == 1


def test_timeline_has_every_step_and_no_personal_data(chat):
    c = chat("ADDRESS_ISSUE")
    c.says(ADDRESS, "yes", "tomorrow evening", "yes")
    events = c.service.timeline(c.awb)
    assert [e["event"] for e in events] == ["NDR_RECEIVED", "CUSTOMER_CONTACTED", "TMS_ADDRESS_OK",
                                            "TMS_REATTEMPT_OK", "CONVERSATION_RESOLVED"]
    assert not re.search("Flat|SBI|98765|Test", str(events))


# -- the test hooks ------------------------------------------------------------------

def test_the_test_hooks_match_the_brief(chat):
    c = chat()
    c.tms.add("A9")
    app = create_app(Settings("http://tms", "sqlite://", True, 60, False), service=c.service)
    with TestClient(app) as web:
        started = web.post("/api/eval/conversations", json={"awb": "A9", "tms_api_key": "k"}).json()
        assert set(started) == {"conversation_id", "messages"} and set(started["messages"][0]) == {"text"}
        url = f"/api/eval/conversations/{started['conversation_id']}/messages"
        web.post(url, json={"text": "tomorrow evening"})
        assert "booked" in web.post(url, json={"text": "yes"}).json()["messages"][0]["text"]
        assert c.tms.shipments["A9"]["next_attempt"] == {"date": TUE, "slot": "evening"}
        assert web.post("/api/eval/conversations", json={"awb": "NOPE", "tms_api_key": "k"}).status_code == 404
        assert web.post("/api/eval/conversations/nope/messages", json={"text": "hi"}).status_code == 404


def test_the_test_hooks_are_off_unless_enabled(chat):
    app = create_app(Settings("http://tms", "sqlite://", False, 60, False), service=chat().service)
    with TestClient(app) as web:
        assert web.post("/api/eval/conversations", json={"awb": "A1", "tms_api_key": "k"}).status_code == 404


def test_masking():
    text = "Kavya Sharma, 108 Civil Lines, +91 98765 43210, k@x.com, Bearer abc123"
    assert mask(text, known=["Kavya Sharma", "108 Civil Lines"]) == "[PERSONAL], [PERSONAL], [PHONE], [EMAIL], Bearer [KEY]"
    record = logging.LogRecord("x", logging.INFO, "", 0, "call %s", ("9876543210",), None)
    assert json.loads(JsonFormatter().format(record))["message"] == "call [PHONE]"


# -- after a hand-over -----------------------------------------------------------

@pytest.mark.parametrize("text", ["I already paid for this", "I want to talk to a person", "wrong number"])
def test_ok_after_a_hand_over_confirms_nothing_and_stays_with_the_desk(chat, text):
    c = chat("CUSTOMER_REFUSED")
    assert "send the order back" in c.says("cancel it")
    c.says(text)
    assert "A person will look at it" in c.says("ok")  # this used to return the parcel
    assert c.shipment["status"] == "NDR" and c.status == "needs_desk"


def test_a_complete_new_wish_after_a_hand_over_is_still_done(chat):
    c = chat()
    c.says("I want to talk to a person", "tomorrow evening", "yes")
    assert c.booked == (TUE, "evening") and c.status == "resolved"


# -- silence, and time that passes ---------------------------------------------------

@pytest.mark.parametrize("reason, before, question", [
    ("CUSTOMER_NOT_REACHABLE", ["tomorrow evening"], "Please confirm: delivery on Tuesday 22 Dec, evening"),
    ("ADDRESS_ISSUE", [ADDRESS, "yes"], "Which day should we come?")])
def test_going_quiet_halfway_gets_one_reminder_and_then_a_person(chat, monkeypatch, reason, before, question):
    c = chat(reason)
    c.says(*before)
    assert c.status == "waiting"
    set_time(monkeypatch, 2026, 12, 21, 11, 30)
    assert c.service.send_due_reminders() == 1 and question in c.agent_texts[-1]
    assert c.service.send_due_reminders() == 0
    set_time(monkeypatch, 2026, 12, 21, 13, 0)
    assert c.service.send_due_reminders() == 1 and c.status == "needs_desk"


def test_a_yes_after_the_slot_has_passed_books_nothing(chat, monkeypatch):
    c = chat()
    c.says("today morning")
    set_time(monkeypatch, 2026, 12, 21, 14, 0)
    assert "already passed" in c.says("yes") and c.booked is None


def test_nobody_came_goes_to_a_person_but_thanks_does_not(chat, monkeypatch):
    c = chat()
    c.says("tomorrow morning", "yes")
    set_time(monkeypatch, 2026, 12, 22, 15, 0)
    assert "all set" in c.says("thank you")
    assert "A person will look at it" in c.says("nobody came")  # the answer used to be "You're all set"


def test_an_old_chat_link_can_no_longer_book_or_return(chat, monkeypatch):
    c = chat()
    c.says("tomorrow morning", "yes")
    set_time(monkeypatch, 2026, 12, 28, 10, 0)  # six days after the booked delivery
    booked = c.booked
    assert "all set" in c.says("thank you")
    for text in ("send it back", "yes", "tomorrow evening", "yes"):
        assert "A person will look at it" in c.says(text)
    assert c.booked == booked and c.shipment["status"] == "REATTEMPT_SCHEDULED" and c.status == "needs_desk"
    c.says("STOP")
    assert c.status == "opted_out"


# -- found by an independent tester with 80 new conversations ------------------------------

@pytest.mark.parametrize("slip", ["sorry 1 digit was missing, 411021", "sorry i typed 5 digits, its 411021", "ek number 0 chhut gaya, 411021",
                                  "sorry ek 3 zyada lag gaya, 411021", "ओह, एक अंक छूट गया, 411021", "411021"])
def test_correcting_the_pincode_keeps_the_street(chat, slip):
    c = chat("ADDRESS_ISSUE")
    c.says("Pls change address to Flat 302, Shanti Apartments, near SBI ATM, 41102", slip, "ok")
    assert (c.shipment["address"]["line1"], c.shipment["address"]["pincode"]) == ("Flat 302, Shanti Apartments", "411021")


def test_a_complaint_with_a_number_is_not_a_street(chat):
    c = chat("ADDRESS_ISSUE")
    assert "house or flat number" in c.says("I called your office 3 times, no one picks up", "near the temple", "411045")


def test_a_flat_number_alone_never_replaces_the_street(chat):
    c = chat()
    assert "the street" in c.says("tomorrow evening", "yes, flat 302")
    assert "Flat 302" not in c.says("yes") and c.booked is None
    assert "flat 302, Tulsi Road, landmark SBI ATM" in c.says("Tulsi Road", "near SBI ATM", "411021")


def test_the_street_on_file_is_asked_for_and_never_shown(chat):
    c = chat("ADDRESS_ISSUE")
    c.says("near Ganesh Mandir, 411021")
    assert "Civil Lines" not in " ".join(c.agent_texts) and "house or flat number" in c.agent_texts[-1]


def test_a_house_with_a_name_is_an_address(chat):
    c = chat("ADDRESS_ISSUE")
    c.says("Rose Villa, MG Road, near SBI ATM, 411021", "yes")
    assert c.shipment["address"]["line1"] == "Rose Villa, MG Road"


def test_a_pincode_corrected_after_it_was_saved_keeps_the_new_street(chat):
    c = chat("ADDRESS_ISSUE")
    c.says(ADDRESS, "yes", "sorry, the pincode is 411045", "yes")
    assert (c.shipment["address"]["line1"], c.shipment["address"]["pincode"]) == ("Flat 302, Shanti Apartments", "411045")


@pytest.mark.parametrize("text", ["thats the only address i have", "no other address", "दूसरा कोई पता नहीं है", "aur koi address nahi hai", "no"])
def test_no_address_we_can_reach_leads_to_a_return_if_they_confirm(chat, text):
    c = chat("ADDRESS_ISSUE")
    assert "Is there another address" in c.says("22 Lake View Road, near the water tank, 999999")
    c.says(text)
    assert c.shipment["status"] == "NDR"
    c.says("yes")
    assert c.shipment["status"] == "RTO_CONFIRMED"


def test_another_address_does_not_keep_the_landmark_of_the_first(chat):
    c = chat("ADDRESS_ISSUE")
    c.says("22 Lake View Road, near the water tank, 999999")
    assert "landmark near your home" in c.says("then my office: 4th floor, Galaxy Tower, 411001")


@pytest.mark.parametrize("text, part", [
    ("your boy never rings the bell", "did not understand"), ("who won the match?", "only help with your Snitch delivery")])
def test_not_understood_is_not_the_same_as_off_topic(chat, text, part):
    assert part in chat().says(text)


def test_a_yes_in_capitals_does_not_change_the_language(chat):
    assert "Ho gaya" in chat(language=None).says("kal shaam ko", "YES")


@pytest.mark.parametrize("text, why", [
    ("I want to talk to a person", "asked for a person"), ("I already paid for this", "says it is already paid"),
    ("wrong number", "says it is the wrong number")])
def test_the_desk_sees_why_it_got_the_case(chat, text, why):
    c = chat()
    c.says(text)
    assert c.service.timeline(c.awb)[-1] == {"at": c.service.timeline(c.awb)[-1]["at"], "event": "CONVERSATION_NEEDS_DESK", "detail": why}


@pytest.mark.parametrize("again", ["no wait, I will pay cash. send it tomorrow morning",
                                   "nahi ruko, papa ke paas cash hai. online nahi karna, kal subah bhej do",
                                   "नहीं, कैश दूंगा, कल सुबह भेज दो"])
def test_cash_after_all_is_never_switched_to_online(chat, again):
    c = chat("COD_NOT_READY")
    assert "online" in c.says("I will pay online")
    c.says(again, "yes")
    assert c.shipment["payment_mode"] == "COD" and c.booked == ("2026-12-22", "morning")


def test_cash_after_all_alone_asks_for_the_day(chat):
    c = chat("COD_NOT_READY")
    c.says("I will pay online")
    assert "Which day" in c.says("no, I will pay cash")
    c.says("yes")
    assert c.shipment["payment_mode"] == "COD" and c.booked is None
