"""A case in a few sentences: true, short, and with something to do for the desk."""
from datetime import timedelta

import pytest

from app import dates
from app.db import Conversation, TmsWrite
from app.desk import Desk
from app.escalation import REASONS, RESOLUTIONS
from app.sample import Samples
from app.summary import ENDED, WHY, tell
from tests.test_conversations import Chat, set_time
from tests.test_figures import more


@pytest.fixture
def chat(tmp_path):
    return Chat(tmp_path)


def story(chat, conversation_id=None):
    return Desk(chat.service).conversation(conversation_id or chat.id)["story"]


def change(chat, conversation_id=None, **values):
    with chat.service.db.session() as s:
        c = s.get(Conversation, conversation_id or chat.id)
        for name, value in values.items():
            setattr(c, name, value)
        s.commit()


def test_from_the_first_message_to_the_delivery(chat, monkeypatch):
    assert story(chat) == {"text": "On Mon 21 Dec, the courier could not reach Test. They have not answered yet.",
                           "next": "The agent waits for their answer."}
    set_time(monkeypatch, 2026, 12, 21, 10, 7)
    chat.says("tomorrow evening")
    assert "confirmed" not in story(chat)["text"]  # they still have to say yes
    chat.says("yes")
    booked = story(chat)
    assert booked["text"] == ("On Mon 21 Dec, the courier could not reach Test. They answered after 7 minutes, in English. "
                              "The TMS confirmed a new delivery on Tue 22 Dec, evening.")
    assert booked["next"] == "Nothing until Tue 22 Dec, evening. Then we ask the TMS whether it arrived."
    assert "delivered" not in booked["text"]
    set_time(monkeypatch, 2026, 12, 22, 20)
    chat.shipment["status"] = "DELIVERED"
    chat.service.check_outcomes()
    assert story(chat)["text"].endswith("The parcel was delivered on Tue 22 Dec.") and story(chat)["next"] == "Nothing. This case is finished."


def test_a_change_the_tms_has_not_confirmed_is_not_told_as_done(chat):
    chat.says("tomorrow evening", "yes")
    with chat.service.db.session() as s:
        s.query(TmsWrite).update({"status": "pending"})
        s.commit()
    found = story(chat)
    assert "confirmed" not in found["text"] and found["next"].startswith("Wait: the TMS has not confirmed the last change.")
    with chat.service.db.session() as s:
        s.query(TmsWrite).update({"status": "rejected"})
        s.commit()
    assert "confirmed" not in story(chat)["text"]


def test_what_a_person_did_comes_after_they_got_the_case(chat):
    desk = Desk(chat.service)
    chat.says("I want to talk to a person")
    assert story(chat)["text"].endswith("It waits for a person, because they asked for one.")
    assert story(chat)["next"] == "Take it over and write to them. Answer by 11:00 am."
    desk.take_over(chat.id, "asha")
    assert "It went to a person, because they asked for one. asha took it at once." in story(chat)["text"]
    assert story(chat)["next"] == "asha is working on it."
    desk.act(chat.id, "reattempt", dates.today() + timedelta(days=1), "evening", "asha")
    desk.resolve(chat.id, "asha", "booked")
    assert story(chat)["text"].endswith("because they asked for one. The TMS confirmed a new delivery on Tue 22 Dec, evening. "
                                        "The desk closed it as booked again.")


def test_late_is_said_with_the_time_and_the_day(chat, monkeypatch):
    chat.says("I want to talk to a person")
    set_time(monkeypatch, 2026, 12, 21, 11, 30)
    assert story(chat)["next"].endswith("Late since 11:00 am.")
    set_time(monkeypatch, 2026, 12, 22, 9)
    assert story(chat)["next"].endswith("Late since 11:00 am on Mon 21 Dec.")


def test_the_other_ends(chat):
    back = more(chat, "B1", "cancel my order", "yes")
    assert "The TMS confirmed the return." in story(chat, back)["text"] and "went back" not in story(chat, back)["text"]
    chat.says("tomorrow evening", "yes")
    change(chat, outcome="failed_again")
    assert story(chat)["text"].endswith("That delivery failed too.") and story(chat)["next"] == "Find out why, and agree on another day."
    silent = more(chat, "B3")
    change(chat, silent, status="closed", reminded_at=dates.now())
    assert story(chat, silent)["text"].endswith("They have not answered, not even after a reminder. It ended without a new delivery.")
    stopped = more(chat, "B2", "STOP")
    assert "They want no more messages." in story(chat, stopped)["text"] and story(chat, stopped)["next"] == "Do not write to them again."


def test_unknown_reasons_and_deleted_names_still_make_a_sentence(chat):
    with chat.service.db.session() as s:
        c = s.get(Conversation, chat.id)
        c.order = {**c.order, "reason": "SOMETHING_NEW", "name": ""}
        c.desk_since, c.desk_reason, c.status, c.failed_at = dates.now(), "never heard of", "needs_desk", None
        found = tell(c, [], None, dates.now(), 60)
        s.rollback()
    assert found == {"text": "On Mon 21 Dec, the delivery to the customer failed. Nobody has written to them yet. It waits for a person.",
                     "next": "Take it over and answer them. Answer by 11:00 am."}


def test_every_reason_and_every_ending_has_its_words():
    assert set(REASONS.values()) <= set(WHY)
    assert set(RESOLUTIONS) - {"other"} == set(ENDED)


def test_all_stories_of_the_sample_are_short_and_whole(chat):
    Samples(chat.service.db, chat.service.vault).refresh()
    cases = Desk(chat.service).cases("demo", limit=200)["cases"]
    assert len(cases) > 150
    for c in cases:
        text, todo = c["story"]["text"], c["story"]["next"]
        assert 40 < len(text) < 330 and text.endswith(".") and todo.endswith(".") and "None" not in text + todo and "  " not in text
        assert ("The parcel was delivered" in text) == (c["outcome"] == "delivered")
        assert "phone" not in text and c["awb"] not in text
