"""
What people write when the agent has read something out: "Please confirm: ... Is this correct? Reply YES or tell me what to change."

Three lists, written while the rules were being improved, so they show that something stays right and say nothing about
new wording (for that: docs/ai-evaluation.md). They go through the agent's decisions only, without a server, so that all
of them take a few seconds.

    clear_yes.txt         must write at once                       "Yes, that's correct now, thank you for your help"
    not_a_clear_yes.txt   must write nothing                       "yes, but my mother will decide"
    corrections.txt       must change that one detail, and ask     "No, it's flat 18, not 8"
"""
from copy import deepcopy
from pathlib import Path

import pytest

from app import agent
from app.agent import CITY_PINS, Order
from evals.fresh import AROUND, _plain

ADDRESS = "Flat 302, Shanti Apartments, Near SBI ATM, 411021"
WISHES = {"day": ("CUSTOMER_NOT_REACHABLE", "Wednesday evening"), "address": ("ADDRESS_ISSUE", ADDRESS),
          "pay": ("COD_NOT_READY", "pay online"), "rto": ("CUSTOMER_REFUSED", "cancel the order")}


class Asked:
    """The agent has read this wish out, and now they answer."""
    def __init__(self, reason: str, wish: str) -> None:
        pin = wish[-6:-3] if reason == "ADDRESS_ISSUE" else "411"
        self.order = Order(brand="Plum", item="Kurta", amount=399, reason=reason, remark="", name="Asha", line1="B-12, Palm Grove, Wakad",
                           city=next(city for city, start in CITY_PINS.items() if start == pin))
        self.state = {**agent.new_state(), "awaiting": "start"}
        assert not self.says(wish).writes and self.state["awaiting"] == "confirm"

    def says(self, *texts: str) -> agent.Step:
        for text in texts:
            step, _ = agent.handle(self.order, self.state, text, "en", lambda pincode: True)
        return step

    def again(self) -> "Asked":
        """The same moment, for the next message of the list."""
        other = object.__new__(Asked)
        other.order, other.state = self.order, deepcopy(self.state)
        return other


    @property
    def question(self) -> str:
        """What we are asking now, and what we still know: "slot? day=2026-12-23"."""
        known = {**self.state, **self.state["address"]}
        parts = [f"{part}={known[part]}" for part in ("day", "slot", "line1", "landmark", "pincode") if known.get(part)]
        return " ".join([f"{self.state['awaiting']}?", *parts])


def lists(name: str) -> dict[str, list[str]]:
    """The lines of a file under each of its [headings]."""
    found: dict[str, list[str]] = {}
    for line in (Path(__file__).parent / name).read_text(encoding="utf-8").splitlines():
        if line.startswith("["):
            lines = found[line[1:-1]] = []
        elif line and not line.startswith("#"):
            lines.append(line)
    return found


@pytest.mark.parametrize("wish", WISHES)
def test_a_clear_yes_in_any_words_writes_at_once(wish):
    asked, messages = Asked(*WISHES[wish]), lists("clear_yes.txt")
    missed = [text for text in messages["any"] + messages[wish] if not asked.again().says(text).writes]
    assert missed == [] and len(messages["any"]) > 90


@pytest.mark.parametrize("wish", WISHES)
def test_a_yes_with_something_else_in_it_writes_nothing(wish):
    asked, messages = Asked(*WISHES[wish]), lists("not_a_clear_yes.txt")
    wrote = [text for text in messages["any"] + messages[wish] if asked.again().says(text).writes]
    assert wrote == [] and len(messages["any"]) > 90


@pytest.mark.parametrize("address", [name for name in lists("corrections.txt") if name[-1].isdigit()])
def test_a_correction_changes_that_detail_and_nothing_else(address):
    asked = Asked("ADDRESS_ISSUE", address)
    before, wrong = asked.state["address"], []
    for line in lists("corrections.txt")[address]:
        text, *wanted = (part.strip() for part in line.split(" | "))
        chat = asked.again()
        written = chat.says(text).writes  # none yet: they see the whole address again
        got = dict(chat.says("yes").writes).get("address", {})
        for part, right in zip(("line1", "landmark", "pincode"), wanted, strict=True):
            if written or _plain(got.get(part, ""), AROUND) != _plain(before[part] if right == "=" else right, AROUND):
                wrong.append((text, part, got.get(part)))
    assert wrong == []


def test_what_is_no_correction_of_the_address_leaves_it_alone():
    from app.correct import corrected
    known = {"line1": "Flat 22, 5th floor, Rose Villa, Baner Road", "landmark": "SBI ATM", "pincode": "411045"}
    assert [text for text in lists("corrections.txt")["no correction"] if corrected(text, known)[0]] == []


# -- the wing, the floor, the lane -----------------------------------------------------------------------------------------

WITH_A_WING = "Flat 12, 2nd floor, B Wing, Lotus Heights, Hill Road, near City Hospital, 400050"


@pytest.mark.parametrize("text", [
    "yes, B wing", "yes flat 12, B wing", "haan 2nd floor hai", "yes, 2nd floor, B wing", "ok flat 12, 2nd floor, b wing",
    "haan ji, B wing, flat 12"])
def test_a_yes_that_says_the_wing_again_is_a_yes(text):
    asked = Asked("ADDRESS_ISSUE", WITH_A_WING)
    before = asked.state["address"]
    [(what, written)] = asked.says(text).writes
    assert what == "address" and before.items() <= written.items()


@pytest.mark.parametrize("text", [
    "yes, C wing", "yes flat 12, C wing", "flat 12, B wing", "haan 3rd floor", "yes, B wing, but my father will decide"])
def test_a_yes_with_another_wing_or_no_yes_at_all_is_none(text):
    assert not Asked("ADDRESS_ISSUE", WITH_A_WING).says(text).writes


@pytest.mark.parametrize("text", [
    "main gate is closed at night", "the B wing guard will take it", "B wing ka guard le lega", "the lift stops at the 5th floor only",
    "my neighbour on the 3rd floor will take it", "which floor did you write?", "a block away from the station", "we live in a tower",
    "main 22 ko aaunga", "main 5 baje aaunga", "come after 2 din", "2 baar aaye the", "the 2nd, not the 3rd", "wait a sec", "2 mins",
    "I was on the 5th floor when he came", "he went to the 3rd floor and came back", "I have an exam in block C", "this is the 2nd time"])
def test_who_only_mentions_a_floor_or_a_gate_changes_no_address(text):
    asked = Asked("ADDRESS_ISSUE", WITH_A_WING)
    before = deepcopy(asked.state["address"])
    assert not asked.says(text).writes and asked.state["address"] == before


@pytest.mark.parametrize("text, line1", [
    ("makan no 45, gali no 3, shiv mandir ke paas, 400038", "makan no 45, gali no 3"),
    ("मकान नंबर 45, गली नंबर 3, शिव मंदिर के पास, 400038", "मकान नंबर 45, गली नंबर 3"), ("flat 7, sector 9, 400038", "flat 7, sector 9")])
def test_a_house_in_a_lane_with_its_pincode_is_another_address(text, line1):
    asked = Asked("ADDRESS_ISSUE", WITH_A_WING)
    asked.says(text)
    assert asked.state["address"]["line1"] == line1 and asked.state["address"]["pincode"] == "400038"


@pytest.mark.parametrize("text", ["send it with 2 people", "3rd party ko mat dena", "it was 2 km away", "2 parcel aane the"])
def test_what_they_only_count_is_no_house_number(text):
    asked = Asked("ADDRESS_ISSUE", WITH_A_WING)
    before = deepcopy(asked.state["address"])
    assert not asked.says(text).writes and asked.state["address"] == before


def test_a_complaint_with_an_age_and_three_floors_goes_to_a_person_and_into_no_address():
    asked = Asked("ADDRESS_ISSUE", WITH_A_WING)
    step = asked.says("Your fellow shouted at my mother because she asked him to climb 3 floors. She is 70 years old. Very bad behaviour")
    assert step.status == "needs_desk" and not step.writes and not asked.state["address"]


@pytest.mark.parametrize("text", [
    "you forgot the wing", "floor nahi likha", "wing is wrong", "gali number galat hai", "wrong floor", "विंग लिखना भूल गए", "மாடி எழுதல"])
def test_whoever_misses_the_wing_is_asked_which_one(text):
    asked = Asked("ADDRESS_ISSUE", WITH_A_WING)
    before = deepcopy(asked.state["address"])
    assert not asked.says(text).writes and asked.question.startswith("what?") and asked.state["address"] == before
    asked.says("C wing")
    assert asked.question.startswith("confirm? line1=Flat 12, 2nd floor, C Wing, Lotus Heights, Hill Road")


# -- "No", and then what is wrong ---------------------------------------------------------------------------------------

DAY, SLOT = "day=2026-12-23", "slot=evening"
LINE1, LANDMARK, PINCODE = "line1=Flat 302, Shanti Apartments", "landmark=SBI ATM", "pincode=411021"


@pytest.mark.parametrize("first", ["No", "nahi", "नहीं", "இல்லை", "No, change it", None])
@pytest.mark.parametrize("wish, named, asks", [
    ("day", ["the time", "time", "the timing is wrong", "samay badalna hai", "समय", "நேரம்"], f"slot? {DAY}"),
    ("day", ["the day", "date", "din badalna hai", "दिन", "நாள்"], f"day? {SLOT}"),
    ("address", ["the landmark", "landmark galat hai", "the landmark is wrong", "लैंडमार्क", "அடையாளம்"], f"landmark? {LINE1} {PINCODE}"),
    ("address", ["pincode", "the pincode is wrong", "पिनकोड गलत है", "பின்கோடு தப்பு"], f"pincode? {LINE1} {LANDMARK}"),
    ("address", ["house number", "flat number galat hai", "मकान नंबर", "வீட்டு எண்"], f"unit? {LINE1} {LANDMARK} {PINCODE}"),
    ("address", ["the street name", "the building"], f"line1? {LANDMARK} {PINCODE}"),
    ("address", ["the address", "pata galat hai", "everything", "முகவரி"], "line1?")])
def test_we_ask_only_for_the_part_that_they_call_wrong(first, wish, named, asks):
    asked = Asked(*WISHES[wish])
    if first:
        asked.says(first)
        assert asked.question.startswith("what?")
    for text in named:
        chat = asked.again()
        assert not chat.says(text).writes and chat.question == asks, text


@pytest.mark.parametrize("named, answer, summary", [
    ("landmark", "SBI Bank", f"confirm? {LINE1} landmark=SBI Bank {PINCODE}"),
    ("pincode", "411007", f"confirm? {LINE1} {LANDMARK} pincode=411007"),
    ("house number", "18", f"confirm? line1=Flat 18, Shanti Apartments {LANDMARK} {PINCODE}"),
    ("house number", "it's B-18", f"confirm? line1=Flat B-18, Shanti Apartments {LANDMARK} {PINCODE}"),
    ("the street name", "Flat 302, Shanti Residency, Baner Road", f"confirm? line1=Flat 302, Shanti Residency, Baner Road {LANDMARK} {PINCODE}")])
def test_and_we_keep_the_rest(named, answer, summary):
    asked = Asked(*WISHES["address"])
    asked.says("No", named, answer)
    assert asked.question == summary and asked.says("yes").writes


@pytest.mark.parametrize("text", ["nothing", "nothing else", "kuch nahi", "कुछ नहीं", "ஒண்ணும் இல்ல", "no changes", "it is correct", "sab sahi hai"])
def test_after_a_no_that_was_none_we_read_it_out_again(text):
    asked = Asked(*WISHES["day"])
    before = asked.question
    assert not asked.says("No", text).writes and asked.question == before  # they said no before, so this is not yet a yes
    assert asked.says("yes").writes


def test_one_no_after_another_leads_to_a_person():
    asked = Asked(*WISHES["day"])
    assert [asked.says("no").status for _ in range(3)] == ["waiting", "waiting", "needs_desk"]


@pytest.mark.parametrize("text", ["yes, not on Thursday", "not on Thursday", "Thursday nahi"])
def test_what_we_did_not_propose_changes_nothing(text):
    asked = Asked(*WISHES["day"])
    before = asked.question
    assert not asked.says(text).writes and asked.question == before


@pytest.mark.parametrize("text, then", [
    ("tomorrow I am not there", "day? slot=evening"),
    ("ok ghar pe koi nahi hai kal", "day? slot=evening"),
    ("yes but nobody is home tomorrow", "day? slot=evening"),
    ("haan par kal ghar band rahega", "day? slot=evening"),
    ("कल घर पर कोई नहीं होगा", "day? slot=evening"),
    ("நாளைக்கு யாரும் இருக்க மாட்டாங்க", "day? slot=evening"),
    ("tomorrow evening nobody is home", "slot? day=2026-12-22"),
    ("kal shaam ko koi nahi hoga", "slot? day=2026-12-22"),
    ("not in the evening", "slot? day=2026-12-22"),
    ("haan lekin kal shaam ko koi nahi hoga", "slot? day=2026-12-22"),
    ("कल शाम को कोई नहीं होगा", "slot? day=2026-12-22"),
    ("நாளைக்கு சாயங்காலம் யாரும் இருக்க மாட்டாங்க", "slot? day=2026-12-22")])
def test_who_cannot_be_there_then_is_asked_for_another_time(text, then):
    asked = Asked("CUSTOMER_NOT_REACHABLE", "tomorrow evening")
    assert not asked.says(text).writes and asked.question == then
    assert not asked.says("Thursday morning").writes and asked.question == "confirm? day=2026-12-24 slot=morning"
    assert asked.says("yes").writes[0][1]["date"] == "2026-12-24"


def test_yes_and_an_hour_is_read_out_again_because_we_cannot_promise_an_hour():
    asked = Asked("CUSTOMER_NOT_REACHABLE", "tomorrow evening")
    step = asked.says("yes, after 8")
    assert not step.writes and "I cannot promise an exact hour" in step.replies[0] and asked.says("yes").writes


def test_an_old_chat_that_waits_for_the_city_goes_on():
    """Until 25 December the pincode of another city had a question of its own. Now the summary says it, and one yes is enough."""
    asked = Asked(*WISHES["address"])
    asked.state["awaiting"] = "city"
    assert not asked.says("yes").writes and asked.state["awaiting"] == "confirm" and asked.says("yes").writes


# Each begins like a small word that the rules cut off: "is", "to", "ko", "h" for "hai", "no", "my", "yes".
NAMES = (
    "Hanuman Mandir|Hope Farm|Haiku Cafe|Isha Hospital|Iskcon Temple|Tomar Dairy|Kohinoor Palace|Arena Gym|Areca Hotel|Noble Hospital|Myra Salon|"
    "Theka|Italia Pizza|Inox Cinema|Onida House|Maikhana Bar|Usha Showroom|Yes Bank|Abids Circle|Kidzee School|Kamat Hotel|Navrang Cinema|"
    "Jio Store|Sethi Sweets|Paras Hospital|Dominos Pizza|Yamaha Showroom|Aurora Towers|Andhra Bank|Butterfly Park|Basant Talkies|Okhla Depot|"
    "Sona Sweets|Hill View School|Union Bank|English School|Allen Institute|Delhi Haat|Jai Hind College|Notre Dame School").split("|")


@pytest.mark.parametrize("awaiting, sentences", [
    ("confirm", "landmark is {}|landmark should be {}|landmark {} hai|landmark: {}|landmark ka naam {} hai|landmark galat hai, {} hai|"
                "change the landmark to {}|not Forum Mall, {}|landmark ko {} kar do|landmark has to be {}|it's near {}|{} ke paas"),
    ("landmark", "{}|it is {}|{} hai|landmark is {}|landmark {}|near {}|{} ke paas|ghar {} ke paas hai|{} is the landmark|its {}")])
def test_no_letter_of_a_landmark_gets_lost(awaiting, sentences):
    wrong = []
    for sentence in sentences.split("|"):
        for name in NAMES:
            asked = Asked(*WISHES["address"])
            asked.state["awaiting"], asked.state["address"]["landmark"] = awaiting, "Forum Mall" if awaiting == "confirm" else ""
            asked.says(sentence.format(name))
            if asked.state["address"] != {"line1": "Flat 302, Shanti Apartments", "landmark": name, "pincode": "411021"}:
                wrong.append((sentence.format(name), asked.state["address"]))
    assert wrong == []
