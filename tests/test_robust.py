"""
Nothing that a customer writes may break the agent. This is a part of `python -m evals.robust`, which does all of it in about a
minute: here every message we know comes at one point of a conversation, there at all 25.
"""
import pytest

from app import agent
from evals import robust

MESSAGES, PLACES = robust.known_messages(), list(robust.PLACES)


@pytest.mark.parametrize("part", range(4))
def test_every_message_gets_a_whole_answer_wherever_it_comes(part):
    asked = [(PLACES[n % len(PLACES)], text) for n, text in enumerate(MESSAGES)][part::4]
    assert len(asked) > 1100 and [f"{place} {text}: {wrong}" for place, text in asked if (wrong := robust.at(place, text))] == []


@pytest.mark.parametrize("part", range(4))
def test_random_conversations_write_only_what_was_in_the_question(part):
    talks = [robust.conversation(seed, MESSAGES) for seed in range(part, 700, 4)]
    assert [fault for _, faults in talks for fault in faults] == [] and sum(written for written, _ in talks) > 50


def test_the_check_finds_what_it_looks_for():
    asks = agent.new_state() | {"awaiting": "confirm"}
    assert robust.unfit(agent.Step(["Please confirm: . Is this correct?"]), asks) == "a half-empty text"
    assert robust.unfit(agent.Step(["Is this correct?"]), asks) == "a question about nothing" and robust.unfit(agent.Step(), asks) == "silent"
    assert robust.unfit(agent.Step(["A person will look at it."], status="needs_desk"), asks | {"day": "2026-12-22"}).startswith("with a person")
    tuesday = {"date": "2026-12-22", "slot": "evening"}
    assert robust.was_asked("reattempt", tuesday, "delivery on Tuesday 22 Dec, evening")
    assert not robust.was_asked("reattempt", tuesday, "delivery on Tuesday 22 Dec, morning")
    ours = {"line1": robust.STREET, "landmark": "not given", "pincode": "600045"}
    question = "Please confirm: your address as we have it, with pincode 600045. Is this correct?"
    assert robust.was_asked("address", ours, question)
    for other in ({"pincode": "600046"}, {"line1": "Flat 8"}, {"landmark": "SBI"}):
        assert not robust.was_asked("address", {**ours, **other}, question)
    assert robust.can_come(tuesday) and not robust.can_come({"date": "2026-12-27", "slot": "evening"})
    booked = agent.new_state() | {"awaiting": None, "booked": tuesday, "leave_with": "with the guard"}
    assert robust.never_told(booked, "Confirmed by customer on chat") == ["Asks to leave it with the guard"]
    assert robust.never_told(booked, "Confirmed by customer on chat. Asks to leave it with the guard") == []
    assert robust.never_told(booked | {"with_desk": True}, "") == robust.never_told(booked | {"awaiting": "confirm", "prepaid": True}, "") == []
