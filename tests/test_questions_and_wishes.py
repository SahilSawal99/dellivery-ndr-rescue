"""
Sentences that looked like a wish and were none, or the other way round. Claude agents played customers on 26 December,
and these are the mistakes that would have moved a parcel, or kept a customer who had said STOP.
"""
import pytest

from app import dates
from app.understand import understand
from evals.fake_tms import tomorrow_evening
from tests.test_conversations import TUE, WED, Chat, set_time


@pytest.fixture
def chat(tmp_path):
    return lambda *a, **k: Chat(tmp_path, *a, **k)


# -- "can I return it if it does not fit?" ---------------------------------------------------------

@pytest.mark.parametrize("day, question, yes", [
    ("tomorrow evening", "can i return it if i dont like it?", "yes"),
    ("tomorrow evening", "will you take it back if the size is wrong", "yes"),
    ("tomorrow evening", "is exchange possible after delivery", "yes"),
    ("kal shaam", "return ho jayega na agar fit na ho to", "haan"),
    ("kal shaam", "pasand nahi aaya to wapas kar sakte hai kya", "haan"),
    ("कल शाम", "पसंद नहीं आया तो वापस कर सकते हैं क्या", "हां"),
    ("நாளைக்கு சாயங்காலம்", "பிடிக்கலனா ரிட்டர்ன் பண்ணலாமா", "சரி"),
    ("naalaiku sayangalam", "pidikalana return pannalama", "sari"),
])
def test_a_question_about_returns_sends_nothing_back(chat, day, question, yes):
    c = chat()
    c.says(day)
    assert "Snitch" in c.says(question)  # their rules, so the customer has to ask them
    c.says(yes)
    assert c.booked == (TUE, "evening") and c.count("RTO_CONFIRMED") == 0


@pytest.mark.parametrize("wish, yes", [
    ("i dont like it, please take it back", "yes"), ("size chhota hai to wapas le jao", "haan"), ("पसंद नहीं आया, वापस ले जाओ", "हाँ"),
    ("பிடிக்கல, ரிட்டர்ன் பண்ணுங்க", "ஆமா"), ("return it", "yes")])
def test_who_wants_it_gone_is_still_heard(chat, wish, yes):
    c = chat("CUSTOMER_REFUSED")
    c.says(wish, yes)
    assert c.count("RTO_CONFIRMED") == 1


# -- "yes, but to my office" -------------------------------------------------------------------------

@pytest.mark.parametrize("day, elsewhere, yes", [
    ("tomorrow evening", "yes but at my office", "yes"), ("tomorrow evening", "yes, but deliver to my shop", "ok"),
    ("kal shaam", "haan lekin office me bhejna", "haan"),
    ("कल शाम", "हां लेकिन ऑफिस में भेजना", "हां"), ("நாளை மாலை", "ஆமா ஆனா ஆபீஸுக்கு அனுப்புங்க", "ஆமா"), ("naalai maalai", "aama aana officeku anupunga", "aama"),
])
def test_another_place_is_not_booked_at_the_old_one(chat, day, elsewhere, yes):
    c = chat()
    c.says(day, elsewhere, yes, yes)
    assert c.booked is None


def test_and_the_office_gets_it_once_we_know_where_that_is(chat):
    c = chat()
    c.says("tomorrow evening", "yes but at my office", "22 MG Road, near SBI ATM, 411001", "yes")
    assert c.booked == (TUE, "evening") and c.shipment["address"]["line1"] == "22 MG Road"


@pytest.mark.parametrize("text", ["i will be at my office till 6, come tomorrow evening", "i have to go to my office now, tomorrow evening please"])
def test_an_office_that_only_explains_the_time_changes_no_address(chat, text):
    c = chat()
    c.says(text, "yes")
    assert c.booked == (TUE, "evening") and c.count("ADDRESS_UPDATED") == 0


# -- a part of the address ---------------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "only the pincode is wrong, it's 411006", "pincode galat hai, sahi 411006 hai", "पिनकोड गलत है, 411006 है", "பின்கோடு தப்பு, 411006 தான்"])
def test_a_new_pincode_keeps_the_street_that_the_tms_has(chat, text):
    c = chat("ADDRESS_ISSUE")
    said = c.says(text)
    assert "411006" in said and "Civil Lines" not in said  # whoever reads this may be somebody else
    c.says("tomorrow evening", "yes")
    assert (c.shipment["address"]["line1"], c.shipment["address"]["pincode"]) == ("108, Civil Lines", "411006") and c.booked


def test_just_change_the_pin_is_no_new_question(chat):
    c = chat("ADDRESS_ISSUE")
    c.says("pls correct pin to 411006")
    assert "411006" in c.says("just change the pin")


@pytest.mark.parametrize("text, landmark", [
    ("the address is right, it's opposite the hanuman temple", "hanuman temple"), ("address sahi hai, hanuman mandir ke saamne", "hanuman mandir"),
    ("पता सही है, शिव मंदिर के पास", "शिव मंदिर"), ("landmark likh lo sai baba mandir, baaki address sahi hai", "sai baba mandir")])
def test_a_landmark_is_added_to_the_address_we_have(chat, text, landmark):
    c = chat("ADDRESS_ISSUE")
    c.says(text, "yes")
    address = c.shipment["address"]
    assert address["line1"] == "108, Civil Lines" and address["landmark"].endswith(landmark) and "likh" not in address["landmark"]


def test_an_address_without_a_single_comma(chat):
    c = chat("ADDRESS_ISSUE")
    c.says("एड्रेस गलत है मकान नं 45 गली नं 3 शिव मंदिर के पास कोथरूड पुणे 411038", "हां")
    address = c.shipment["address"]
    assert address["line1"].startswith("मकान नं 45 गली नं 3") and address["landmark"] == "शिव मंदिर" and address["pincode"] == "411038"


# -- STOP --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "Kindly stop sending these SMS", "stop messaging me, I am busy", "mujhe msg mat karo pareshan ho gaya hu", "stop karo ye msg",
    "मैसेज मत करो परेशान मत करो",
    "STOP pannunga da", "enaku msg anupatheenga", "இனிமே மெசேஜ் பண்ணாதீங்க ரொம்ப தொல்லையா இருக்கு", "வேணாம் இனிமே மெசேஜ் பண்ணாதீங்க",
])
def test_more_ways_to_say_stop(chat, text):
    c = chat()
    c.says(text)
    assert c.status == "opted_out" and c.shipment["opted_out"] and c.says("hello") == ""


@pytest.mark.parametrize("text", [
    "stop messaging and just bring it tomorrow", "don't message now, busy hu. kal shaam ko aana", "दिमाग खराब कर दिया",
    "parcel vendam", "stop karo delivery"])
def test_and_what_may_mean_less_than_that(chat, text):
    c = chat()
    c.says(text)
    assert c.status == "waiting" and not c.shipment["opted_out"]


# -- the rest ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text", ["stop wasting my time and bring my parcel", "bring my parcel you idiots", "बकवास मत करो, पार्सल भेजो"])
def test_who_is_angry_and_wants_the_parcel_gets_it(chat, text):
    c = chat()
    c.says(text)
    assert c.status == "waiting"
    c.says("tomorrow evening", "yes")
    assert c.booked == (TUE, "evening")


def test_who_is_only_angry_is_left_alone(chat):
    c = chat()
    c.says("you idiots")
    assert c.status == "closed"


@pytest.mark.parametrize("text", ["yes, free delivery", "haan discount bhi dena"])
def test_a_yes_with_a_price_is_no_yes(chat, text):
    c = chat()
    c.says("tomorrow evening")
    assert "discount" in c.says(text) and c.booked is None


def test_or_is_no_yes(chat):
    c = chat()
    c.says("wednesday evening", "haan budhwar ya guruwar")
    assert c.booked is None


def test_today_does_not_suit_and_nor_does_tuesday(chat):
    c = chat()
    c.says("aaj nahi mangal chhod ke kabhi bhi", "haan")
    assert c.booked[0] == WED


def test_hindi_without_its_dots(chat):
    c = chat("CUSTOMER_REFUSED")
    assert "वापस" in c.says("नही चाहिए")
    c.says("हा")
    assert c.count("RTO_CONFIRMED") == 1


# -- a weekday that is today ------------------------------------------------------------------------------------

@pytest.mark.parametrize("text, day", [
    ("saturday evening please", "2026-12-26"), ("shanivaar shaam ko", "2026-12-26"),
    ("शनिवार शाम को", "2026-12-26"), ("சனிக்கிழமை மாலை", "2026-12-26"),
    ("next saturday evening", "2027-01-02"), ("agle shanivaar shaam ko", "2027-01-02"),
    ("saturday morning", "2027-01-02"), ("monday evening", "2026-12-28")])
def test_a_saturday_asked_for_on_a_saturday_is_today_while_it_can_be(monkeypatch, text, day):
    set_time(monkeypatch, 2026, 12, 26, 14, 0)
    assert str(understand(text).day) == day


@pytest.mark.parametrize("day", range(20, 27))
def test_the_scripts_that_use_the_real_clock_ask_for_a_day_we_can_come(monkeypatch, day):
    """The load test, the three servers and the restore. The first of them failed on its first Saturday: "tomorrow" was a Sunday."""
    set_time(monkeypatch, 2026, 12, day, 23, 0)
    assert understand(tomorrow_evening()).day in dates.bookable_days()
