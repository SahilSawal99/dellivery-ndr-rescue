"""
Days and times that do not suit. What the customer refuses is not offered again, in our text or on the buttons, until
they name it themselves. And "before 12" is the morning, "5 baje ke baad mat aana" the afternoon.

days_and_times.txt holds the first messages. Most were used to write the rules, so they show that something stays
right and say little about new wording. For that, see "Days and hours that do not suit" in docs/testing.md.
"""
import time
from pathlib import Path

import pytest

from app import agent, dates
from app.agent import Order, day_name
from app.brands import STANDARD
from app.db import Conversation
from app.desk import Desk
from app.replies import LANGUAGES, SLOT, TEXT
from app.understand import understand
from tests.test_conversations import THU, TUE, WED, Chat, set_time

ORDER = Order(brand="Plum", item="Kurta", amount=399, reason="CUSTOMER_NOT_REACHABLE", remark="", city="Pune",
              line1="B-12, Palm Grove, Wakad", name="Asha")
MESSAGES = [[part.strip() for part in line.split("|", 1)]
            for line in Path(__file__).with_name("days_and_times.txt").read_text(encoding="utf-8").splitlines() if "|" in line]


def days_in(text: str, lang: str) -> list[str]:
    return [str(day.day) for day in dates.bookable_days() if day_name(day, lang) in text]


def offers(text: str) -> str:
    """What the agent asks after this first message, as days_and_times.txt writes it. The buttons have to offer the same."""
    state = {**agent.new_state(), "awaiting": "start"}
    say = lambda text, lang: agent.handle(ORDER, state, text, lang, lambda pincode: True, STANDARD)
    buttons = lambda lang: " / ".join(agent.suggestions(ORDER, state, step.status, lang, STANDARD))
    step, lang = say(text, "en")
    assert not step.writes  # nothing is ever written after one message
    day = (state["day"] or "")[-2:]
    if state["awaiting"] != "day":
        return {"confirm": f"confirm {day} {state['slot']}", "slot": f"slot? {day}", "line1": f"address? then {day}",
                "start": "nothing"}[state["awaiting"]]
    days = days_in(" ".join(step.replies), lang)
    assert days_in(buttons(lang), lang) == days
    if len(days) < len(dates.bookable_days()):
        return " ".join(["day?", *days])
    step, lang = say("Thursday", lang)
    times = [slot for slot in dates.SLOTS if SLOT[lang][slot] in " ".join(step.replies)]
    assert buttons(lang) == " / ".join(SLOT[lang][slot] for slot in times)
    return " ".join(["time?", *times]) if len(times) < len(dates.SLOTS) else "day?"


@pytest.mark.parametrize("expected, message", MESSAGES, ids=[message for _, message in MESSAGES])
def test_a_first_message(expected, message):
    assert offers(message) == expected


@pytest.mark.parametrize("text, day", [
    ("next day morning", WED), ("agle din", WED), ("make it the day after", WED), ("a day later please", WED), ("the following day", WED),
    ("उसके अगले दिन", WED), ("அதுக்கு அடுத்த நாள்", WED), ("not tomorrow, the day after that", WED), ("Tuesday I'm out, next day is ok", WED),
    ("budhwar ko nahi, uske agle din subah", THU), ("the day after Wednesday", THU), ("day after tomorrow", WED), ("parso nahi, kal", TUE)])
def test_the_next_day_counts_from_the_day_that_we_had_read_out(text, day):
    state = {**agent.new_state(), "awaiting": "confirm", "day": TUE, "slot": "evening"}
    step, _ = agent.handle(ORDER, state, text, "en", lambda pincode: True, STANDARD)
    assert not step.writes and state["day"] == day


def test_and_from_the_day_that_is_booked(tmp_path):
    chat = Chat(tmp_path)
    chat.says("tomorrow evening", "yes")
    assert "Wednesday 23 Dec" in chat.says("make it the next day")
    chat.says("yes")
    assert chat.booked == (WED, "evening")


def buttons(chat):
    return Desk(chat.service).conversation(chat.id)["suggestions"]


def state(chat):
    with chat.service.db.session() as s:
        return s.get(Conversation, chat.id).state


# -- one day or one time left ---------------------------------------------------

SCRIPT = {"en": "en", "hinglish": "hi", "hi": "hi", "ta": "ta"}
EXAM = {"en": "Don't come tomorrow, I have an exam", "hinglish": "kal mat aana, exam hai", "hi": "कल मत आना, परीक्षा है",
        "ta": "நாளைக்கு வராதீங்க, பரீட்சை இருக்கு"}
OK = {"en": "ok", "hinglish": "haan", "hi": "हाँ", "ta": "சரி"}
NO = {"en": "no", "hinglish": "nahi", "hi": "नहीं", "ta": "இல்ல"}


@pytest.fixture
def christmas_eve(tmp_path, monkeypatch):
    """Thursday 24 December, 21:35: we can come tomorrow and on Saturday. There is no delivery on Sundays."""
    set_time(monkeypatch, 2026, 12, 24, 21, 35)
    return lambda lang: Chat(tmp_path, language=SCRIPT[lang])


@pytest.mark.parametrize("lang", LANGUAGES)
def test_with_one_day_left_we_ask_for_that_one_and_an_ok_takes_it(christmas_eve, lang):
    chat = christmas_eve(lang)
    friday, saturday = (day_name(day, lang) for day in dates.bookable_days())
    assert chat.says(EXAM[lang]) == TEXT["one_day"][lang].format(days=saturday)
    assert buttons(chat) == [saturday]
    assert chat.says(OK[lang]) == TEXT["need_slot"][lang].format(day=saturday, slots=" / ".join(SLOT[lang].values()))
    assert "26" in chat.says(SLOT[lang]["evening"]) and chat.booked is None
    chat.says(OK[lang])
    assert chat.booked == ("2026-12-26", "evening")
    assert not any(friday in text for text in chat.agent_texts)


@pytest.mark.parametrize("lang", LANGUAGES)
def test_no_to_the_only_day_left_goes_to_a_person(christmas_eve, lang):
    chat = christmas_eve(lang)
    chat.says(EXAM[lang], NO[lang])
    assert chat.status == "needs_desk" and chat.booked is None and chat.shipment["status"] == "NDR"


@pytest.mark.parametrize("lang", LANGUAGES)
def test_today_at_five_only_the_evening_is_left(tmp_path, monkeypatch, lang):
    set_time(monkeypatch, 2026, 12, 21, 17, 0)
    today = {"en": "today", "hinglish": "aaj", "hi": "आज", "ta": "இன்னைக்கு"}[lang]
    chat = Chat(tmp_path, language=SCRIPT[lang])
    if lang == "hinglish":
        chat.says("kya hai yeh")
    monday = day_name(dates.today(), lang)
    assert chat.says(today) == TEXT["one_slot"][lang].format(day=monday, slots=SLOT[lang]["evening"])
    assert buttons(chat) == [SLOT[lang]["evening"]]
    chat.says(OK[lang])
    assert chat.booked is None  # that was a yes to the time. The summary still needs its own
    chat.says(OK[lang])
    assert chat.booked == ("2026-12-21", "evening")


def test_no_to_the_only_time_left_asks_for_another_day(tmp_path, monkeypatch):
    set_time(monkeypatch, 2026, 12, 21, 17, 0)
    chat = Chat(tmp_path)
    assert days_in(chat.says("today", "no"), "en") == ["22", "23", "24"] == days_in(" ".join(buttons(chat)), "en")


# -- refused in the course of the conversation -------------------------------------

def test_a_refused_time_is_gone_for_that_day(tmp_path):
    chat = Chat(tmp_path)
    chat.says("tomorrow")
    assert chat.says("not in the evening") == "What time on Tuesday 22 Dec: morning / afternoon?"
    assert buttons(chat) == ["morning", "afternoon"]
    chat.says("morning", "yes")
    assert chat.booked == (TUE, "morning")


def test_the_time_stays_when_only_the_day_does_not_suit(tmp_path):
    chat = Chat(tmp_path)
    chat.says("in the evening", "not tomorrow")
    assert "Wednesday 23 Dec, evening" in chat.says("Wednesday")
    chat.says("yes")
    assert chat.booked == (WED, "evening")


def test_when_every_day_is_refused_we_say_what_is_possible_and_then_a_person_takes_over(tmp_path):
    chat = Chat(tmp_path)
    reply = chat.says("Not today, not tomorrow, not Wednesday, not Thursday")
    assert reply.startswith("Sorry, we can only come on") and days_in(reply, "en") == ["21", "22", "23", "24"]
    chat.says("no")
    assert chat.status == "needs_desk" and chat.booked is None


def test_after_that_a_yes_asks_which_day(tmp_path):
    chat = Chat(tmp_path)
    reply = chat.says("Not today, not tomorrow, not Wednesday, not Thursday", "yes")
    assert reply.startswith("Which day") and days_in(reply, "en") == ["21", "22", "23", "24"]
    chat.says("Thursday morning", "yes")
    assert chat.booked == (THU, "morning")


@pytest.mark.parametrize("none", ["none of these days", "in me se koi din nahi", "इनमें से कोई नहीं", "இதுல எதுவும் வேண்டாம்"])
def test_none_of_these_days_goes_to_a_person(tmp_path, none):
    chat = Chat(tmp_path)
    chat.says("not tomorrow", none)
    if chat.status != "needs_desk":  # we listed all of them once more
        chat.says(NO["en"])
    assert chat.status == "needs_desk" and chat.booked is None


def test_a_bare_no_to_the_list_of_days_is_asked_once_more(tmp_path):
    chat = Chat(tmp_path)
    chat.says("not tomorrow")
    assert chat.says("no").startswith("Sorry, we can only come on") and chat.status == "waiting"
    chat.says("no")
    assert chat.status == "needs_desk"


def test_a_day_that_they_refused_can_still_be_chosen(tmp_path):
    chat = Chat(tmp_path)
    chat.says("not tomorrow", "ok then tomorrow evening", "yes")
    assert chat.booked == (TUE, "evening")


@pytest.mark.parametrize("said", ["I'll let you know tomorrow", "kal bata dunga", "कल बताऊँगा", "நாளைக்கு சொல்றேன்"])
def test_whoever_answers_tomorrow_has_not_refused_tomorrow(tmp_path, said):
    chat = Chat(tmp_path)
    chat.says(said)
    assert len(buttons(chat)) == 4 and "refused" not in state(chat)


def test_an_exam_in_the_morning_leaves_the_rest_of_the_day(tmp_path):
    chat = Chat(tmp_path)
    chat.says("I have an exam tomorrow morning")
    assert len(buttons(chat)) == 4
    assert chat.says("tomorrow") == "What time on Tuesday 22 Dec: afternoon / evening?"


# -- after a booking ---------------------------------------------------------------

def test_a_booking_for_another_day_stands(tmp_path):
    chat = Chat(tmp_path)
    chat.says("Thursday evening", "yes")
    assert "already booked for Thursday 24 Dec, evening" in chat.says("don't come tomorrow")
    chat.says("no")
    assert chat.booked == (THU, "evening") and chat.count("REATTEMPT_SCHEDULED") == 1


def test_a_booked_day_that_no_longer_suits_is_moved_and_the_search_is_forgotten(tmp_path):
    chat = Chat(tmp_path)
    chat.says("tomorrow evening", "yes")
    assert "22" not in days_in(chat.says("I can't make it tomorrow"), "en") and state(chat)["refused"] == [TUE]
    chat.says("Wednesday morning", "yes")
    assert chat.booked == (WED, "morning") and chat.count("REATTEMPT_SCHEDULED") == 2
    assert "refused" not in state(chat)


@pytest.mark.parametrize("said", ["Thursday, same time", "guruwar usi time", "गुरुवार उसी समय", "வியாழன் அதே நேரம்"])
def test_the_same_time_on_another_day(tmp_path, said):
    chat = Chat(tmp_path)
    chat.says("tomorrow evening", "yes", "tomorrow won't work any more", said, "yes")
    assert chat.booked == (THU, "evening")


# -- a question and a day in one message -----------------------------------------------

def test_the_price_is_told_before_we_ask_for_the_yes(tmp_path):
    chat = Chat(tmp_path)
    reply = chat.says("tomorrow evening, how much do I have to pay?")
    assert "Rs 399 cash on delivery" in reply and "Please confirm: delivery on Tuesday 22 Dec, evening" in reply
    chat.says("yes")
    assert chat.booked == (TUE, "evening")


def test_after_the_switch_to_online_payment_it_is_no_longer_cash(tmp_path):
    chat = Chat(tmp_path)
    chat.says("I want to pay online", "yes")
    reply = chat.says("tomorrow evening, how much do I have to pay?")
    assert "Rs 399, to be paid online" in reply and "cash" not in reply


def test_done_by_noon_is_no_claim_that_the_parcel_has_come(tmp_path):
    chat = Chat(tmp_path)
    chat.says("anytime Wednesday as long as it's done by noon", "yes")
    assert chat.booked == (WED, "morning")
    assert understand("the delivery is done").already_has


# -- hours ---------------------------------------------------------------------------

@pytest.mark.parametrize("text, day, slot", [
    ("after 2 days", WED, None), ("after 3 attempts you still did not come", None, None),  # no hours
    ("come after 12 and before 5 tomorrow", TUE, "afternoon"), ("कल 12 बजे के बाद और 4 बजे से पहले", TUE, "afternoon"),
    ("tomorrow not before 12 and not after 4", TUE, "afternoon"), ("I'm at work till 5 tomorrow, after 6 is fine", TUE, "evening"),
    ("not in the morning, before 5 is fine tomorrow", TUE, "afternoon"), ("kal subah nahi, 5 baje se pehle", TUE, "afternoon"),
    ("kal 2 baje tak ghar aa jaungi", TUE, "afternoon"), ("kal 2 baje tak aa jana", TUE, "morning"),
    ("tomorrow evening but not after 7", TUE, "evening"), ("kal shaam 7 baje se pehle", TUE, "evening"),
    ("party is tomorrow at 5 so anything before noon that day is perfect", TUE, "morning")])
def test_several_hours_in_one_message(text, day, slot):
    u = understand(text)
    assert (u.day and u.day.isoformat(), u.slot) == (day, slot) and not {TUE, WED} & u.refused


@pytest.mark.parametrize("text", [
    "I'm at my new house tomorrow", "kal main ghar pe rahunga", "kal chhutti pe hu", "कल मैं घर पर ही हूँ", "நாளைக்கு வீட்ல இருப்பேன்",
    "tomorrow please, I'm in a meeting", "tomorrow is fine, I'm at work now", "kal aana, abhi main office me hu"])
def test_whoever_is_at_home_or_busy_now_has_not_refused_tomorrow(text):
    u = understand(text)
    assert u.day.isoformat() == TUE and not u.refused


@pytest.mark.parametrize("words", [
    "not tomorrow and not after 5 ", "any day but tomorrow ", "after tomorrow ", "before 5 ", "5 baje ke baad mat ", "till 5 at work ",
    "kal se pehle ", "कल के बाद ", "5 बजे से पहले नहीं ", "நாளை தவிர ", "5 மணிக்கு மேல ", "tomorrow is a day, we're at ", "kal hum log me ", "will!"])
def test_no_long_message_keeps_the_server_busy(words):
    text = (words * 1000)[:999] + "~"
    started = time.perf_counter()
    understand(text)
    assert time.perf_counter() - started < 0.5
