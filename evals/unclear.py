"""
Unclear messages: how many do the rules alone understand, how many with our own small reader, and how many with an AI?

    python -m evals.unclear                          # the rules, our own reader, and a Claude agent's readings; free
    OPENROUTER_API_KEY=... python -m evals.unclear   # and with the AI itself, about Rs 1

The third line comes from evals/unclear_read_by_claude.jsonl. On 23 December 2026 a Claude agent (Opus 5.6) was given
what the app would have sent: the same prompt, question and masked message for each, shuffled, and neither the right
answers nor any code. It is **not** the model the app is set to use (Haiku 5.5, smaller) and it read them in one go,
not in 5 seconds each. So it shows what a good reader adds, not what the live site would score.

evals/unclear.jsonl has 30 meanings in 4 languages, worded to be hard. Claude Code
wrote them before the rules and the prompt were finished, and neither was changed
to fit them. Each says at which stage of the chat it comes and which next steps are right:

    "+2 evening"  asks them to confirm that day and time     "return", "online"  asks them to confirm that
    "slot? +2"    asks what time on that day                 "day?", "address?"  asks which one
    "order"       says what the order is                     "money"             says it can promise no discount
    "stop"        says how to stop the messages              "close", "person"   says sorry, or hands over
    "again"       did not understand, and asks again

For "I agree" and "take my number off your list" the file also has "by_rules": since 25 December the rules know many of
those words, and then they may book, or stop the messages, at once. A reader still may not: it has to ask.
"""
import json
import logging
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import date, datetime
from pathlib import Path
from statistics import median

from app import agent, dates, own_reader
from app.agent import CLOSED, NEEDS_DESK, Order, WriteResult
from app.config import settings
from app.reader import Reader
from app.replies import LANGUAGES, say

FILE = Path(__file__).with_name("unclear.jsonl")
READ_BY_CLAUDE = Path(__file__).with_name("unclear_read_by_claude.jsonl")
NOW = datetime(2026, 12, 21, 10, 0, tzinfo=dates.IST)  # a Monday, so no Sunday in range
BOOKED = {"date": "2026-12-22", "slot": "evening"}


def rows() -> list[dict]:
    return [json.loads(line) for line in FILE.read_text(encoding="utf-8").splitlines()]


def at_stage(row: dict) -> tuple[Order, dict]:
    """The start; after "tomorrow evening", so waiting for a yes; or after that yes."""
    order = Order("Snitch", "Kurta", 399, row["reason"], "", "Pune", "108, Civil Lines", "Asha", "Rao")
    state = agent.new_state() | {"awaiting": "start"}
    if row["stage"] in ("confirm", "booked"):
        agent.handle(order, state, "tomorrow evening", row["language"], lambda _: True)
    if row["stage"] == "booked":
        agent.finish(order, state, row["language"], [WriteResult("reattempt", "ok", BOOKED)])
    return order, state


def next_step(order: Order, before: dict, state: dict, step: agent.Step, lang: str) -> str:
    """What the agent did, in the words of the file."""
    if step.writes:
        return f"wrote {step.writes[0][0]}"
    if step.status in (NEEDS_DESK, CLOSED):
        return "person" if step.status == NEEDS_DESK else "close"
    said = {"again": say("redirect", lang, brand=order.brand), "money": say("no_promise_short", lang), "stop": say("opt_out_hint", lang),
            "order": say("order_info", lang, brand=order.brand, item=order.item, amount=order.amount),
            "all set": say("all_set", lang), "change?": say("what_to_change", lang)}
    if step.replies[0].startswith(say("not_understood", lang)):
        return "again"
    for name, text in said.items():
        if step.replies[0].startswith(text):
            return name
    if state["awaiting"] in ("address", "line1", "landmark", "pincode", "other_address", "city"):
        return "address?"
    if {**state, "unclear": 0} == {**before, "unclear": 0} or _plan(state) == _plan(before) != "nothing yet":
        return "again"
    if state["rto"] or state["prepaid"]:
        return "return" if state["rto"] else "online"
    if not state["day"]:
        return "day?"
    day = f"+{(date.fromisoformat(state['day']) - dates.today()).days}"
    return f"{day} {state['slot']}" if state["slot"] else f"slot? {day}"


def _plan(state: dict) -> dict | str:
    """What we read out to them. That we now also know which day does not suit them changes nothing in it."""
    return {**state, "unclear": 0, "refused": []} if state["awaiting"] == "confirm" else "nothing yet"


def answer(row: dict, ask_ai=None) -> tuple[bool, str, str]:
    """Was the next step right, what was it, and what did the AI read?"""
    order, state = at_stage(row)
    before = deepcopy(state)
    step, lang = agent.handle(order, state, row["text"], row["language"], lambda _: True, ask_ai=ask_ai)
    did = next_step(order, before, state, step, lang)
    return did in row["right"] or (step.reading is None and did in row.get("by_rules", ())), did, step.read_by_ai


def rules_alone(messages: list[dict]) -> list[tuple[bool, str, str]]:
    ours, own_reader.read = own_reader.read, lambda *_: None
    try:
        return [answer(row) for row in messages]
    finally:
        own_reader.read = ours


def with_claude(messages: list[dict]) -> list[tuple[bool, str, str]]:
    """The same answers, with the readings that a Claude agent gave."""
    lines = READ_BY_CLAUDE.read_text(encoding="utf-8").splitlines()
    read = {line.pop("text"): Reader._checked(line) for line in map(json.loads, lines)}
    return [answer(row, lambda *_, row=row: read.get(row["text"])) for row in messages]


class Bills(logging.Handler):
    """Collects the time and price that the reader logs for each reading."""
    def __init__(self) -> None:
        super().__init__()
        self.all: list[dict] = []

    def emit(self, record: logging.LogRecord) -> None:
        if fields := getattr(record, "fields", None):
            self.all.append(fields)
        else:
            print(record.getMessage(), file=sys.stderr)


def main() -> None:
    dates.now = lambda: NOW
    messages, bills = rows(), Bills()
    results = {"rules alone": rules_alone(messages), "with our own reader": [answer(row) for row in messages],
               "read by a Claude agent": with_claude(messages)}
    if settings.openrouter_api_key:
        logging.getLogger("app.reader").addHandler(bills)
        logging.getLogger("app.reader").setLevel(logging.INFO)
        reader = Reader(settings.openrouter_api_key, settings.ai_model, len(messages))
        with ThreadPoolExecutor(5) as pool:
            results[f"with {settings.ai_model}"] = list(pool.map(
                lambda n: answer(messages[n], lambda text, question: reader.read(str(n), text, question)), range(len(messages))))

    for name, answers in results.items():
        right = Counter(row["language"] for row, (ok, *_) in zip(messages, answers, strict=True) if ok)
        total = Counter(row["language"] for row in messages)
        print(f"{name}: {right.total()}/{total.total()}  " + "  ".join(f"{lang} {right[lang]}/{total[lang]}" for lang in LANGUAGES))
        if "--wrong" in sys.argv:
            for row, (ok, did, read) in zip(messages, answers, strict=True):
                if not ok:
                    print(f"  {row['stage']:8} {did:14} not {' or '.join(row['right']):22} {row['text']}{f'  (AI: {read})' if read else ''}")
    if bills.all:
        cost = sum(b["cost_usd"] or 0 for b in bills.all)
        ms = sorted(b["ms"] for b in bills.all)
        print(f"{len(ms)} readings, half within {median(ms) / 1000:.1f} s, the slowest {ms[-1] / 1000:.1f} s, "
              f"{cost:.5f} US dollars in all, {cost / len(ms):.6f} each")


if __name__ == "__main__":
    main()
