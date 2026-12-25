"""
"Hindi please", "I can't read English", "kannada gotta?". We answer in the language that a customer writes in, and in the
one that they ask for. languages.txt holds the messages; most were written while the rules were being improved.
"""
import pytest

from app import agent
from app.agent import Order
from app.brands import STANDARD, Rules
from app.languages import asked_language
from app.replies import TEXT
from app.understand import detect_language
from tests.test_answers_to_a_summary import lists
from tests.test_conversations import TUE, Chat

ROWS = [[part.strip() for part in line.split("|", 1)] for lines in lists("languages.txt").values() for line in lines]
ORDER = Order(brand="Plum", item="Kurta", amount=399, reason="CUSTOMER_NOT_REACHABLE", remark="", city="Pune", line1="x", name="Asha")
DAY = {"en": "Which day should we come?", "hinglish": "Kis din aayein?", "hi": "किस दिन आएँ?", "ta": "எந்த நாள் வரலாம்?"}


class Talk:
    """One chat without a server. The first message went out in English."""
    def __init__(self, rules: Rules = STANDARD, **state) -> None:
        self.rules, self.language = rules, "en"
        self.state = {**agent.new_state(), "awaiting": "start", **state}

    def says(self, *texts: str) -> agent.Step:
        for text in texts:
            step, self.language = agent.handle(ORDER, self.state, text, self.language, lambda pincode: True, self.rules)
        return step


@pytest.mark.parametrize("language, text", ROWS, ids=[text for _, text in ROWS])
def test_which_language_they_ask_for(language, text):
    assert (asked_language(text, detect_language(text), "Pune")[0] or "-") == language


@pytest.mark.parametrize("text, language", [("Hindi please", "hi"), ("Hindi me baat karo", "hinglish"), ("can you write in Tamil?", "ta")])
def test_who_cannot_read_our_first_message_gets_it_in_their_language(text, language):
    talk = Talk()
    step = talk.says(text)
    assert not step.writes and step.status == "waiting" and talk.state["unclear"] == 0
    assert step.replies == [agent.opening(ORDER, language, None, STANDARD)]


def test_what_they_asked_for_holds_until_they_write_in_other_letters():
    talk = Talk()
    talk.says("Hindi please")
    assert talk.says("tomorrow").replies[0].startswith("मंगलवार 22 दिसंबर")
    assert "मंगलवार 22 दिसंबर, शाम" in talk.says("evening").replies[0]
    assert "செவ்வாய் 22 டிசம்பர்" in talk.says("ஒரு நிமிஷம்").replies[-1]  # they write Tamil now
    assert talk.says("English please").replies[0].startswith("Please confirm: delivery on Tuesday 22 Dec, evening")


@pytest.mark.parametrize("text, language", [("Hindi me batao, kal shaam ko aa jao", "hinglish"), ("Tamil please. Come tomorrow evening", "ta"),
                                            ("I can't read Hindi, come tomorrow evening", "en")])
def test_the_wish_beside_it_is_not_lost(text, language):
    talk = Talk()
    step = talk.says(text)
    assert (talk.state["day"], talk.state["slot"], talk.state["awaiting"]) == (TUE, "evening", "confirm")
    assert step.replies[0].startswith(TEXT["confirm"][language].split("{")[0])


def test_a_language_is_no_yes_and_books_nothing(tmp_path):
    chat = Chat(tmp_path)
    chat.says("tomorrow evening")
    assert "मंगलवार 22 दिसंबर, शाम" in chat.says("Hindi please") and chat.booked is None
    assert "बुक" in chat.says("yes") and chat.booked == (TUE, "evening")  # "yes" is in both, so we stay with Hindi
    assert "booked for Tuesday 22 Dec" in chat.says("English please") and chat.count("REATTEMPT_SCHEDULED") == 1


def test_after_a_return_they_hear_that_it_is_done_in_their_language():
    talk = Talk(awaiting=None, rto=True, done=["rto"])
    step = talk.says("हिंदी में लिखिए")
    assert step.replies == [TEXT["done_rto"]["hi"]] and not step.writes and step.status == "resolved"


def test_who_asks_for_a_language_that_we_do_not_write_hears_which_ones_we_do_and_then_gets_a_person():
    talk = Talk()
    said = " ".join(talk.says("do you speak Marathi?").replies)
    assert said.startswith("I can write in English, Hindi and Tamil. ") and "morning, afternoon or evening" in said
    assert talk.says("marathi please").status == "waiting"
    step = talk.says("Marathi!!")
    assert (step.status, step.note) == ("needs_desk", "asks for a language that we do not write")


@pytest.mark.parametrize("answer", ["ok", "yes", "theek hai", "ஆமா"])
def test_an_ok_to_that_person_is_no_yes_to_our_old_question(answer):
    talk = Talk(awaiting="confirm", day=TUE, slot="evening")
    assert talk.says("do you speak Marathi?", "marathi please", "Telugu lo matladandi").status == "needs_desk"
    step = talk.says(answer)
    assert not step.writes and step.status == "needs_desk"


def test_and_any_wish_starts_the_count_again():
    talk = Talk()
    talk.says("do you speak Marathi?", "marathi please", "tomorrow")
    assert talk.state["day"] == TUE and talk.says("Marathi?").status == "waiting"


def test_a_brand_that_does_not_write_it_says_so():
    talk = Talk(Rules(languages=("en", "hi")))
    assert talk.says("Tamil please").replies[0].startswith("I can write in English and Hindi. ")
    assert "language" not in talk.state
    assert DAY["en"] in talk.says("I want it").replies[0]
