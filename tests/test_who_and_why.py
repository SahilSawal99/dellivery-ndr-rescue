"""
What customers write about other people: "leave it with the guard", "my mother didn't know and sent it back", "nobody
came", "he asked for 100 rupees more". who_and_why.txt holds the messages, in four languages.

They were written while the rules were being improved, so they show that something stays right and say little about new
wording (for that: docs/testing.md). Below them, whole conversations: what the courier, the desk and the brand get to see.
"""
from datetime import date

import pytest

from app import agent
from app.agent import Order
from app.brands import tidy
from app.db import Conversation, TmsWrite
from app.desk import Desk
from app.escalation import URGENT
from app.leave_with import CALL_FIRST, NO_CALL, leave_with
from app.replies import TEXT
from app.words import normalise
from tests.test_answers_to_a_summary import lists
from tests.test_business_rules import save
from tests.test_conversations import TUE, WED, Chat

LISTS = {name.split(":")[0]: [[part.strip() for part in line.split(" | ")] for line in lines] for name, lines in lists("who_and_why.txt").items()}


def ids(name: str) -> list[str]:
    return [row[-1] for row in LISTS[name]]


def says(text: str, reason: str = "CUSTOMER_NOT_REACHABLE") -> tuple[agent.Step, dict, str]:
    """The answer to our first message, without a server."""
    order = Order(brand="Plum", item="Kurta", amount=399, reason=reason, remark="", city="Pune", line1="x")
    state = {**agent.new_state(), "awaiting": "start"}
    step, language = agent.handle(order, state, text, "en", lambda pincode: True)
    assert not step.writes
    return step, state, language


# -- who should take it ------------------------------------------------------------------

@pytest.mark.parametrize("plan, promise, text", LISTS["leave it with somebody"], ids=ids("leave it with somebody"))
def test_who_should_take_it_and_when_come_from_one_message(plan, promise, text):
    step, state, language = says(text)
    assert (f"{state['day'][-2:]} {state['slot'] or ''}".strip() if state["day"] else "day") == plan
    assert (TEXT["with_somebody"][language].format(amount=399) in " ".join(step.replies)) == (promise == "yes")
    assert step.status == "waiting"


@pytest.mark.parametrize("where, text", LISTS["the same words, and three meanings"], ids=ids("the same words, and three meanings"))
def test_a_wish_nobody_else_and_already_there(where, text):
    assert (leave_with(normalise(text))[1] or "-") == where


@pytest.mark.parametrize("where, text", LISTS["a flat, a floor or a gate with its number"], ids=ids("a flat, a floor or a gate with its number"))
def test_the_courier_reads_which_flat_floor_or_gate(where, text):
    assert (leave_with(normalise(text))[1] or "-") == where


def test_where_we_wait_for_an_address_a_flat_is_part_of_it_and_no_wish():
    for text in ("deliver it to flat 14", "flat 14 me de dena", "फ्लैट 302 वाले को दे दो", "ஃப்ளாட் 14 கிட்ட குடுங்க"):
        assert leave_with(normalise(text), address_expected=True)[1] == "", text
    assert leave_with(normalise("leave it with the guard at gate 2"), address_expected=True)[1] == "with the guard, gate 2"


@pytest.mark.parametrize("text", ["don't come tomorrow, leave it with the guard", "kal mat aana, guard ko de dena", "कल मत आना, गार्ड को दे देना"])
def test_a_wish_for_the_guard_does_not_bring_back_the_day_they_refused(text):
    step, state, _ = says(text)
    assert (state["day"], state["awaiting"], state["refused"]) == (None, "day", [TUE]) and "22" not in step.replies[-1]


def test_we_do_not_ask_for_a_day_if_it_is_there_already():
    for text in ("the parcel is with the guard", "guard ko de diya hai", "गार्ड को दे दिया है"):
        step, _, _ = says(text)
        assert step.status == "needs_desk", text


@pytest.mark.parametrize("plan, wish, text", LISTS["call me before you come"], ids=ids("call me before you come"))
def test_a_call_before_they_come_is_a_note_for_the_courier(plan, wish, text):
    step, state, language = says(text)
    known = {CALL_FIRST: "first", NO_CALL: "none", None: "-"}[state.get("about_call")]
    assert known == wish
    if plan != "-":  # "-": what they say about the last visit
        assert (f"{state['day'][-2:]} {state['slot'] or ''}".strip() if state["day"] else "day") == plan and step.status == "waiting"
        assert step.replies[0] == TEXT["call_first" if wish == "first" else "no_call"][language]


# -- why nobody opened, and what the courier did ------------------------------------------------------------------

@pytest.mark.parametrize("text", [row[0] for row in LISTS["why nobody opened"]])
def test_an_excuse_is_no_wish_so_we_go_on_and_ask_for_a_day(text):
    step, state, _ = says(text)
    assert (step.status, state["day"], state["rto"], state["awaiting"]) == ("waiting", None, False, "day")


@pytest.mark.parametrize("text", [row[0] for row in LISTS["nobody called or came"]])
def test_we_are_sorry_that_nobody_came_and_ask_for_a_day(text):
    step, state, language = says(text)
    said = step.replies[1:] if step.replies[0] == TEXT["sorry_for_the_wait"][language] else step.replies  # "I was at home the whole day"
    assert said[0].startswith(TEXT["about_why"][language].split("{")[0].strip()[:20])
    assert (step.status, state["day"], state["awaiting"]) == ("waiting", None, "day")


@pytest.mark.parametrize("who, text", LISTS["about the courier"], ids=ids("about the courier"))
def test_a_person_looks_at_complaints_about_the_courier_and_at_nothing_that_only_sounds_like_one(who, text):
    step, state, _ = says(text)
    assert (step.status == "needs_desk") == (who == "person")
    assert (state.get("about_courier") == agent.RUDE) == (who == "person")


REASONS = ["CUSTOMER_NOT_REACHABLE", "CUSTOMER_REFUSED", "ADDRESS_ISSUE", "COD_NOT_READY"]


@pytest.mark.parametrize("reason", REASONS)
def test_a_damaged_parcel_is_not_sent_again_before_a_person_has_looked_at_it(reason):
    assert len(LISTS["the parcel is damaged"]) >= 130
    wrong = []
    for then, text in LISTS["the parcel is damaged"]:
        step, state, _ = says(text, reason)
        if (got := "desk" if step.status == "needs_desk" else "back" if state["rto"] else "-") != then:
            wrong.append((text, then, got))
    assert wrong == []


# -- whole conversations ------------------------------------------------------------------

@pytest.fixture
def chat(tmp_path):
    return lambda *a, **k: Chat(tmp_path, *a, **k)


def notes(chat: Chat) -> list[str]:
    """What the courier reads in the TMS."""
    with chat.service.db.session() as s:
        return [w.payload["note"] for w in s.query(TmsWrite).filter_by(action="reattempt").order_by(TmsWrite.id)]


def events(chat: Chat, name: str) -> list[str]:
    return [e["detail"] for e in chat.service.timeline(chat.awb) if e["event"] == name]


def story(chat: Chat) -> str:
    return Desk(chat.service).conversation(chat.id)["story"]["text"]


@pytest.mark.parametrize("wish, note", [
    ("give it to flat 14, tomorrow evening", "Asks to leave it at flat 14"), ("kal shaam ko gate no 3 pe chhod dena", "Asks to leave it at gate 3")])
def test_the_number_of_the_flat_or_gate_reaches_the_courier(chat, wish, note):
    c = chat()
    c.says(wish)
    c.says("yes")
    assert c.booked == (TUE, "evening") and notes(c) == [f"Confirmed by customer on chat. {note}"]


def test_the_wish_is_read_out_and_goes_to_the_courier_as_a_note(chat):
    c = chat()
    asked = c.says("I'll be at work, leave it with the guard tomorrow evening")
    assert "I cannot promise it" in asked and "Is this correct?" in asked and c.booked is None
    c.says("yes")
    assert c.booked == (TUE, "evening")
    assert notes(c) == ["Confirmed by customer on chat. Asks to leave it with the guard"]
    assert events(c, "WISH_FOR_THE_COURIER") == ["with the guard"]
    assert "They asked the courier to leave it with the guard." in story(c)


@pytest.mark.parametrize("language, day, yes", [
    ("en", "tomorrow evening", "Yes, but please call me before you come"), ("hinglish", "kal shaam", "haan, aane se pehle call kar lena"),
    ("hi", "कल शाम", "हाँ, आने से पहले फ़ोन कर लेना"), ("ta", "நாளை மாலை", "ஆமா, வர்றதுக்கு முன்னாடி கால் பண்ணுங்க")])
def test_a_yes_with_a_wish_for_a_call_books_at_once_and_says_that_it_is_only_noted(chat, language, day, yes):
    c = chat()
    c.says(day)
    said = c.says(yes)
    assert c.booked == (TUE, "evening") and c.count("REATTEMPT_SCHEDULED") == 1
    assert said.endswith(TEXT["call_first"][language])
    assert notes(c) == ["Confirmed by customer on chat. Asks for a call before coming"]
    assert events(c, "WISH_FOR_THE_COURIER") == ["call before coming"]
    assert "They want a call before the courier comes." in story(c)


def test_both_wishes_go_into_one_note(chat):
    c = chat()
    c.says("tomorrow evening, leave it with the guard and call me before coming", "yes")
    assert notes(c) == ["Confirmed by customer on chat. Asks to leave it with the guard. Asks for a call before coming"]


def test_we_say_it_once(chat):
    c = chat()
    assert "you want a call first" in c.says("call me before you come")
    assert "call first" not in c.says("tomorrow evening, and call me before you come") + c.says("yes")
    assert notes(c)[0].endswith("Asks for a call before coming")


def test_a_wish_for_a_call_after_the_booking_goes_to_a_person_because_the_note_is_written(chat):
    c = chat()
    c.says("tomorrow evening", "yes", "call me before you come")
    assert c.status == "needs_desk" and c.count("REATTEMPT_SCHEDULED") == 1
    assert c.says("tomorrow evening") and c.count("REATTEMPT_SCHEDULED") == 1


@pytest.mark.parametrize("text", ["no need to call", "call karne ki zaroorat nahi", "कॉल करने की ज़रूरत नहीं", "கால் பண்ண தேவையில்லை"])
def test_no_need_to_call_after_the_booking_changes_nothing(chat, text):
    c = chat()
    c.says("tomorrow evening", "yes", text)
    assert c.status == "resolved" and c.booked == (TUE, "evening") and c.count("REATTEMPT_SCHEDULED") == 1


def test_a_call_before_you_come_is_no_yes_to_a_return(chat):
    c = chat("CUSTOMER_REFUSED")
    c.says("nahi chahiye")
    assert "wapas bhejna" in c.says("haan, aane se pehle call karna")
    assert c.shipment["status"] == "NDR"


def test_only_to_me_is_a_note_too_and_needs_no_warning(chat):
    c = chat()
    assert "promise" not in c.says("tomorrow evening, don't give it to the guard")
    c.says("yes")
    assert notes(c) == ["Confirmed by customer on chat. Asks to give it to nobody else"]
    assert "They asked the courier to give it to nobody else." in story(c)


def test_a_wish_that_comes_after_the_booking_makes_no_second_one(chat):
    c = chat()
    c.says("tomorrow evening", "yes")
    assert "I cannot promise it" in c.says("leave it with my neighbour")
    c.says("ok", "thanks")
    assert c.count("REATTEMPT_SCHEDULED") == 1 and c.booked == (TUE, "evening")
    assert events(c, "WISH_FOR_THE_COURIER") == ["with a neighbour"]


# The note goes to the TMS with the booking. A wish that comes later is in no note, so a person has to tell the courier.
AFTERWARDS = [("en", "tomorrow evening", "yes", "leave it with the guard"), ("hinglish", "kal shaam", "haan", "guard ko de dena"),
              ("hi", "कल शाम", "हाँ", "गार्ड को दे देना"), ("ta", "நாளை மாலை", "ஆமா", "செக்யூரிட்டி கிட்ட குடுத்துடுங்க")]


@pytest.mark.parametrize("language, day, yes, wish", AFTERWARDS)
def test_who_should_take_it_after_the_booking_goes_to_a_person(chat, language, day, yes, wish):
    c = chat()
    c.says(day, yes)
    said = c.says(wish)
    assert said == f"{TEXT['to_desk'][language]} {TEXT['with_somebody_later'][language].format(amount=399)}"  # and not "I have noted that"
    assert c.status == "needs_desk" and events(c, "WISH_FOR_THE_COURIER") == ["with the guard"]
    with c.service.db.session() as s:
        assert s.get(Conversation, c.id).desk_reason == "after_booking"
    c.says(yes)
    assert c.booked == (TUE, "evening") and c.count("REATTEMPT_SCHEDULED") == 1 and notes(c) == ["Confirmed by customer on chat"]


def test_no_text_for_a_later_wish_says_that_it_is_noted():
    for noted, later in (("with_somebody", "with_somebody_later"), ("with_somebody_prepaid", "with_somebody_later_prepaid")):
        for language, text in TEXT[later].items():
            assert len(text) < len(TEXT[noted][language]) and "note" not in text


def test_what_the_courier_can_read_already_needs_no_person(chat):
    c = chat()
    c.says("leave it with the guard tomorrow evening", "yes", "please leave it with the guard")
    assert c.status == "resolved" and notes(c) == ["Confirmed by customer on chat. Asks to leave it with the guard"]
    c.says("no, give it to my neighbour")  # that is somebody else
    assert c.status == "needs_desk" and c.count("REATTEMPT_SCHEDULED") == 1


def test_a_new_day_with_the_wish_is_a_new_booking_and_needs_no_person(chat):
    c = chat()
    c.says("tomorrow evening", "yes", "Wednesday evening, and leave it with the guard", "yes")
    assert c.status == "resolved" and c.booked == (WED, "evening")
    assert notes(c) == ["Confirmed by customer on chat", "Confirmed by customer on chat. Asks to leave it with the guard"]


@pytest.mark.parametrize("wish", ["leave it with the guard", "call me before you come", "don't give it to anyone else", "bring change for 500"])
def test_who_drops_the_other_day_again_does_not_lose_the_wish(chat, wish):
    c = chat()
    c.says("tomorrow evening", "yes", "Wednesday please", wish)
    assert c.status == "waiting" and c.booked == (TUE, "evening")
    assert "Until then, your delivery stays booked for Tuesday 22 Dec, evening." in c.says("no, keep Tuesday")
    assert c.status == "needs_desk" and c.booked == (TUE, "evening") and c.count("REATTEMPT_SCHEDULED") == 1


def test_who_also_pays_online_does_not_lose_it_either(chat):
    c = chat()
    c.says("tomorrow evening", "yes", "can I pay online? and leave it with the guard")
    assert c.shipment["payment_mode"] == "COD"
    assert "A person will look at it." in c.says("yes")
    assert c.shipment["payment_mode"] == "PREPAID_PENDING" and c.status == "needs_desk" and c.count("REATTEMPT_SCHEDULED") == 1


def test_who_has_paid_reads_nothing_about_cash(chat):
    c = chat("COD_NOT_READY")
    c.says("pay online", "yes", "tomorrow evening", "yes")
    said = c.says("leave it with the guard")
    assert "I cannot promise it" in said and "Rs 399" not in said and c.status == "needs_desk"


def test_a_return_needs_nobody_at_the_door(chat):
    c = chat()
    c.says("tomorrow evening", "yes", "cancel it, and leave it with the guard", "yes")
    assert c.status == "resolved" and c.count("RTO_CONFIRMED") == 1


def test_what_a_person_has_seen_is_not_brought_up_again(chat):
    c = chat()
    c.says("tomorrow evening", "yes", "leave it with the guard")
    Desk(c.service).take_over(c.id, by="Meera")
    Desk(c.service).hand_back(c.id, by="Meera")
    said = c.says("ok thanks")
    assert "A person will look at it." not in said and c.status == "resolved"


def test_the_desk_reads_that_the_courier_does_not_know_it_yet(chat):
    c = chat()
    desk, missing = Desk(c.service), "The courier's note does not say that yet."
    c.says("tomorrow evening", "yes", "leave it with the guard")
    assert f"They asked the courier to leave it with the guard. {missing}" in story(c)
    desk.take_over(c.id, by="Meera")
    assert missing in story(c)  # still, because Meera has to tell the courier
    desk.act(c.id, "reattempt", date.fromisoformat(WED), "evening", by="Meera")
    assert missing not in story(c) and notes(c)[-1] == "Booked by the NDR desk. Asks to leave it with the guard"


def test_a_wish_that_is_in_the_note_is_not_called_missing(chat):
    c = chat()
    c.says("tomorrow evening, leave it with the guard, no need to call", "yes", "I want to talk to a person")
    assert c.status == "needs_desk" and "does not say that yet" not in story(c)


def test_who_books_by_hand_passes_on_what_they_wished_for_in_the_chat(chat):
    c = chat()
    c.says("bring change for 500, and call me before you come", "I want to talk to a person")
    Desk(c.service).take_over(c.id, by="Meera")
    Desk(c.service).act(c.id, "reattempt", date.fromisoformat(TUE), "evening", by="Meera")
    assert notes(c) == ["Booked by the NDR desk. Asks for a call before coming. Asks to bring change for Rs 500"]


def test_a_new_day_after_the_wish_keeps_it(chat):
    c = chat()
    c.says("guard ko de dena kal shaam", "haan", "parso kar do", "haan")
    assert c.booked == (WED, "evening") and c.count("REATTEMPT_SCHEDULED") == 2
    assert notes(c)[-1].endswith("Asks to leave it with the guard")


def test_somebody_has_to_pay_unless_it_is_paid(chat):
    assert "pay the Rs 399" in chat().says("leave it with the guard tomorrow evening")
    c = chat("COD_NOT_READY")
    c.says("pay online", "yes")
    said = c.says("leave it with the guard tomorrow evening")
    assert "I cannot promise it" in said and "Rs 399" not in said


GUARDS = {"asks": ["guard ko de do", "leave it with the guard"], "says": {"en": "We hand parcels only to the buyer."}}


def test_the_brands_own_rule_about_guards_comes_first(chat):
    c = chat()
    save(c, GUARDS | {"person": False})
    asked = c.says("leave it with the guard tomorrow evening")
    assert "We hand parcels only to the buyer." in asked and "promise" not in asked
    c.says("yes")
    assert c.booked == (TUE, "evening")


def test_the_brands_own_rule_comes_first_after_the_booking_too(chat):
    c = chat()
    save(c, GUARDS | {"person": False})
    c.says("tomorrow evening", "yes")
    assert c.says("leave it with the guard") == f"We hand parcels only to the buyer. {TEXT['to_desk']['en']}" and c.status == "needs_desk"


def test_and_it_may_ask_for_a_person(chat):
    c = chat()
    save(c, GUARDS | {"person": True})
    assert "We hand parcels only to the buyer." in c.says("leave it with the guard tomorrow evening")
    assert c.status == "needs_desk" and c.booked is None


def test_a_brand_can_write_such_a_rule_and_not_one_for_what_the_agent_does_itself():
    assert tidy([GUARDS], "Snitch")[0]["asks"] == GUARDS["asks"]
    with pytest.raises(ValueError, match="already understands"):
        tidy([GUARDS | {"asks": ["tomorrow evening"]}], "Snitch")


def test_a_complaint_goes_to_a_person_first_and_the_desk_sees_what_it_is_about(chat):
    c = chat()
    c.says("your delivery boy was very rude, he asked for 100 rupees extra")
    assert c.status == "needs_desk" and events(c, "ABOUT_THE_COURIER") == [agent.RUDE]
    with c.service.db.session() as s:
        reason = s.get(Conversation, c.id).desk_reason
    assert reason == "complaint" and reason in URGENT
    assert "They say that the courier was rude or asked for more money." in story(c)
    assert "because they complained" in story(c)


def test_a_damaged_parcel_goes_to_a_person_first_and_the_desk_sees_why(chat):
    c = chat("CUSTOMER_REFUSED")
    c.says("the box was open so I refused, bring me a new one tomorrow evening")
    assert c.status == "needs_desk" and c.booked is None and c.count("RTO_CONFIRMED") == 0
    with c.service.db.session() as s:
        reason = s.get(Conversation, c.id).desk_reason
    assert reason == "damaged" and reason in URGENT
    assert "they say that the parcel is damaged or was opened" in story(c)


def test_who_wants_to_send_a_damaged_parcel_back_is_asked_and_not_argued_with(chat):
    c = chat("CUSTOMER_REFUSED")
    assert "send the order back. Is this correct?" in c.says("the box was torn, please cancel the order")
    c.says("yes")
    assert c.count("RTO_CONFIRMED") == 1


def test_who_complains_and_names_a_day_still_gets_a_new_delivery(chat):
    c = chat()
    assert "Is this correct?" in c.says("your courier was rude. come tomorrow evening")
    c.says("yes")
    assert c.booked == (TUE, "evening") and events(c, "ABOUT_THE_COURIER") == [agent.RUDE]


def test_nobody_came_is_written_down_and_we_go_on(chat):
    c = chat()
    c.says("nobody came to my house", "tomorrow evening", "yes")
    assert c.booked == (TUE, "evening") and events(c, "ABOUT_THE_COURIER") == [agent.NOBODY_CAME]
    assert "They say that nobody came or called." in story(c)


@pytest.mark.parametrize("text", ["wo parcel wapas le gaya", "he took the parcel back", "वो पार्सल वापस ले गया", "பார்சலை திரும்ப எடுத்துட்டு போயிட்டார்",
                                  "वो वापस चला गया", "कूरियर वाला वापस चला गया था", "लड़का लेकर चला गया",
                                  "your rider refused", "the delivery man refused because he was late"])
def test_what_the_courier_did_with_it_is_no_wish_for_a_return(chat, text):
    c = chat()
    c.says(text)
    assert c.status == "waiting"
    c.says("tomorrow evening", "yes")
    assert c.booked == (TUE, "evening") and c.count("RTO_CONFIRMED") == 0
