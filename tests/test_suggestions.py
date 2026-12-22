"""Every button we show must be understood when it is tapped, in every language."""
import pytest

from app.replies import LANGUAGES, TEXT
from tests.test_conversations import TUE, Chat

SCRIPT = {"en": "en", "hi": "hi", "ta": "ta", "hinglish": "hi"}


def buttons(chat):
    from app.desk import Desk
    return Desk(chat.service).conversation(chat.id)["suggestions"]


def new_chat(tmp_path, reason, language):
    chat = Chat(tmp_path, reason, language=SCRIPT[language])
    if language == "hinglish":
        chat.says("kya hai yeh")  # they write Hindi in English letters, so we do too
    return chat


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("reason", ["CUSTOMER_NOT_REACHABLE", "FUTURE_DELIVERY_REQUESTED", "CUSTOMER_REFUSED", "COD_NOT_READY"])
def test_every_first_button_leads_to_a_confirmation(tmp_path, reason, language):
    count = len(buttons(new_chat(tmp_path, reason, language)))
    assert count == 3
    for n in range(count):
        folder = tmp_path / str(n)
        folder.mkdir()
        chat = new_chat(folder, reason, language)
        reply = chat.says(buttons(chat)[n])
        assert reply.startswith(TEXT["confirm"][language].split("{")[0]), (buttons(chat), reply)


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_whole_booking_with_taps_only(tmp_path, language):
    chat = new_chat(tmp_path, "COD_NOT_READY", language)
    chat.says(buttons(chat)[0])
    chat.says(buttons(chat)[0])
    assert chat.count("PAYMENT_MODE_CHANGED") == 1
    chat.says(buttons(chat)[1])             # the second day: Tuesday
    assert len(buttons(chat)) == 3          # morning, afternoon, evening
    chat.says(buttons(chat)[2])
    assert len(buttons(chat)) == 2          # yes, change
    chat.says(buttons(chat)[0])
    assert chat.booked == (TUE, "evening") and buttons(chat) == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_change_button_writes_nothing(tmp_path, language):
    chat = new_chat(tmp_path, "CUSTOMER_REFUSED", language)
    chat.says(buttons(chat)[2])
    assert chat.says(buttons(chat)[1]) == TEXT["what_to_change"][language]
    assert chat.shipment["status"] == "NDR"


def test_no_buttons_once_they_opt_out_or_a_person_takes_over(tmp_path):
    from app.desk import Desk
    chat = Chat(tmp_path)
    Desk(chat.service).take_over(chat.id)
    assert buttons(chat) == []
    chat.says("STOP")
    assert buttons(chat) == []
