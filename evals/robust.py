"""
Can anything a customer writes break the agent? Two checks that need no right answers, so they find what nobody thought of:

1. Every message we know, at each of 25 points of a conversation: no crash, no silence, no half-empty question, and nothing
   written to the TMS unless we had asked and they said yes.
2. Random conversations of nine messages, with a TMS that answers yes, no or nothing at all: what is written was in the question
   they had just answered, on a day we can come, only what the TMS confirmed is called done, and what the courier should know is
   in the note of the booking, or a person has it.

    python -m evals.robust [conversations]    # free: no AI model, no TMS. All of 1. and 6,000 of 2. take about three minutes

This says nothing about whether the agent understood: for that, see docs/ai-evaluation.md.
"""
import json
import os
import random
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime
from pathlib import Path

from app import agent, dates
from app.brands import STANDARD
from app.replies import LANGUAGES, say, when

NOW = datetime(2026, 12, 21, 10, 0, tzinfo=dates.IST)  # a Monday: we can come on the 21st, 22nd, 23rd and 24th
REASONS = ("CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "CUSTOMER_REFUSED", "COD_NOT_READY")
ADDRESS = {"line1": "Flat 8, Rose Villa, Baner Road", "landmark": "Orchid Hotel", "pincode": "411045"}
BOOKED = {"booked": {"date": "2026-12-22", "slot": "evening"}, "done": ["reattempt"]}
TUESDAY = {"day": "2026-12-22", "slot": "evening"}
PLACES = {
    "first answer": {"awaiting": "start"},
    "which day?": {"awaiting": "day"},
    "which day? one is left": {"awaiting": "day", "refused": ["2026-12-21", "2026-12-22", "2026-12-23"]},
    "which day? address saved": {"awaiting": "day", "saved_address": ADDRESS, "done": ["address"]},
    "what time?": {"awaiting": "slot", "day": "2026-12-22"},
    "is this day right?": {"awaiting": "confirm", **TUESDAY},
    "is this day right? the third time": {"awaiting": "confirm", "unclear": 2, **TUESDAY},
    "is this address right?": {"awaiting": "confirm", "address": ADDRESS},
    "are both right?": {"awaiting": "confirm", "address": ADDRESS, **TUESDAY},
    "pay online?": {"awaiting": "confirm", "prepaid": True},
    "send it back?": {"awaiting": "confirm", "rto": True},
    "what is wrong with the day?": {"awaiting": "what", **TUESDAY},
    "what is wrong with the address?": {"awaiting": "what", "address": ADDRESS},
    "which address?": {"awaiting": "address", "asked_address": True},
    "which street?": {"awaiting": "line1", "address": {"pincode": "411045"}},
    "which flat?": {"awaiting": "unit", "address": ADDRESS},
    "which landmark?": {"awaiting": "landmark", "address": {"line1": "Flat 8, Rose Villa", "pincode": "411045"}},
    "which pincode?": {"awaiting": "pincode", "address": {"line1": "Flat 8, Rose Villa", "landmark": "SBI"}},
    "an address we can reach?": {"awaiting": "other_address", "asked_address": True},
    "stop writing?": {"awaiting": "stop"},
    "booked": {"awaiting": None, **BOOKED},
    "booked, change it?": {"awaiting": "change", **BOOKED},
    "booked, is the new day right?": {"awaiting": "confirm", "day": "2026-12-24", "slot": "morning", **BOOKED},
    "with a person": {"awaiting": None, "with_desk": True},
    "on its way back": {"awaiting": None, "done": ["rto"]},
}
STREET = "B-12, Palm Grove"  # what the TMS has
SHORT = ("yes|no|haan|nahi|ok|haan ji|yes please|ஆமா|हाँ|नहीं|இல்ல|YES|sahi hai|theek hai|tomorrow evening|kal shaam|Thursday|morning|"
         "Flat 8, Rose Villa, Baner Road, near Orchid Hotel, 411045|pay online|cancel it|24|5 baje|the last one|no, Thursday|change it|"
         "leave it|STOP please|kal|parso|evening|near SBI|411021|flat 18, not 8").split("|")


def known_messages() -> list[str]:
    """Every customer message in our evaluations and in the tables of the tests."""
    here, found = Path(__file__).parent, {}
    for path in sorted(here.glob("*.jsonl")):
        for row in map(json.loads, filter(None, path.read_text(encoding="utf-8").splitlines())):
            for key in ("text", "says", "turns", "customer_turns"):
                said = row.get(key) or []
                found.update(dict.fromkeys([said] if isinstance(said, str) else [text for text in said if isinstance(text, str)]))
    for path in sorted((here.parent / "tests").glob("*.txt")):
        lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line and line[0] not in "#["]
        found.update(dict.fromkeys(line.rsplit(" | ", 1)[-1].strip() for line in lines))
    return [text for text in found if text]


def order(reason: str) -> agent.Order:
    return agent.Order("Plum", "Kurta", 399, reason, "", "Pune", STREET, "Asha Rao")


def unfit(step: agent.Step, state: dict) -> str:
    """What is wrong with this answer, if anything."""
    said = " ".join(step.replies)
    if not said and not step.writes:
        return "silent"
    if any(sign in said for sign in ("None", "{", "}", "  ", ": .")):
        return "a half-empty text"
    if state["awaiting"] == "confirm" and not step.writes and not (state["day"] or state["address"] or state["prepaid"] or state["rto"]):
        return "a question about nothing"
    if step.status == agent.NEEDS_DESK and state["awaiting"]:
        return "with a person, and our question is still open"  # an "ok" to that person would be a yes to it
    return ""


def at(place: str, text: str, reason: str = REASONS[0]) -> str:
    """What goes wrong when they write this here, if anything."""
    state = agent.new_state() | json.loads(json.dumps(PLACES[place]))
    try:
        step, lang = agent.handle(order(reason), state, text, "en", lambda pincode: True)
        agent.suggestions(order(reason), state, step.status, lang, STANDARD)
    except Exception as error:  # every crash counts, whatever it is
        return f"crash: {error!r}"
    if step.writes and step.writes[0][0] != "opt_out" and PLACES[place]["awaiting"] != "confirm":
        return f"written without a question: {step.writes}"
    return unfit(step, state)


def was_asked(action: str, payload: dict, question: str) -> bool:
    """Is what we write now what our last message said?"""
    if action == "address":
        key = "part_same_street_only" if payload["landmark"] == agent.NONE else "part_same_street"  # their street is not shown: who reads it?
        ours = payload["line1"] == STREET and any(say(key, lang, **payload) in question for lang in LANGUAGES)
        return payload["pincode"] in question and (payload["line1"] in question or ours)
    if action == "reattempt":
        return any(when(date.fromisoformat(payload["date"]), payload["slot"], lang) in question for lang in LANGUAGES)
    return any(say(f"part_{action}", lang, amount=399) in question for lang in LANGUAGES)


def never_told(state: dict, note: str) -> list[str]:
    """Wishes that stand in no booking, while no person has the case and nothing is left to confirm: the courier never hears of them."""
    goes_on = agent._pending(state) or state["awaiting"] not in (None, "change")
    if not state["booked"] or state.get("with_desk") or goes_on:
        return []
    return [wish for wish in agent.wishes_in(state) if wish not in note and wish != agent.NEEDS_NO_CALL]


def can_come(payload: dict) -> bool:
    day = date.fromisoformat(payload["date"])
    return day in dates.bookable_days() and payload["slot"] in dates.open_slots(day)


def conversation(seed: int, messages: list[str]) -> tuple[int, list[str]]:
    """Nine random messages, most of them short answers. How often something was written, and what went wrong."""
    r = random.Random(seed)
    about, state, lang = order(r.choice(REASONS)), agent.new_state() | {"awaiting": "start"}, "en"
    question, note, log, faults, written = agent.opening(about, None, None), "", [], [], 0
    for _ in range(9):
        log.append(text := r.choice(SHORT) if r.random() < 0.6 else r.choice(messages))
        state = json.loads(json.dumps(state))  # as the database keeps it
        waited_for = state["awaiting"]
        try:
            step, lang = agent.handle(about, state, text, lang, lambda pincode: not pincode.endswith("9"))
            writes = [write for write in step.writes if write[0] != "opt_out"]
            written += bool(writes)
            if writes and waited_for != "confirm":
                faults.append(f"written without a question: {writes} after {log[-3:]}")
            faults += [f"not in the question: {write} after {log[-3:]}" for write in writes if not was_asked(*write, question)]
            faults += [f"we cannot come then: {what} after {log[-3:]}" for action, what in writes if action == "reattempt" and not can_come(what)]
            if step.writes:
                results = []
                for action, payload in step.writes:
                    answer = {"payment_link": "https://pay.example/1"} if r.random() < 0.9 else {}
                    results.append(agent.WriteResult(action, r.choices(["ok", "rejected", "unknown"], [8, 1, 1])[0], payload, answer))
                    if results[-1].outcome != "ok":
                        break
                step = agent.finish(about, state, lang, results)
                last, said = results[-1], " ".join(step.replies)
                note = next((r.payload["note"] for r in results if (r.action, r.outcome) == ("reattempt", "ok")), note)
                if last.outcome != "ok" and last.action != "opt_out" and any(agent.done(about, last, x, STANDARD) in said for x in LANGUAGES):
                    faults.append(f"called done, and the TMS did not confirm it: {last} after {log[-3:]}")
            if wrong := unfit(step, state):
                faults.append(f"{wrong}: {step.replies} after {log[-3:]}")
            if step.status != agent.OPTED_OUT and (wishes := never_told(state, note)):
                faults.append(f"the courier never hears it: {wishes} after {log[-4:]}")
            question = " ".join(step.replies)
            if step.status == agent.OPTED_OUT:
                break
        except Exception as error:
            return written, [*faults, f"crash: {error!r} after {log[-4:]}"]
    return written, faults


# -- the whole check, on several processes ----------------------------------------

def _everywhere(texts: list[str]) -> list[str]:
    dates.now = lambda: NOW
    both = ("first answer", "which day?", "is this day right?")  # who has to send an address is asked for it first
    asked = [(place, reason) for place in PLACES for reason in (REASONS[:2] if place in both else REASONS[:1])]
    return [f"{place} {text!r}: {wrong}" if (wrong := at(place, text, reason)) else "" for text in texts for place, reason in asked]


def _conversations(seeds: range) -> list[tuple[int, list[str]]]:
    dates.now = lambda: NOW
    messages = known_messages()
    return [conversation(seed, messages) for seed in seeds]


def main() -> None:
    started, messages = time.time(), known_messages()
    conversations = int(sys.argv[1]) if len(sys.argv) > 1 else 6000
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 2)) as pool:
        answers = [wrong for part in pool.map(_everywhere, [messages[i::40] for i in range(40)]) for wrong in part]
        talks = [talk for part in pool.map(_conversations, [range(i, conversations, 24) for i in range(24)]) for talk in part]
    faults = [*filter(None, answers), *(fault for _, found in talks for fault in found)]
    print(f"{len(messages)} messages at {len(PLACES)} points of a conversation: {len(answers)} answers, {sum(map(bool, answers))} faults")
    print(f"{len(talks)} random conversations, {sum(n for n, _ in talks)} times something was written: {sum(len(f) for _, f in talks)} faults")
    print(f"{time.time() - started:.0f} s", dict(Counter(fault.split(":")[0].split("'")[0] for fault in faults).most_common(8)))
    print("\n".join(fault[:300] for fault in faults[:25]))
    sys.exit(bool(faults))


if __name__ == "__main__":
    main()
