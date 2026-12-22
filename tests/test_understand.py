"""
Messages written for this project, not taken from the sample pack.

The 300 samples follow a few dozen templates. These are the harder things real
people type. "Today" is Monday 21 December 2026, 10:00 IST.
"""
from datetime import date

import pytest

from app.understand import understand

MON, TUE, WED, THU = (date(2026, 12, d) for d in (21, 22, 23, 24))


@pytest.mark.parametrize("text, day, slot", [
    ("kal nahi, parso shaam ko", WED, "evening"),
    ("Not tomorrow, Wednesday morning is better", WED, "morning"),
    ("kal main ghar pe nahi tha, parso subah bhej do", WED, "morning"),
    ("Tomorrow I am not available, day after tomorrow evening please", WED, "evening"),
    ("24 dec ko dopahar mein", THU, "afternoon"),
    ("Dec 24th, after 5 pm", THU, "evening"),
    ("24 tarikh subah", THU, "morning"),
    ("kal 5 baje", TUE, "evening"),
    ("kal 11 baje aa jao", TUE, "morning"),
    ("Good morning! Please deliver tomorrow evening", TUE, "evening"),
    ("aaj shaam ko aa sakte ho?", MON, "evening"),
    ("thursday afternoon", THU, "afternoon"),
    ("guruwar shaam", THU, "evening"),
    ("गुरुवार शाम को", THU, "evening"),
    ("வியாழக்கிழமை மாலை", THU, "evening"),
    ("நாளை வேண்டாம், நாளை மறுநாள் காலை", WED, "morning"),
    ("naalai maalai vaanga", TUE, "evening"),
    ("२४ दिसंबर नहीं, कल सुबह", TUE, "morning"),
    ("tmrw eve", TUE, "evening"),
    ("not morning, evening tomorrow", TUE, "evening"),
    ("subah nahi shaam ko, kal", TUE, "evening"),
    ("3 din baad subah", THU, "morning"),
    ("kal", TUE, None),
    ("evening", None, "evening"),
])
def test_day_and_slot(text, day, slot):
    u = understand(text)
    assert (u.day, u.slot) == (day, slot)
    assert not (u.rto or u.stop or u.abuse)


@pytest.mark.parametrize("text", [
    "Maine ye order kiya hi nahi", "I didn't order anything", "cancel kar do", "wapas le jao bhai",
    "mujhe nahi chahiye", "not interested, take it back", "मुझे नहीं चाहिए", "वापस ले जाओ",
    "எனக்கு வேண்டாம்", "Please return the parcel",
])
def test_return_requests(text):
    assert understand(text).rto


@pytest.mark.parametrize("text", [
    "Don't cancel, I want it", "cancel mat karo", "kal wapas bhej do shaam ko", "I don't want it tomorrow, come Thursday",
    "रद्द मत करो", "I don't want to pay cash", "ரத்து செய்ய வேண்டாம்",
])
def test_these_are_not_return_requests(text):
    assert not understand(text).rto


@pytest.mark.parametrize("text", [
    "STOP", "stop", "Stop.", "STOP!!", "please stop", "Stop messaging me", "don't message me again", "unsubscribe",
    "message mat karo", "message bhejna band karo", "मैसेज मत भेजो", "எனக்கு மெசேஜ் அனுப்ப வேண்டாம்", "STOP. Not interested",
])
def test_opt_out(text):
    assert understand(text).stop


@pytest.mark.parametrize("text", [
    "stop wasting my time", "baar baar message kyun", "Don't stop the delivery", "The bus stop is near my house",
    "stop by tomorrow evening", "message kal karna",
])
def test_these_are_not_opt_outs(text):
    assert not understand(text).stop


@pytest.mark.parametrize("text", ["gpay kar dunga", "can I pay by card", "online payment karna hai", "UPI se de sakta hu?",
                                  "ऑनलाइन पेमेंट कर दूँ?", "யுபிஐ மூலம் செலுத்தலாமா"])
def test_wants_to_prepay(text):
    assert understand(text).prepaid


@pytest.mark.parametrize("text", ["I can't pay online", "online nahi karunga, cash dunga", "already paid online"])
def test_does_not_want_to_prepay(text):
    assert not understand(text).prepaid


@pytest.mark.parametrize("text, expected", [
    ("Flat 5B, Rose Villa, MG Road, opposite City Mall, Pune 411 021",
     {"line1": "Flat 5B, Rose Villa, MG Road", "landmark": "opposite City Mall", "pincode": "411021"}),
    ("mera address hai 12/4 Gandhi Nagar, Shiv Mandir ke samne, 411021",
     {"line1": "12/4 Gandhi Nagar", "landmark": "Shiv Mandir", "pincode": "411021"}),
    ("H.No. 14, Lajpat Nagar, landmark: Metro Gate 3, pin code is 110024",
     {"line1": "H.No. 14, Lajpat Nagar", "landmark": "Metro Gate 3", "pincode": "110024"}),
    ("मकान 22, गली 4, शिव नगर, मंदिर के पास, पिन ४११०२१", {"line1": "मकान 22, गली 4, शिव नगर", "landmark": "मंदिर", "pincode": "411021"}),
    ("Sorry, 411021 hai", {"pincode": "411021"}),
    ("pincode galat hai, 411021", {"pincode": "411021"}),
    ("call me on 9876543210", {}),
    ("The address is wrong", {}),
])
def test_address(text, expected):
    assert understand(text, city="Pune", expects_address=True).address == expected


def test_address_and_delivery_time_together():
    u = understand("Flat 302, Shanti Apartments, 2nd Cross, near SBI ATM, 411021. Come tomorrow evening.", expects_address=True)
    assert u.address == {"line1": "Flat 302, Shanti Apartments, 2nd Cross", "landmark": "SBI ATM", "pincode": "411021"}
    assert (u.day, u.slot) == (TUE, "evening")


@pytest.mark.parametrize("text", ["yes", "ok", "👍", "haan ji", "theek hai", "जी हाँ", "ஆமாம்", "no problem", "Yes, go ahead"])
def test_yes(text):
    u = understand(text)
    assert u.yes and not u.no


@pytest.mark.parametrize("text", ["no", "nahi", "sahi nahi hai", "galat hai", "not correct", "नहीं", "இல்லை", "that is wrong"])
def test_no(text):
    u = understand(text)
    assert u.no and not u.yes


def test_a_brand_name_is_not_an_insult():
    assert not understand("Where is my Bewakoof parcel", brand="Bewakoof").abuse
    assert understand("bewakoof ho kya", brand="Plum").abuse


@pytest.mark.parametrize("text", ["Aaj match kaun jeeta?", "what is the weather today?", "tell me a joke"])
def test_off_topic_is_not_a_request(text):
    assert not understand(text).is_request


@pytest.mark.parametrize("text, language", [
    ("kal shaam ko", "hinglish"), ("tomorrow evening", "en"), ("कल शाम", "hi"), ("நாளை", "ta"), ("naalai", "ta"),
    ("ok", None), ("411021", None), ("STOP", None),
])
def test_language(text, language):
    assert understand(text).language == language
