"""
"Don't bring it", "it says refused, and I never refused it", "I'm not coming home today", "will it be late?", "give it only to
me": messages with a "not", a "refused" or a "late" in them. Some want the parcel sent back, most do not, and none of them is
the plain yes that we wait for. dont_bring.txt holds them, in four languages.

They were written while the rules were being improved, so they show that something stays right and say little about new
wording (for that: docs/testing.md).
"""
from copy import deepcopy

import pytest

from app import agent
from app.agent import Order
from app.leave_with import CALL_FIRST, NOBODY_ELSE
from app.replies import TEXT
from tests.test_answers_to_a_summary import Asked, lists
from tests.test_conversations import TUE, Chat
from tests.test_who_and_why import events, notes, says, story

LISTS = {name: [[part.strip() for part in line.split(" | ")] for line in lines] for name, lines in lists("dont_bring.txt").items()}
ROWS = [row for rows in LISTS.values() for row in rows]
BOOKED = {"awaiting": None, "booked": {"date": "2026-12-22", "slot": "evening"}, "done": ["reattempt"]}


def what_we_do(text: str) -> str:
    step, state, language = says(text)
    said = " ".join(step.replies)
    for not_this in ("not_understood", "redirect", "no_promise", "opt_out_hint"):
        assert TEXT[not_this][language].split("{")[0] not in said, text
    if step.status == "needs_desk":
        return "desk"
    if state["rto"]:
        return "return"
    if state.get("leave_with") == NOBODY_ELSE:
        return "nobody else"
    if state.get("about_call") == CALL_FIRST:
        return "call first"
    if state["day"]:
        return f"{state['day'][-2:]} {state['slot'] or ''}".strip()
    if state["slot"]:
        return state["slot"]
    if state.get("refused"):
        return "not " + " ".join(day[-2:] if day[:2] == "20" else day for day in state["refused"])
    return "time" if TEXT["about_exact_time"][language] in said else "keeps"


@pytest.mark.parametrize("then, text", ROWS, ids=[row[-1] for row in ROWS])
def test_what_we_do_with_it(then, text):
    assert what_we_do(text) == then


@pytest.mark.parametrize("name", LISTS)
def test_none_of_them_is_the_yes_that_we_wait_for(name):
    asked = Asked("CUSTOMER_NOT_REACHABLE", "Wednesday evening")
    assert [text for _, text in LISTS[name] if asked.again().says(text).writes] == []


@pytest.mark.parametrize("name", LISTS)
def test_none_of_them_changes_what_is_booked(name):
    order = Order(brand="Plum", item="Kurta", amount=399, reason="CUSTOMER_NOT_REACHABLE", remark="", city="Pune", line1="x")
    for _, text in LISTS[name]:
        state = agent.new_state() | deepcopy(BOOKED)
        step, _ = agent.handle(order, state, text, "en", lambda pincode: True)
        assert not step.writes and state["booked"] == BOOKED["booked"], text


# -- "I never refused it" ------------------------------------------------------------------

NOT_THEIRS = [
    "I never refused it", "I never cancelled it", "I didn't refuse the parcel", "it says refused", "my brother refused it by mistake",
    "sorry I cancelled it by mistake", "maine kabhi refuse nahi kiya", "galti se cancel ho gaya", "मैंने मना नहीं किया", "गलती से कैंसिल हो गया",
    "naan refuse pannala", "naan cancel pannave illa", "நான் கேன்சல் பண்ணல", "தெரியாம கேன்சல் பண்ணிட்டேன்"]


@pytest.mark.parametrize("text", NOT_THEIRS)
def test_who_never_refused_it_still_has_to_say_yes(text):
    """They keep the order. But whether Wednesday evening suits them, they have not said."""
    asked = Asked("CUSTOMER_NOT_REACHABLE", "Wednesday evening")
    step = asked.says(text)
    assert not step.writes and asked.question == "confirm? day=2026-12-23 slot=evening" and not asked.state["rto"]
    assert [action for action, _ in asked.says("yes").writes] == ["reattempt"]


@pytest.mark.parametrize("text", ["yes, I never refused it", "haan, maine refuse nahi kiya tha", "हाँ, मैंने मना नहीं किया था", "ஆமா, நான் ரெஃப்யூஸ் பண்ணல"])
def test_a_yes_before_it_is_a_yes(text):
    assert [action for action, _ in Asked("CUSTOMER_NOT_REACHABLE", "Wednesday evening").says(text).writes] == ["reattempt"]


@pytest.mark.parametrize("text", [
    "yes who cancelled it", "yes, who cancelled it?", "haan kisne cancel kiya", "हाँ, किसने कैंसिल किया", "ஆமா, யார் கேன்சல் பண்ணது"])
def test_a_question_beside_the_yes_is_answered_first(text):
    asked = Asked("CUSTOMER_NOT_REACHABLE", "Wednesday evening")
    step = asked.says(text)
    assert not step.writes and len(step.replies) == 2 and asked.question == "confirm? day=2026-12-23 slot=evening"


@pytest.mark.parametrize("text", ["don't bring it", "mat laana", "मत लाना", "கொண்டு வராதீங்க"])
def test_dont_bring_it_is_read_out_as_a_return_before_we_write_one(text):
    asked = Asked("CUSTOMER_NOT_REACHABLE", "Wednesday evening")
    assert not asked.says(text).writes and asked.state["rto"] and asked.state["awaiting"] == "confirm"
    assert [action for action, _ in asked.says("yes").writes] == ["rto"]


def test_yes_come_late_is_read_out_as_the_evening_once_more():
    asked = Asked("CUSTOMER_NOT_REACHABLE", "Wednesday evening")
    assert not asked.says("yes, come late").writes and asked.question == "confirm? day=2026-12-23 slot=evening"


# -- who may take it, and a call before ------------------------------------------------------------------

@pytest.fixture
def chat(tmp_path):
    return lambda *a, **k: Chat(tmp_path, *a, **k)


@pytest.mark.parametrize("language, text", [
    ("en", "Tomorrow evening, and don't give it to anyone else"), ("hinglish", "kal shaam, aur kisi aur ko mat dena"),
    ("hi", "कल शाम, और किसी और को मत देना"), ("ta", "நாளைக்கு சாயங்காலம், வேற யார்கிட்டயும் குடுக்காதீங்க")])
def test_only_to_me_goes_to_the_courier_as_a_note(chat, language, text):
    c = chat()
    assert TEXT["nobody_else"][language] in c.says(text) and c.booked is None
    c.says("yes")
    assert c.booked == (TUE, "evening") and notes(c) == ["Confirmed by customer on chat. Asks to give it to nobody else"]
    assert events(c, "WISH_FOR_THE_COURIER") == ["nobody else"]
    assert "They asked the courier to give it to nobody else." in story(c)


def test_who_sends_it_back_gets_no_note_about_who_may_take_it(chat):
    c = chat()
    asked = c.says("don't give it to anyone else, send it back")
    assert asked.startswith(TEXT["confirm"]["en"].split("{")[0]) and "nobody else" not in asked


def test_not_without_a_call_is_a_call_before_coming_and_not_the_opposite(chat):
    c = chat()
    c.says("bina phone kiye mat aana, kal shaam ko aana")
    c.says("haan")
    assert c.booked == (TUE, "evening") and notes(c) == ["Confirmed by customer on chat. Asks for a call before coming"]


@pytest.mark.parametrize("text, note", [
    ("please don't give it to anyone else", "wants it given to nobody else"), ("don't come without calling me", "wants a call before the delivery")])
def test_after_the_booking_a_person_passes_such_a_wish_on(chat, text, note):
    c = chat()
    c.says("tomorrow evening")
    c.says("yes")
    c.says(text)
    assert (c.status, c.booked) == ("needs_desk", (TUE, "evening")) and events(c, "CONVERSATION_NEEDS_DESK") == [note]


# -- a question after the booking ------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "will it be late?", "ok, will it be late?", "who cancelled my order?", "why don't you bring it?", "kya late hoga?", "किसने कैंसिल किया?",
    "லேட் ஆகுமா?"])
def test_a_question_after_the_booking_gets_its_answer_and_no_new_question_for_a_day(text):
    order = Order(brand="Plum", item="Kurta", amount=399, reason="CUSTOMER_NOT_REACHABLE", remark="", city="Pune", line1="x")
    state = agent.new_state() | deepcopy(BOOKED)
    step, language = agent.handle(order, state, text, "en", lambda pincode: True)
    assert state["awaiting"] == "change" and agent.when(agent.date(2026, 12, 22), "evening", language) in step.replies[-1]
