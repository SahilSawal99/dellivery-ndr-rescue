"""
Messages that sound alike and mean different things: "stop messaging me" and "stop the courier", "cancel it" and "I never
cancelled it", "I have no cash" and "I'll arrange cash". what_they_mean.txt holds them, in four languages.

They were written while the rules were being improved, so they show that something stays right, and say nothing about new
wording (for that: docs/ai-evaluation.md).
"""
from copy import deepcopy

import pytest

from app import agent
from app.agent import Order
from tests.test_answers_to_a_summary import lists

MESSAGES = lists("what_they_mean.txt")


class Asks:
    """Our first message has gone out, and now they answer."""
    def __init__(self, reason: str = "CUSTOMER_NOT_REACHABLE") -> None:
        self.order = Order(brand="Plum", item="Kurta", amount=399, reason=reason, remark="", city="Pune", line1="B-12, Palm Grove")
        self.state = {**agent.new_state(), "awaiting": "start"}

    def says(self, *texts: str) -> agent.Step:
        for text in texts:
            step, _ = agent.handle(self.order, self.state, text, "en", lambda pincode: True)
        return step


def messages(name: str, at_least: int) -> list[str]:
    assert len(MESSAGES[name]) >= at_least
    return MESSAGES[name]


def test_who_tells_us_to_stop_writing_is_never_written_to_again():
    missed = [text for text in messages("stop writing to me", 105) if Asks().says(text).writes != [("opt_out", {})]]
    assert missed == []


def test_an_opt_out_cannot_be_taken_back_so_nothing_else_counts_as_one():
    stopped = [text for text in messages("stop, but not the messages", 45) if Asks().says(text).writes]
    assert stopped == []


def test_who_wants_the_parcel_and_no_messages_keeps_the_parcel_and_hears_how_to_stop_us():
    """After an opt-out the TMS books nothing more. So "don't message, just come tomorrow" must not be one."""
    for text in messages("do not write, just bring it", 20):
        asks = Asks()
        step = asks.says(text)
        assert not step.writes and asks.state["awaiting"] in ("day", "slot", "confirm") and "STOP" in step.replies[-1], text
    for text in messages("do not write at that hour", 8):
        asks = Asks()
        step = asks.says(text)
        assert not step.writes and asks.state["day"] is None and "STOP" in step.replies[-1], text


def test_never_again_is_an_opt_out_whatever_else_they_want():
    for text in messages("never write again, whatever else they want", 15):
        step = Asks().says(text)
        assert step.writes == [("opt_out", {})], text
    assert Asks().says("never message me again, just deliver it tomorrow evening").note == "but wants the parcel 2026-12-22 evening"
    assert Asks().says("stop messaging me, I don't want the parcel").note == ""


def test_another_number_is_no_opt_out_and_a_person_changes_it():
    step = Asks().says("don't contact me on this number, use 98765 43210")
    assert not step.writes and step.status == "needs_desk"


def test_a_person_instead_of_a_machine_and_a_machine_that_goes_back():
    assert [text for text in messages("a person, not a machine", 19) if Asks().says(text).status != "needs_desk"] == []
    for text in messages("I do not want the machine that I ordered", 6):
        asks = Asks()
        assert asks.says(text).status == "waiting" and asks.state["rto"], text


@pytest.mark.parametrize("text", ["STOP! Don't send it back", "STOP, I want my parcel", "har ghante message mat bhejo, band karo ye"])
def test_a_stop_that_may_mean_something_else_is_asked_about(text):
    asks = Asks("CUSTOMER_REFUSED")
    assert not asks.says(text).writes and asks.state["awaiting"] == "stop"
    assert asks.says("STOP").writes == [("opt_out", {})]


def test_who_never_refused_it_is_asked_for_a_day_and_not_whether_to_send_it_back():
    wrong = []
    for text in messages("I never refused it", 60):
        asks = Asks("CUSTOMER_REFUSED")
        step = asks.says(text)
        if step.status != "waiting" or asks.state["rto"] or asks.says("tomorrow evening").status != "waiting" or asks.state["awaiting"] != "confirm":
            wrong.append(text)
    assert wrong == []


@pytest.mark.parametrize("reason", ["CUSTOMER_REFUSED", "CUSTOMER_NOT_REACHABLE"])
def test_do_not_send_it_back_is_the_opposite_of_send_it_back(reason):
    """Our first question may be "would you still like it?". Then "return nahi karna hai" has a no in it, and means yes."""
    for text in messages("don't send it back", 28):
        asks = Asks(reason)
        asks.says(text)
        assert asks.state["awaiting"] == "day" and not asks.state["rto"], text
    for text in [*messages("send it back", 16), "I did not cancel, but now I don't want it", "maine cancel kiya tha, phir kyun aaye"]:
        asks = Asks(reason)
        assert not asks.says(text).writes and asks.state["rto"], text


@pytest.mark.parametrize("reason", ["CUSTOMER_REFUSED", "CUSTOMER_NOT_REACHABLE", "COD_NOT_READY"])
def test_i_do_not_need_it_any_more_is_about_the_order_unless_they_name_something_else(reason):
    for text in messages("I do not need it any more", 20):
        asks = Asks(reason)
        assert not asks.says(text).writes and asks.state["rto"], text
        assert asks.says("yes").writes[0][0] == "rto", text
    for text in messages("no need of something else", 12):
        asks = Asks("CUSTOMER_NOT_REACHABLE")
        assert not asks.says(text).writes and not asks.state["rto"], text


@pytest.mark.parametrize("text", ["not needed", "no need", "zaroorat nahi", "ज़रूरत नहीं है", "தேவையில்லை", "theva illa"])
def test_not_needed_is_about_the_landmark_if_we_had_asked_for_one(text):
    asks = Asks("ADDRESS_ISSUE")
    asks.says("14, Gandhi Street")
    assert asks.state["awaiting"] == "landmark"
    asks.says(text)
    assert asks.state["awaiting"] == "pincode" and not asks.state["rto"]


@pytest.mark.parametrize("name, online, at_least", [("I pay cash after all", False, 30), ("still no cash", True, 14)])
def test_cash_or_online_is_what_they_said_last(name, online, at_least):
    asks, wrong = Asks("COD_NOT_READY"), []
    asks.says("Can I pay online?")
    assert asks.state["prepaid"]
    for text in messages(name, at_least):
        chat = deepcopy(asks)
        chat.says(text)
        if (chat.state["prepaid"], chat.state["day"], chat.state["slot"]) != (online, "2026-12-22", "evening"):
            wrong.append(text)
    assert wrong == []


def booked_for_tuesday_and_asked_about_thursday() -> Asks:
    asks = Asks()
    asks.state |= {"awaiting": "confirm", "day": "2026-12-24", "slot": "morning",
                   "booked": {"date": "2026-12-22", "slot": "evening"}, "done": ["reattempt"]}
    return asks


def test_leaving_it_as_it_was_booked_changes_nothing():
    wrong = []
    for text in messages("leave it as it was booked", 145):
        asks = booked_for_tuesday_and_asked_about_thursday()
        step = asks.says(text)
        if step.writes or asks.state["day"] or asks.state["rto"] or " 22" not in " ".join(step.replies):  # "stays booked for Tuesday 22 Dec"
            wrong.append((text, step.writes or step.replies))
    assert wrong == []


@pytest.mark.parametrize("text", ["no change", "no changes needed", "don't change anything", "my mistake, no change"])
def test_no_change_may_be_about_either_plan_so_we_ask_again(text):
    asks = booked_for_tuesday_and_asked_about_thursday()
    step = asks.says(text)
    assert not step.writes and "Please confirm: delivery on Thursday 24 Dec, morning" in step.replies[0]


def test_without_a_booking_leave_it_is_no_answer_to_the_summary():
    for text in ("leave it", "rehne do", "रहने दो", "விடுங்க"):
        asks = Asks()
        asks.says("tomorrow evening")
        assert not asks.says(text).writes, text


def test_thanking_us_for_the_help_does_not_call_a_person():
    assert [text for text in messages("thanks for the help", 15) if Asks().says(text).status == "needs_desk"] == []


@pytest.mark.parametrize("reason", ["CUSTOMER_REFUSED", "CUSTOMER_NOT_REACHABLE"])
def test_a_wrong_number_goes_to_a_person_unless_it_only_explains_why_they_never_ordered(reason):
    """The client: some say "I never ordered this". If they insist, we mark RTO."""
    for text in messages("never ordered, so the number is wrong", 6):
        asks = Asks(reason)
        assert not asks.says(text).writes and asks.state["rto"], text
    for text in messages("wrong number", 6):
        assert Asks(reason).says(text).status == "needs_desk", text
