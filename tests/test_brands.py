"""Settings per brand: what they change, and what they never change."""
import re

import pytest

from app.brands import Rules
from app.db import BrandSettings
from app.desk import Desk
from app.replies import FORMAL, LANGUAGES, TEXT
from app.service import NotFound
from tests.test_console import web  # noqa: F401 (a fixture)
from tests.test_conversations import ADDRESS, TUE, Chat

ALL = ["prepaid", "address", "rto"]


@pytest.fixture
def chat(tmp_path):
    return Chat(tmp_path)


def new_chat(tmp_path, reason="CUSTOMER_NOT_REACHABLE", *, tone="friendly", languages=LANGUAGES, actions=ALL, **ndr):
    """A customer of a brand with these settings. The brand is chosen first, so the opening uses them too."""
    chat = Chat(tmp_path, reason, **ndr)
    Desk(chat.service).set_brand("Snitch", tone, list(languages), list(actions))
    chat.awb = chat.tms.add("A2", reason, **ndr)
    chat.id, chat.opening = chat.service.start(chat.awb, "k")
    return chat


def case(chat):
    return Desk(chat.service).conversation(chat.id)


# -- tone ------------------------------------------------------------------------

@pytest.mark.parametrize("language", LANGUAGES)
def test_the_formal_tone_is_used_from_hello_to_the_booking(tmp_path, language):
    chat = new_chat(tmp_path, tone="formal", languages=[language])
    assert chat.opening[0].startswith(FORMAL["hello"][language].split("{")[0])
    assert chat.says("tomorrow evening", "yes").startswith(FORMAL["done_reattempt"][language].split("{")[0])
    assert chat.booked == (TUE, "evening")
    assert chat.says("thanks") == FORMAL["all_set"][language]


def test_formal_texts_have_every_language_and_the_same_blanks():
    blanks = lambda text: sorted(re.findall(r"{\w+}", text))
    for key, texts in FORMAL.items():
        assert set(texts) == set(LANGUAGES), key
        for language, text in texts.items():
            assert blanks(text) == blanks(TEXT[key][language]), (key, language)


def test_no_formal_text_offers_money():
    words = re.compile(r"discount|refund|free|cashback|छूट|रिफंड|मुफ़्त|தள்ளுபடி|ரீஃபண்ட்|இலவச", re.I)
    assert not [text for texts in FORMAL.values() for text in texts.values() if words.search(text)]


# -- languages --------------------------------------------------------------------

@pytest.mark.parametrize("allowed, wanted, answer", [
    (("en", "hi"), "hi", "hi"), (("en", "hi"), "hinglish", "hi"), (("en", "hi"), "ta", "en"),
    (("hinglish", "ta"), "hi", "hinglish"), (("ta",), "en", "ta")])
def test_which_language_it_answers_in(allowed, wanted, answer):
    assert Rules(languages=allowed).language(wanted) == answer


def test_a_language_it_does_not_answer_in_is_still_understood(tmp_path):
    chat = new_chat(tmp_path, languages=["en"], language="ta")
    assert chat.opening[0].startswith("Hi ")
    assert chat.says("நாளை மாலை").startswith("Please confirm")
    assert chat.says("ஆம்").startswith("Done")
    assert chat.booked == (TUE, "evening")


def test_it_does_not_invite_languages_the_brand_left_out(tmp_path):
    assert "தமிழ்" not in new_chat(tmp_path, languages=["en", "hi"], language=None).opening[0]


# -- what the agent may do --------------------------------------------------------------

@pytest.mark.parametrize("language", LANGUAGES)
def test_without_online_payment_it_is_never_offered(tmp_path, language):
    chat = new_chat(tmp_path, "COD_NOT_READY", languages=[language], actions=["address", "rto"])
    assert TEXT["ask_COD_NOT_READY_without_prepaid"][language] in chat.opening[0]
    assert len(case(chat)["suggestions"]) == 3
    assert chat.says("I want to pay online").startswith(TEXT["no_prepaid"][language])
    chat.says("yes")  # not a yes to paying online
    chat.says("tomorrow evening", "yes")
    assert chat.booked == (TUE, "evening") and chat.shipment["payment_mode"] == "COD"


def test_yes_to_the_question_without_online_payment_does_not_switch_to_it(tmp_path):
    chat = new_chat(tmp_path, "COD_NOT_READY", actions=[])
    assert "Which day" in chat.says("yes")


def test_asking_to_pay_online_again_and_again_never_ends_at_the_desk(tmp_path):
    chat = new_chat(tmp_path, "COD_NOT_READY", actions=["rto"])
    chat.says(*["can I pay online?"] * 5)
    assert case(chat)["status"] == "waiting"


def test_a_return_that_needs_a_person_goes_to_the_desk_after_a_yes(tmp_path):
    chat = new_chat(tmp_path, "CUSTOMER_REFUSED", actions=["prepaid", "address"])
    assert "send it back" not in chat.opening[0] and "delivery desk" in chat.opening[0]
    assert "ask our delivery desk" in chat.says("I don't want it")
    assert chat.says("yes") == TEXT["to_desk"]["en"]
    assert chat.shipment["status"] == "NDR"
    seen = case(chat)
    assert seen["status"] == "needs_desk" and seen["suggestions"] == []
    assert seen["timeline"][-1]["detail"] == "Return: this brand wants a person to do it"
    Desk(chat.service).take_over(chat.id)
    Desk(chat.service).act(chat.id, "rto")  # the person may
    assert chat.shipment["status"] == "RTO_CONFIRMED"


def test_an_address_that_needs_a_person_is_collected_but_not_written_or_booked(tmp_path):
    chat = new_chat(tmp_path, "ADDRESS_ISSUE", actions=["prepaid", "rto"])
    before = dict(chat.shipment["address"])
    assert "411021" in chat.says(ADDRESS, "tomorrow evening")
    assert chat.says("yes") == TEXT["to_desk"]["en"]
    assert chat.shipment["address"] == before and chat.booked is None  # a visit to the old address would only fail again


def test_no_promise_does_not_offer_a_return_the_agent_may_not_make(tmp_path):
    reply = new_chat(tmp_path, actions=["prepaid"]).says("give me a discount")
    assert reply.startswith(TEXT["no_promise_short"]["en"]) and "back" not in reply


def test_stop_works_with_everything_switched_off(tmp_path):
    chat = new_chat(tmp_path, languages=["ta"], actions=[])
    assert chat.says("STOP") == TEXT["opted_out"]["ta"]
    assert chat.shipment["opted_out"]


# -- when a change counts ---------------------------------------------------------------------

def test_a_change_counts_from_the_next_message(chat):
    chat.says("cancel the order")
    Desk(chat.service).set_brand("Snitch", "formal", ["en"], [])
    assert chat.says("yes") == TEXT["to_desk"]["en"]
    assert chat.shipment["status"] == "NDR"


def test_other_brands_keep_the_standard_settings(tmp_path):
    chat = new_chat(tmp_path, actions=[])
    awb = chat.tms.add("A3", "COD_NOT_READY", brand="Plum")
    assert TEXT["ask_COD_NOT_READY"]["en"] in chat.service.start(awb, "k")[1][0]


def test_the_contest_hooks_ignore_the_settings(chat):
    """Anyone can sign in to the public demo. What they choose must not change the contest's tests."""
    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.main import create_app
    Desk(chat.service).set_brand("Snitch", "formal", ["ta"], [])
    chat.awb = chat.tms.add("A9", "CUSTOMER_REFUSED")
    with TestClient(create_app(Settings("http://tms", "sqlite://", True, 60, False), service=chat.service)) as hooks:
        started = hooks.post("/api/eval/conversations", json={"awb": "A9", "tms_api_key": "k"}).json()
        assert started["messages"][0]["text"].startswith("Hi ")
        for text in ("I don't want it", "yes"):
            hooks.post(f"/api/eval/conversations/{started['conversation_id']}/messages", json={"text": text})
    assert chat.shipment["status"] == "RTO_CONFIRMED"


# -- the console -------------------------------------------------------------------------------------

def test_the_page_lists_brands_and_saves(web, chat):  # noqa: F811
    choice = {"name": "Snitch", "tone": "formal", "languages": ["ta", "en", "en"], "actions": ["rto"]}
    assert web.get("/api/ops/brands").status_code == web.post("/api/ops/brands", json=choice).status_code == 401
    web.post("/api/ops/sign-in", json={"password": "right"})
    before = web.get("/api/ops/brands").json()
    assert [b["name"] for b in before["brands"]] == ["Snitch"] and before["brands"][0]["changed_at"] is None
    assert set(before["examples"]) == {"friendly", "formal"}
    after = web.post("/api/ops/brands", json=choice).json()["brands"][0]
    assert (after["tone"], after["languages"], after["actions"]) == ("formal", ["en", "ta"], ["rto"]) and after["changed_at"]
    web.post("/api/ops/brands", json={**choice, "tone": "friendly"})
    assert web.get("/api/ops/brands").json()["brands"][0]["tone"] == "friendly"


@pytest.mark.parametrize("wrong", [{"languages": []}, {"tone": "rude"}, {"actions": ["refund"]}, {"name": ""}])
def test_settings_that_make_no_sense_are_refused(web, chat, wrong):  # noqa: F811
    web.post("/api/ops/sign-in", json={"password": "right"})
    choice = {"name": "Snitch", "tone": "formal", "languages": ["en"], "actions": []}
    assert web.post("/api/ops/brands", json={**choice, **wrong}).status_code == 422
    with chat.service.db.session() as s:
        assert s.get(BrandSettings, "Snitch") is None


def test_an_unknown_brand_cannot_be_added(chat):
    with pytest.raises(NotFound):
        Desk(chat.service).set_brand("Nobody", "formal", ["en"], [])
