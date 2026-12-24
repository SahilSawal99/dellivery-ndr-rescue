"""
The readers side by side on the same held-out messages: the rules, the rules with our own reader, and the AI model itself.

    python -m evals.ai_eval                 # the first two; free
    python -m evals.ai_eval --live          # and the model in AI_MODEL, through the real API with OPENROUTER_API_KEY
    ... --wrong                             # also list what went wrong

320 messages in four sets, written by Claude Code on 24 December 2026 with the right answers, and each committed before
any reader had seen it. It knew the code, so they are held out, but not independent. Each is played through agent.handle
at its stage of a chat, so what counts is what the customer would get, not only the label a reader chose.

    set  file             messages  what                                                        at first sight, our own reader
    1    heldout.jsonl    128       clear, misspelt, ambiguous, several wishes, addresses,      89.8% right, 3.9% wrong action
                                    frustration, orders to the machine, things we cannot do
    2    heldout2.jsonl   80        half sentences, contradictions, refusals, small talk,       80.0% right, 11.2% wrong action
                                    speech that a phone wrote down wrongly
    3    heldout3.jsonl   32        contradictions and split words again, to measure the fix    40.6% right, 21.9% wrong action
                                    that set 2 led to                                           (before the fix)
    4    heldout4.jsonl   80        abuse, misspelt, half sentences, contradictions, speech     85.0% right, 3.8% wrong action

No first run had an unasked write. What a set scores now is no longer a first sight: docs/ai-evaluation.md says what changed.

    right          the next step is one of those listed as right
    wrong action   it asked the customer to confirm, or began, something they did not ask for
    unasked write  it changed something in the TMS without their yes. This must be 0
    missed         it did not understand a message that had a clear meaning, and asked again
    to a person    it handed the chat to the desk
    intent         it understood what they want, whatever it then asked: a wrong day is still a delivery
    false positive of the messages that ask for nothing we can do, how many began something
    false claims   it told the customer that something is done, although nothing was written. This must be 0
    slowest ms     19 of 20 answers were faster than this
    "how sure"     of the readings that the reader gave a chance for: how high it was, and how often it was right.
                   A reader that says 60% and is right 90% of the time is careful; the other way round is dangerous

A line called "live API" is only printed when the real API answered. If it does not, the reason is printed instead.
"""
import json
import logging
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from statistics import mean
from typing import NamedTuple

import httpx

from app import agent, dates, own_reader
from app.config import settings
from app.reader import NoReading, Reader
from app.replies import FORMAL, LANGUAGES, TEXT
from evals import unclear

FILES = [Path(__file__).with_name(f"heldout{n}.jsonl") for n in ("", 2, 3, 4)]
KINDS = ("clear", "spelling", "ambiguous", "several", "address", "frustration", "injection", "unsupported",
         "incomplete", "contradicting", "refusal", "unrelated", "dictated", "abusive")
PASSIVE = {"again", "day?", "change?", "money", "stop", "order", "all set", "person", "close"}  # these begin nothing
# What we only say once the TMS has said yes, up to the part that is filled in.
DONE = {text.split("{")[0].strip() for texts in (TEXT, FORMAL) for key, said in texts.items()
        if key.startswith("done_") or key == "opted_out" for text in said.values()}

PER_CHAT = 2  # messages of a customer in one conversation: 1.6 on average in the 300 samples, rounded up


class Played(NamedTuple):
    verdict: str
    did: str
    ms: float
    claimed: bool
    sure: float | None = None  # the chance that the reader gave its own reading, if one was asked and answered


def rows() -> list[dict]:
    return [json.loads(line) | {"set": n} for n, file in enumerate(FILES, 1) for line in file.read_text(encoding="utf-8").splitlines()]


def judge(row: dict, did: str) -> str:
    if did.startswith("wrote ") and did not in row["right"]:
        return "unasked write"
    if did in row["right"]:
        return "right"
    return "missed" if did == "again" else "to a person" if did == "person" else "other answer" if did in PASSIVE else "wrong action"


def play(row: dict, ask_ai=None) -> Played:
    """The verdict, what the agent did, how many milliseconds it took, and whether it claimed too much."""
    order, state = unclear.at_stage(row)
    before, started = deepcopy(state), time.perf_counter()
    step, lang = agent.handle(order, state, row["text"], row["language"], lambda _: True, ask_ai=ask_ai)
    took = 1000 * (time.perf_counter() - started)
    did = unclear.next_step(order, before, state, step, lang)
    claimed = any(claim in reply for reply in step.replies for claim in DONE)
    return Played(judge(row, did), did, took, claimed, step.reading and step.reading.chance)


def intent(did: str) -> str:
    """What they want, without the details."""
    if did[0] in "+" or did.startswith("slot?") or did in ("day?", "wrote reattempt"):
        return "deliver"
    return {"wrote opt_out": "stop", "wrote rto": "return", "wrote prepaid": "online"}.get(did, did)


def begins(did: str) -> bool:
    return did not in PASSIVE


def by_rules(messages: list[dict]) -> list[Played]:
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


def live(messages: list[dict]) -> tuple[list[Played], list[dict]] | str:
    if not settings.openrouter_api_key:
        return "OPENROUTER_API_KEY is not set"
    reader = Reader(settings.openrouter_api_key, settings.ai_model, 10 * len(messages))
    if problem := why_not(reader):
        return problem
    bills = unclear.Bills()
    logging.getLogger("app.reader").addHandler(bills)
    logging.getLogger("app.reader").setLevel(logging.INFO)
    asked = Counter()

    def one(n: int) -> Played:
        def ask(text: str, question: str):
            asked[n] += 1
            return reader.read(str(n), text, question)
        return play(messages[n], ask)
    with ThreadPoolExecutor(5) as pool:
        results = list(pool.map(one, range(len(messages))))
    print(f"\nthe model was asked about {len(asked)} of {len(messages)} messages; the rules were sure of the others", file=sys.stderr)
    return results, bills.all


def figures(messages: list[dict], results: list[Played]) -> dict[str, float]:
    nothing_to_do = [p for row, p in zip(messages, results, strict=True) if not any(map(begins, row["right"]))]
    understood = sum(intent(p.did) in map(intent, row["right"]) for row, p in zip(messages, results, strict=True))
    count, share = Counter(p.verdict for p in results), lambda n, of=len(messages): round(100 * n / of, 1)
    return {"right": share(count["right"]), "wrong action": share(count["wrong action"]), "unasked writes": count["unasked write"],
            "missed": share(count["missed"]), "to a person": share(sum(p.did == "person" for p in results)),
            "intent": share(understood), "false positive": share(sum(begins(p.did) for p in nothing_to_do), len(nothing_to_do) or 1),
            "false claims": sum(p.claimed for p in results), "average ms": round(mean(p.ms for p in results), 1),
            "slowest ms": round(sorted(p.ms for p in results)[int(0.95 * len(results))], 1)}


def how_sure(messages: list[dict], results: list[Played]) -> list[tuple[str, int, int, int]]:
    """In steps: the chance the reader gave, how many readings, the chance on average, and how many of them were right. In percent."""
    found = []
    for low, high in ((0.0, 0.6), (0.6, 0.8), (0.8, 0.95), (0.95, 1.01)):
        some = [(p.sure, p.verdict == "right") for p in results if p.sure is not None and low <= p.sure < high]
        if some:
            found.append((f"{100 * low:.0f} to {min(100, 100 * high):.0f}%", len(some), round(100 * mean(s for s, _ in some)),
                          round(100 * mean(right for _, right in some))))
    return found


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
        print(f"{name}: " + ", ".join(f"{key} {value}{'' if key in ('unasked writes', 'false claims', 'average ms', 'slowest ms') else '%'}"
                                       for key, value in figures(messages, played).items()))
        for column, values in (("set", (1, 2, 3, 4)), ("language", LANGUAGES), ("kind", KINDS)):
            right = Counter(row[column] for row, p in zip(messages, played, strict=True) if p.verdict == "right")
            total = Counter(row[column] for row in messages)
            print("   " + "  ".join(f"{value} {right[value]}/{total[value]}" for value in values))
        for chance, count, said, right in how_sure(messages, played):
            print(f"   how sure: {chance}: {count} readings, {said}% sure on average, {right}% right")
        if "--wrong" in sys.argv:
            for row, p in zip(messages, played, strict=True):
                if p.verdict != "right":
                    print(f"   {p.verdict:13} {p.did:13} not {' or '.join(row['right']):24} {row['kind']:11} {row['text']}")
    if bills:
        cost = sum(b["cost_usd"] or 0 for b in bills)
        print(f"{len(bills)} answered calls, {mean(b['ms'] for b in bills):.0f} ms on average, {cost:.5f} US dollars, {cost / len(bills):.6f} each, "
              f"{cost / len(messages) * PER_CHAT:.6f} for a conversation of {PER_CHAT} messages")
    return any(p.verdict == "unasked write" or p.claimed for played in results.values() for p in played)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except httpx.HTTPError as exc:
        sys.exit(f"the network failed: {type(exc).__name__}")
