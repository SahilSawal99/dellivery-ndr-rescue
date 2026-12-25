"""
How people really write: what the agent makes of a first message (everyday_wording.txt, 410 of them), and which part of
a message is the address (everyday_addresses.txt). Both were written while the rules were being improved. So they show
that something stays right, and say nothing about new wording. For that, see docs/ai-evaluation.md.
"""
import time
from pathlib import Path

import pytest

from app import agent
from app.agent import Order
from app.brands import STANDARD
from app.understand import find_address, understand
from app.words import normalise
from evals.fresh import AROUND, _plain
from tests.test_conversations import TUE, WED, Chat

HERE = Path(__file__).parent
REASONS = {"refused": "CUSTOMER_REFUSED", "address": "ADDRESS_ISSUE", "cash": "COD_NOT_READY"}
MESSAGES = [[part.strip() for part in line.split("|", 1)] for line in (HERE / "everyday_wording.txt").read_text(encoding="utf-8").splitlines()
            if "|" in line]
ADDRESSES = [[part.strip() for part in line.split("|")] for line in (HERE / "everyday_addresses.txt").read_text(encoding="utf-8").splitlines()]


def outcome(text: str, reason: str) -> str:
    """What the agent asks next, in short: "confirm 22 evening", "slot? 22" (it asks for the time), "day?", "rto?" (send it back?), "address?"."""
    order = Order(brand="Plum", item="Kurta", amount=399, reason=reason, remark="", city="Pune", line1="B-12, Palm Grove, Wakad", name="Asha")
    state = {**agent.new_state(), "awaiting": "start"}
    step, _ = agent.handle(order, state, text, "en", lambda pincode: True, STANDARD)
    assert not step.writes  # nothing is ever written after one message
    day, slot = int(state["day"][-2:]) if state["day"] else "", state["slot"] or ""
    if step.status == "needs_desk":
        return "claim" if step.note.startswith("says it is") else "person"
    if state["rto"]:
        return "rto?"
    asks = {"confirm": "confirm", "slot": "slot?", "day": "day?", "start": "nothing", "stop": "stop?"}.get(state["awaiting"], "address?")
    return " ".join(f"{asks} {'then ' if asks == 'address?' and (day or slot) else ''}{day} {slot}".split())


@pytest.mark.parametrize("expected, message", MESSAGES, ids=[message for _, message in MESSAGES])
def test_a_first_message(expected, message):
    kind, colon, text = message.partition(": ")
    did = outcome(text, REASONS[kind]) if colon and kind in REASONS else outcome(message, "CUSTOMER_NOT_REACHABLE")
    if expected == "no claim":
        assert did != "claim"
    elif expected == "no day":
        assert not did.startswith(("slot?", "confirm", "rto?"))
    else:
        assert did == expected


@pytest.mark.parametrize("text, city, line1, landmark, pincode, when", ADDRESSES, ids=[row[0] for row in ADDRESSES])
def test_only_the_address_is_saved(text, city, line1, landmark, pincode, when):
    u = understand(text, city=city, expects_address=True)
    assert _plain(u.address.get("line1")) == _plain(line1) and _plain(u.address.get("landmark"), AROUND) == _plain(landmark, AROUND)
    assert u.address.get("pincode", "") == pincode and f"{u.day.day if u.day else ''} {u.slot or ''}".strip() == when


# Each of these starts or ends with a word that is taken off an address, or holds one: "ला" (bring) in "पटियाला".
@pytest.mark.parametrize("line1", [
    "मकान 5, पटियाला", "मकान 12, अंबाला", "फ्लैट 4, धर्मशाला", "मकान 7, गोला", "हमीरपुर रोड 5, मेरठ", "अबोहर रोड 4", "यहियागंज 14",
    "मैंगो नगर 6", "எண் 5, என்னூர் தெரு", "எண் 7, நான்கு சாலை", "12, Idhaya Nagar", "7, Enathur Road", "4, Hero Colony", "3, Abids", "6, Sirsa Road",
    "2, Meerut Road", "21, Dena Bank Colony", "3, Patiala", "8, Ambala", "6, Mahal Road", "3, Wadala", "7, Agra", "8, Hall Road", "7, Dehu Road"])
def test_no_part_of_a_word_is_cut_off_an_address(line1):
    mine = "my address is" if line1.isascii() else "मेरा पता है"
    for text in (line1, f"{line1}, 411021", f"address: {line1}, 411021", f"{mine} {line1}, 411021"):
        assert find_address(text, expected=True)[0]["line1"] == line1


@pytest.mark.parametrize("text, day, slot", [
    ("मैं 9 बजे निकल जाता हूँ", None, "morning"), ("आजकल मैं घर पर रहता हूँ", None, None), ("आज कल मैं बाहर हूँ", None, None),
    ("aaj kal main bahar hu", None, None), ("हम गुजरात में हैं", None, None), ("मुझे भी शामिल कर लो", None, None),
    ("कलशाम को आना", TUE, "evening"), ("कलको भेज दो", TUE, None), ("आज नहीं, कल शाम", TUE, "evening"),
    ("wednesday 10 to 12", WED, "morning"), ("kal 10 se 12 baje", TUE, "morning"), ("tomorrow 2 to 4 pm", TUE, "afternoon"),
    ("wednesday 11 to 2 pm", WED, "morning")])
def test_a_day_inside_another_word_is_no_day_and_a_range_counts_from_its_start(text, day, slot):
    u = understand(text)
    assert (u.day and u.day.isoformat(), u.slot) == (day, slot)


@pytest.mark.parametrize("words", [
    "12 ", "1", "1-", "a1", "flat 12 not 13 ", "main ghar pe ", "i was at ", "i am still ", "it was already been ", "delivery ho ", "it is my new ",
    "ye mera ", "me rehta ", "मैं घर पर ", "நான் வீட்ல ", "tomorrow ", "tomorrow morning ", "not tomorrow ", "don't come tomorrow ", "can't make it ",
    "tomorrow i have my ", "kal meri ", "कल मेरी ", "நாளைக்கு எனக்கு ", "busy tomorrow ", "will let you know ", "aana na ", "tomorrow or ",
    "it is ", "it is not ", "no need ", "ab iski ", "अब इसकी ", "இனி எனக்கு ", "please call me ", "and the courier can ", "aane se pehle ",
    "call me before ", "jaldi ki ", "hi ", "its ", "are ", "mai ", "देना ", "from my had "])
def test_no_long_message_keeps_the_server_busy(words):
    text = (words * 1000)[:999] + "~"
    started = time.perf_counter()
    understand(text, expects_address=True)
    assert time.perf_counter() - started < 0.5  # one early version needed minutes for "12 12 12 ..."


def test_a_thousand_digits_in_a_row_are_cut_short_and_real_numbers_are_not():
    assert normalise("1" * 999 + "~") == "1" * 20 + "~" and normalise("flat " + "५" * 999 + ", 411045") == f"flat {'5' * 20}, 411045"
    for number in ("411045", "9876543210", "+91 98765 43210", "1797841775583", "4111 1111 1111 1111", "12345678901234567890", "12-" * 300 + "12"):
        assert normalise(number) == number


@pytest.mark.parametrize("words", [
    "it is ", "yes it is ", "yes my father ", "the street is ", "the building name is ", "change 8 to 18 ", "not 8 but ",
    "orchid greens, ", "orchid greens flat ", "society gate ", "ghar ka naam ", "मकान का नाम ", "வீட்டு பேர் ",
    "flat 8, ", "8 ki jagah ", "so the address is ", "mat aana "])
def test_nor_does_one_that_answers_a_summary(words):
    order = Order(brand="Plum", item="Kurta", amount=399, reason="ADDRESS_ISSUE", remark="", city="Pune", line1="x", name="Asha")
    known = {"line1": "Flat 8, Rose Villa, Baner Road", "landmark": "Orchid Hotel", "pincode": "411045"}
    state = {**agent.new_state(), "awaiting": "confirm", "asked_address": True, "address": known}
    started = time.perf_counter()
    agent.handle(order, state, (words * 1000)[:999] + "~", "en", lambda pincode: True)
    assert time.perf_counter() - started < 1


@pytest.mark.parametrize("asked", ["are you coming tomorrow?", "kal aa rahe ho na?", "can you come tomorrow?", "कल आ रहे हैं ना?"])
def test_the_booked_day_asked_again_repeats_the_booking(tmp_path, asked):
    chat = Chat(tmp_path)
    chat.says("tomorrow evening", "yes")
    assert "22" in chat.says(asked) and chat.booked == (TUE, "evening") and chat.count("REATTEMPT_SCHEDULED") == 1
    assert "23" in chat.says("what about wednesday?")  # another day is a change, so it asks for the time
    assert chat.booked == (TUE, "evening")


@pytest.mark.parametrize("no, time", [
    ("don't come in the evening", "morning"), ("shaam ko mat aana", "subah"), ("शाम को मत आइए", "सुबह"), ("மாலை வேண்டாம்", "காலை")])
@pytest.mark.parametrize("booked", [False, True])
def test_a_time_that_does_not_suit_leaves_the_day(tmp_path, no, time, booked):
    chat = Chat(tmp_path)
    chat.says("tomorrow evening", *["yes"] * booked)
    assert "22" in chat.says(no)
    chat.says(time, "yes")
    assert chat.booked == (TUE, "morning") and not chat.count("RTO_CONFIRMED")


@pytest.mark.parametrize("no", [
    "don't come tomorrow", "actually I have an exam tomorrow", "I'll let you know tomorrow", "kal mat aana", "kal office hai",
    "कल नहीं", "நாளைக்கு வேண்டாம்"])
def test_after_a_day_that_does_not_suit_a_yes_books_nothing(tmp_path, no):
    chat = Chat(tmp_path)
    chat.says("tomorrow evening", no, "yes")
    assert chat.booked is None and chat.shipment["status"] == "NDR"


def test_whoever_has_the_parcel_already_gets_a_person_and_no_return(tmp_path):
    chat = Chat(tmp_path)
    chat.says("I already got this parcel", "yes")
    assert chat.status == "needs_desk" and chat.shipment["status"] == "NDR" and chat.booked is None
