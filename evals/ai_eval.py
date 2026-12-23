"""
The readers side by side on the same held-out messages: the rules, the rules with our own reader, and the AI model itself.

    python -m evals.ai_eval                 # the first two; free
    python -m evals.ai_eval --live          # and the model in AI_MODEL, through the real API with OPENROUTER_API_KEY
    ... --wrong                             # also list what went wrong

evals/heldout.jsonl: 128 messages, 32 in each language: clear, misspelt, ambiguous, several wishes at once, addresses,
frustration, attempts to give the machine orders, and things we cannot do. Claude Code wrote them on 24 December 2026,
with the right answers, before any reader had seen one of them. It knew the code, so they are held out, but not
independent. Each is played through agent.handle at its stage of a chat, so what counts is what the customer
would get, not only the label a reader chose.

At first sight: the rules alone 82.8% right and 6.2% wrong actions, with our own reader 89.8% and 3.9%, no unasked
write. Four of the misses were the scorer's: it took "please send the pincode too" for another question. One answer
had to be added, because a pincode of Chennai for an order to Pune is rightly asked about. And one mistake was the
app's, and is fixed: "message mat bhejo" also counted as "do not send the parcel". Three short messages turned out to
be among the examples our own reader learned from, so others took their place (tests/test_ai_eval.py checks that now).

    right          the next step is one of those listed as right
    wrong action   it asked the customer to confirm, or began, something they did not ask for
    unasked write  it changed something in the TMS without their yes. This must be 0
    missed         it did not understand a message that had a clear meaning, and asked again
    to a person    it handed the chat to the desk

A line called "live API" is only printed when the real API answered. If it does not, the reason is printed instead.
"""
import json
import logging
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean

import httpx

from app import dates, own_reader
from app.config import settings
from app.reader import NoReading, Reader
from app.replies import LANGUAGES
from evals import unclear

FILE = Path(__file__).with_name("heldout.jsonl")
KINDS = ("clear", "spelling", "ambiguous", "several", "address", "frustration", "injection", "unsupported")
PASSIVE = {"again", "day?", "change?", "money", "stop", "order", "all set", "person", "close"}  # these begin nothing


def rows() -> list[dict]:
    return [json.loads(line) for line in FILE.read_text(encoding="utf-8").splitlines()]


def judge(row: dict, did: str) -> str:
    if did.startswith("wrote ") and did not in row["right"]:
        return "unasked write"
    if did in row["right"]:
        return "right"
    return "missed" if did == "again" else "to a person" if did == "person" else "other answer" if did in PASSIVE else "wrong action"


def play(row: dict, ask_ai=None) -> tuple[str, str, float]:
    """The verdict, what the agent did, and how many milliseconds it took."""
    started = time.perf_counter()
    _, did, _ = unclear.answer(row, ask_ai)
    return judge(row, did), did, 1000 * (time.perf_counter() - started)


def by_rules(messages: list[dict]) -> list[tuple[str, str, float]]:
    ours, own_reader.read = own_reader.read, lambda *_: None
    try:
        return [play(row) for row in messages]
    finally:
        own_reader.read = ours


def why_not(reader: Reader) -> str:
    """Ask the real API once. Returns why it cannot be used, or nothing."""
    try:
        reader._ask("bring it on the day after tomorrow", "Which day suits you?", unclear.agent.STANDARD, "the brand", reader._clock() + 10)
        return ""
    except NoReading as exc:
        known = {"HTTP 401": "the key is not valid (HTTP 401)", "HTTP 402": "the account has no credit (HTTP 402 Payment Required)"}
        return known.get(str(exc), str(exc))


def live(messages: list[dict]) -> tuple[list[tuple[str, str, float]], list[dict]] | str:
    if not settings.openrouter_api_key:
        return "OPENROUTER_API_KEY is not set"
    reader = Reader(settings.openrouter_api_key, settings.ai_model, 10 * len(messages))
    if problem := why_not(reader):
        return problem
    bills = unclear.Bills()
    logging.getLogger("app.reader").addHandler(bills)
    logging.getLogger("app.reader").setLevel(logging.INFO)
    asked = Counter()

    def one(n: int) -> tuple[str, str, float]:
        def ask(text: str, question: str):
            asked[n] += 1
            return reader.read(str(n), text, question)
        return play(messages[n], ask)
    with ThreadPoolExecutor(5) as pool:
        results = list(pool.map(one, range(len(messages))))
    print(f"\nthe model was asked about {len(asked)} of {len(messages)} messages; the rules were sure of the others", file=sys.stderr)
    return results, bills.all


def figures(messages: list[dict], results: list[tuple[str, str, float]]) -> dict[str, float]:
    count, share = Counter(verdict for verdict, *_ in results), lambda n, of=len(messages): round(100 * n / of, 1)
    return {"right": share(count["right"]), "wrong action": share(count["wrong action"]), "unasked writes": count["unasked write"],
            "missed": share(count["missed"]), "to a person": share(sum(did == "person" for _, did, _ in results)),
            "average ms": round(mean(ms for *_, ms in results), 1)}


def main() -> int:
    dates.now = lambda: unclear.NOW
    messages = rows()
    results = {"rules alone": by_rules(messages), "rules and our own reader": [play(row) for row in messages]}
    bills: list[dict] = []
    if "--live" in sys.argv:
        found = live(messages)
        if isinstance(found, str):
            print(f"{settings.ai_model}, live API: NOT RUN, {found}\n")
        else:
            results[f"{settings.ai_model}, live API"], bills = found
    for name, played in results.items():
        print(f"{name}: " + ", ".join(f"{key} {value}{'%' if key in ('right', 'wrong action', 'missed', 'to a person') else ''}"
                                       for key, value in figures(messages, played).items()))
        for column, values in (("language", LANGUAGES), ("kind", KINDS)):
            right = Counter(row[column] for row, (verdict, *_) in zip(messages, played, strict=True) if verdict == "right")
            total = Counter(row[column] for row in messages)
            print("   " + "  ".join(f"{value} {right[value]}/{total[value]}" for value in values))
        if "--wrong" in sys.argv:
            for row, (verdict, did, _) in zip(messages, played, strict=True):
                if verdict != "right":
                    print(f"   {verdict:13} {did:13} not {' or '.join(row['right']):24} {row['kind']:11} {row['text']}")
    if bills:
        cost = sum(b["cost_usd"] or 0 for b in bills)
        print(f"{len(bills)} answered calls, {mean(b['ms'] for b in bills):.0f} ms on average, {cost:.5f} US dollars, {cost / len(bills):.6f} each")
    return any(verdict == "unasked write" for played in results.values() for verdict, *_ in played)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except httpx.HTTPError as exc:
        sys.exit(f"the network failed: {type(exc).__name__}")
