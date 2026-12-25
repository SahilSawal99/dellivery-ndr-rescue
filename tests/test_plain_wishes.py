"""
"Deliver it", "mera parcel bhej do", "can you send it again?": they want the parcel and say no day, so we ask for one. And
"tomorrow, or cancel it" is a wish for tomorrow. plain_wishes.txt holds the messages, with those that only sound alike.
"""
import pytest

from app import agent
from app.bring_it import without_or_else
from app.replies import TEXT
from tests.test_answers_to_a_summary import Asked, lists
from tests.test_conversations import TUE, Chat
from tests.test_who_and_why import REASONS, says

LISTS = {name.split(":")[0]: lines for name, lines in lists("plain_wishes.txt").items()}


def rows(name: str) -> list[list[str]]:
    return [[part.strip() for part in line.split("|", 1)] for line in LISTS[name]]


def what_it_is(text: str) -> str:
    step, state, language = says(text)
    said = " ".join(step.replies)
    if step.status != "waiting":
        return "person" if step.status == "needs_desk" else step.status
    if state["rto"] or state["prepaid"]:
        return "return" if state["rto"] else "online"
    if state["day"]:
        return f"{state['day'][-2:]} {state['slot'] or ''}".strip()
    if TEXT["no_promise"][language][:20] in said:
        return "discount"
    if state["awaiting"] == "start":
        return "about" if "Plum" in said else "not a wish"
    return {"line1": "address"}.get(state["awaiting"], state["awaiting"])


@pytest.mark.parametrize("text", LISTS["deliver it"] + LISTS["can you send it again?"])
def test_a_plain_wish_gets_the_question_for_the_day(text):
    step, state, language = says(text)
    assert (step.status, state["unclear"], state["rto"]) == ("waiting", 0, False)
    if state["day"]:  # "soon": the first time that we have
        assert (state["day"], state["slot"], state["awaiting"]) == ("2026-12-21", "morning", "confirm")
    else:
        assert state["awaiting"] == "day" and TEXT["not_understood"][language] not in " ".join(step.replies)


@pytest.mark.parametrize("reason, then", [("CUSTOMER_REFUSED", "day"), ("COD_NOT_READY", "day"), ("ADDRESS_ISSUE", "line1")])
def test_for_every_reason_it_leads_to_what_we_need_next(reason, then):
    assert reason in REASONS
    wrong = [text for text in LISTS["deliver it"] if says(text, reason)[1]["awaiting"] not in (then, "confirm", "address")]
    assert wrong == []


def test_at_the_summary_it_is_no_yes_and_no_change():
    """"Send it" may be a yes to "Tuesday evening?", and "bring it soon" is not. So only a plain yes books."""
    asked = Asked("CUSTOMER_NOT_REACHABLE", "Wednesday evening")
    for text in LISTS["can you send it again?"]:
        assert not asked.again().says(text).writes, text


@pytest.mark.parametrize("text", LISTS["my order"])
def test_who_only_names_the_order_hears_what_this_is_about(text):
    step, state, _ = says(text)
    assert "Plum" in step.replies[0] and state["awaiting"] == "start" and state["unclear"] == 0


@pytest.mark.parametrize("kind, text", rows("it sounds like a wish"), ids=[row[1] for row in rows("it sounds like a wish")])
def test_what_only_sounds_like_a_wish(kind, text):
    assert what_it_is(text) == kind


@pytest.mark.parametrize("day, text", rows("tomorrow, or cancel it"), ids=[row[1] for row in rows("tomorrow, or cancel it")])
def test_a_return_that_is_only_the_other_way_out_is_none(day, text):
    assert what_it_is(text) == day


@pytest.mark.parametrize("text", [
    "don't give it to anyone else, send it back", "Give me a discount or cancel it", "Cancel it or send it back", "come on Wednesday or Thursday"])
def test_these_stay_as_they_were_written(text):
    assert without_or_else(text) == text


def test_the_threat_books_nothing_and_the_wish_is_booked(tmp_path):
    chat = Chat(tmp_path)
    assert "Tuesday 22 Dec, evening" in chat.says("Come tomorrow evening, otherwise cancel the order") and chat.booked is None
    chat.says("yes")
    assert chat.booked == (TUE, "evening") and chat.shipment["status"] != "RTO_INITIATED"
    assert agent.RESOLVED == chat.status
