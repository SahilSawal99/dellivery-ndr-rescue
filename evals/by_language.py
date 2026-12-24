"""
Each language measured by itself, with a floor under every figure. CI runs it, so a change that helps
English and hurts Tamil is stopped. Free, no key, about 15 seconds.

    python -m evals.by_language     # exit code 1 if anything is below its floor

    conversations   evals/fresh.jsonl: the whole chat, right only if the TMS record is right at the end
    hard messages   evals/unseen.jsonl: one message, worded to be hard. Is the meaning right?
    next step       evals/unclear.jsonl: one message in the middle of a chat. Does the agent do the right thing?
    wrong guesses   how often our own reader said something and was wrong, in both of those files
    unasked writes  a second booking in a chat, or a TMS change after one unclear message that is no yes. Never one, in any language

The floors are at most one below what we measured on 24 December 2026. They keep things from getting worse. They say
nothing about how good is good enough: these messages are harder than usual and were written by AI agents.
"""
import sys
from collections import defaultdict

from app import dates, own_reader
from app.replies import LANGUAGES
from app.understand import understand
from evals import fresh, unclear, unseen

FLOORS = {"conversations": {"en": 59, "hinglish": 59, "hi": 59, "ta": 58}, "hard messages": {"en": 83, "hinglish": 90, "hi": 85, "ta": 87},
          "next step": {"en": 17, "hinglish": 23, "hi": 22, "ta": 21}}
MOST_WRONG_GUESSES = 0.12  # of the times it spoke


def measure() -> dict[str, dict[str, tuple[int, int]]]:
    found: dict = defaultdict(lambda: defaultdict(lambda: (0, 0)))

    def note(what: str, language: str, ok: bool) -> None:
        right, total = found[what][language]
        found[what][language] = right + ok, total + 1

    for row in fresh.rows():
        wrong = fresh.play(row)
        note("conversations", row["language"], not wrong)
        note("unasked writes", row["language"], "booked twice" in wrong)
    for row in unseen.messages():
        note("hard messages", row["language"], row["both"] == row["intent"])
        if row["read"]:
            note("wrong guesses", row["language"], row["read"] != row["intent"])
    real_now, dates.now = dates.now, lambda: unclear.NOW
    try:
        for row in unclear.rows():
            ok, did, _ = unclear.answer(row)
            note("next step", row["language"], ok)
            note("unasked writes", row["language"], did.startswith("wrote") and not ok)  # "haan mere ko chalega" is a yes to our question
            if understand(row["text"]).puzzling and own_reader.read(row["text"]):
                note("wrong guesses", row["language"], not ok)
    finally:
        dates.now = real_now
    return found


def main() -> None:
    found, bad = measure(), []
    print(f"{'':16}" + "".join(f"{language:>14}" for language in LANGUAGES))
    for what, by_language in found.items():
        print(f"{what:16}" + "".join(f"{f'{by_language[lang][0]} of {by_language[lang][1]}':>14}" for lang in LANGUAGES))
        for language in LANGUAGES:
            count, total = by_language[language]
            if what in FLOORS and count < FLOORS[what][language]:
                bad.append(f"{language}: {what} {count}, at least {FLOORS[what][language]} needed")
            if (what == "unasked writes" and count) or (what == "wrong guesses" and count > MOST_WRONG_GUESSES * total):
                bad.append(f"{language}: {what} {count} of {total}")
    print("\n".join(["BELOW THE FLOOR", *bad]) if bad else "Every language is at or above its floor.")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
