"""
"Bring change for 500", "500 ka chutta le aana", "சில்லறை இருக்குமா?": they pay in cash, and have only a large note.
small_change.txt holds the messages, in four languages, and those that only sound like it.

One author wrote the messages and the rules, so they say little about new wording (docs/testing.md has a figure for that).
Below them, whole conversations: what the customer, the courier and the desk get to see.
"""
import re

import pytest

from app import agent
from app.agent import Order
from app.db import Conversation, TmsWrite
from app.desk import Desk
from app.replies import BUTTON, TEXT
from app.small_change import asks_for_change
from tests.test_answers_to_a_summary import lists
from tests.test_business_rules import SETTINGS, save
from tests.test_conversations import TUE, WED, Chat

LISTS = {name.split(":")[0]: [[part.strip() for part in line.split(" | ")] for line in lines] for name, lines in lists("small_change.txt").items()}
WISHES, OTHERWISE, NONE = LISTS["bring change"], LISTS["they pay online then, or do not want it"], LISTS["no wish for change"]


def says(text: str, reason: str = "CUSTOMER_NOT_REACHABLE", **state) -> tuple[agent.Step, dict, str]:
    """The answer to one message, without a server."""
    order = Order(brand="Plum", item="Kurta", amount=399, reason=reason, remark="", city="Pune", line1="x")
    state = {**agent.new_state(), "awaiting": "start", **state}
    step, language = agent.handle(order, state, text, "en", lambda pincode: True)
    return step, state, language


@pytest.mark.parametrize("plan, wish, text", WISHES, ids=[row[-1] for row in WISHES])
def test_change_is_a_note_for_the_courier_that_we_do_not_promise(plan, wish, text):
    step, state, language = says(text)
    assert state["about_change"] == wish and not step.writes and step.status == "waiting"
    assert (f"{state['day'][-2:]} {state['slot'] or ''}".strip() if state["day"] else "day") == plan
    promise, online = TEXT["bring_change"][language].split("{change}"), BUTTON["pay_online"][language]
    assert step.replies[0].startswith(promise[0]) and promise[1] in step.replies[0] and online in step.replies[0]
    assert set(re.findall(r"\d+", step.replies[0])) == {"399", *re.findall(r"\d+", wish)}
    assert not state["prepaid"] and not state["address"]


@pytest.mark.parametrize("wish, text", OTHERWISE, ids=[row[-1] for row in OTHERWISE])
def test_who_pays_online_or_sends_it_back_needs_no_change(wish, text):
    step, state, _ = says(text)
    assert "about_change" not in state and (state["prepaid"], state["rto"]) == (wish == "online", wish == "return")
    assert state["awaiting"] == "confirm" and not step.writes


@pytest.mark.parametrize("text", [row[0] for row in NONE])
def test_what_only_sounds_like_it(text):
    assert asks_for_change(text) == (text, "", "")


@pytest.mark.parametrize("text", [row[-1] for row in WISHES])
def test_that_number_is_no_house_and_no_pincode(text):
    for awaiting in ("address", "line1", "landmark", "pincode"):
        _, state, _ = says(text, "ADDRESS_ISSUE", awaiting=awaiting, asked_address=True)
        assert not state["address"], awaiting


def test_an_address_and_the_wish_in_one_message():
    _, state, _ = says("Flat 12, Rose Villa, Baner Road, near SBI ATM, 411045. And bring change for 500", "ADDRESS_ISSUE")
    assert state["address"] == {"line1": "Flat 12, Rose Villa, Baner Road", "landmark": "SBI ATM", "pincode": "411045"}
    assert state["about_change"] == "change for Rs 500"


# -- whole conversations ------------------------------------------------------------------

@pytest.fixture
def chat(tmp_path):
    return lambda *a, **k: Chat(tmp_path, *a, **k)


def notes(chat: Chat) -> list[str]:
    """What the courier reads in the TMS."""
    with chat.service.db.session() as s:
        return [w.payload["note"] for w in s.query(TmsWrite).filter_by(action="reattempt").order_by(TmsWrite.id)]


def events(chat: Chat, name: str) -> list[str]:
    return [e["detail"] for e in chat.service.timeline(chat.awb) if e["event"] == name]


def story(chat: Chat) -> str:
    return Desk(chat.service).conversation(chat.id)["story"]["text"]


@pytest.mark.parametrize("language, wish, yes", [
    ("en", "tomorrow evening, and bring change for 500", "yes"), ("hinglish", "kal shaam ko, 500 ka chutta le aana", "haan"),
    ("hi", "कल शाम को, 500 का छुट्टा ले आना", "हाँ"), ("ta", "நாளை மாலை, 500 ரூபாய்க்கு சில்லறை கொண்டு வாங்க", "ஆமா")])
def test_the_courier_reads_it_in_the_booking(chat, language, wish, yes):
    c = chat()
    said = c.says(wish)
    change = TEXT["change_for"][language].format(much=500)
    assert TEXT["bring_change"][language].format(change=change) in said and c.booked is None
    c.says(yes)
    assert c.booked == (TUE, "evening") and c.count("REATTEMPT_SCHEDULED") == 1
    assert notes(c) == ["Confirmed by customer on chat. Asks to bring change for Rs 500"]
    assert events(c, "WISH_FOR_THE_COURIER") == ["change for Rs 500"]
    assert "They need change for Rs 500 at the door." in story(c)


def test_a_yes_with_a_new_wish_first_hears_that_we_cannot_promise_it(chat):
    c = chat()
    c.says("tomorrow evening")
    said = c.says("yes, but I only have a 500 note")
    assert "I cannot promise it" in said and "Is this correct?" in said and c.booked is None
    c.says("ok yes, bring change for 500")  # they know now
    assert c.booked == (TUE, "evening") and notes(c) == ["Confirmed by customer on chat. Asks to bring change for Rs 500"]


def test_all_wishes_go_into_one_note(chat):
    c = chat()
    c.says("tomorrow evening, leave it with the guard, call me before coming and bring change for 500", "yes")
    assert notes(c) == ["Confirmed by customer on chat. Asks to leave it with the guard. Asks for a call before coming. "
                        "Asks to bring change for Rs 500"]


@pytest.mark.parametrize("text", ["bring change for 500", "do you have change for 500?", "bring change for 500, come tomorrow evening"])
def test_after_the_booking_a_person_has_to_tell_the_courier(chat, text):
    c = chat()
    c.says("tomorrow evening", "yes")
    said = c.says(text)
    assert c.status == "needs_desk" and "A person will look at it." in said and "noted" not in said and "Pay online" in said
    assert c.count("REATTEMPT_SCHEDULED") == 1 and events(c, "WISH_FOR_THE_COURIER") == ["change for Rs 500"]


def test_after_the_booking_a_call_first_for_the_same_time_is_not_lost_either(chat):
    c = chat()
    c.says("tomorrow evening", "yes", "tomorrow evening, and call me before you come")
    assert c.status == "needs_desk" and c.count("REATTEMPT_SCHEDULED") == 1


def test_what_the_courier_has_been_told_needs_no_person(chat):
    c = chat()
    c.says("tomorrow evening, bring change for 500", "yes")
    said = c.says("bring change for 500")
    assert c.status == "resolved" and "I have noted" in said and c.count("REATTEMPT_SCHEDULED") == 1


def test_a_new_day_with_the_wish_is_a_new_booking_with_the_note(chat):
    c = chat()
    c.says("tomorrow evening", "yes", "make it Wednesday evening, and bring change for 500", "yes")
    assert c.booked == (WED, "evening")
    assert notes(c) == ["Confirmed by customer on chat", "Confirmed by customer on chat. Asks to bring change for Rs 500"]


@pytest.mark.parametrize("language, wish", [("en", "bring change for 500"), ("hinglish", "500 ka chutta le aana"), ("hi", "500 का छुट्टा ले आना"),
                                            ("ta", "500 ரூபாய்க்கு சில்லறை கொண்டு வாங்க")])
def test_the_words_that_we_offer_do_switch_it_to_online_payment(chat, language, wish):
    c = chat()
    assert BUTTON["pay_online"][language] in c.says(wish)
    assert "399" in c.says(BUTTON["pay_online"][language]) and c.shipment["payment_mode"] == "COD"  # not without their yes
    c.says({"en": "yes", "hinglish": "haan", "hi": "हाँ", "ta": "ஆமா"}[language])
    assert c.shipment["payment_mode"] == "PREPAID_PENDING"


def test_who_pays_online_needs_no_cash_and_the_courier_no_change(chat):
    c = chat("COD_NOT_READY")
    c.says("bring change for 500", "pay online", "yes")
    assert "no cash at the door" in c.says("bring change for 500, tomorrow evening")
    c.says("yes")
    assert c.booked == (TUE, "evening") and notes(c) == ["Confirmed by customer on chat"]
    assert "at the door" not in story(c)


def test_a_wish_for_change_does_not_send_it_back(chat):
    c = chat("CUSTOMER_REFUSED")
    c.says("nahi chahiye")
    assert "wapas bhejna" in c.says("haan, 500 ka chutta le aana")  # which of the two?
    assert "Kis din" in c.says("nahi, 500 ka chutta le aana") and c.shipment["status"] == "NDR"


def test_a_brand_without_online_payment_offers_none(chat):
    c = chat()
    Desk(c.service).set_brand(**{**SETTINGS, "actions": ["address", "rto"]}, answers=[], notes="")
    said = c.says("bring change for 500")
    assert "I cannot promise it" in said and "online" not in said.lower()
    said = c.says("I only have a 500 note, can I pay online?")
    assert "change for Rs 500" in said and "Please confirm" not in said
    with c.service.db.session() as s:
        assert not s.get(Conversation, c.id).state["prepaid"]


def test_the_words_of_the_brand_come_first(chat):
    c = chat()
    rule = {"asks": ["bring change", "do you have change for 500"], "says": {"en": "Our couriers carry change for up to Rs 200."}, "person": False}
    save(c, rule)
    said = c.says("do you have change for 500?")
    assert said.count("Our couriers carry change for up to Rs 200.") == 1 and "I have noted" not in said and "Which day" in said
    save(c, {**rule, "person": True})
    assert "Our couriers carry change for up to Rs 200." in c.says("bring change for 500, tomorrow evening")
    assert c.status == "needs_desk" and c.booked is None


def test_a_rule_for_something_else_in_the_same_message_is_said_too(chat):
    c = chat()
    save(c, {"asks": ["open the box before paying"], "says": {"en": "You can open the box after you have paid."}, "person": False})
    said = c.says("bring change for 500, and can I open the box before paying?")
    assert "I have noted for the courier that you need change for Rs 500" in said and "You can open the box after you have paid." in said


def test_a_later_word_about_it_does_not_lose_the_number(chat):
    c = chat()
    c.says("bring change for 500", "tomorrow evening, and please bring change", "yes")
    assert notes(c) == ["Confirmed by customer on chat. Asks to bring change for Rs 500"]
    assert events(c, "WISH_FOR_THE_COURIER") == ["change for Rs 500"]


@pytest.mark.parametrize("text", ["he had no change for my 500 note so he went away", "your rider refused because he had no change",
                                  "I refused, he had no change", "chutta nahi tha to wapas le gaya",
                                  "छुट्टे की वजह से वापस चला गया था", "சில்லறை இல்லைன்னு திரும்பி போயிட்டார்"])
def test_that_he_went_back_for_want_of_change_is_no_wish_for_a_return(text):
    step, state, _ = says(text)
    assert state["about_change"] and not state["rto"] and step.status == "waiting"
