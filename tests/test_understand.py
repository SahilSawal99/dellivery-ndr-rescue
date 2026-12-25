"""
Messages written for this project, not taken from the sample pack.

The 300 samples follow a few dozen templates. These are the harder things real
people type. "Today" is Monday 21 December 2026, 10:00 IST.
"""
import time
from datetime import date

import pytest

from app.understand import find_address, understand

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


@pytest.mark.parametrize("text", [
    "Dont send me any more messages pls", "rehne do yaar STOP, ab msg mat karna", "मुझे अब कोई मैसेज मत भेजना", "இனிமே எனக்கு மெசேஜ் அனுப்பாதீங்க",
    "I don't want these messages", "no more messages please", "not interested, stop messaging me",
    "stop texting me and remove my number from this list"])
def test_an_opt_out_with_a_few_words_around_it(text):
    assert understand(text).stop


@pytest.mark.parametrize("text", [  # nine ordinary complaints: seven of them used to opt the customer out for good
    "No call no message, i was at home whole day", "there was no message or call from your side", "no msg no call nothing, very bad",
    "i got no messages from courier", "Why no message before coming? i was home", "you dont message before coming thats why i missed it",
    "i didnt get any call or message", "koi call ya message nahi aaya", "no one called me, no text also",
    "dont call me, text me", "your courier dont message or call before coming"])
def test_a_complaint_that_no_message_came_is_not_an_opt_out(text):
    u = understand(text)
    assert not (u.stop or u.asks_to_stop)


@pytest.mark.parametrize("text", ["don't message me at night", "stop messaging my wife's number, use mine", "raat ko message mat karo"])
def test_an_opt_out_with_a_limit_is_asked_about(text):
    u = understand(text)
    assert u.asks_to_stop and not u.stop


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


@pytest.mark.parametrize("wanted, texts", [
    ("new_time", ["reschedule", "can we change the time?", "please postpone", "not tomorrow, some other day", "time change karna hai",
                  "kisi aur din aana", "phir kabhi", "डिलीवरी का दिन बदल दो", "किसी और दिन आना", "நேரத்தை மாற்ற வேண்டும்", "வேறு நாள் வாங்க"]),
    ("wants_change", ["change it", "I want to change it", "No, change it", "Nahi, badalna hai", "नहीं, बदलना है", "இல்லை, மாற்ற வேண்டும்"]),
    ("new_address", ["I want to change my address", "address is not correct", "pata badalna hai", "मेरा पता गलत है", "முகவரி தவறு"]),
    ("asks_to_stop", ["leave me alone", "please don't bother me again", "मुझे परेशान मत करो"]),
    ("asks_which_order", ["when will it come?", "where is my parcel", "kab aayega?", "mera order kahan hai", "कब आएगा?", "मेरा पार्सल कहाँ है",
                          "எப்போ வரும்?", "eppo varum", "yaaru neenga?", "aap log kaunsi company se ho"]),
    (None, ["don't change the time", "no need to reschedule", "नहीं बदलना है", "nahi badalna hai", "change the delivery boy",
            "the other day he was rude", "come when I am home", "when you come please call", "address is correct", "पता सही है"]),
])
def test_asking_for_something_without_saying_what(wanted, texts):
    """They want another time or address, or an answer, but give us nothing to book."""
    names = {"new_time", "wants_change", "new_address", "asks_to_stop", "asks_which_order"}
    for text in texts:
        u = understand(text)
        assert {name for name in names if getattr(u, name)} == ({wanted} if wanted else set()), text
        assert not (u.stop or u.day or u.slot or u.rto), text


@pytest.mark.parametrize("text", ["मेरा पार्सल कहाँ है", "यहाँ मत आना", "आज मैच कौन जीता?"])
def test_a_yes_inside_another_hindi_word_is_not_a_yes(text):
    assert not understand(text).yes


def test_a_brand_name_is_not_an_insult():
    assert not understand("Where is my Bewakoof parcel", brand="Bewakoof").abuse
    assert understand("bewakoof ho kya", brand="Plum").abuse


@pytest.mark.parametrize("text", ["Aaj match kaun jeeta?", "what is the weather today?", "tell me a joke"])
def test_off_topic_is_not_a_request(text):
    assert not understand(text).is_request


@pytest.mark.parametrize("text, language", [
    ("kal shaam ko", "hinglish"), ("tomorrow evening", "en"), ("कल शाम", "hi"), ("நாளை", "ta"), ("naalai", "ta"),
    ("ok", None), ("411021", None), ("STOP", None), ("when will it come", "en"),
    ("kab aayega?", "hinglish"), ("order kab ayega", "hinglish"), ("pata badal do", "hinglish"),
    ("eppo varum", "ta"), ("neenga yaaru", "ta"), ("venda", "ta"),
])
def test_language(text, language):
    assert understand(text).language == language


@pytest.mark.parametrize("text", ["हाँ।", "जी हाँ।", "हाँ, सही है।", "ठीक है।", "हाँ ॥"])
def test_a_yes_with_a_hindi_full_stop_is_still_a_yes(text):
    u = understand(text)
    assert u.yes and not u.besides_yes and not u.unknown


@pytest.mark.parametrize("text", ["pin a" + " " * 990 + "x", "address" + "\n" * 990 + "x", "near " * 199, "x ke " * 199, "1 " * 499, "हाँ " * 249])
def test_no_message_can_keep_the_server_busy(text):
    started = time.perf_counter()
    understand(text, expects_address=True)
    assert time.perf_counter() - started < 0.5  # the first one took 2.4 seconds, and nobody else was answered meanwhile


@pytest.mark.parametrize("text, day, slot", [
    ("naalaikku kaalaila vaanga", TUE, "morning"), ("நாளைக்கு மதியத்துக்கு மேல வாங்க", TUE, "afternoon"), ("naalaikku madhiyam", TUE, "afternoon"),
    ("நாளைக்கு சாயந்தரம்", TUE, "evening"), ("kal 7 baje ke baad", TUE, "evening"),
    ("tomorrow after 7", TUE, "evening"), ("kal subah 8 baje", TUE, "morning")])
def test_days_and_times_as_they_are_spoken(text, day, slot):
    u = understand(text)
    assert (u.day, u.slot) == (day, slot)


@pytest.mark.parametrize("field, texts", [
    ("wants_human", ["मुझे किसी आदमी से बात करनी है", "யாராவது ஆபீஸர் கிட்ட பேசணும்", "kisi bande se baat karao", "let me talk to an actual person"]),
    ("prepaid", ["मोबाइल से पेमेंट कर दूं क्या?", "online la pay panren, link anupunga", "லிங்க் அனுப்புங்க", "link de do online bhar dunga"]),
    ("asks_discount", ["reduce 200 rs and i'll take it", "500 me doge to le lunga", "will i get my money back",
                       "konjam rate kammi pannunga", "थोड़ा सस्ता कर दो"]),
    ("new_address", ["house number is missing in the address", "makan number reh gaya tha", "வீட்டு நம்பர் விட்டு போச்சு", "அட்ரஸ் மாத்தணும்"]),
    ("wants_it", ["parcel venum", "parcel chahiye mujhe", "हां मुझे पार्सल चाहिए", "Hi, yes I still want the parcel", "எனக்கு பார்சல் வேணும்"]),
    ("abuse", ["லூசு பசங்களா, அறிவே இல்லையா உங்களுக்கு"]),
    ("rto", ["நான் எதுவும் வாங்கலையே", "maine to kuch mangwaya hi nahi"])])
def test_more_ways_to_say_it(field, texts):
    for text in texts:
        assert getattr(understand(text), field), text


@pytest.mark.parametrize("field, texts", [
    ("asks_discount", ["मकान नंबर छूट गया था"]), ("rto", ["My father refused it, I do want it", "mat bhejo message"]),
    ("wants_it", ["I want my money back", "I don't want it", "order nahi chahiye", "मुझे पार्सल नहीं चाहिए"]),
    ("no", ["அறிவே இல்லையா உங்களுக்கு"]), ("yes", ["parcel chahiye mujhe"])])
def test_these_do_not_mean_that(field, texts):
    for text in texts:
        assert not getattr(understand(text), field), text


@pytest.mark.parametrize("text, line1", [
    ("Flat 9, RS Puram, near temple, 641002", "Flat 9, RS Puram"),  # neither "at 9" nor an amount in rupees
    ("6-3-1109 Raj Bhavan Road, Somajiguda, near the hospital, 500082. also send it on friday after 5", "6-3-1109 Raj Bhavan Road, Somajiguda"),
    ("acha to delhi me hi bhej do. D-56 Kamla Nagar, ghanta ghar ke paas, 110007", "D-56 Kamla Nagar"),
    ("naya ye h - 702 Orchid Towers, Kothrud, 411038", "702 Orchid Towers, Kothrud"), ("h - 702 Orchid Towers, 411038", "h - 702 Orchid Towers"),
    ("सही पता लिखिए - मकान 62, रोड नंबर 8, 800024", "मकान 62, रोड नंबर 8"), ("H no. 5, St. Marks Road, 560001", "H no. 5, St. Marks Road")])
def test_only_the_address_goes_into_the_address(text, line1):
    assert find_address(text, expected=True)[0]["line1"] == line1


def test_flat_9_is_not_nine_o_clock():
    assert understand("flat 9").slot is None and understand("at 9").slot == "morning"


@pytest.mark.parametrize("text, cash", [("I will pay in cash", True), ("cash dunga", True), ("online nahi karna", True), ("cash only", True),
                                        ("hey I'll be paying in cash", True), ("payment will be in cash", True), ("cash me dena hai", True),
                                        ("cash me payment kar sakta hu?", True), ("paid in cash already", False),
                                        ("I don't want to pay cash", False), ("not paying in cash", False), ("can I avoid paying cash?", False),
                                        ("I can't pay cash", False), ("cash nahi hai", False), ("don't have cash, will pay online", False)])
def test_paying_in_cash(text, cash):
    assert understand(text).pays_cash is cash


@pytest.mark.parametrize("text", ["100 percent wrong", "yes fix it", "ஆமா அதே முகவரி", "yes but not this one", "everything is late"])
def test_not_a_clear_yes(text):
    u = understand(text)
    assert not u.yes or u.besides_yes
