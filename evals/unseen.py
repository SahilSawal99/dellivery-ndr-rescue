"""
What the app understands without any AI model, on messages it has never seen. Free, no key, two seconds.

    python -m evals.unseen           # add --wrong to list the mistakes

1. evals/unseen.jsonl: 400 messages worded to be hard. How many do the rules get right alone, and how many
   with our own small reader (app/own_reader.py)? The second 200 (M001...) were new on 24 December. At first sight
   the version of the day before got 151 of them right, and the reader with 5,943 more examples 158. Their mistakes
   showed that rules are too sure of themselves. A sure reader may now question them (agent.doubtful), which brought
   both halves to 174. So neither half is blind any more, and for a new score new messages are needed.
2. evals/brand_questions.txt: 400 questions about ten typical shop rules, such as size exchange or a bill.
   evals/brand_rules.json is what somebody else wrote as "words to look for". How often is the right rule found?

Claude agents wrote all of it on 23 and 24 December 2026. None saw the code, the examples the reader learned from, or
each other's work, and none of it was copied into the examples. But one kind of model wrote the examples and the
test, so real customers will be harder than this.
"""
import json
import sys
from collections import Counter
from pathlib import Path

from app import knowledge, own_reader
from app.agent import FROM_AI, doubtful
from app.brands import Answer
from app.leave_with import NOBODY_ELSE
from app.replies import LANGUAGES
from app.understand import understand

HERE = Path(__file__).parent


def by_rules(text: str) -> str:
    """What the rules take a message for, in the words of the readers. "unclear" when they do not know its words."""
    u = understand(text)
    if u.puzzling:
        return "unclear"
    if u.stop:
        return "stop_messages"
    if u.complains or (u.damaged and not u.rto) or u.leave_with not in ("", NOBODY_ELSE):
        # The readers' word for a rude courier or a torn parcel, and for "leave it with the guard" (the agent notes that and asks for the day).
        return "person"
    for meaning, name in FROM_AI.items():
        if meaning not in ("deliver", "refuses") and getattr(u, name):
            return meaning
    return "deliver" if u.day or u.slot or u.any_time or u.keeps_order or u.yes else "refuses" if u.no else "unclear"


def messages() -> list[dict]:
    """Each message with its right meaning, what the rules make of it, and what our reader adds."""
    rows = [json.loads(line) for line in (HERE / "unseen.jsonl").read_text(encoding="utf-8").splitlines()]
    for row in rows:
        u = understand(row["text"])
        reading = own_reader.read(row["text"]) if u.puzzling or doubtful(row["text"], u) else None
        row.update(rules=by_rules(row["text"]), read=reading.intent if reading else None)
        row["both"] = row["read"] or row["rules"]
    return rows


def questions() -> list[dict]:
    """Each question that the rules do not take for a request, with the brand's rule that was found for it."""
    wanted = {topic: tuple(line for line in lines if understand(line).for_the_brand)  # the Brands page refuses the others
              for topic, lines in json.loads((HERE / "brand_rules.json").read_text(encoding="utf-8")).items()}
    answers = [Answer(lines, {"en": topic}) for topic, lines in wanted.items()]
    rows = [dict(zip(("topic", "language", "text"), line.split("|"), strict=True))
            for line in (HERE / "brand_questions.txt").read_text(encoding="utf-8").splitlines()]
    rows += [{"topic": None, "language": row["language"], "text": row["text"]} for row in messages()]  # no rule fits these
    rows = [row for row in rows if understand(row["text"]).for_the_brand]
    for row in rows:
        found = knowledge.find(row["text"], answers)
        row["found"] = found.says["en"] if found else None
    return rows


def main() -> None:
    rows = messages()
    for name, key in (("rules alone", "rules"), ("with our own reader", "both")):
        right, total = Counter(row["language"] for row in rows if row[key] == row["intent"]), Counter(row["language"] for row in rows)
        print(f"{name}: {right.total()}/{total.total()}  " + "  ".join(f"{lang} {right[lang]}/{total[lang]}" for lang in LANGUAGES))
    read = [row for row in rows if row["read"]]
    print(f"our reader spoke {len(read)} times and was wrong {sum(row['read'] != row['intent'] for row in read)} times")

    asked = questions()
    about, others = [row for row in asked if row["topic"]], [row for row in asked if not row["topic"]]
    right, none = sum(row["found"] == row["topic"] for row in about), sum(not row["found"] for row in about)
    print(f"brand questions: right rule {right}/{len(about)}, wrong rule {len(about) - right - none}, none found {none}")
    print(f"other messages that got a brand's rule by mistake: {sum(bool(row['found']) for row in others)}/{len(others)}")
    if "--wrong" in sys.argv:
        for row in rows:
            if row["both"] != row["intent"]:
                print(f"  {row['intent']:13} taken for {row['both']:13} {row['text']}")
        for row in asked:
            if row["found"] != row["topic"]:
                print(f"  {row['topic'] or 'no rule':13} found {row['found'] or 'nothing':13} {row['text']}")


if __name__ == "__main__":
    main()
