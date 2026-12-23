"""The confirm step. A yes with a correction in it must never book, or return, what is being corrected."""
import pytest

from tests.test_conversations import THU, TUE, WED, Chat


@pytest.fixture
def asked(tmp_path):
    """The agent has just asked: "Please confirm: delivery on Wednesday 23 Dec, evening"."""
    chat = Chat(tmp_path)
    chat.says("Wednesday evening")
    return chat


@pytest.mark.parametrize("text", [
    "yes thu evening", "ok but thrusday evening", "haan lekin thursdy", "haan veervar ko",
    "seri viyazhan", "ஆம் ஆனால் வியாழக்கிழமை", "हाँ पर गुरूवार को", "हाँ वीरवार को"])
def test_a_yes_with_another_day_asks_about_that_day(asked, text):
    asked.says(text)
    assert asked.booked is None
    asked.says("yes")
    assert asked.booked == (THU, "evening")


@pytest.mark.parametrize("text", [
    "yes 24 evening", "ok 24", "ok but not wednesday", "yes but come after 6", "ok but change the day", "yes but different time",
    "haan par kisi aur din", "हाँ लेकिन दिन बदलना है", "ஆம் ஆனால் நேரம் மாற்ற வேண்டும்",
    "yes i won't be home", "haan main bahar hu", "हाँ मैं बाहर हूँ", "சரி நான் வீட்டில் இருக்க மாட்டேன்",
    "ok wait", "haan ruko", "ok let me check", "theek hai batata hu", "haan ek din baad", "हाँ बाद में", "சரி பிறகு", "haan 2 din baad",
    "சரியில்லை", "ok deliver to my office", "is it correct?", "ok which day?", "ok?", "yes cash only",
    "haan budhwar ya guruwar", "ok i am at work", "ok i will call", "ok will confirm", "yes before wednesday", "சரி மாலைக்குள் வாங்க", "ok 👎", "yes ❌"])
def test_anything_more_than_a_clear_yes_is_not_booked(asked, text):
    assert asked.says(text) and asked.booked is None


@pytest.mark.parametrize("text", ["good morning ji 🙏", "Good evening sir", "gud mrng ji", "शुभ प्रभात जी", "गुड मॉर्निंग", "காலை வணக்கம்"])
def test_a_greeting_is_not_a_yes_and_names_no_time(asked, text):
    asked.says(text)
    assert asked.booked is None
    asked.says("yes")
    assert asked.booked == (WED, "evening")


@pytest.mark.parametrize("text", [
    "yes", "Yes, correct", "YES!!", "yes please", "ok thanks", "okay sir", "good", "alright", "that's right", "bilkul", "👍", "👌", "ok done 👍",
    "yes, call before coming", "yes i will be home", "yes please send fast", "yes go ahead and book it", "yes I am available then",
    "yes wednesday evening", "yes 23 dec", "yes 23", "ok wensday", "ok no problem", "ok not a problem", "sure, that works",
    "Haan, sahi hai", "haan bhai theek hai", "ji bilkul", "haan ghar par hu", "haan koi dikkat nahi", "haan budhwar shaam",
    "हाँ, सही है", "जी हाँ", "हाँ घर पर हूँ", "हाँ बुधवार शाम ठीक है", "ஆம், சரி", "ஆமாங்க", "சரி நேரத்துக்கு வாங்க", "ஆமாம் புதன்கிழமை மாலையில்",
    "haan chalega", "chalega", "theek rahega", "haan shaam ko aana", "हाँ चलेगा", "ok got it", "fine with me",
    "சரி கொண்டு வாங்க", "ya", "yes i am at home", "yes, that works for me", "haan theek h", "ha yahi h", "haan sab sahi", "हां यही है", "हाँ।", "ஆமா கரெக்ட்"])
def test_a_clear_yes_books_at_once(asked, text):
    asked.says(text)
    assert asked.booked == (WED, "evening")


@pytest.mark.parametrize("text", [
    "yes i want it", "haan chahiye", "हाँ चाहिए", "ஆம் வேணும்", "yes deliver it",
    "haan bhej do", "yes i will be home", "ok wait", "haan de do",
    "i don't want to cancel", "cancelled by mistake", "what if i cancel", "who cancelled my order?", "galti se cancel kiya, bhej do",
    "wapas mat bhejo", "रद्द नहीं करना है", "वापस न भेजें", "ரத்து வேண்டாம்", "திருப்பி அனுப்ப வேண்டாம்"])
def test_wanting_the_order_never_confirms_its_return(tmp_path, text):
    chat = Chat(tmp_path, "CUSTOMER_REFUSED")
    chat.says("cancel the order", text)
    assert chat.shipment["status"] == "NDR"


@pytest.mark.parametrize("text", [
    "yes", "yes cancel it", "yes return it", "yes please return", "I don't want it", "nahi chahiye", "I told you I never ordered this",
    "मैंने ऑर्डर नहीं किया", "haan wapas kar do",
    "haan cancel kar do", "हाँ रद्द कर दो", "ஆம், சரி",
    "yes send it back", "yes take it back", "haan wapas bhej do", "haan wapas le jao", "हां लौटा दो", "हां वापस भेज दो", "ஆமா ரிட்டர்ன் பண்ணுங்க",
    "maine bola na, maine nahi mangaya"])
def test_a_clear_yes_to_a_return(tmp_path, text):
    chat = Chat(tmp_path, "CUSTOMER_REFUSED")
    chat.says("cancel the order", text)
    assert chat.shipment["status"] == "RTO_CONFIRMED"


@pytest.mark.parametrize("text, mode", [
    ("yes online", "PREPAID_PENDING"), ("haan UPI", "PREPAID_PENDING"), ("Yes please, send me the link", "PREPAID_PENDING"),
    ("हां लिंक भेजो", "PREPAID_PENDING"), ("சரி லிங்க் அனுப்புங்க", "PREPAID_PENDING"), ("ha bhej do link", "PREPAID_PENDING"),
    ("ok i will pay on delivery", "COD"), ("yes pay at home", "COD"), ("haan ghar pe payment", "COD"), ("yes cash only", "COD"), ("ok wait", "COD")])
def test_a_yes_to_paying_online(tmp_path, text, mode):
    chat = Chat(tmp_path, "COD_NOT_READY")
    chat.says("pay online", text)
    assert chat.shipment["payment_mode"] == mode


@pytest.mark.parametrize("text", [
    "wait let me ask my wife, i didnt order it", "i didnt order it but maybe my son did, dont send it back yet",
    "hold on, checking with family. i did not order it myself", "maybe my brother ordered, i never ordered",
    "ruko bhai se puchta hu, maine nahi mangaya tha", "maine nahi mangaya, shayad papa ne mangaya ho",
    "रुकिए, मैंने नहीं मंगवाया, पापा से पूछता हूं", "இருங்க, நான் ஆர்டர் பண்ணல, அண்ணன் கிட்ட கேக்குறேன்"])
def test_still_finding_out_who_ordered_it_is_not_a_yes_to_the_return(tmp_path, text):
    chat = Chat(tmp_path, "CUSTOMER_REFUSED")
    assert "send the order back" in chat.says("i never ordered this")
    assert chat.says(text) and chat.shipment["status"] == "NDR"


def test_unclear_three_times_goes_to_a_person(asked):
    assert "delivery desk" in asked.says(*["yes but later"] * 3)
    assert asked.booked is None


@pytest.mark.parametrize("text", [
    "don't cancel", "ok don't cancel it", "no don't cancel", "do not return it", "ok but don't return",
    "cancel mat karo", "रद्द मत करो", "ரத்து செய்ய வேண்டாம்"])
def test_do_not_cancel_is_not_a_yes_to_returning_it(tmp_path, text):
    chat = Chat(tmp_path, "CUSTOMER_REFUSED")
    chat.says("cancel the order", text)
    assert chat.shipment["status"] == "NDR"
    chat.says("tomorrow evening", "yes")
    assert chat.booked == (TUE, "evening")


@pytest.mark.parametrize("text, day", [
    ("Thursday evening, I am busy on Wednesday", THU), ("not available today, come tomorrow evening", TUE)])
def test_a_day_they_are_away_is_not_the_day_they_want(tmp_path, text, day):
    chat = Chat(tmp_path)
    chat.says(text, "yes")
    assert chat.booked == (day, "evening")


def test_only_the_day_they_are_away_asks_for_another(tmp_path):
    assert "Which day" in Chat(tmp_path).says("I am not home on Wednesday")
