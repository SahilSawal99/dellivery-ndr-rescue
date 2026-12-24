"""
Numbers and short answers: "24 ko bhej do", "paanch baje", "5" to "What time?", "send it now", and an address that comes
in three messages. numbers.txt holds the conversations, in four languages.

Most of them were used to write the rules, so they show that something stays right and say little about new wording. For
that, see docs/testing.md. One test is different: it writes every day that we can offer in some 60 ways, seen from every
morning between 26 December and 12 January, when "2" may be a date, an hour or a house.
"""
import re
import time
from datetime import date, datetime, timedelta

import pytest

from app import agent, dates
from app.agent import Order
from app.numerals import plain_numbers
from app.replies import TEXT
from tests.test_answers_to_a_summary import lists

LISTS = {name.split(":")[0]: [[part.strip() for part in line.split(" | ")] for line in lines if " | " in line]
         for name, lines in lists("numbers.txt").items()}
CANNOT = tuple(text.split("{")[0].strip() for text in TEXT["bad_day"].values())


def talk(messages: str, reason: str = "CUSTOMER_NOT_REACHABLE") -> tuple[agent.Step, dict]:
    order = Order(brand="Plum", item="Kurta", amount=399, reason=reason, remark="", city="Pune", line1="x")
    state, language = {**agent.new_state(), "awaiting": "start"}, "en"
    for text in messages.split(" >> "):
        step, language = agent.handle(order, state, text, language, lambda pincode: True)
        assert not step.writes  # none of these is a yes to a summary
    return step, state


def when(state: dict) -> str:
    return f"{(state['day'] or '')[-2:]} {state['slot'] or ''}".strip() or "-"


@pytest.mark.parametrize("plan, messages", LISTS["days and times"], ids=[row[1] for row in LISTS["days and times"]])
def test_days_and_times(plan, messages):
    step, state = talk(messages)
    if plan.startswith("not "):
        assert {f"2026-12-{day}" for day in plan.split()[1:]} <= set(state["refused"]) and when(state) == "-"
    elif "; no " in plan:  # they named a day on which we cannot come, and we say so
        assert when(state) == plan.split(";")[0] and step.replies[0].startswith(CANNOT)
    else:
        assert when(state) == plan


@pytest.mark.parametrize("plan, message", LISTS["now"], ids=[row[1] for row in LISTS["now"]])
def test_now_is_the_first_time_we_have(plan, message):
    assert when(talk(message)[1]) == plan


def street(text: str) -> str:
    """Without "flat no." and the like in front, and without signs."""
    label = r"(?i)^(?:(?:flat|house|door|plot|makan|ghar|no|number|num|h|मकान|फ्लैट|घर|नंबर|வீட்டு|கதவு|எண்)[ .]+)+"
    return re.sub(r"\W+", " ", re.sub(label, "", text)).strip().lower()


@pytest.mark.parametrize("line1, then, messages", LISTS["an address in pieces"], ids=[row[2] for row in LISTS["an address in pieces"]])
def test_an_address_in_pieces(line1, then, messages):
    state = talk(messages, "ADDRESS_ISSUE")[1]
    assert (street(state["address"]["line1"]), state["awaiting"]) == (street(line1), then)


# -- what a number is not ------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "maybe 24 is fine", "market 5", "separate 2 parcels", "24 may be ok"])
def test_a_word_that_begins_like_a_month_is_none(monkeypatch, text):
    assert not re.search(r"May|Mar|Sep", " ".join(talk(text)[0].replies))


@pytest.mark.parametrize("text", [
    "2 packets", "do log the", "flat 5 ko de do", "rs 24 ko", "17/3", "10-12", "on the first floor", "second attempt", "2 மணி நேரம்", "5th main"])
def test_what_counts_something_else_stays_as_it_is(text):
    assert plain_numbers(text) == text


def test_a_number_after_a_weekday_is_its_date_if_that_fits(monkeypatch):
    monkeypatch.setattr(dates, "now", lambda: datetime(2026, 12, 30, 9, tzinfo=dates.IST))
    assert when(talk("Friday 1")[1]) == "01" and when(talk("Friday 5")[1]) == "01 evening"  # the 1st is a Friday, the 5th is not


# -- every day, in every way ------------------------------------------------------------------

MONTHS = {12: ("Dec", "December", "दिसंबर", "டிசம்பர்"), 1: ("Jan", "January", "जनवरी", "ஜனவரி")}
WORDS = [line.split() for line in (
    "ek do teen chaar paanch chhe saat aath nau das gyarah barah", "एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह",
    "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth")]


def ways(day: date) -> dict[str, str | None]:
    """A message, and the part of the day in it."""
    n, m, (short, long, hindi, tamil), weekday = day.day, day.month, MONTHS[day.month], f"{day:%A}"
    nth = f"{n}{'th' if 10 <= n <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"
    alone = [f"{n} ko", f"{n} ko bhej do", nth, f"on {nth}", f"on the {nth} please", f"{n} {short}", f"{long} {n}", f"{short} {nth}",
             f"{nth} of {long}", f"{n}/{m}", f"{n:02}/{m:02}/{day.year}", f"{n} tarikh", f"{n} tareekh ko bhej dena", f"{n} thethi vaanga",
             f"{n}am thethi", f"{n} तारीख को", f"{n} को भेज दीजिए", f"{n} {hindi}", f"{n} தேதி", f"{n}ஆம் தேதி வாங்க", f"{n} {tamil}", f"{tamil} {n}",
             f"{weekday} {n}", f"{weekday} {nth}", f"{weekday}, {n} {short}", f"come on {n}", f"deliver on {n} {short}", f"{n} is fine",
             f"{n} theek hai", f"not today, {n} {short}", f"I will be there on {n} {short}"]
    if n <= 12:
        hinglish, deva, english = (words[n - 1] for words in WORDS)
        alone += [f"{hinglish} tarikh ko", f"{hinglish} {long}", f"{deva} तारीख", f"on the {english}", f"{english} {long}", f"{long} {english}"]
    timed = {}
    for slot, words, hour, hours in (("morning", "morning subah सुबह காலை", "11 am", "10-12"), ("evening", "evening shaam शाम மாலை", "5 pm", "5-7 pm")):
        en, hinglish, hi, ta = words.split()
        timed |= dict.fromkeys((f"{n} {short} {en}", f"{en} {n} {short}", f"{en} of the {nth}", f"{n} ko {hinglish} ko", f"{hinglish} ko {n} tarikh",
                                f"{n} को {hi} को", f"{n} தேதி {ta}", f"{n} ko {hour[:-3]} baje", f"{n} {short} at {hour}", f"{nth} {hours}"), slot)
    return {**dict.fromkeys(alone), **timed}


@pytest.mark.parametrize("morning", [date(2026, 12, 26) + timedelta(days=n) for n in range(18)], ids=str)
def test_every_day_we_can_offer_written_in_every_way(monkeypatch, morning):
    monkeypatch.setattr(dates, "now", lambda: datetime(morning.year, morning.month, morning.day, 9, tzinfo=dates.IST))
    wrong = []
    for day in dates.bookable_days():
        for text, slot in ways(day).items():
            state = talk(text)[1]
            if (state["day"], state["slot"]) != (day.isoformat(), slot):
                wrong.append((text, state["day"], state["slot"]))
    assert wrong == []


ADDRESS = "Flat 302, Shanti Apartments, near SBI ATM, 411021"
MAY_BE_A_HOUSE = re.compile(r"\d+/\d+|\d+ (?:is fine|theek hai)|do January")  # "26/12", or "26 is fine" right beside an address


@pytest.mark.parametrize("morning", [date(2026, 12, 26), date(2026, 12, 29), date(2027, 1, 1), date(2027, 1, 5), date(2027, 1, 9)], ids=str)
def test_a_day_is_no_address(monkeypatch, morning):
    """We ask some customers for their address, and they name the day too: "31 Dec at 5 pm" is no house, wherever it stands."""
    monkeypatch.setattr(dates, "now", lambda: datetime(morning.year, morning.month, morning.day, 9, tzinfo=dates.IST))
    order, wrong = Order(brand="Plum", item="Kurta", amount=399, reason="ADDRESS_ISSUE", remark="", city="Pune", line1="x"), []
    for day in dates.bookable_days():
        for text, slot in ways(day).items():
            for where, messages in {"after our question": [ADDRESS, "yes", text], "first": [text], "instead of a yes": [ADDRESS, text],
                                    "behind it": [f"{ADDRESS}. {text}"], "before it": [f"{text}. {ADDRESS}"],
                                    "in one line": [f"{ADDRESS}, {text}"]}.items():
                if where != "after our question" and MAY_BE_A_HOUSE.fullmatch(text):
                    continue
                state, language = {**agent.new_state(), "awaiting": "start"}, "en"
                for message in messages:
                    step, language = agent.handle(order, state, message, language, lambda pincode: True)
                    if step.writes:  # the address, after their yes
                        agent.finish(order, state, language, [agent.WriteResult(action, "ok", payload) for action, payload in step.writes])
                saved_or_none = "" if where in ("after our question", "first") else "Flat 302, Shanti Apartments"
                if (state["day"], state["slot"], state["address"].get("line1", "")) != (day.isoformat(), slot, saved_or_none):
                    wrong.append((where, text, state["day"], state["slot"], state["address"]))
    assert wrong == []


def test_what_may_be_a_house_or_a_day_is_read_out_before_anything_is_saved():
    step, state = talk(f"{ADDRESS} >> 24/12", "ADDRESS_ISSUE")
    assert "Flat 24/12, Shanti Apartments" in step.replies[0] and state["awaiting"] == "confirm"


@pytest.mark.parametrize("line1", ["15 August Road", "9-1-22, Station Road", "26 January Marg", "2nd Main, 5th Cross", "Flat 12/12, Rose Villa"])
def test_an_address_may_look_like_a_date(line1):
    state = talk(f"{line1}, near SBI ATM, 411021", "ADDRESS_ISSUE")[1]
    assert (state["address"]["line1"], state["day"]) == (line1, None)


@pytest.mark.parametrize("words", ["24 ko ", "paanch baje ", "five to six ", "on the first ", "monday 5 ", "twenty ", "1-1 ", "jan ", "abhi bhej ",
                                   "send it now ", "24. ", "se 5 ", "இருபத்தி "])
def test_no_long_message_keeps_the_server_busy(words):
    text = (words * 1000)[:999] + "~"
    started = time.perf_counter()
    talk(text)
    assert time.perf_counter() - started < 0.5
