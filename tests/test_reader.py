"""
The AI that reads unclear messages: what it may cause, what it may see, and that we do well without it.

No test calls a real model. How well one reads is measured by evals/unclear.py.
"""
import json
import logging
import threading
from copy import deepcopy
from dataclasses import fields, replace
from datetime import date
from itertools import product

import httpx
import pytest
from fastapi.testclient import TestClient

from app import agent, dates
from app.config import Settings
from app.costs import Prices
from app.desk import Desk
from app.logs import JsonFormatter
from app.main import _own_service, create_app
from app.masking import is_private, mask, mask_names
from app.reader import ANSWER, AT_ONCE, DAYS, FAILURES, INTENTS, MAX_ANSWER, PAUSE, PER_CHAT, URL, Reader, Reading
from app.replies import BUTTON, LANGUAGES
from app.understand import Understanding, understand
from evals import unclear
from tests.test_conversations import TUE, Chat

KEY = "a-made-up-key"
PUZZLE = "my cousin knows best"  # nothing in it means anything to the rules


# -- a whole conversation ------------------------------------------------------------------

class FakeReader:
    """Gives the readings it was told to, one after the other, and remembers what it was asked."""
    paused = False

    def __init__(self, *readings):
        self.readings, self.asked = list(readings), []

    def read(self, chat, text, question, rules=None, brand=""):
        self.asked.append((chat, text, question))
        return self.readings.pop(0) if self.readings else None


@pytest.fixture
def chat(tmp_path):
    def start(*readings, **ndr):
        c = Chat(tmp_path, **ndr)
        c.service.reader = FakeReader(*readings)
        return c
    return start


def test_an_unclear_message_is_read_confirmed_and_booked(chat):
    c = chat(Reading("deliver", date(2026, 12, 22), "evening"))
    assert "Please confirm: delivery on Tuesday 22 Dec, evening" in c.says(PUZZLE)
    assert c.booked is None  # the AI understood, but only the customer can say yes
    c.says("yes")
    assert c.booked == (TUE, "evening")
    assert c.service.reader.asked == [(c.id, PUZZLE, agent._ask(ORDER, "en", agent.STANDARD))]


def test_the_desk_sees_what_the_ai_made_of_it_but_not_the_message(chat):
    c = chat(Reading("deliver", date(2026, 12, 22), "evening"), Reading("person"))
    c.says(PUZZLE, "my cousin will explain")
    events = [(e["event"], e["detail"]) for e in c.service.timeline(c.awb)]
    assert events[-3:] == [("AI_READ", "wants it delivered, Tuesday 22 Dec, evening"),
                           ("AI_READ", "needs a person"), ("CONVERSATION_NEEDS_DESK", "asked for a person")]
    assert "cousin" not in str(events)


def test_the_test_hooks_use_the_ai_too(chat):
    c = chat(Reading("pay_online"))
    c.tms.add("B2", "COD_NOT_READY")
    with TestClient(create_app(settings(), service=c.service)) as web:
        opened = web.post("/api/eval/conversations", json={"awb": "B2", "tms_api_key": "k"}).json()
        answer = web.post(f"/api/eval/conversations/{opened['conversation_id']}/messages", json={"text": PUZZLE}).json()
    assert "online" in answer["messages"][0]["text"]


def test_nobody_is_read_after_they_opt_out_or_while_a_person_is_talking(chat):
    c = chat()
    Desk(c.service).take_over(c.id)
    c.says(PUZZLE)
    Desk(c.service).hand_back(c.id)
    c.says("STOP", PUZZLE)
    assert c.service.reader.asked == []


def test_readings_are_counted_and_paid_for(chat):
    c = chat(Reading("unclear"), Reading("deliver"))
    c.says(PUZZLE, PUZZLE, PUZZLE)  # the third one failed
    m = Desk(c.service, Prices(message=0, desk_minute=0, ai_reading=0.5)).metrics()
    assert m["ai_readings"] == 2 and m["cost"]["running"] == 1.0
    assert Desk(c.service).dashboard()["activity"] == []  # routine, so not news


# -- what a reading may cause -----------------------------------------------------------------

ORDER = agent.Order("Snitch", "Kurta", 399, "CUSTOMER_NOT_REACHABLE", "", "Pune", "108, Civil Lines", "Asha", "Rao Iyer")
STAGES = {
    "start": ("CUSTOMER_NOT_REACHABLE",),
    "start, refused": ("CUSTOMER_REFUSED",),
    "start, no cash": ("COD_NOT_READY",),
    "which day?": ("CUSTOMER_NOT_REACHABLE", "reschedule it"),
    "what time?": ("CUSTOMER_NOT_REACHABLE", "tomorrow"),
    "confirm a delivery": ("CUSTOMER_NOT_REACHABLE", "tomorrow evening"),
    "confirm a return": ("CUSTOMER_REFUSED", "I don't want it"),
    "confirm paying online": ("COD_NOT_READY", "I will pay online"),
    "booked": ("CUSTOMER_NOT_REACHABLE", "tomorrow evening", "yes"),
    "booked, change it?": ("CUSTOMER_NOT_REACHABLE", "tomorrow evening", "yes", "when will it come?"),
    "booked, what other time?": ("CUSTOMER_NOT_REACHABLE", "tomorrow evening", "yes", "Thursday"),
    "booked, confirm another day": ("CUSTOMER_NOT_REACHABLE", "tomorrow evening", "yes", "Thursday morning"),
    "paid online": ("COD_NOT_READY", "I will pay online", "yes"),
    "returned": ("CUSTOMER_REFUSED", "I don't want it", "yes"),
    "stop?": ("CUSTOMER_NOT_REACHABLE", "tomorrow evening", "leave me alone"),
}
PUZZLES = (PUZZLE, f"yes {PUZZLE}", f"no {PUZZLE}")


def handle(order, state, text, **options):
    return agent.handle(order, state, text, "en", lambda _: True, **options)


def reach(stage):
    """The order and the state at this stage of a conversation, with a TMS that accepts everything."""
    reason, *texts = STAGES[stage]
    order, state = replace(ORDER, reason=reason), agent.new_state() | {"awaiting": "start"}
    for text in texts:
        step, _ = handle(order, state, text)
        if step.writes:
            agent.finish(order, state, "en", [agent.WriteResult(action, "ok", payload) for action, payload in step.writes])
    return order, state


def test_no_reading_can_write_anything_or_opt_anyone_out():
    """Every answer the model can give, at every stage, whatever the customer wrote."""
    readings = [Reading(intent, day, slot) for intent, day, slot in product(
        INTENTS, [None, *(dates.today() + dates.timedelta(days=n) for n in DAYS.values())], [None, *dates.SLOTS])]
    tried = 0
    for stage in STAGES:
        order, state = reach(stage)
        for reading, text in product(readings, PUZZLES):
            step, _ = handle(order, deepcopy(state), text, ask_ai=lambda *_, r=reading: r)
            assert step.read_by_ai == str(reading), (stage, text)
            assert step.writes == [] and step.status != agent.OPTED_OUT, (stage, text, reading)
            assert step.replies, (stage, text, reading)
            tried += 1
    assert tried == len(STAGES) * len(INTENTS) * 6 * 4 * 3


def test_a_reading_never_counts_as_a_yes_or_a_stop():
    assert set(agent.FROM_AI) == set(INTENTS) - {"unclear"}
    assert set(agent.FROM_AI.values()) <= {f.name for f in fields(Understanding)} - {"yes", "stop"}


@pytest.mark.parametrize("stage", STAGES)
def test_without_an_answer_from_the_ai_everything_is_as_before(stage):
    order, state = reach(stage)
    for text in PUZZLES:
        alone, failed, unsure = deepcopy(state), deepcopy(state), deepcopy(state)
        expected = handle(order, alone, text)
        assert handle(order, failed, text, ask_ai=lambda *_: None) == expected and failed == alone
        step, lang = handle(order, unsure, text, ask_ai=lambda *_: Reading("unclear"))
        assert (replace(step, reading=None), lang) == expected and unsure == alone


@pytest.mark.parametrize("stage, reading, reply", [
    ("start", Reading("deliver"), "Which day should we come?"),
    ("start", Reading("deliver", slot="evening"), "Which day should we come?"),
    ("start", Reading("deliver", date(2026, 12, 23)), "What time on Wednesday 23 Dec"),
    ("start", Reading("deliver", date(2026, 12, 28)), "cannot deliver on Monday 28 Dec"),
    ("start", Reading("new_address"), "house or flat number"),
    ("start", Reading("which_order"), "This is about your Snitch order"),
    ("start", Reading("discount"), "not able to offer discounts"),
    ("start", Reading("stop_messages"), "Reply STOP to stop these messages."),
    ("start", Reading("angry"), "I won't take more of your time"),
    ("start", Reading("person"), "A person will look at it"),
    ("start", Reading("person", date(2026, 12, 22), "evening"), "A person will look at it"),  # a day in it changes nothing
    ("start", Reading("angry", date(2026, 12, 22)), "I won't take more of your time"),
    ("start", Reading("wrong_number"), "A person will look at it"),
    ("start", Reading("already_paid"), "A person will look at it"),
    ("start, refused", Reading("another_time"), "Which day should we come?"),  # not at home is not a refusal
    ("start, refused", Reading("refuses"), "send the order back. Is this correct?"),
    ("start, no cash", Reading("deliver"), "Which day should we come?"),
    ("start, no cash", Reading("pay_online"), "pay Rs 399 online instead of cash. Is this correct?"),
    ("confirm a delivery", Reading("deliver", slot="morning"), "delivery on Tuesday 22 Dec, morning. Is this correct?"),
    ("confirm a delivery", Reading("another_time"), "Which day should we come?"),
    ("confirm a delivery", Reading("refuses"), "What should I change?"),
    ("confirm a delivery", Reading("return"), "send the order back. Is this correct?"),
    ("booked", Reading("another_time"), "Which day should we come?"),
    ("booked", Reading("deliver"), "You're all set"),
    ("returned", Reading("deliver"), "A person will look at it"),
])
def test_what_a_reading_leads_to(stage, reading, reply):
    order, state = reach(stage)
    step, _ = handle(order, state, PUZZLE, ask_ai=lambda *_: reading)
    assert reply in step.replies[0]


def test_their_own_yes_is_kept_when_the_ai_reads_the_same():
    order, state = reach("booked, change it?")
    assert "Which day should we come?" in handle(order, state, f"yes {PUZZLE}", ask_ai=lambda *_: Reading("deliver"))[0].replies[0]


def test_readings_that_lead_nowhere_end_with_a_person():
    order, state = reach("which day?")
    steps = [handle(order, state, PUZZLE, ask_ai=lambda *_: Reading("deliver"))[0] for _ in range(3)]
    assert [s.status for s in steps] == ["waiting", "waiting", "needs_desk"]


# -- what the AI may see ------------------------------------------------------------------------

def sent(order, state, text):
    asked = []
    handle(order, deepcopy(state), text, ask_ai=lambda *a: asked.append(a))
    return asked


@pytest.mark.parametrize("stage", STAGES)
def test_it_is_never_told_who_the_customer_is(stage):
    [(text, question)] = sent(*reach(stage), "Asha here, ask rao, or IYER of civil lines: asha@example.com")
    assert text == "[PERSONAL] here, ask [PERSONAL], or [PERSONAL] of civil lines: [EMAIL]"
    assert not any(private in question for private in ("Asha", "Rao", "Iyer", "Civil Lines", "@"))


@pytest.mark.parametrize("text", [
    "my cousin has 98765 43210", "मेरे भाई का ९८७६५४३२१०", "the house of my cousin", "cousin ka ghar mandir ke paas", "next to my cousin",
    "Shanti Nagar", "மாமா வீட்டு எண்", "gali wala makaan", "behind the temple", "third floor cousin",
])
def test_a_message_that_may_hold_a_number_or_an_address_stays_here(text):
    assert sent(*reach("start"), text) == []


@pytest.mark.parametrize("text", [
    "nine eight seven six five four three two one zero", "nau aath saat che paanch", "Ravi bol raha hu, batao", "मेरा नाम आशा है",
    "give it to ramesh", "रमेश को दे दो", "suresh ke paas rakh do", "my cousin is in hospital", "अस्पताल में हूँ",
])
def test_a_spoken_number_a_name_or_an_illness_stays_here(text):
    assert is_private(text) and sent(*reach("start"), text) == []


@pytest.mark.parametrize("text, hidden", [
    ("my cousin Sunil Kumar will be there till Friday", "my cousin [NAME] will be there till Friday"),
    ("pay to asha@okaxis", "pay to [EMAIL]"), ("My cousin is away, Please wait", "My cousin is away, Please wait")])
def test_other_names_and_upi_ids_are_hidden(text, hidden):
    assert mask_names(mask(text)) == hidden


def test_a_short_name_is_hidden_but_not_inside_other_words():
    assert mask("Om says tomorrow", ["Om"]) == "[PERSONAL] says tomorrow"


@pytest.mark.parametrize("text", ["leave it with my neighbour", "padosi ko de dena", "give it to me on friday", "ek do din ruk jao", "do din baad"])
def test_a_message_without_personal_data_may_go(text):
    assert not is_private(text)


@pytest.mark.parametrize("texts", [(), ("flat 302, Shanti Apartments",), ("flat 302, Shanti Apartments, near SBI ATM",),
                                   ("flat 302, Shanti Apartments, near SBI ATM, 411021",), ("flat 302, Shanti Apartments, near SBI ATM, 400021",)])
def test_nothing_is_sent_while_we_wait_for_an_address(texts):
    order, state = replace(ORDER, reason="ADDRESS_ISSUE"), agent.new_state() | {"awaiting": "start"}
    for text in texts:
        handle(order, state, text)
    assert sent(order, state, "Lotus Heights Andheri") == []


@pytest.mark.parametrize("text", [
    "no", "nahi", "नहीं", "இல்லை", "yes", "ok thanks", "hi", "good morning", "👍", "👋", "...", "?", "STOP", "tomorrow evening", "cancel it",
    "you idiots", "call me", "any discount?", "when will it come?", "change the time", "leave me alone", "I want to change my address",
])
def test_it_is_not_asked_when_the_rules_know(text):
    assert [stage for stage in STAGES if sent(*reach(stage), text)] == []


@pytest.mark.parametrize("text", ["yes, I will be home", "haan bhej do", "जी हाँ, भेज दीजिए", "yes, book it"])
def test_a_clear_yes_books_without_asking_it(text):
    order, state = reach("confirm a delivery")
    step, _ = handle(order, state, text, ask_ai=lambda *_: pytest.fail("asked"))
    assert [action for action, _ in step.writes] == ["reattempt"]


def test_no_button_of_ours_needs_the_ai():
    for stage, button, lang in product(STAGES, BUTTON.values(), LANGUAGES):
        assert sent(*reach(stage), button[lang]) == [], (stage, button[lang])


# -- the call itself --------------------------------------------------------------------------------

def body(intent="deliver", day="tomorrow", slot="evening", **changes):
    """What OpenRouter sends back when all goes well, or with something in it changed."""
    choice = {"finish_reason": "stop", "message": {"role": "assistant", "content": json.dumps({"intent": intent, "day": day, "slot": slot})}}
    return {"id": "gen-1", "choices": [choice | changes], "usage": {"prompt_tokens": 700, "completion_tokens": 25, "cost": 0.00008}}


def reader(answer, per_day=1000, clock=lambda: 0.0):
    """A Reader whose calls end at `answer`: a response body, a response, an error to raise, or a function."""
    calls = []

    def transport(request):
        calls.append(request)
        result = answer(request) if callable(answer) else answer
        if isinstance(result, Exception):
            raise result
        return result if isinstance(result, httpx.Response) else httpx.Response(200, json=result)
    r = Reader(KEY, "some/model", per_day, transport=httpx.MockTransport(transport), clock=clock)
    r.calls = calls
    return r


@pytest.mark.parametrize("day, expected", [("today", 21), ("tomorrow", 22), ("in_2_days", 23), ("in_3_days", 24), ("later", 28), ("none", None)])
def test_a_good_answer(day, expected):
    reading = reader(body(day=day, slot="none")).read("c", PUZZLE, "Which day?")
    assert reading == Reading("deliver", expected and date(2026, 12, expected), None)


def test_what_is_sent():
    r = reader(body())
    r.read("c", "after my cousin's wedding", "Which day should we come?")
    [request] = r.calls
    told = json.loads(request.content)
    assert (request.method, str(request.url)) == ("POST", URL) and request.headers["authorization"] == f"Bearer {KEY}"
    assert not {"http-referer", "x-title"} & set(request.headers)  # those would list this app in public
    assert set(told) == {"model", "max_tokens", "reasoning", "messages", "response_format", "provider"}
    # Only providers that keep nothing, learn nothing from it, and can hold to our answer format.
    assert told["provider"] == {"zdr": True, "data_collection": "deny", "require_parameters": True}
    assert told["response_format"]["json_schema"]["strict"] is True and told["response_format"]["json_schema"]["schema"] == ANSWER
    system, user = told["messages"]
    assert all(f"- {intent}: " in system["content"] for intent in INTENTS)
    assert user["content"] == (
        "today = Monday 21 Dec, tomorrow = Tuesday 22 Dec, in_2_days = Wednesday 23 Dec, in_3_days = Thursday 24 Dec\n"
        "We wrote: Which day should we come?\nThe customer wrote:\n<message>\nafter my cousin's wedding\n</message>")


BAD = {
    "wrong key": httpx.Response(401, json={"error": {"code": 401, "message": "No auth credentials found"}}),
    "no money": httpx.Response(402, json={"error": {"code": 402, "message": "Insufficient credits"}}),
    "moderated": httpx.Response(403, json={"error": {"code": 403, "message": "flagged", "metadata": {"flagged_input": PUZZLE}}}),
    "too many": httpx.Response(429, json={}),
    "their error": httpx.Response(502, text="<html>Bad gateway</html>"),
    "no provider": httpx.Response(503, json={}),
    "moved": httpx.Response(302, headers={"Location": "https://example.com"}),
    "no connection": httpx.ConnectError("refused"),
    "slow to connect": httpx.ConnectTimeout("slow"),
    "slow to answer": httpx.ReadTimeout("slow"),
    "not JSON": httpx.Response(200, text="Sure! The customer wants"),
    "empty": httpx.Response(200, text=""),
    "a list": httpx.Response(200, json=[]),
    "endless": httpx.Response(200, text=" " * (MAX_ANSWER + 1) + json.dumps(body())),
    "error in a 200": {"error": {"code": 502, "message": PUZZLE}},
    "error in the choice": body(error={"code": 502, "message": PUZZLE}),
    "error as text": {"error": PUZZLE},
    "no choices": {"choices": []},
    "cut off": body(finish_reason="length"),
    "refused": body(finish_reason="content_filter"),
    "no content": body(message={"role": "assistant", "content": None}),
    "words": body(message={"role": "assistant", "content": f"They said {PUZZLE}"}),
    "another intent": body(intent="book_it_now"),
    "another day": body(day="yesterday"),
    "another slot": body(slot="midnight"),
    "a missing part": body(message={"role": "assistant", "content": '{"intent": "deliver"}'}),
    "a wrong type": body(intent=["deliver"]),
    "a surprise": RuntimeError("something nobody thought of"),
}


@pytest.mark.parametrize("problem", BAD)
def test_when_it_fails_there_is_no_reading_and_the_log_says_why_but_not_what(problem, caplog):
    with caplog.at_level(logging.INFO):
        assert reader(BAD[problem]).read("c", PUZZLE, "Which day?") is None
    logged = "\n".join(JsonFormatter().format(r) for r in caplog.records)
    assert "AI reading failed: " in logged
    assert PUZZLE not in logged and KEY not in logged and "Which day?" not in logged


def test_a_good_reading_is_logged_with_its_time_and_price_only(caplog):
    with caplog.at_level(logging.INFO):
        reader(body()).read("c", PUZZLE, "Which day?")
    [line] = [json.loads(JsonFormatter().format(r)) for r in caplog.records if r.name == "app.reader"]
    assert (line["ms"], line["cost_usd"], line["clear"]) == (0, 0.00008, True)
    assert PUZZLE not in str(line) and KEY not in str(line)


def test_an_answer_that_trickles_in_is_given_up():
    now = [0.0]

    class Trickle(httpx.SyncByteStream):
        def __iter__(self):
            for _ in range(100):
                now[0] += 1
                yield b" "
            yield json.dumps(body()).encode()
    assert reader(httpx.Response(200, stream=Trickle()), clock=lambda: now[0]).read("c", PUZZLE, "") is None
    assert now[0] == 6  # not 100


def test_after_a_few_failures_in_a_row_it_is_left_alone_for_a_while():
    now, answer = [0.0], [httpx.Response(503)]
    r = reader(lambda _: answer[0], clock=lambda: now[0])
    for _ in range(FAILURES + 5):
        assert r.read("c", PUZZLE, "") is None
    assert len(r.calls) == FAILURES and r.paused
    now[0] += PAUSE
    assert not r.paused and r.read("c", PUZZLE, "") is None and r.paused  # one try, and it still fails
    now[0] += PAUSE
    answer[0] = body()
    assert r.read("c", PUZZLE, "") and not r.paused
    answer[0] = httpx.Response(503)
    assert r.read("c", PUZZLE, "") is None and not r.paused  # the count starts again after a success


def test_there_is_a_limit_for_each_chat_and_for_the_day():
    now = [0.0]
    r = reader(body(), per_day=PER_CHAT + 2, clock=lambda: now[0])
    assert sum(r.read("a", PUZZLE, "") is not None for _ in range(PER_CHAT + 5)) == PER_CHAT
    assert sum(r.read("b", PUZZLE, "") is not None for _ in range(5)) == 2
    now[0] += 24 * 3600
    assert r.read("a", PUZZLE, "")


def test_a_slow_model_cannot_hold_every_thread():
    inside, go = threading.Semaphore(0), threading.Event()

    def slow(_):
        inside.release()
        go.wait(10)
        return body()
    r = reader(slow)
    threads = [threading.Thread(target=r.read, args=(str(i), PUZZLE, "")) for i in range(AT_ONCE)]
    [t.start() for t in threads]
    assert all(inside.acquire(timeout=10) for _ in threads)
    assert r.read("one more", PUZZLE, "") is None and len(r.calls) == AT_ONCE  # at once, without waiting
    go.set()
    [t.join() for t in threads]
    assert r.read("one more", PUZZLE, "")


# -- settings ------------------------------------------------------------------------------------------

def settings(**changes):
    return replace(Settings("http://tms", "sqlite://", True, 60, False, tms_api_key="k", app_secret="s"), **changes)


@pytest.mark.parametrize("config, on", [
    (settings(), False), (settings(openrouter_api_key=KEY), True), (settings(openrouter_api_key=KEY, ai_readings_per_day=0), False)])
def test_it_is_off_without_a_key_or_with_a_limit_of_nothing(config, on):
    assert (_own_service(config).reader is not None) == on


def test_ready_says_whether_the_ai_is_on(chat):
    c = chat()
    with TestClient(create_app(settings(openrouter_api_key=KEY), service=c.service)) as web:
        assert web.get("/ready").json()["ai_reader"] == "on"
        c.service.reader.paused = True
        assert web.get("/ready").json()["ai_reader"] == "paused after errors"
        assert KEY not in web.get("/ready").text
        c.service.reader = None
        assert web.get("/ready").json()["ai_reader"] == "off"


# -- the evaluation -----------------------------------------------------------------------------------------

def test_the_puzzles_really_are_puzzling():
    assert all(understand(text).puzzling for text in PUZZLES)


def test_the_rules_alone_do_not_get_worse_at_the_unclear_messages():
    """17 of 120 on first sight. Not a good score: it is why the AI is here."""
    assert sum(unclear.answer(row)[0] for row in unclear.rows()) >= 17


def test_a_good_reader_still_adds_as_much(monkeypatch):
    """With the readings a Claude agent gave, so no model is called."""
    monkeypatch.setattr(dates, "now", lambda: unclear.NOW)
    results = unclear.with_claude(unclear.rows())
    assert sum(ok for ok, *_ in results) >= 101
    assert [did for ok, did, read in results if read and did.startswith("wrote")] == []  # a reading never writes


def test_an_error_that_is_over_at_once_costs_the_customer_nothing():
    answers = [httpx.Response(503), body(day="none", slot="none")]
    r = reader(lambda _: answers.pop(0))
    assert r.read("c", PUZZLE, "").intent == "deliver" and len(r.calls) == 2 and not r.paused
    r = reader(lambda _: httpx.Response(402))  # no credit: asking again cannot help
    assert r.read("c", PUZZLE, "") is None and len(r.calls) == 1
