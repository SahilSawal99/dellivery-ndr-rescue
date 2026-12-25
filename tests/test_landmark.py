"""
"Please send a landmark near your home": what people answer to that. landmarks.txt holds 268 answers, in four languages.

What we take here goes to the courier, so "landmark: ok" or "landmark nahi" is worse than none. The answers were written
while the rules were being improved: they show that something stays right and say little about new wording (docs/testing.md).
"""
from time import perf_counter

import pytest

from app import agent
from app.agent import Order
from app.landmark import NONE, place_in
from app.replies import BUTTON, TEXT
from app.understand import understand
from tests.test_answers_to_a_summary import Asked, lists

LISTS = {name.split(":")[0]: lines for name, lines in lists("landmarks.txt").items()}
STREET = "Flat 8, Rose Villa, Baner Road"


class AtTheLandmark:
    """They have sent their street, and we ask for a landmark."""
    def __init__(self, language: str = "en", awaiting: str = "landmark") -> None:
        self.order = Order(brand="Plum", item="Kurta", amount=399, reason="ADDRESS_ISSUE", remark="", city="Pune", line1="B-12, Palm Grove")
        address = {"line1": STREET} if awaiting == "landmark" else {}
        self.state, self.language = agent.new_state() | {"awaiting": awaiting, "address": address}, language

    def says(self, *texts: str) -> agent.Step:
        for text in texts:
            step, self.language = agent.handle(self.order, self.state, text, self.language, lambda pincode: True)
        return step


@pytest.mark.parametrize("text", LISTS["a landmark"])
def test_a_place_is_taken_and_the_street_stays(text):
    chat = AtTheLandmark()
    chat.says(text)
    assert chat.state["address"]["line1"] == STREET and chat.state["address"]["landmark"] not in ("", NONE)
    assert chat.state["awaiting"] == "pincode" and not chat.state["day"]  # "Sunday Market" and "4th pillar" are no days


@pytest.mark.parametrize("text", LISTS["they have none"])
def test_whoever_has_none_is_not_asked_again(text):
    chat = AtTheLandmark()
    chat.says(text)
    assert chat.state["address"] == {"line1": STREET, "landmark": NONE} and chat.state["awaiting"] == "pincode" and not chat.state["rto"]


@pytest.mark.parametrize("text", LISTS["no answer to that"])
def test_what_is_no_answer_goes_into_no_address(text):
    chat = AtTheLandmark()
    step = chat.says(text)
    assert chat.state["address"] == {"line1": STREET} and chat.state["awaiting"] == "landmark" and step.status == "waiting"


@pytest.mark.parametrize("language, unclear, no, without", [
    ("en", "what do you mean by landmark", "NO", "no landmark"),
    ("hinglish", "landmark matlab kya", "NO", "koi landmark nahi"),
    ("hi", "लैंडमार्क मतलब क्या", "नहीं", "कोई लैंडमार्क नहीं"),
    ("ta", "லேண்ட்மார்க்னா என்ன", "இல்லை", "அடையாளம் இல்லை")])
def test_we_explain_once_and_then_go_on_without_one(language, unclear, no, without):
    chat = AtTheLandmark(language)
    assert chat.says(unclear).replies[-1].endswith(TEXT["need_landmark_or_no"][language])
    assert chat.says(no).replies == [TEXT["need_pincode"][language]]
    assert without in chat.says("411045").replies[-1]  # in their language, not "landmark not given"
    chat = AtTheLandmark(language)
    chat.says(unclear, "ok")
    assert chat.state["awaiting"] == "pincode" and chat.state["address"]["landmark"] == NONE


@pytest.mark.parametrize("language", ["en", "hinglish", "hi", "ta"])
def test_the_button_says_that_there_is_none(language):
    chat = AtTheLandmark(language)
    assert agent.suggestions(chat.order, chat.state, "waiting", language) == [BUTTON["no_landmark"][language]]
    chat.says(BUTTON["no_landmark"][language])
    assert chat.state["address"]["landmark"] == NONE


@pytest.mark.parametrize("text, landmark", [
    (f"{STREET}, no landmark, 411045", NONE), (f"{STREET} 411045, there is no landmark", NONE),
    (f"{STREET}, landmark: none, pincode 411045", NONE), (f"{STREET}. Landmark nahi hai. Pin 411045", NONE),
    (f"{STREET}, koi landmark nahi hai, 411045", NONE), (f"{STREET}, landmark edhuvum illa, 411045", NONE),
    (f"{STREET}, landmark - NA, 411045", NONE),
    (f"{STREET}, Landmark - Nakshatra Mall, 411045", "Nakshatra Mall"), (f"{STREET}, landmark Nil Ganga temple, 411045", "Nil Ganga temple"),
    (f"{STREET}, landmark, 411045", None)])
def test_a_whole_address_that_names_no_landmark(text, landmark):
    address = understand(text, city="Pune", expects_address=True).address
    assert address == {"line1": STREET, "pincode": "411045", **({"landmark": landmark} if landmark else {})}


def test_a_building_may_be_called_landmark():
    assert understand("Flat 8, Landmark Heights, Baner Road, near SBI ATM, 411045", city="Pune", expects_address=True).address == {
        "line1": "Flat 8, Landmark Heights, Baner Road", "landmark": "SBI ATM", "pincode": "411045"}


def test_no_landmark_after_the_summary_takes_it_out():
    asked = Asked("ADDRESS_ISSUE", "Flat 302, Shanti Apartments, near SBI ATM, 411021")
    assert "no landmark" in asked.says("there is no landmark").replies[-1] and asked.state["address"]["landmark"] == NONE


def test_greetings_and_complaints_are_no_street():
    for text in ("hello", "thanks", "what?", "I already told you", "you already have my address", "pehle hi bata diya", "please hurry",
                 "बता दिया है", "ஏற்கனவே சொன்னேன்"):
        chat = AtTheLandmark(awaiting="line1")
        chat.says(text)
        assert not chat.state["address"], text
    chat = AtTheLandmark(awaiting="line1")
    chat.says("Hill Road")
    assert chat.state["address"]["line1"] == "Hill Road"


def test_a_long_and_nasty_message_is_read_quickly():
    for part in ("landmark ", "no landmark, ", "the courier knows ", "usko pata hai ", "Aa ", "कूरियर को "):
        started = perf_counter()
        place_in((part * 1000)[:1000] + "~")
        understand((part * 1000)[:1000] + "~", expects_address=True)
        assert perf_counter() - started < 0.5, part
