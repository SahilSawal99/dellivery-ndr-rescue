"""
"He took my 500 and never gave the change back": the courier has money that is theirs, and only a person can look into that.
kept_money.txt holds the messages, in four languages, and those that only sound like it.

One author wrote the messages and the rules, so they say little about new wording (docs/testing.md has a figure for that).
Below them, whole conversations: what the customer, the desk and the TMS get to see.
"""
import time

import pytest

from app import agent
from app.agent import KEPT, Order
from app.brands import tidy
from app.db import Conversation
from app.desk import Desk
from app.escalation import URGENT
from app.kept_money import kept_money
from app.replies import TEXT
from tests.test_answers_to_a_summary import lists
from tests.test_business_rules import save
from tests.test_conversations import TUE, Chat

LISTS = lists("kept_money.txt")
CLAIMS, NONE = LISTS["he has money of theirs"], LISTS["it only sounds like that"]
NOTE = "complains about the courier, who kept money"


def says(text: str, reason: str = "CUSTOMER_NOT_REACHABLE", **state) -> tuple[agent.Step, dict, str]:
    """The answer to one message, without a server."""
    order = Order(brand="Plum", item="Kurta", amount=399, reason=reason, remark="", city="Pune", line1="x")
    state = {**agent.new_state(), "awaiting": "start", **state}
    step, language = agent.handle(order, state, text, "en", lambda pincode: True)
    return step, state, language


@pytest.mark.parametrize("text", CLAIMS)
def test_a_person_looks_into_it_and_we_promise_nothing(text):
    step, state, language = says(text)
    assert (step.status, step.note, step.writes) == ("needs_desk", NOTE, [])
    assert step.replies == [TEXT["to_desk"][language]] and state["about_courier"] == KEPT
    assert not (state["day"] or state["prepaid"] or state["rto"] or state["address"])  # "101 rupees" is no house, "return" no return


@pytest.mark.parametrize("text", NONE)
def test_what_only_sounds_like_it(text):
    assert not kept_money(text)


@pytest.mark.parametrize("text", LISTS["he asked for more than the bill"])
def test_a_courier_who_asked_for_more_is_for_a_person_too(text):
    step, _, language = says(text)
    assert (step.status, step.writes, step.replies) == ("needs_desk", [], [TEXT["to_desk"][language]])


@pytest.mark.parametrize("reason, place", [
    ("CUSTOMER_NOT_REACHABLE", {"awaiting": "confirm", "day": "2026-12-22", "slot": "evening"}),
    ("CUSTOMER_REFUSED", {"awaiting": "confirm", "rto": True}), ("COD_NOT_READY", {"awaiting": "confirm", "prepaid": True}),
    ("ADDRESS_ISSUE", {"awaiting": "address"}), ("ADDRESS_ISSUE", {"awaiting": "line1"}),
    ("ADDRESS_ISSUE", {"awaiting": "landmark", "address": {"line1": "Flat 12, Rose Villa"}}), ("ADDRESS_ISSUE", {"awaiting": "pincode"}),
    ("CUSTOMER_NOT_REACHABLE", {"awaiting": None, "booked": {"date": "2026-12-22", "slot": "evening"}, "done": ["reattempt"]})])
def test_it_is_the_same_at_every_place_of_a_chat_and_a_later_yes_writes_nothing(reason, place):
    order = Order(brand="Plum", item="Kurta", amount=399, reason=reason, remark="", city="Pune", line1="x")
    wrong = []
    for text in CLAIMS:
        step, state, _ = says(text, reason, **{**place, "address": dict(place.get("address", {}))})
        then, _ = agent.handle(order, state, "yes", "en", lambda pincode: True)
        if step.note != NOTE or step.writes or then.writes:
            wrong.append(text)
    assert wrong == []


@pytest.mark.parametrize("words", ["he took my 500 ", "return my change ", "STOP. return my change ", "12 ", "500 ", "balance ", "baki paise ",
                                   "मेरे पैसे ", "மீதி காசு "])
def test_no_long_message_about_money_keeps_the_server_busy(words):
    start = time.perf_counter()
    kept_money((words * 1000)[:999])
    assert time.perf_counter() - start < 0.5


# -- whole conversations ------------------------------------------------------------------

@pytest.fixture
def chat(tmp_path):
    return lambda *a, **k: Chat(tmp_path, *a, **k)


def events(chat: Chat, name: str) -> list[str]:
    return [e["detail"] for e in chat.service.timeline(chat.awb) if e["event"] == name]


def story(chat: Chat) -> str:
    return Desk(chat.service).conversation(chat.id)["story"]["text"]


@pytest.mark.parametrize("text", ["he took my 500 and never gave the change back", "usne 500 liye aur chutta wapas nahi diya",
                                  "उसने 500 लिए और बाकी पैसे वापस नहीं दिए", "500 வாங்கிட்டு மீதி காசு தரல"])
def test_the_desk_gets_it_first_and_sees_what_it_is_about(chat, text):
    c = chat()
    c.says(text)
    assert c.status == "needs_desk" and c.booked is None and c.shipment["status"] == "NDR"
    with c.service.db.session() as s:
        reason = s.get(Conversation, c.id).desk_reason
    assert reason == "complaint" and reason in URGENT
    assert events(c, "ABOUT_THE_COURIER") == [KEPT]
    assert "They say that the courier kept money that is theirs." in story(c)


def test_a_day_or_a_yes_beside_it_books_nothing_before_a_person_has_looked(chat):
    c = chat()
    c.says("he never gave my 101 rupees back, come tomorrow evening", "yes")
    assert c.status == "needs_desk" and c.booked is None
    other = chat()
    other.says("tomorrow evening", "yes, and he never gave my 101 back", "ok")
    assert other.status == "needs_desk" and other.booked is None


def test_after_the_booking_the_delivery_stays(chat):
    c = chat()
    c.says("tomorrow evening", "yes", "last time he kept my change")
    assert c.status == "needs_desk" and c.booked == (TUE, "evening") and c.count("REATTEMPT_SCHEDULED") == 1


def test_what_they_say_afterwards_does_not_hide_it(chat):
    c = chat()
    c.says("he never returned my change", "nobody called me")
    assert "They say that the courier kept money that is theirs." in story(c)


@pytest.mark.parametrize("text", ["STOP. your man never returned my change", "he kept my 101 rupees. STOP", "STOP, return my balance tomorrow",
                                  "STOP. उसने बाकी पैसे वापस नहीं दिए", "stop messaging me, he never gave my change back"])
def test_stop_is_stop_and_the_money_stays_in_the_timeline(chat, text):
    c = chat()
    c.says(text)
    assert c.status == "opted_out" and events(c, "ABOUT_THE_COURIER") == [KEPT]


def test_who_shouts_stop_and_still_wants_the_parcel_hears_how_to_stop_it(chat):
    c = chat()
    said = c.says("STOP. he kept my change, bring the parcel tomorrow")
    assert c.status == "needs_desk" and said.endswith(TEXT["opt_out_hint"]["en"])
    c.says("STOP")
    assert c.status == "opted_out"


def test_the_wish_for_change_and_the_wish_for_a_refund_are_answered_as_before(chat):
    c = chat()
    assert "I have noted" in c.says("I have a 500 note, he should give the change back") and c.status == "waiting"
    assert "Is this correct?" in chat("COD_NOT_READY").says("he had no change, can I pay online?")
    assert "refund" in chat().says("I want my money back")


def test_a_rule_of_the_brand_that_only_sounds_like_it_does_not_answer(chat):
    c = chat()
    save(c, {"asks": ["return policy"], "says": {"en": "You can send it back within 7 days."}, "person": False})
    assert "7 days" in c.says("what is your return policy")
    assert "7 days" not in c.says("he took my 500 and never returned the change") and c.status == "needs_desk"
    with pytest.raises(ValueError, match="already understands"):  # nobody writes a rule that is never used
        tidy([{"asks": ["he never returned my change"], "says": {"en": "He settles it on his next visit."}}], "Snitch")
