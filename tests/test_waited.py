"""
"I have been waiting for 4 days", "abhi tak nahi aaya", "why is my order so late": people who still want the parcel.
waited.txt holds the messages, in four languages.

They were written while the rules were being improved, so they show that something stays right and say little about new
wording (for that: docs/testing.md).
"""
from copy import deepcopy
from datetime import timedelta
from time import perf_counter

import pytest

from app import agent, dates
from app.agent import Order
from app.replies import TEXT
from app.understand import detect_language, understand
from app.waited import without_the_wait
from tests.test_answers_to_a_summary import Asked, lists
from tests.test_who_and_why import says

LISTS = {name.split(":")[0]: [[part.strip() for part in line.split(" | ")] for line in lines] for name, lines in lists("waited.txt").items()}
WAITED = [row for name in ("how long they have waited", "nothing has come yet", "so late") for row in LISTS[name]]
OTHERS = LISTS["something else has not come, or is late"]
PLAIN = [text for plan, _, text in WAITED if plan == "day"]  # they say nothing else
BOOKED = {"awaiting": None, "booked": {"date": "2026-12-22", "slot": "evening"}, "done": ["reattempt"]}
ADDRESS = {"line1": "Flat 8, Rose Villa, Baner Road", "landmark": "Orchid Hotel", "pincode": "411045"}


def is_sorry(step: agent.Step, language: str) -> bool:
    return step.replies[0] == TEXT["sorry_for_the_wait"][language]


def plan(state: dict) -> str:
    return f"{state['day'][-2:]} {state['slot'] or ''}".strip() if state["day"] else state["slot"] or "day"


@pytest.mark.parametrize("then, sorry, text", WAITED, ids=[row[-1] for row in WAITED])
def test_we_say_sorry_and_go_on_with_the_day(then, sorry, text):
    step, state, language = says(text)
    assert (plan(state), is_sorry(step, language)) == (then, sorry == "sorry")
    assert step.status == "waiting" and not state["address"] and not state["rto"] and not state.get("refused")
    assert then != "day" or state["awaiting"] == "day"


@pytest.mark.parametrize("then, sorry, text", OTHERS, ids=[row[-1] for row in OTHERS])
def test_a_salary_or_a_call_that_did_not_come_is_no_parcel(then, sorry, text):
    step, state, language = says(text)
    does = "desk" if step.status == "needs_desk" else "return" if state["rto"] else "asks" if state["awaiting"] == "start" else plan(state)
    assert (does, is_sorry(step, language)) == (then, sorry == "sorry")


@pytest.mark.parametrize("reason, before, then", [
    ("ADDRESS_ISSUE", {"awaiting": "start"}, "address"),
    ("CUSTOMER_REFUSED", {"awaiting": "start"}, "day"),  # "not received yet" is no wish to send it back
    ("COD_NOT_READY", {"awaiting": "start"}, "day"),
    ("CUSTOMER_NOT_REACHABLE", {"awaiting": "slot", "day": "2026-12-22"}, "slot"),
    ("CUSTOMER_NOT_REACHABLE", {"awaiting": "confirm", "day": "2026-12-22", "slot": "evening"}, "confirm"),
    ("ADDRESS_ISSUE", {"awaiting": "confirm", "asked_address": True, "address": ADDRESS}, "confirm"),
    ("ADDRESS_ISSUE", {"awaiting": "landmark", "address": {"line1": "Flat 8, Rose Villa, Baner Road"}}, "landmark"),
    ("CUSTOMER_NOT_REACHABLE", BOOKED, "change"),  # they hear for when it is booked
    ("CUSTOMER_NOT_REACHABLE", {**BOOKED, "booked": {"date": "2026-12-19", "slot": "evening"}}, "desk")])  # nobody came then
def test_at_any_other_point_it_changes_nothing(reason, before, then):
    order = Order(brand="Plum", item="Kurta", amount=399, reason=reason, remark="", city="Pune", line1="x")
    for text in PLAIN:
        state = agent.new_state() | deepcopy(before)
        step, _ = agent.handle(order, state, text, "en", lambda pincode: True)
        assert not step.writes and ("desk" if step.status == "needs_desk" else state["awaiting"]) == then, text
        same = {part: (agent.new_state() | before)[part] for part in ("day", "slot", "address", "rto", "prepaid", "booked")}
        assert then == "desk" or same == {part: state[part] for part in same}, text


@pytest.mark.parametrize("text", [
    "yes, I've been waiting for 3 days", "haan, 3 din se wait kar raha hu", "हाँ, 3 दिन से इंतज़ार कर रहा हूँ", "ஆம், 3 நாளா வெயிட் பண்றேன்"])
def test_a_yes_with_a_complaint_about_the_wait_is_a_yes(text):
    assert [action for action, _ in Asked("CUSTOMER_NOT_REACHABLE", "Wednesday evening").says(text).writes] == ["reattempt"]


def test_a_no_with_a_complaint_about_the_wait_is_a_no():
    asked = Asked("CUSTOMER_NOT_REACHABLE", "Wednesday evening")
    assert not asked.says("no, I have been waiting for 3 days").writes and asked.state["awaiting"] == "what"


def test_three_days_of_waiting_are_no_wish_for_the_24th():
    for text in ("3 din se wait kar raha hu", "waiting for 3 days", "3 நாளா காத்துட்டு இருக்கேன்", "3 naala wait panren"):
        assert understand(text).day is None, text
    for text in ("3 din baad aana", "come after 3 days", "3 naal kalichu vaanga", "3 நாள் கழிச்சு வாங்க"):
        assert understand(text).day == dates.today() + timedelta(days=3), text


@pytest.mark.parametrize("language, texts", [
    ("ta", ["parcel innum varala", "nethu varen nu sonneenga", "naan veetla iruken", "marupadiyum vaanga", "yen late", "enaku theriyala"]),
    ("hinglish", ["kitne din ho gaye", "maine bola tha", "bahut late kar diya", "dobara try karke dekho", "hamare ghar koi aaya tha"]),
    ("en", ["my order is late", "same time please", "main road is closed"])])
def test_which_language_that_is(language, texts):
    for text in texts:
        assert detect_language(text) == language, text


def test_a_long_and_nasty_message_is_read_quickly():
    for part in ("mera order abhi tak ", "yen ", "still not ", "waiting for ", "3 din se ", "இன்னும் ", "अभी तक ", "my order not "):
        started = perf_counter()
        without_the_wait((part * 1000)[:1000] + "~")
        assert perf_counter() - started < 0.5, part
