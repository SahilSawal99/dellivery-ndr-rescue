"""
The agent's decisions. No network and no database: state in, replies and
writes out, so every path can be tested in milliseconds.

    handle()  one customer message  -> what to say, or what to write to the TMS
    finish()  how the writes went   -> what to say about them

Nothing is written until the customer has confirmed it, and nothing is called
done until the TMS has said so. `state` is a small dict stored with the
conversation: the decision being built up, and what is already done.
"""
import re
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any

from . import dates, knowledge, own_reader
from .address import (
    ADDRESS_WORD,
    ANOTHER_PLACE,
    MOVED,
    NEW_ADDRESS,
    NO_STREET,
    UNIT,
    house_number,
    may_hold_address,
    names_a_house,
    only_the_pincode,
    starts_an_address,
    tidy,
)
from .agreed import (
    AT_THE_DOOR,
    BESIDE_A_YES,
    NEVER_ORDERED,
    ONLINE,
    PAYS,
    PLAIN_RETURN,
    SAME_ADDRESS,
    SENDS_BACK,
    WITH_ADDRESS,
    WITH_DELIVERY,
    WITH_ONLINE,
    WITH_RETURN,
    fits,
)
from .brands import ACTIONS, STANDARD, Answer, Rules
from .bring_it import without_or_else
from .correct import corrected, in_this_address, named_details, named_place, says_again
from .guard import is_trick
from .kept_money import kept_money
from .landmark import LANDMARK_WORD, NONE, is_a_spot, names_a_place, place_in
from .languages import asked_language
from .leave_with import CALL_FIRST, IS_THERE, NOBODY_ELSE, SOMEBODY
from .masking import is_private, mask, mask_names
from .optout import PLAIN_STOP, SAYS_STOP
from .reader import Reading
from .replies import BUTTON, SLOT, day_name, language_names, say, when
from .short_answers import a_day_that_suits, in_full
from .small_change import asks_for_change
from .understand import RETURNS, Understanding, detect_language, only_a_time, understand, without_explanation
from .waited import how_often, without_the_wait
from .when import NO_HURRY, the_day_after

WAITING, RESOLVED, CLOSED = "waiting", "resolved", "closed"
NEEDS_DESK, HUMAN, OPTED_OUT = "needs_desk", "human", "opted_out"

MAX_UNCLEAR = 3  # messages in a row that got us no further; then a person takes over
NOBODY_CAME, RUDE, KEPT = "nobody came or called", "rude, or asked for more money", "kept money that is theirs"  # what they say about the courier
NOTES = {"prepaid": "Online payment", "address": "Address change", "rto": "Return"}
CHANGE_AT_THE_DOOR, NEEDS_NO_CALL = "wants change at the door", "Needs no call before"

# Everything a reading can change. "yes" and "stop" are left out on purpose: those two write
# to the TMS, so they must be the customer's own words. Nothing here can cause a write by itself.
FROM_AI = {"deliver": "keeps_order", "another_time": "new_time", "return": "rto", "pay_online": "prepaid", "new_address": "new_address",
           "person": "wants_human", "already_paid": "already_paid", "wrong_number": "wrong_number", "which_order": "asks_which_order",
           "discount": "asks_discount", "stop_messages": "asks_to_stop", "angry": "abuse", "refuses": "no"}

# First three digits of the pincode for each pilot city, as in the NDR data.
CITY_PINS = {"Mumbai": "400", "Delhi": "110", "Bengaluru": "560", "Jaipur": "302", "Pune": "411",
             "Coimbatore": "641", "Lucknow": "226", "Hyderabad": "500", "Chennai": "600", "Patna": "800"}


@dataclass(frozen=True)
class Order:
    brand: str
    item: str
    amount: int
    reason: str
    remark: str
    city: str
    line1: str
    name: str = ""  # the first name, to greet them with
    surname: str = ""  # only to hide it from the AI
    pincode: str = ""  # for the figures by place. Never sent to the AI
    standard_rules: bool = False  # from the test hooks: ignore the brand's settings


@dataclass
class Step:
    replies: list[str] = field(default_factory=list)
    writes: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    status: str = WAITING
    note: str = ""  # for the desk, in the timeline
    reading: Reading | None = None  # what a reader made of the message, for the timeline

    @property
    def read_by_ai(self) -> str:
        return str(self.reading) if self.reading and self.reading.by == "ai" else ""


def new_state() -> dict[str, Any]:
    return {"day": None, "slot": None, "address": {}, "prepaid": False, "rto": False,
            "awaiting": None, "asked_address": False, "address_ok": False,
            "unclear": 0, "done": [], "booked": None, "with_desk": False}


def _ask(order: Order, lang: str, rules: Rules) -> str:
    """The first question for this reason, without offering what the agent may not do."""
    key = f"ask_{order.reason}"
    for reason, action in (("COD_NOT_READY", "prepaid"), ("CUSTOMER_REFUSED", "rto")):
        if order.reason == reason and action not in rules.actions:
            key += f"_without_{action}"
    return say(key, lang)


def opening(order: Order, language: str | None, booked: dict | None, rules: Rules = STANDARD) -> str:
    lang = rules.language(language or "en")
    hello = say("hello", lang, rules.tone, name=order.name, brand=order.brand, item=order.item, amount=order.amount)
    return " ".join([hello, first_question(order, language, booked, rules), say("opt_out_hint", lang)])


def first_question(order: Order, language: str | None, booked: dict | None, rules: Rules = STANDARD) -> str:
    lang = rules.language(language or "en")
    if booked:
        question = say("already_booked", lang, when=when(date.fromisoformat(booked["date"]), booked["slot"], lang))
    else:
        question = _ask(order, lang, rules)
    return f"{question} {say('any_language', 'en')}" if language is None and rules.languages == STANDARD.languages else question


# -- one customer message -------------------------------------------------------

def handle(order: Order, state: dict, text: str, language: str, is_serviceable: Callable[[str], bool],
           rules: Rules = STANDARD, ask_ai: Callable[[str, str], Reading | None] | None = None) -> tuple[Step, str]:
    asked, rest = asked_language(text, detect_language(text), order.city)
    if rules.writes(asked):
        state["language"] = asked
    if asked and not state.get("with_desk"):
        text = rest
        if not re.search(r"\w", rest):
            lang = rules.language(_speaks(state, text, None) or language)
            return _in_their_language(order, state, asked, lang, rules), lang
    awaiting, wrote, explains, change, its_words = state["awaiting"], text, False, "", ""
    kept = kept_money(text)
    if not kept:  # "he refused to give the change back" is no wish for change
        text, change, its_words = asks_for_change(text)  # first of all: the 500 in "bring change for 500" is no house number
    text = without_or_else(text)  # "tomorrow, or cancel it"
    if awaiting == "confirm" and state["address"] and not re.search(r"\d", text):
        text, explains = MOVED.subn(" ", text)  # "yes, we have shifted to Noida" says why the address is right, and asks for no other
    asks_address = awaiting in ("address", "line1", "landmark") or (awaiting == "start" and order.reason == "ADDRESS_ISSUE")
    if asks_address or state["address"]:
        text = a_day_that_suits(text, _days_left(state) or dates.bookable_days())
    if not asks_address:
        text = _in_full(state, text)
    if known := state["day"] or (state["booked"] or {}).get("date"):
        text = the_day_after(text, date.fromisoformat(known))  # "make it the next day"
    expects_address = (order.reason == "ADDRESS_ISSUE" or bool(state["address"])) and awaiting not in ("day", "slot")  # there "31 Dec" is no house
    u = understand(text, brand=order.brand, city=order.city, expects_address=expects_address)
    if text != wrote:
        u.language, u.keeps_order = detect_language(wrote), u.keeps_order or bool(explains)
    if "line1" in u.address:
        u.address = {**u.address, "line1": _without_their_name(order, u.address["line1"])}
    if asks_address and not (u.stop or UNIT.fullmatch(u.address.get("line1", ""))) and (number := house_number(text)):
        _add_house_number(state, u, number)
    if kept or u.complains or u.denies:
        state["about_courier"] = KEPT if kept or state.get("about_courier") == KEPT else RUDE if u.complains else NOBODY_CAME
    u.leaves_it = u.leaves_it if state["booked"] else ""  # "leave it": without a booking, that may be anything
    if u.leaves_it:
        u.asks_to_stop = False  # "छोड़ो"
        if u.leaves_it == "all" and awaiting not in (None, "start", "stop") and not state["rto"]:
            u.rto = False  # "not needed", and we had asked about a change
    no_landmark = ((awaiting == "landmark" and not change) or bool(LANDMARK_WORD.search(text))) and place_in(text) == NONE
    if (no_landmark and awaiting == "landmark") or (u.not_needed and awaiting in ("line1", "unit", "landmark", "pincode")):
        u.rto, u.no, u.besides_yes = False, True, set()  # no landmark, not no parcel
    if u.leave_with and u.leave_with == state.get("leave_with"):
        u.leave_with = ""  # they have heard what we can and cannot do about that
    if u.about_call and state["rto"]:
        u.about_call, u.keeps_order, u.besides_yes = "", False, u.besides_yes | {"call"}  # nobody comes for a return: is it one?
    wishes_call = u.about_call not in ("", state.get("about_call"))
    only_to_them = u.leave_with == NOBODY_ELSE
    if u.about_call:
        state["about_call"] = u.about_call
    if awaiting == "landmark" and is_a_spot(text):
        u = Understanding(language=u.language, address={"landmark": tidy(text)})  # "4th pillar" is no date, and "gate no 3" no house
    elif not u.stop:
        u = _with_corrections(order, state, text, u)
    if change and state["rto"] and u.yes:
        change, u.besides_yes = "", u.besides_yes | {"change"}  # nobody pays for a return: is it one?
    if change == "change":
        change = state.get("about_change") or change  # "and don't forget the change", after "bring change for 500"
    if change != state.get("about_change"):
        u.about_change = change  # otherwise they have heard what we can and cannot do about that
    u.kept_money = kept
    no_changes = awaiting in ("confirm", "what") and u.no_changes and not (state["prepaid"] or state["rto"])
    keep_it = no_changes and not state["booked"]
    if keep_it:
        u.yes, u.no = True, False  # "no changes needed"
    lang = rules.language(_speaks(state, text, u.language) or language)
    if state["awaiting"] == "stop" and u.besides_yes & SAYS_STOP and u.besides_yes <= PLAIN_STOP:
        u.stop = True  # "band karo", in answer to "Reply STOP to stop these messages"
    clear = state["awaiting"] == "confirm" and u.yes and _clear_yes(state, u)
    if clear:  # "yes, please update the address, and thanks for your help" asks for no other address, and for no person
        u = replace(u, wants_human=False, wants_change=False, new_address=False, new_time=False, new_slot=False,
                    any_time=u.any_time and not state["prepaid"])  # "yes, I'll pay right away"
    elif awaiting not in ("address", "line1", "unit", "landmark", "other_address") and not (u.stop or u.pays_cash or u.prepaid or u.no_other_address):
        if parts := named_details(text, after_yes=u.yes) - ({"number"} if not state["address"] else set()):  # that may be their phone number
            u = replace(u, wrong_parts=parts, address={}, new_address=False, new_time=False, new_slot=False)  # "the landmark is wrong"
    if with_ours := _with_our_street(order, state, text, u):
        u = replace(u, address=with_ours, wrong_parts=set(), new_address=False)
    elif awaiting == "confirm" and state["address"].get("pincode") and not u.address and ONLY_THAT.search(text) and only_the_pincode(text):
        u = replace(u, wrong_parts=set())  # "just change the pin", and we have just read out the new one
    is_plain = clear or no_changes or bool(u.wrong_parts) or no_landmark
    if change and sum(bool(re.search(r"[^\W\d_]", word)) for word in text.split()) < 3:
        is_plain = True  # "he was" is what is left of "he was asking for exact change"
    reading = None
    if not is_plain and (u.puzzling or u.about == RETURNS or doubtful(text, u)):
        reading = _read(order, state, text, u, rules, ask_ai, wrote if change else text)
    if reading:
        u = replace(_from_reading(reading, u), about_change=u.about_change)
    elif u.waited and u.puzzling:
        u = replace(u, keeps_order=True)  # "waiting for 3 days, this is pathetic": they still wait for it, and we go on
    no_online = u.prepaid and "prepaid" not in rules.actions
    if no_online:
        u.prepaid = False
    before = _progress(state)
    if u.prepaid or u.rto or u.stop or u.already_paid:
        change = u.about_change = ""  # "I only have a 500 note, can I pay online?"
    elif change:
        state["about_change"], u.keeps_order = change, True
    theirs = knowledge.find(its_words, rules.answers) if change and not _pays_online(order, state) else None  # the brand's own rule for it
    if change and awaiting in ("line1", "landmark") and not (names_a_place(text) or may_hold_address(text)):
        text = ""  # "wapas le gaya" is left of "chutta nahi tha to wapas le gaya", and no landmark
    if state["booked"] and (wish := _wish_for_the_courier(order, state, u, wishes_call)):
        state["untold"] = wish  # the booking is written, and its note with it
    answer = reading.answer if reading else theirs if theirs and theirs.person else None
    step = _answer(order, state, answer, lang, rules) if answer else _decide(order, state, text, u, lang, is_serviceable, rules, no_online)
    if state["booked"] and state.get("untold") and step.status in (WAITING, RESOLVED) and not (step.writes or _pending(state)) and (
            state["awaiting"] in (None, "change")):
        step = _to_tell(order, state, text, u, lang, rules)
    if _long_over(state) and not (step.status == OPTED_OUT or state["awaiting"] == "stop") and (
            step.writes or _progress(state) != before):
        step = _to_desk(lang, "wants a change days after the booked delivery")  # that parcel has most likely come
    if _progress(state) != before:
        state["unclear"] = 0
    elif (step.status == WAITING or u.puzzling) and not (step.writes or u.asks_discount or u.asks_something or answer or no_online):
        state["unclear"] += 1  # it got us no further, and it was not a question that we answered
        if state["unclear"] >= MAX_UNCLEAR:
            step = _to_desk(lang, "not understood three times")
    if no_online and step.replies and step.status in (WAITING, RESOLVED):
        step.replies.insert(0, say("no_prepaid", lang))
    if u.waited and step.replies and step.status == WAITING:
        step.replies.insert(0, say("sorry_for_the_wait", lang))
    if wishes_call and step.replies and step.status == WAITING:
        step.replies.insert(0, _about_the_call(state, lang))
    if change and step.replies and step.status in (WAITING, RESOLVED):
        step.replies.insert(0, _about_the_change(order, state, theirs, lang, rules))
    if only_to_them and step.replies and step.status == WAITING and not state["rto"]:
        step.replies.insert(0, say("nobody_else", lang))
    if u.asks_to_stop and step.replies and step.status in (WAITING, NEEDS_DESK) and state["awaiting"] != "stop":
        step.replies[-1] += " " + say("opt_out_hint", lang)  # "don't message, just come tomorrow": our question, and how to stop it
    if wishes_call and step.writes:
        state["tell_call"] = True  # we say it with the booking
    if step.status == NEEDS_DESK:
        hand_over(state)
    elif not step.writes:
        state["with_desk"] = False
    step.reading = reading
    return step, lang


def _speaks(state: dict, text: str, written: str | None) -> str | None:
    """The language they asked for, or else the one they write in. Hindi or Tamil letters tell more than what they asked for before."""
    asked = state.get("language")
    return written if not asked or re.search(r"[\u0900-\u097F\u0B80-\u0BFF]", text) else asked


def _in_their_language(order: Order, state: dict, asked: str, lang: str, rules: Rules) -> Step:
    """"Hindi please": our open question once more. If we do not write that language, they hear which ones we do."""
    if not rules.writes(asked):
        state["unclear"] += 1
        if state["unclear"] >= MAX_UNCLEAR:
            hand_over(state)
            return _to_desk(lang, "asks for a language that we do not write")
        return _tell(order, state, say("our_languages", lang, languages=language_names(rules.languages, lang)), lang, rules)
    if "rto" in state["done"]:
        return Step([say("done_rto", lang, rules.tone)], status=RESOLVED)
    if state["awaiting"] == "start":
        return Step([opening(order, lang, state["booked"], rules)])  # they could not read the first one
    return Step([_tell(order, state, "", lang, rules).replies[0].strip()])


def _in_full(state: dict, text: str) -> str:
    """"24", "5" or "the last one", as the answer to what we have just asked."""
    days = _days_left(state) or dates.bookable_days()
    slots = _times_left(state, date.fromisoformat(state["day"])) if state["awaiting"] == "slot" and state["day"] else []
    if state["awaiting"] in ("confirm", "what") and (state["address"] or not state["day"]):
        return text  # there "18, not 8" is a house
    return in_full(text, state["awaiting"], days, slots)


def _without_their_name(order: Order, line1: str) -> str:
    """"Asha Rao, flat 8, Baner Road": the courier has the name already."""
    first, _, street = line1.partition(", ")
    words = [word for word in first.lower().replace(".", " ").split() if word not in ("mr", "mrs", "ms", "miss", "dr", "shri", "smt")]
    own = [name for name in (order.name.lower(), order.surname.lower()) if name]
    is_theirs = own and words[:1] == own[:1] and (words == own if len(own) > 1 else len(words) < 3) and not ADDRESS_WORD.search(first.lower())
    return street if street and is_theirs else line1


def _add_house_number(state: dict, u: Understanding, number: str) -> None:
    """"It's 45/2", when we had asked for the address or for more of it."""
    street = state["address"].get("line1", "")
    if not street or UNIT.fullmatch(street):
        u.address = {**u.address, "line1": number}
    elif not names_a_house(street):
        u.address = {**u.address, "line1": f"{number}, {street}"}


def _progress(state: dict) -> dict:
    """What has to change for a message to have got us further. "No", "no" and "no" to the same summary have not."""
    return deepcopy({**state, "unclear": 0, "awaiting": "confirm" if state["awaiting"] == "what" else state["awaiting"]})


def _with_corrections(order: Order, state: dict, text: str, u: Understanding) -> Understanding:
    """"No, it's flat 18, not 8": worked into the address that we read out, or that we have just saved."""
    if (u.day or u.refused) and not u.address and (state["day"] or state["awaiting"] in ("day", "slot", "change")):
        return u  # "the 23rd, not the 22nd" is about the day
    known = state["address"] if state["address"].get("line1") else state.get("saved_address") or {}
    if (left := says_again(text, known.get("line1", ""))) is not None:  # "yes, flat 12, B wing" is a yes
        return replace(understand(left, brand=order.brand, city=order.city), language=u.language)
    fixed, rest = corrected(text, known, asked_number=state["awaiting"] == "unit")
    if not fixed:
        street = u.address.get("line1", "")
        had = known.get("line1", "")
        elsewhere = state["awaiting"] == "other_address" or NEW_ADDRESS.search(text.lower()) or ANOTHER_PLACE.search(text.lower())
        if elsewhere or not street or names_a_house(street) or not names_a_house(had) or UNIT.fullmatch(had):
            return u
        fixed = {**u.address, "line1": in_this_address(had, street)}  # "Hill Road" alone: the house number stays
        return replace(u, address={**({} if state["address"] else known), **fixed})
    address = {**({} if state["address"] else known), **fixed}
    return replace(understand(rest, brand=order.brand, city=order.city), language=u.language, address=address,
                   no=False, new_address=False, wants_change=False)


def unreadable(order: Order, state: dict, kind: str, lang: str, rules: Rules = STANDARD) -> Step:
    """A voice message, a photo or a place on the map. A person can use those, we cannot."""
    state["unclear"] += 1
    if kind == "location" or state.get("with_desk") or state["unclear"] >= MAX_UNCLEAR:
        step = _to_desk(lang, "sent a place on the map" if kind == "location" else "sent pictures or voice messages")
        hand_over(state)
        return step
    return _tell(order, state, say("only_text", lang), lang, rules)


def _to_desk(lang: str, why: str) -> Step:
    """`why` is for the desk. Our own words only: the timeline holds no personal data."""
    return Step([say("to_desk", lang)], status=NEEDS_DESK, note=why)


def hand_over(state: dict, to_desk: bool = True) -> None:
    """
    Forget what we were asking. An "ok, thank you" to the person who helped them
    must never confirm an old question, such as "send the order back?".
    """
    _clear(state)
    state["with_desk"] = to_desk


def _agrees(u: Understanding, meaning: str) -> bool:
    """Is this among the things that the rules found in the message?"""
    if meaning == "deliver":
        return (u.is_request or u.keeps_order or u.yes) and not u.rto
    return meaning in FROM_AI and bool(getattr(u, FROM_AI[meaning]))


def doubtful(text: str, u: Understanding) -> bool:
    """
    The rules found words they know, but "tomorrow is my cousin's wedding" is no
    wish for tomorrow. So if there are other words too, and our own reader is quite
    sure of something else, the message counts as one the rules do not understand.
    What a person has to look at, STOP, and an address are never put in doubt.
    """
    if (not u.unknown or u.stop or u.address or u.pays_cash or u.already_paid or u.already_has or u.wrong_number or u.complains or u.damaged
            or u.kept_money):
        return False
    if (u.keeps_order or u.wants_it or u.wants_change or u.leaves_it or u.no_changes or u.no_other_address or u.none_of_them
            or (u.refused and u.any_time) or (u.rto and u.yes) or NO_HURRY.search(text.lower())):
        return False  # "don't cancel", "change it", "yes, send it back": no reader knows better than the plain words
    if u.rto and (NEVER_ORDERED.search(text.lower()) or any(
            part.rto and part.unknown <= PLAIN_RETURN for part in map(understand, re.split(r"[.!?।\n]+", text)))):
        return False  # one of their sentences is just "send it back"
    wish = without_explanation(text)
    if (u.day or u.slot) and only_a_time(wish):
        said = understand(wish)
        if (said.day, said.slot) == (u.day, u.slot):
            return False  # "I was at my shop, come tomorrow evening" is no new address
    other = own_reader.read(text, own_reader.SURER)
    if other is None or _agrees(u, other.intent):
        return False
    if u.wants_human:
        return other.intent == "robot" and other.chance > 0.8  # "is there a human?" is not "give me a human"
    if other.intent in knowledge.ABOUT:
        return not (u.day or u.slot or (u.new_time and len(text.split()) < 5))  # "can he come at 5?" has an answer to our question in it
    if other.intent == "another_time" and ((u.day and u.slot) or u.several_times):
        return False  # "not that day, I have an exam. Thursday afternoon"
    if other.intent in ("return", "stop_messages") and u.refused and not (u.no or u.rto):
        return False  # "it's late now, don't come today" is about the day
    return other.intent != "refuses" and not (u.asks_discount and other.intent == "deliver")


def _read(order: Order, state: dict, text: str, u: Understanding, rules: Rules,
          ask_ai: Callable[[str, str], Reading | None] | None, wrote: str) -> Reading | None:
    """
    The rules do not know these words. Who does? First the brand's own answers,
    then the AI model if there is one, and our own small reader if there is not.
    Only the AI is outside this server, so only it is kept from private messages.
    Both read all that they wrote: "he had no change, can I pay by phone" is easier than its second half.
    """
    if is_trick(text):
        return None
    for_the_desk = state.get("with_desk") or _missed(state)
    if not for_the_desk and state["awaiting"] not in ("line1", "landmark") and (answer := knowledge.find(text, rules.answers)):
        return Reading("rule", answer=answer, by="brand")
    if u.about == RETURNS:
        return None  # nobody but the brand knows its rules for that
    waiting_for_address = (state["address"] or state["awaiting"] in ("address", "line1", "unit", "landmark", "pincode", "other_address")
                           or (state["awaiting"] == "start" and order.reason == "ADDRESS_ISSUE"))
    if u.address or (waiting_for_address and (state["address"] or state["awaiting"] not in ("start", "address") or len(text.split()) < 4)):
        return None  # "Hub Mall", "Block C, Janakpuri": our reader knows no places
    text = wrote
    if ask_ai and not (waiting_for_address or is_private(text) or may_hold_address(text)):
        hidden = (order.name, *order.surname.split(), order.line1, *(part for part in map(str.strip, order.line1.split(",")) if len(part) > 3))
        if reading := ask_ai(mask_names(mask(text, hidden)), _question(order, state, "en", rules)):
            return reading
    reading = None if u.pays_cash else own_reader.read(text)
    if u.waited and (reading is None or reading.intent == "deliver"):
        reading = own_reader.read(without_the_wait(text)[0])  # "waiting for 3 days, I bought it in a shop now"
    if reading and state["booked"] and reading.intent in ("return", "pay_online"):
        return None  # "no, leave it": a guess must not put a booked delivery in doubt
    if reading and reading.intent == "person" and SOMEBODY.search(text.lower()):
        return None  # "the guard did not let him in": a guard is a person, but not the one from our desk
    if reading and u.maybe_day and reading.intent == "deliver" and reading.chance < own_reader.SURE_OF_A_DAY:
        return None  # "will it rain tomorrow?"
    return reading


def _answer(order: Order, state: dict, answer: Answer, lang: str, rules: Rules) -> Step:
    """The brand's own words, and then our open question again. It changes nothing about the delivery."""
    if answer.person:
        return Step([f"{answer.text(lang)} {say('to_desk', lang)}"], status=NEEDS_DESK, note=f"asked: {answer.asks[0]}")
    return _tell(order, state, answer.text(lang), lang, rules)


def _from_reading(reading: Reading, by_rules: Understanding) -> Understanding:
    if reading.intent not in FROM_AI and reading.intent not in knowledge.ABOUT:
        return by_rules  # the reader is not sure either
    u = Understanding(language=by_rules.language, refused=by_rules.refused, besides_yes={"read by AI"})  # so it never passes for a clear yes
    if reading.intent in knowledge.ABOUT:
        u.about = reading.intent
        return u
    setattr(u, FROM_AI[reading.intent], True)
    if reading.intent in ("deliver", "pay_online", "new_address"):
        # Our own reader does not read times, so those are the ones that the rules found.
        u.day, u.slot = (by_rules.day or by_rules.maybe_day, by_rules.slot) if reading.by == "app" else (reading.day, reading.slot)
    u.yes = by_rules.yes and reading.intent == "deliver"  # the customer's own yes, when the AI read the same
    return u


def _decide(order: Order, state: dict, text: str, u: Understanding, lang: str,
            is_serviceable: Callable[[str], bool], rules: Rules, no_online: bool) -> Step:
    if u.stop:
        wish = " ".join(filter(None, [u.day and u.day.isoformat(), u.slot]))  # they never hear from us again, so the desk has to know
        return Step(writes=[("opt_out", {})], status=OPTED_OUT, note=f"but wants the parcel {wish}".strip() if u.keeps_order else "")
    if u.asks_to_stop and not (u.is_request or u.bring_instead or u.kept_money):
        if state["awaiting"] == "stop":
            return _to_desk(lang, "wants fewer messages, but did not write STOP")
        state["awaiting"] = "stop"
        return Step([say("opt_out_hint", lang)])
    if u.already_paid or u.already_has or u.kept_money or (u.wrong_number and not u.wrong_parts) or (u.damaged and not u.rto) or (
            (u.wants_human or u.complains) and not u.is_request):
        why = ("says it is already delivered" if u.already_has else "complains about the courier, who kept money" if u.kept_money
               else "says it is already paid" if u.already_paid
               else "says the parcel is damaged" if u.damaged else "says it is the wrong number" if u.wrong_number
               else "complains about the courier" if u.complains else "asked for a person")
        return _to_desk(lang, why)
    if state.get("with_desk") and not ((u.day and u.slot) or u.address or u.prepaid or u.rto):
        return _to_desk(lang, "wrote again")  # an "ok" does not take the case back from the desk
    waits = u.waited or bool(without_the_wait(text)[1])  # "I'm waiting for my parcel" is one of these too
    if _missed(state) and (u.unknown or u.no or u.asks_something or waits) and not (u.is_request or u.abuse):
        return _to_desk(lang, "wrote after the booked time")  # "nobody came yesterday", or perhaps "it is damaged"
    if "rto" in state["done"]:
        # The TMS would accept a new booking here, but the parcel may be on its way back.
        if (u.is_request or u.keeps_order or u.wants_change) and not u.rto:
            return _to_desk(lang, "wants it after all, but it is going back")
        return Step([_told(order, state, u, lang) if u.about else say("done_rto", lang, rules.tone)], status=RESOLVED)
    if u.abuse and not (u.is_request or u.keeps_order or no_online):  # "stop wasting my time and bring it": they want it
        _clear(state)
        return Step([say("close_politely", lang)], status=CLOSED, note="angry")

    allowed = knowledge.find(text, rules.answers) if _wishes_somebody(u) else None  # who may take the parcel, in the brand's own words
    if allowed and allowed.person:
        return _answer(order, state, allowed, lang, rules)
    awaiting = state["awaiting"]
    ask_again = _hear_refusals(state, u)
    changed = _merge(state, u)
    if awaiting in ("confirm", "what") and bool(state["day"]) != bool(state["slot"]):
        changed = True  # "nobody is home tomorrow evening", and that is what we had proposed. When else?
    if u.refused and (u.new_time or u.new_slot) and awaiting in (None, "change") and not _pending(state) and (booked := state["booked"]) \
            and booked["slot"] in _times_left(state, date.fromisoformat(booked["date"])):
        state["awaiting"] = "change"
        return Step([_question(order, state, lang, rules)])  # "not tomorrow", and it is booked for another day
    if u.refused and awaiting in ("confirm", "what") and not changed and state["day"] and state["slot"]:
        state["awaiting"] = "confirm"
        return Step([_question(order, state, lang, rules)])  # "yes, not on Thursday", and we had proposed Wednesday
    if u.wrong_parts and not changed:
        return _ask_for(order, state, u.wrong_parts, lang, is_serviceable, rules)
    if u.new_time:
        state["day"], state["slot"] = None, state["slot"] if u.refused else None  # "not tomorrow": still in the evening, as they said
        if awaiting == "day" and not _days_left(state) and not ask_again:
            return _to_desk(lang, "none of the days we can offer suits them")
    elif u.new_slot:
        state["slot"], booked = None, state["booked"]
        if booked and not state["day"] and dates.open_slots(date.fromisoformat(booked["date"])):
            state["day"] = booked["date"]
        if state["day"] and not _times_left(state, date.fromisoformat(state["day"])):
            state["day"] = None  # nothing else is possible on that day
    if u.new_address and awaiting in ("confirm", "what"):
        state["address"] = {}  # the one we just read out to them
    if u.new_time or u.new_slot or (u.new_address and not state["address"]):
        question = _address_question(order, state, lang, is_serviceable)
        if not question:
            state["awaiting"] = "line1" if u.new_address else "slot" if state["day"] else "day"
            question = _question(order, state, lang, rules)
        return _also(order, state, u, lang, Step([question]), allowed)
    asked_for_it = awaiting == "address" or (awaiting == "start" and order.reason == "ADDRESS_ISSUE")
    if asked_for_it and not changed and u.unknown and starts_an_address(text) and not (
            u.yes or u.no or u.is_request or u.asks_something or u.asks_discount or u.off_topic):
        changed = _take_free_text(state, "line1", text, u)  # "Shanti Niwas, Kothrud", and the house number comes with the next message
    if not changed and awaiting in ("landmark", "line1") and not (u.asks_discount or u.asks_something or u.new_address or u.leave_with):
        changed = _take_free_text(state, awaiting, text, u)
        if not changed and awaiting == "landmark" and not u.leaves_it:
            return Step([say("need_landmark_or_no", lang)])  # what a landmark is, and that they may have none

    if not changed:
        if u.leaves_it and awaiting not in (None, "change", "stop", "what"):
            return _drop_change(order, state, lang, rules)
        if state["booked"] and u.no_changes and awaiting in ("confirm", "what") and _pending(state):
            return Step([_question(order, state, lang, rules)])  # no change to this, or to what is booked? They have to say yes
        if awaiting == "other_address" and (u.no_other_address or u.no):
            state["rto"] = True  # then a return is all we can offer, and they still have to confirm it
        elif awaiting == "other_address" and not (u.asks_something or u.asks_discount or u.new_address):
            return Step([_question(order, state, lang, rules)])
        elif awaiting == "confirm" and (u.yes or u.rto) and _clear_yes(state, u):
            if state["day"] and (question := _time_question(state, lang)):
                return Step([question])  # they took so long that the time we offered has passed
            return _confirmed(order, state, lang, rules)
        elif awaiting == "confirm" and (u.yes or u.rto or u.keeps_order or u.is_request):
            return _also(order, state, u, lang, Step([_question(order, state, lang, rules)]), allowed)  # rather than book what they may be correcting
        elif awaiting == "confirm" and (u.no or u.wants_change):
            if state["rto"] or (state["prepaid"] and not (state["address"] or state["day"])):
                _clear(state)  # that was all we asked
            state["awaiting"] = "what" if _pending(state) else None
            stands = [say("stays_booked", lang, when=_booked_for(state, lang))] if u.no and state["booked"] and not _missed(state) else []
            return Step([" ".join([say("what_to_change", lang, rules.tone), *stands])])
        elif awaiting == "what" and state["booked"] and (u.no or u.leaves_it or (u.yes and _clear_yes(state, u))):
            _clear(state)  # "nothing", "ok": we have just told them what is booked
            return Step([say("all_set", lang, rules.tone)], status=RESOLVED)
        elif awaiting == "what" and u.wants_change:
            return Step([_question(order, state, lang, rules)])
        elif awaiting == "start" and u.yes and not u.keeps_order and order.reason == "COD_NOT_READY" and "prepaid" in rules.actions:
            state["prepaid"] = True
        elif awaiting == "start" and u.no and not u.keeps_order and order.reason == "CUSTOMER_REFUSED":
            state["rto"] = True
        elif u.asks_discount:
            if awaiting == "confirm":
                return Step([f"{say('no_promise_short', lang)} {_question(order, state, lang, rules)}"])
            if "rto" in rules.actions:
                return Step([say("no_promise", lang)])
            return Step([f"{say('no_promise_short', lang)} {_ask_day(state, lang)}"])
        elif awaiting == "stop" and u.yes and not u.keeps_order and not _pending(state):
            return Step([_question(order, state, lang, rules)])  # "ok" is not STOP, and stopping cannot be undone
        elif state["booked"] and u.no and not u.is_request and awaiting not in (None, "change", "stop"):
            return _drop_change(order, state, lang, rules)
        elif state["booked"] and not _pending(state) and _wishes_somebody(u):
            return _tell(order, state, _about_somebody(order, state, lang, allowed), lang, rules)
        elif state["booked"] and waits and not u.yes_first and not _pending(state) and awaiting in (None, "change"):
            state["awaiting"] = "change"
            return Step([_question(order, state, lang, rules)])  # "it has not come yet": they hear for when it is booked
        elif state["booked"] and not _pending(state) and awaiting in (None, "change", "stop") and not (
                u.asks_something or u.wants_change or (awaiting == "change" and u.yes)):  # those want something
            return Step([say("all_set", lang, rules.tone)], status=RESOLVED)
        elif state["booked"] and not _pending(state) and u.asks_something and not (
                u.no or u.is_request or u.wants_change or no_online or (awaiting == "change" and u.yes and not u.keeps_order)):
            return _off_topic(order, state, u, lang, rules)  # "will it be late?": the answer, and for when it is booked
        elif not (u.yes or u.no or u.keeps_order or u.is_request or u.wants_change or u.pays_cash or no_online):
            return _off_topic(order, state, u, lang, rules)  # "I will pay cash": they take it, so we go on

    if awaiting == "line1" and not (state["address"] or state["rto"] or u.address_is_right or u.no or u.leaves_it or u.no_other_address):
        state["awaiting"] = "line1"  # they want it at another place, so a "yes" or a day alone must not bring it to the old one
        return _also(order, state, u, lang, Step([_question(order, state, lang, rules)]), allowed)
    step = _next(order, state, lang, is_serviceable, rules)
    return _also(order, state, u, lang, step, allowed)


def _ask_for(order: Order, state: dict, parts: set[str], lang: str, is_serviceable: Callable[[str], bool], rules: Rules) -> Step:
    """They named what is wrong, and not yet what is right. We forget just that, and ask for it."""
    address = state["address"]
    if "all" in parts:
        parts = {"address"} if address else {"day", "time"}
    if "time" in parts and state["booked"] and not state["day"]:
        state["day"] = state["booked"]["date"]
    if parts & {"address", "street"} or (parts & {"landmark", "pincode", "unit"} and not address):
        state["address"] = {} if "address" in parts else {k: v for k, v in address.items() if k != "line1"}
        state["awaiting"] = "line1"
        return Step([_question(order, state, lang, rules)])
    for part in parts & {"landmark", "pincode"}:
        address.pop(part, None)
    if "time" in parts:
        state["slot"] = None
    if "day" in parts:
        state["day"] = None
    if "detail" in parts:
        state["awaiting"] = "what"  # the wing or the floor: which one is right?
    elif parts & {"unit", "number"}:
        state["awaiting"] = "unit"
    elif parts & {"time", "day"}:
        state["awaiting"] = "slot" if state["day"] else "day"
    else:
        return _next(order, state, lang, is_serviceable, rules)
    return Step([_question(order, state, lang, rules)])


def _drop_change(order: Order, state: dict, lang: str, rules: Rules) -> Step:
    """The booking stands, and we say so."""
    _clear(state)
    state["awaiting"] = "change"
    return Step([_question(order, state, lang, rules)])


def _booked_for(state: dict, lang: str) -> str:
    return when(date.fromisoformat(state["booked"]["date"]), state["booked"]["slot"], lang)


def _missed(state: dict) -> bool:
    """The time we booked is over. The TMS does not tell us whether the parcel came."""
    if not state["booked"]:
        return False
    day = date.fromisoformat(state["booked"]["date"])
    return day < dates.today() or (day == dates.today() and state["booked"]["slot"] not in dates.open_slots(day))


def _long_over(state: dict) -> bool:
    return bool(state["booked"]) and (dates.today() - date.fromisoformat(state["booked"]["date"])).days > dates.DAYS_AHEAD


def _clear_yes(state: dict, u: Understanding) -> bool:
    """A yes and nothing else. "Yes, I won't be home" has a yes in it, but must not book."""
    if u.refused or u.hour == "odd" or u.about_change or u.asks_discount or _wishes_somebody(u):
        return False  # "yes, before Wednesday", "yes, after 8", "yes, free delivery", "yes, leave it with the guard": first they hear what we can do
    said = set(u.besides_yes)
    kinds = ["return" if state["rto"] else "online" if state["prepaid"] else "home", *(["address"] if state["address"] else [])]
    extra = {word for word in said if not any(fits(kind, word) for kind in kinds)}
    if state["rto"]:
        extra -= WITH_RETURN if said & SENDS_BACK else set()  # "yes, it is my order" sends nothing back
    elif state["prepaid"]:
        pays = said & (PAYS | ONLINE) or any(fits("online", word) for word in said)
        extra -= WITH_DELIVERY - AT_THE_DOOR if pays else WITH_DELIVERY  # "yes, pay at home" is cash
    else:
        extra -= WITH_DELIVERY
    if state["prepaid"]:
        extra -= WITH_ONLINE
    if state["address"]:
        extra -= WITH_ADDRESS
    elif u.address_is_right:
        extra -= SAME_ADDRESS  # "yes, same address": the one we have
    if state["day"]:
        extra.discard(str(date.fromisoformat(state["day"]).day))
    if not extra or not u.yes_first or state["rto"] or state["prepaid"]:
        return not extra
    says_more = (u.wants_human, u.complains, u.damaged, u.about, u.asks_something, u.asks_discount, u.new_address, u.new_time, u.new_slot,
                 u.wrong_parts, u.leave_with, u.any_time, u.rto, u.prepaid, u.already_paid, u.already_has)
    return not any(says_more) and len(extra) < 9 and extra <= BESIDE_A_YES  # "yes, my father will take it, somebody is always there"


def _confirmed(order: Order, state: dict, lang: str, rules: Rules) -> Step:
    """They said yes. Write it, or give it to a person if any part of it needs one for this brand."""
    writes = _writes(order, state)
    needs_person = [action for action, _ in writes if action in ACTIONS and action not in rules.actions]
    if not needs_person:
        return Step(writes=writes)
    state["awaiting"] = None
    return Step([say("to_desk", lang)], status=NEEDS_DESK, note=f"{NOTES[needs_person[0]]}: this brand wants a person to do it")


def _off_topic(order: Order, state: dict, u: Understanding, lang: str, rules: Rules) -> Step:
    if u.asks_something:
        return _tell(order, state, _told(order, state, u, lang), lang, rules)
    return _tell(order, state, say("redirect", lang, brand=order.brand) if u.off_topic else say("not_understood", lang), lang, rules)


def _told(order: Order, state: dict, u: Understanding, lang: str) -> str:
    """What we know about what they asked."""
    key = f"about_{u.about}" if u.about else "order_info_prepaid" if "prepaid" in state["done"] else "order_info"
    return say(key, lang, brand=order.brand, item=order.item, amount=order.amount)


def _wishes_somebody(u: Understanding) -> bool:
    return u.leave_with not in ("", NOBODY_ELSE, IS_THERE)


def _about_somebody(order: Order, state: dict, lang: str, allowed: Answer | None, noted: bool = True) -> str:
    """
    What we can say to "leave it with the guard": it goes into the booking as a note, and nobody knows what
    the courier will do. Unless the brand has a rule for it.
    """
    if allowed:
        return allowed.text(lang)
    paid = state["prepaid"] or "prepaid" in state["done"]
    return say(f"with_somebody{'' if noted else '_later'}{'_prepaid' if paid else ''}", lang, amount=order.amount)


def _wish_for_the_courier(order: Order, state: dict, u: Understanding, wishes_call: bool) -> str:
    """What the courier has to know from this message, as the desk reads it."""
    if _wishes_somebody(u):
        return "wants it left with somebody"
    if u.leave_with == NOBODY_ELSE:
        return "wants it given to nobody else"
    if wishes_call and u.about_call == CALL_FIRST:
        return "wants a call before the delivery"
    return CHANGE_AT_THE_DOOR if u.about_change and not _pays_online(order, state) else ""


def _to_tell(order: Order, state: dict, text: str, u: Understanding, lang: str, rules: Rules) -> Step:
    """A wish for the courier that is in no booking, because they had it afterwards. A person has to tell the courier, so we do not say "noted"."""
    step = _to_desk(lang, state["untold"])
    if _wishes_somebody(u):
        allowed = knowledge.find(text, rules.answers)
        step.replies.insert(0 if allowed else 1, _about_somebody(order, state, lang, allowed, noted=False))
    elif u.about_change:
        step.replies += _or_online(order, lang, rules)
    elif not (u.leave_with or u.about_call):  # from an earlier message, and now they do not want the other day after all
        step.replies.append(say("stays_booked", lang, when=_booked_for(state, lang)))
    return step


def _about_the_call(state: dict, lang: str) -> str:
    return say("call_first" if state["about_call"] == CALL_FIRST else "no_call", lang)


def _pays_online(order: Order, state: dict) -> bool:
    return state["prepaid"] or "prepaid" in state["done"] or not order.amount


def _or_online(order: Order, lang: str, rules: Rules) -> list[str]:
    """How they can do without any cash. We only tell them: the switch needs their own words, and then their yes."""
    return [say("or_pay_online", lang, amount=order.amount, words=BUTTON["pay_online"][lang])] if "prepaid" in rules.actions else []


def _about_the_change(order: Order, state: dict, theirs: Answer | None, lang: str, rules: Rules) -> str:
    """
    "Bring change for 500" goes into the booking as a note, and nobody knows whether the courier will have it. Unless the brand has a rule for it.
    """
    if _pays_online(order, state):
        return say("no_cash_needed", lang)
    if theirs:
        return theirs.text(lang)
    wish = state["about_change"]
    much = re.search(r"\d+", wish)
    kind = "change" if not much else "change_for" if wish.startswith("change") else "in_change"
    return " ".join([say("bring_change", lang, change=say(kind, lang, much=much and much[0])), *_or_online(order, lang, rules)])


def _also(order: Order, state: dict, u: Understanding, lang: str, step: Step, allowed: Answer | None = None) -> Step:
    """Before our question, what else they wanted in the same message: a discount, or to know what it costs."""
    if u.asks_discount:
        step.replies.insert(0, say("no_promise_short", lang))
    elif u.asks_what or (u.about and u.keeps_order):
        step.replies.insert(0, _told(order, state, u, lang))
    elif u.hour == "odd" or (u.hour and u.yes and state["awaiting"] == "confirm"):
        step.replies.insert(0, say("about_exact_time", lang))  # "tomorrow at 10 pm", "yes, at 5 sharp"
    if _wishes_somebody(u):
        step.replies.insert(0, _about_somebody(order, state, lang, allowed))
    return step


def _tell(order: Order, state: dict, about: str, lang: str, rules: Rules) -> Step:
    """Say this, and ask our open question again: their next yes will be taken as the answer to it."""
    if "rto" in state["done"]:
        return Step([about], status=RESOLVED)
    if state["booked"] and state["awaiting"] is None:
        state["awaiting"] = "change"
    return Step([f"{about} {_question(order, state, lang, rules)}"])


def open_question(order: Order, state: dict, lang: str, rules: Rules) -> str:
    """What the customer has not answered yet, for the reminder."""
    return _question(order, state, lang, rules)


def _question(order: Order, state: dict, lang: str, rules: Rules) -> str:
    """
    What the customer is being asked now. It is repeated after anything else we
    say, because their next yes will be taken as the answer to it.
    """
    awaiting = state["awaiting"]
    if awaiting == "confirm":
        return _read_out(order, state, lang, rules)
    if awaiting == "day":
        return _ask_day(state, lang)
    if awaiting == "slot" and state["day"]:
        return _ask_slot(state, lang)
    if awaiting == "what":
        return say("what_to_change", lang, rules.tone)
    if awaiting in ("line1", "unit", "landmark", "pincode"):
        return say("need_street" if awaiting == "line1" and state["address"].get("line1") else f"need_{awaiting}", lang)
    if awaiting == "other_address":
        return say("other_address", lang)
    if awaiting == "stop":
        return say("opt_out_hint", lang)
    if state["booked"]:
        return say("already_booked", lang, when=_booked_for(state, lang))
    return _ask(order, lang, rules)


def _merge(state: dict, u: Understanding) -> bool:
    """Add what the customer said to the decision. True if it changed anything."""
    before = (state["day"], state["slot"], dict(state["address"]), state["prepaid"], state["rto"])
    if u.leave_with:
        state["leave_with"] = u.leave_with
        if _wishes_somebody(u):  # the days when they are not at home are possible again
            state["refused"] = [what for what in state.get("refused", ()) if what in u.refused]
    if u.rto:
        state.update(day=None, slot=None, address={}, prepaid=False, rto=True)
    else:
        if u.day:
            if (booked := state["booked"]) and not u.slot and state["day"] and state["day"] != str(u.day) == booked["date"]:
                state["slot"] = booked["slot"]  # "no, keep Tuesday": as booked, and not at the time we proposed for another day
            state["day"] = u.day.isoformat()
        if u.slot or (u.same_time and state["booked"]):
            state["slot"] = u.slot or state["booked"]["slot"]
        if u.any_time and not (u.day and u.slot):
            _earliest(state)
        if u.address:
            _add_address(state, u.address)
        if u.pays_cash:
            state["prepaid"] = False  # they changed their mind before we switched it
        elif u.prepaid and "prepaid" not in state["done"]:
            state["prepaid"] = True
        if u.address_is_right:
            state["address_ok"] = True
            if state["awaiting"] == "other_address":
                state["address"], state["awaiting"] = {}, None
        if u.is_request or u.keeps_order:
            state["rto"] = False
    return before != (state["day"], state["slot"], state["address"], state["prepaid"], state["rto"])


ONLY_THAT = re.compile(r"(?<![a-z])(?:only|just|sirf|bas)(?![a-z])|सिर्फ|सिर्फ़|बस|மட்டும்", re.I)
MARKUP = re.compile(r"</?[a-z][^<>]{0,80}>|[<>{}]", re.I)


def _without_markup(value: str) -> str:
    return " ".join(MARKUP.sub(" ", value).split()).strip(" ,")


def _with_our_street(order: Order, state: dict, text: str, u: Understanding) -> dict[str, str]:
    """
    "Only the pincode is wrong", "the address is right, it's opposite the temple": the street that the TMS has, with what
    they said. We do not write that street in our question, because whoever reads it may be somebody else.
    """
    known = state["address"].get("line1") or state.get("saved_address")
    if u.stop or u.rto or u.address.get("line1") or known or not order.line1 or NO_STREET.fullmatch(order.line1):
        return {}
    if only_the_pincode(text):
        return {"line1": order.line1, "landmark": NONE, **u.address}
    if u.address_is_right and set(u.address) == {"landmark"} and order.pincode:
        return {"line1": order.line1, "pincode": order.pincode, **u.address}
    return {}


def _add_address(state: dict, new: dict[str, str]) -> None:
    """Add what they sent to the address we are building, without markup: other systems will show it too."""
    old, new = state["address"], {part: _without_markup(value) for part, value in new.items()}
    if state["awaiting"] == "other_address" and "line1" in new:
        old = {}  # another place, so not with the landmark of the first one
    had, street = old.get("line1", ""), new.get("line1", "")
    only_a_floor = not names_a_house(had) and had.lower() not in street.lower()
    if street and NO_STREET.fullmatch(had) and (only_a_floor or not names_a_house(street)):
        new = {**new, "line1": f"{had}, {street}"}  # "Flat 302", and then "3rd Main, Tulsi Road"
    state["address"] = {**old, **new}


def _earliest(state: dict) -> None:
    for day in _days_left(state) or dates.bookable_days():
        if state["day"] and day.isoformat() != state["day"]:
            continue
        slots = _times_left(state, day) or dates.open_slots(day)
        if not state["slot"] or state["slot"] in slots:
            state["day"], state["slot"] = day.isoformat(), state["slot"] or slots[0]
            return


def _take_free_text(state: dict, awaiting: str, text: str, u: Understanding) -> bool:
    """We asked for a landmark or a street, so a plain answer is that, unless it is "ok", "what?" or "I already told you"."""
    said = " ".join((how_often(without_the_wait(text)[0]) if u.waited else text).split()).strip(" .,")
    if is_trick(text) or not MARKUP.sub("", said).strip(" .,") or only_the_pincode(text):
        return False  # orders to a machine are no place that a courier can find, and nor is "just change the pin"
    place = place_in(said, says_no=u.no) if not u.waited or names_a_place(said) else ""  # "4 days over and nothing"
    if awaiting == "line1":
        value = place if place != NONE and not (u.no or u.yes) and 3 <= len(place) <= 120 else ""
    elif place in ("", NONE):
        value = NONE if place or state["unclear"] else ""  # they have none, or did not name one twice. We do not ask for ever
    else:
        value = named_place(place) or place  # "it is SBI ATM"
    if value:
        _add_address(state, {awaiting: value})
    return bool(value)


def _pending(state: dict) -> bool:
    """Have they asked for something that is not in the TMS yet?"""
    return bool(state["day"] or state["slot"] or state["address"] or state["prepaid"] or state["rto"])


def _clear(state: dict) -> None:
    state.update(day=None, slot=None, address={}, prepaid=False, rto=False, awaiting=None)


# -- what to ask or confirm next --------------------------------------------------

def _next(order: Order, state: dict, lang: str, is_serviceable: Callable[[str], bool], rules: Rules) -> Step:
    if not state["rto"]:
        question = _address_question(order, state, lang, is_serviceable) or _time_question(state, lang)
        if question:
            return Step([question])
        if (state["booked"] and not state["address"] and not state["prepaid"]
                and state["booked"] == {"date": state["day"], "slot": state["slot"]}):
            _clear(state)
            return Step([_done_reattempt(state, lang, rules)], status=RESOLVED)
    state["awaiting"] = "confirm"
    return Step([_read_out(order, state, lang, rules)])


def _address_question(order: Order, state: dict, lang: str, is_serviceable: Callable[[str], bool]) -> str | None:
    address = state["address"]
    if state["awaiting"] == "other_address" and not address.get("pincode"):
        return say("other_address", lang)
    if not address:
        wanted = order.reason == "ADDRESS_ISSUE" and "address" not in state["done"] and not state["address_ok"]
        if not wanted or state["asked_address"]:
            return None
        state["asked_address"], state["awaiting"] = True, "address"
        return say("ask_ADDRESS_ISSUE", lang)

    if pincode := address.get("pincode"):
        if len(pincode) != 6 or pincode[0] == "0":
            del address["pincode"]
            state["awaiting"] = "pincode"
            return say("pincode_length", lang, pincode=pincode)
        if not is_serviceable(pincode):
            del address["pincode"]
            state["awaiting"] = "other_address"
            return f"{say('pincode_unserviceable', lang, pincode=pincode)} {say('other_address', lang)}"
    if not address.get("line1") and (saved := state.get("saved_address")):
        address.update({**saved, **address})  # "sorry, the pincode is 411021", after we saved the rest
    if not address.get("line1") or NO_STREET.fullmatch(address["line1"]):
        state["awaiting"] = "line1"  # never the street on file without asking: that may be what is wrong
        return say("need_street" if address.get("line1") else "need_line1", lang)
    for part in ("landmark", "pincode"):
        if not address.get(part):
            again = state["awaiting"] == part == "landmark"
            state["awaiting"] = part
            return say("need_landmark_or_no" if again else f"need_{part}", lang)
    return None


def _time_question(state: dict, lang: str) -> str | None:
    booked = state["booked"]
    if booked and state["slot"] and not state["day"] and state["awaiting"] != "day" and \
            state["slot"] in dates.open_slots(date.fromisoformat(booked["date"])):
        state["day"] = booked["date"]  # "make it morning": the same day, which they still have to confirm
    if booked and state["day"] and not state["slot"] and state["awaiting"] != "slot" and \
            booked["slot"] in _times_left(state, date.fromisoformat(state["day"])):
        state["slot"] = booked["slot"]  # "are you coming tomorrow?": yes, as booked. "Make it Thursday": at the same time
    if not state["day"]:
        if not state["slot"] and (state["address"] or state["prepaid"]):
            return None  # fix that first; the day is asked afterwards
        state["awaiting"] = "day"
        return _ask_day(state, lang)
    day = date.fromisoformat(state["day"])
    if day not in dates.bookable_days():
        state["day"], state["awaiting"] = None, "day"
        return say("bad_day", lang, day=day_name(day, lang), days=_days(state, lang))
    slots = dates.open_slots(day)
    if state["slot"] not in slots:
        is_over = bool(state["slot"])
        state["slot"], state["awaiting"] = None, "slot"
        return _ask_slot(state, lang, is_over)
    return None


def _hear_refusals(state: dict, u: Understanding) -> bool:
    """
    Remember which days and times do not suit them, so that we do not offer those again, until they name one themselves.
    A plain "no" refuses all that we offered, and when there is only one left, a plain "ok" names it.
    True if we should ask once more before we give up: "no" to a list of days may be no answer to it.
    """
    awaiting, day, ask_again = state["awaiting"], state["day"], False
    if awaiting == "day" or (awaiting == "slot" and day):
        offered = [str(d) for d in _days_left(state)] if awaiting == "day" else _times_left(state, date.fromisoformat(day))
        answers = not (u.is_request or u.keeps_order or u.wants_change or u.asks_something or u.asks_discount)
        if u.none_of_them or (u.no and answers and (len(offered) < 2 or not u.unknown)):
            u.refused |= {*offered}
            u.new_time, u.new_slot = awaiting == "day", awaiting == "slot"
            ask_again = len(offered) > 1 and not u.none_of_them
        elif len(offered) == 1 and awaiting == "day" and ((u.slot and not u.day) or (u.yes and not u.is_request and _clear_yes(state, u))):
            u.day = date.fromisoformat(offered[0])  # "ok", or "in the evening"
        elif u.yes and not u.is_request and _clear_yes(state, u):
            if len(offered) == 1:
                u.slot = offered[0]
            elif not offered:
                state["refused"] = []  # one of those days does suit them, then. Which one?
    if not u.refused and "refused" not in state:
        return ask_again
    new = {f"{day} {what}" if day and what in dates.SLOTS else what for what in u.refused}
    if state["slot"] in new or f"{day} {state['slot']}" in new:
        state["slot"] = None
    if day in new:
        state["day"] = None
    wished = str(u.day) if u.day else day
    state["refused"] = sorted({*state.get("refused", ()), *new} - {str(u.day), u.slot, f"{wished} {u.slot}"})
    return ask_again


def _times_left(state: dict, day: date) -> list[str]:
    """When we can still come on that day, without what does not suit them."""
    return [slot for slot in dates.open_slots(day) if not {str(day), slot, f"{day} {slot}"} & {*state.get("refused", ())}]


def _days_left(state: dict) -> list[date]:
    return [day for day in dates.bookable_days() if _times_left(state, day)]


def _ask_day(state: dict, lang: str) -> str:
    return say({0: "only_days", 1: "one_day"}.get(len(_days_left(state)), "need_day"), lang, days=_days(state, lang))


def _days(state: dict, lang: str) -> str:
    """If nothing that is left suits them, all of them: they have to know what is possible."""
    return ", ".join(day_name(day, lang) for day in _days_left(state) or dates.bookable_days())


def _ask_slot(state: dict, lang: str, is_over: bool = False) -> str:
    day = date.fromisoformat(state["day"])
    slots = _times_left(state, day) or dates.open_slots(day)
    key = "slot_over" if is_over else "one_slot" if len(slots) == 1 else "need_slot"
    return say(key, lang, day=day_name(day, lang), slots=" / ".join(SLOT[lang][s] for s in slots))


def _read_out(order: Order, state: dict, lang: str, rules: Rules) -> str:
    """What we are about to write, for their yes. A pincode of another city may be a slip, or the place they moved to: we say so."""
    question = say("confirm", lang, summary=_summary(order, state, lang, rules))
    pincode = state["address"].get("pincode")
    if not pincode or pincode.startswith(CITY_PINS.get(order.city, "")):
        return question
    return f"{say('pincode_city', lang, pincode=pincode, city=order.city)} {question}"


def _summary(order: Order, state: dict, lang: str, rules: Rules) -> str:
    if state["rto"]:
        return say("part_rto" if "rto" in rules.actions else "part_rto_without_rto", lang)
    parts = []
    if address := state["address"]:
        key = "part_same_street" if address["line1"] == _without_markup(order.line1) else "part_address"
        parts.append(say(key if address.get("landmark") != NONE else f"{key}_only", lang, **address))
    if state["prepaid"]:
        parts.append(say("part_prepaid", lang, amount=order.amount))
    if state["day"]:
        parts.append(say("part_reattempt", lang, when=when(date.fromisoformat(state["day"]), state["slot"], lang)))
    return "; ".join(parts)


def _writes(order: Order, state: dict) -> list[tuple[str, dict[str, Any]]]:
    """The address goes first: a booking to the wrong address would only fail again."""
    if state["rto"]:
        return [("rto", {"reason": "Customer confirmed on chat: does not want the order"})]
    writes: list[tuple[str, dict[str, Any]]] = []
    if address := state["address"]:
        writes.append(("address", {**address, "city": city_of(address["pincode"], order.city)}))
    if state["prepaid"]:
        writes.append(("prepaid", {"mode": "prepaid"}))
    if state["day"]:
        writes.append(("reattempt", {"date": state["day"], "slot": state["slot"], "note": note_for_the_courier(state)}))
    return writes


def note_for_the_courier(state: dict, booked: str = "Confirmed by customer on chat") -> str:
    """It goes to the TMS with the booking."""
    return ". ".join([booked, *wishes_in(state)])


def wishes_in(state: dict) -> list[str]:
    """What the courier should know. In our own words, because what the customer wrote may hold a name or a number."""
    where, call, change = state.get("leave_with"), state.get("about_call"), state.get("about_change")
    wishes = [("Asks to give it to nobody else" if where == NOBODY_ELSE else f"Asks to leave it {where}")] if where else []
    if call:
        wishes.append("Asks for a call before coming" if call == CALL_FIRST else NEEDS_NO_CALL)
    if change and not (state["prepaid"] or "prepaid" in state["done"]):
        wishes.append(f"Asks to bring {change}")
    return wishes


def suggestions(order: Order, state: dict, status: str, lang: str, rules: Rules = STANDARD) -> list[str]:
    """Answers the customer can tap instead of typing, for the question just asked."""
    if status not in (WAITING, RESOLVED, NEEDS_DESK) or "rto" in state["done"]:
        return []
    awaiting, days = state["awaiting"], _days_left(state) or dates.bookable_days()
    button = lambda name: BUTTON[name][lang]
    soon = [when(d, s, lang) for d in days[:2] for s in ("morning", "evening") if s in _times_left(state, d)][:3]
    if awaiting == "confirm":
        return [button("yes"), button("change")]
    if awaiting == "what":
        return [button(part) for part in ((["day", "time"] if state["day"] else []) + (["unit", "landmark", "pincode"] if state["address"] else []))]
    if awaiting == "stop":
        return ["STOP"]
    if awaiting == "landmark":
        return [button("no_landmark")]
    if awaiting in ("day", "change"):
        return [day_name(d, lang) for d in days]
    if awaiting == "slot" and state["day"]:
        day = date.fromisoformat(state["day"])
        return [SLOT[lang][s] for s in _times_left(state, day) or dates.open_slots(day)]
    if awaiting == "start":
        return {"ADDRESS_ISSUE": [], "COD_NOT_READY": [button("pay_online")] + soon[:2] if "prepaid" in rules.actions else soon,
                "CUSTOMER_REFUSED": soon[:2] + [button("return")]}.get(order.reason, soon)
    return []


# -- after the TMS answered ---------------------------------------------------------

@dataclass(frozen=True)
class WriteResult:
    action: str
    outcome: str                 # "ok", "rejected" (the TMS said no) or "unknown" (gave up)
    payload: dict[str, Any]
    response: dict[str, Any] = field(default_factory=dict)
    code: str = ""


def finish(order: Order, state: dict, lang: str, results: list[WriteResult], rules: Rules = STANDARD) -> Step:
    said: list[str] = []
    for r in results:
        if r.action == "opt_out":
            # We stop messaging whatever the TMS says; the write is retried in the background.
            return Step([say("opted_out", lang)], status=OPTED_OUT)
        if r.outcome == "rejected":
            return _rejected(state, lang, r, said)
        if r.outcome != "ok":  # only a plain yes from the TMS counts as one
            hand_over(state)
            if r.action in ("reattempt", "rto"):
                state["booked"] = None  # the old slot or the new one: until the TMS says it, neither is told to them as booked
            state["asked_address"] |= r.action == "address"  # we have it, and it is still being sent
            return Step([" ".join(said + [say("tms_down", lang)])], status=NEEDS_DESK, note="the TMS did not answer, trying again")
        note_done(state, r)
        if r.action == "reattempt":
            said.append(_done_reattempt(state, lang, rules))
            if state.pop("tell_call", False):
                said.append(_about_the_call(state, lang))
        else:
            said.append(done(order, r, lang, rules))
    if any(r.action == "prepaid" and not r.response.get("payment_link") for r in results):
        hand_over(state)
        return Step([" ".join(said)], status=NEEDS_DESK, note="the TMS gave no payment link")
    hand_over(state, to_desk=False)
    if state["booked"] and state.get("untold"):  # "pay online, and leave it with the guard", when it was booked already
        state["with_desk"] = True
        return Step([" ".join([*said, say("to_desk", lang)])], status=NEEDS_DESK, note=state["untold"])
    if "rto" in state["done"] or state["booked"]:
        return Step([" ".join(said)], status=RESOLVED)
    state["awaiting"] = "day"  # a new address or online payment alone does not bring the parcel
    return Step([" ".join([*said, say("when_to_come", lang, days=_days(state, lang))])])


def done(order: Order, r: WriteResult, lang: str, rules: Rules) -> str:
    """The sentence that says it is done, whoever did it."""
    if r.action == "reattempt":
        return say("done_reattempt", lang, rules.tone, when=when(date.fromisoformat(r.payload["date"]), r.payload["slot"], lang))
    if r.action == "prepaid":
        link = r.response.get("payment_link")
        return say("done_prepaid", lang, link=link) if link else say("done_prepaid_no_link", lang)
    return say(f"done_{r.action}", lang, rules.tone)


def city_of(pincode: str, otherwise: str) -> str:
    return next((city for city, pin in CITY_PINS.items() if pincode.startswith(pin)), otherwise)


def note_done(state: dict, r: WriteResult) -> None:
    """The TMS accepted this. Keep it in the state, whoever asked for it."""
    if r.action != "opt_out":
        state["done"] = sorted({*state["done"], r.action})
    if r.action in ("reattempt", "rto") or (r.action == "prepaid" and state.get("untold") == CHANGE_AT_THE_DOOR):
        state.pop("untold", None)  # it is in the note of this booking, or nobody needs it any more
    if r.action == "reattempt":
        state["booked"] = {"date": r.payload["date"], "slot": r.payload["slot"]}
        state.pop("refused", None)  # that search is over
    elif r.action == "address":
        state["saved_address"] = {k: v for k, v in r.payload.items() if k != "city"}
    elif r.action == "rto":
        state["booked"] = None


def is_open_decision(order: Order, state: dict, writes: list[tuple[str, dict[str, Any]]]) -> bool:
    """
    Is this what the conversation was last about? After an outage nothing is
    pending in the state; after a crash it still waits for the yes to these.
    A refused address goes back into the state, so that its pincode can be corrected.
    """
    if _pending(state) and _writes(order, state) != writes:
        return False
    for action, payload in writes:
        if action == "address":
            state["address"] = {k: v for k, v in payload.items() if k != "city"}
    return True


def _done_reattempt(state: dict, lang: str, rules: Rules) -> str:
    booked = state["booked"]
    return say("done_reattempt", lang, rules.tone, when=when(date.fromisoformat(booked["date"]), booked["slot"], lang))


def _rejected(state: dict, lang: str, r: WriteResult, said: list[str]) -> Step:
    if r.code == "OPTED_OUT":
        return Step(status=OPTED_OUT)  # say nothing at all
    if r.code == "PARCEL_CLOSED":  # delivered or on its way back since we last heard. A person tells them, and knows why
        hand_over(state)
        if r.response["parcel"] == "returned":
            state.update(booked=None, done=sorted({*state["done"], "rto"}))
        return Step([" ".join(said + [say("to_desk", lang)])], status=NEEDS_DESK, note=f"changed in the TMS: the parcel was {r.response['parcel']}")
    if r.code in ("BAD_DATE", "BAD_SLOT"):
        state.update(day=None, slot=None, awaiting="day", address={}, prepaid=False)
        return Step([" ".join(said + [_ask_day(state, lang)])])
    if r.code in ("NOT_SERVICEABLE", "BAD_PINCODE"):
        state["address"].pop("pincode", None)
        state["awaiting"] = "other_address"
        return Step([" ".join([*said, say("pincode_unserviceable", lang, pincode=r.payload.get("pincode", "")), say("other_address", lang)])])
    hand_over(state)
    return Step([" ".join(said + [say("to_desk", lang)])], status=NEEDS_DESK, note=f"the TMS refused it: {r.code}")
