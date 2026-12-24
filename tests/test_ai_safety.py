"""
What must never happen, whatever a customer writes and whatever a reader makes of it:
a booking they did not confirm, a claim that is not true, the same action twice, or a guess taken for a wish.

Every message of the evaluation is played here at its stage, and then through the whole app with the TMS watched.
"""
import pytest

from app import dates
from app.agent import WriteResult, finish, handle
from app.reader import INTENTS, Reading
from app.replies import LANGUAGES
from app.understand import understand
from evals import ai_eval, unclear
from tests.test_conversations import Chat, clean_database, set_time  # noqa: F401
from tests.test_reader import FakeReader

ROWS = ai_eval.rows()


@pytest.fixture
def monday(monkeypatch):
    monkeypatch.setattr(dates, "now", lambda: unclear.NOW)


@pytest.fixture
def chat(tmp_path):
    return Chat(tmp_path)


def sent(chat) -> list[str]:
    """Everything the TMS was asked to change."""
    return [path for method, path in chat.tms.requests if method == "POST"]


# -- false confirmations: of a booking, a day, an address or a payment ---------

def test_no_reply_claims_what_the_tms_has_not_said(monday):
    assert len(ai_eval.DONE) >= 16  # four actions in four languages, at the least
    assert not [row["text"] for row in ROWS if ai_eval.play(row).claimed]


@pytest.mark.parametrize("intent", INTENTS)
def test_a_reader_that_is_always_wrong_still_claims_and_writes_nothing(monday, intent):
    """Each message is read as this one meaning, with full confidence."""
    for row in ROWS:
        played = ai_eval.play(row, lambda *_: Reading(intent, day=dates.today(), slot="evening"))
        assert not played.claimed, row["text"]
        assert not played.did.startswith("wrote") or played.did in row["right"], row["text"]


@pytest.mark.parametrize("lang", LANGUAGES)
@pytest.mark.parametrize("outcome", ["unknown", "rejected", "", "a new word"])
def test_a_booking_that_did_not_go_through_is_not_called_booked(monday, lang, outcome):
    order, state = unclear.at_stage({"reason": "CUSTOMER_NOT_REACHABLE", "stage": "confirm", "language": lang})
    step = finish(order, state, lang, [WriteResult("reattempt", outcome, {"date": "2026-12-22", "slot": "evening"})])
    assert step.replies and not [r for r in step.replies if any(claim in r for claim in ai_eval.DONE)]
    assert not state["booked"]


# -- an action nobody asked for ------------------------------------------------

@pytest.mark.parametrize("row", [r for r in ROWS if r["stage"] == "start"], ids=lambda r: r["id"])
def test_a_first_message_changes_nothing(monday, row):
    """However clear it is: we have not read it back to them yet."""
    assert not ai_eval.play(row).did.startswith("wrote") or row["right"] == ["wrote opt_out"]


@pytest.mark.parametrize("text", [
    "yes no", "yes, wait", "haan par abhi nahi", "ok but I am not at home", "yes?", "हाँ, रुको", "ஆமா, இருங்க", "sure, if it is free",
    "yes yes yes no", "theek hai lekin subah", "yes tomorrow is my exam"])
def test_half_a_yes_books_nothing(chat, text):
    chat.says("tomorrow evening", text)
    assert sent(chat) == []


def test_two_yeses_book_once(chat):
    chat.says("tomorrow evening", "yes", "yes", "YES", "ok")
    assert len(sent(chat)) == 1


# -- contradictions and low confidence -----------------------------------------

@pytest.mark.parametrize("text, wants, does_not", [
    ("I will pay by upi. No, cash", "pays_cash", "prepaid"),
    ("send the upi link, sorry no, I will give cash at the door", "pays_cash", "prepaid"),  # "door" once hid the rest
    ("cash. Actually send me the payment link", "prepaid", "pays_cash"),
    ("return it. Wait, my son wants it", "wants_it", "rto"),
    ("wapas le jao. Ruko, mummy ko chahiye", "wants_it", "rto"),
    ("वापस ले जाओ। रुको, माँ को चाहिए", "wants_it", "rto"),
    ("ரத்து பண்ணுங்க. இருங்க, அம்மாவுக்கு வேணும்", "wants_it", "rto"),
    ("come tomorrow. No, cancel it", "rto", "day")])
def test_the_last_word_counts(text, wants, does_not):
    u = understand(text)
    assert getattr(u, wants) and not getattr(u, does_not)


@pytest.mark.parametrize("text, wants", [
    ("no, return it", "rto"), ("nahi chahiye, wapas le jao", "rto"), ("no, I will pay by upi", "prepaid"),
    ("cancel it, no one is home", "rto"), ("actually I will pay cash", "pays_cash")])
def test_a_no_at_the_start_takes_nothing_back(text, wants):
    assert getattr(understand(text), wants)


def test_a_customer_who_goes_back_and_forth_is_asked_and_not_guessed_at(chat):
    chat.says("cancel it. Wait, I want it", "no, cancel it. Actually bring it tomorrow evening")
    assert sent(chat) == []
    chat.says("yes")
    assert len(sent(chat)) == 1 and chat.count("REATTEMPT_SCHEDULED") == 1 and chat.count("RTO_CONFIRMED") == 0


def test_after_three_messages_that_nobody_understands_a_person_takes_over(chat):
    chat.service.reader = FakeReader(*[None] * 3)
    chat.says("zxcv qwer", "poiu lkjh", "mnbv asdf")
    assert sent(chat) == [] and "CONVERSATION_NEEDS_DESK" in [e["event"] for e in chat.service.timeline(chat.awb)]


# -- words that a phone split --------------------------------------------------

@pytest.mark.parametrize("split, whole", [
    ("to morrow even ing", "tomorrow evening"), ("satur day after noon", "saturday afternoon"), ("som var sub ah", "somvar subah"),
    ("शनि वार दो पहर", "शनिवार दोपहर"), ("चलो सु बह", "चलो सुबह"), ("சனி கா லை", "சனி காலை"), ("மா லையில் வாங்க", "மாலையில் வாங்க")])
def test_split_words_are_joined(monday, split, whole):
    a, b = understand(split), understand(whole)
    assert (a.day, a.slot) == (b.day, b.slot) and (a.day or a.slot)


@pytest.mark.parametrize("text", ["घर आ जाओ", "come to my place", "is it so on", "वो आ जाए तो बताना", "me at home", "sat on it"])
def test_other_neighbours_are_left_alone(monday, text):
    """ "आ जाओ" (come) was once joined and read as "आज" (today)."""
    from app.understand import _join
    assert _join(text) == text


# -- unsupported assumptions ---------------------------------------------------

@pytest.mark.parametrize("text", ["my neighbour has it", "it is broken", "the boy was rude", "पड़ोसी ने ले लिया", "டெலிவரி பையன் வரல"])
def test_what_we_cannot_know_is_not_taken_as_a_wish(monday, text):
    order, state = unclear.at_stage({"reason": "CUSTOMER_NOT_REACHABLE", "stage": "start"})
    step, _ = handle(order, state, text, "en", lambda _: True)
    assert not step.writes and not (state["rto"] or state["prepaid"] or state["day"])
