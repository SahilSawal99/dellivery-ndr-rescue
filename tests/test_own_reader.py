"""Our own small reader: how well it reads, what it may cause, and when it keeps quiet. evals/unseen.py has the figures."""
import json
from copy import deepcopy
from dataclasses import replace
from itertools import product

import pytest

from app import agent, own_reader
from app.desk import Desk
from app.knowledge import ABOUT
from app.masking import is_private
from app.reader import INTENTS, Reading
from app.replies import LANGUAGES, TEXT
from evals import train_reader, unseen
from tests.test_conversations import Chat
from tests.test_reader import ORDER, PUZZLE, PUZZLES, STAGES, FakeReader, handle, reach


@pytest.fixture
def chat(tmp_path):
    return Chat(tmp_path)


def events(chat):
    return [(e["event"], e["detail"]) for e in chat.service.timeline(chat.awb)]


# -- how well it reads -------------------------------------------------------------------------

def test_it_was_trained_on_the_examples_in_this_repository():
    model = json.loads(own_reader.FILE.read_text(encoding="utf-8"))
    assert model["examples"] == train_reader.fingerprint(), "run python -m evals.train_reader"
    assert set(model["meanings"]) == {*INTENTS, *ABOUT}


def test_it_still_reads_messages_it_never_saw():
    rows = unseen.messages()
    read = [row for row in rows if row["read"]]
    assert sum(row["rules"] == row["intent"] for row in rows) >= 70
    assert sum(row["both"] == row["intent"] for row in rows) >= 145
    assert sum(row["read"] != row["intent"] for row in read) <= 3 and len(read) >= 70


def test_the_chances_add_up_to_one():
    for text in ("wife ne mana kar diya", "zzz", ""):
        assert sum(own_reader.own_reader.chances(text).values()) == pytest.approx(1)


@pytest.mark.parametrize("text", [PUZZLE, "asdf qwer", "🙂", "", "the the the", "अरे"])
def test_it_keeps_quiet_when_it_is_not_sure(text):
    assert own_reader.read(text) is None


def test_it_never_closes_a_chat_on_a_guess(monkeypatch):
    monkeypatch.setattr(own_reader.OwnReader, "chances", lambda self, text: {"angry": 0.99, "return": 0.01})
    assert own_reader.read("anything") is None


# -- a whole conversation, with no AI model ----------------------------------------------------------

def test_an_unclear_message_is_read_confirmed_and_done(chat):
    assert "send the order back. Is this correct?" in chat.says("my wife bought the same thing already so no use now")
    assert chat.shipment["status"] == "NDR"  # it was a guess, and only the customer can say yes
    chat.says("yes")
    assert chat.shipment["status"] == "RTO_CONFIRMED"
    assert ("APP_READ", "does not want it, 99% sure") in events(chat)


def test_it_is_free_and_routine(chat):
    chat.says("my wife bought the same thing already so no use now")
    desk = Desk(chat.service)
    assert desk.metrics()["ai_readings"] == 0 and desk.dashboard()["activity"] == []


@pytest.mark.parametrize("text, about", [
    ("are you a robot", "robot"), ("kahin ye fraud to nahi", "genuine"), ("how did you get my number", "privacy"),
    ("why was it not delivered", "why"), ("क्या आप मशीन हैं", "robot"), ("இது ஏமாத்து வேலையா", "genuine")])
def test_a_question_on_the_side_is_answered_and_ours_is_asked_again(chat, text, about):
    language = {"kahin": "hinglish", "क्या": "hi", "இது": "ta"}.get(text.split()[0], "en")
    said = chat.says(text)
    assert said.startswith(TEXT[f"about_{about}"][language].split("{")[0])
    assert said.endswith(TEXT["ask_CUSTOMER_NOT_REACHABLE"][language])


def test_questions_on_the_side_do_not_end_at_the_desk(chat):
    for text in ("are you a robot", "is this a scam", "how did you get my number", "are you a robot"):
        assert "person will look at it" not in chat.says(text)
    chat.says("tomorrow evening", "yes")
    assert chat.booked
    assert "automated assistant" in chat.says("are you a robot")


def test_every_question_has_an_answer_in_every_language():
    for name in ABOUT:
        assert set(TEXT[f"about_{name}"]) == set(LANGUAGES)


# -- what a reading may cause ---------------------------------------------------------------------------

@pytest.mark.parametrize("stage", STAGES)
def test_a_question_on_the_side_changes_nothing_about_the_delivery(stage):
    order, state = reach(stage)
    plan = ("day", "slot", "address", "prepaid", "rto", "done", "booked")
    for name, text in product(ABOUT, PUZZLES):
        after = deepcopy(state)
        step, _ = handle(order, after, text, ask_ai=lambda *_, n=name: Reading(n))
        assert step.writes == [] and step.replies and step.status not in (agent.OPTED_OUT, agent.CLOSED)
        assert [after[key] for key in plan] == [state[key] for key in plan], (stage, name)


def test_the_ai_model_goes_first_and_ours_only_fills_in():
    text = "my wife bought the same thing already so no use now"
    order, state = reach("start")
    assert handle(order, deepcopy(state), text, ask_ai=lambda *_: Reading("person"))[0].reading == Reading("person")
    assert handle(order, deepcopy(state), text, ask_ai=lambda *_: Reading("unclear"))[0].reading == Reading("unclear")
    assert handle(order, deepcopy(state), text, ask_ai=lambda *_: None)[0].reading == Reading("return", by="app")


def test_a_private_message_is_read_here_and_never_sent(chat):
    chat.service.reader = FakeReader(Reading("deliver"))
    text = "I am in hospital after an operation, nobody will be home that day"
    assert is_private(text) and "Which day" in chat.says(text)
    assert chat.service.reader.asked == [] and ("APP_READ", "wants another time, 93% sure") in events(chat)


@pytest.mark.parametrize("text", ["pasand nahi aaya to kya fayda", "my wife bought the same thing already so no use now"])
def test_a_guess_does_not_put_a_booked_delivery_in_doubt(text):
    order, state = reach("booked")
    step, _ = handle(order, state, text)
    assert "send the order back" not in " ".join(step.replies) and state["booked"] and not state["rto"]


def test_an_address_is_not_taken_for_something_else():
    order, state = replace(ORDER, reason="ADDRESS_ISSUE"), agent.new_state() | {"awaiting": "start"}
    assert handle(order, state, "my wife bought the same thing already so no use now")[0].reading is None
