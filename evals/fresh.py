"""
240 conversations by independent testers: three AI agents (Claude), who wrote them before seeing any of our code.

    python -m evals.fresh [--faults]    # free: no AI model, a pretend TMS

At first sight, before anything was fixed:
    batch 1 (EN01...)    69 of 80 right; 57 if the customer says yes only once
    batch 2 (EN201...)   59 of 80 right, saying yes only once. Written after batch 1 was fixed. Eight of the 21 misses
                         are an unusual yes ("lock it in"): the agent asks once more, and writes nothing until it is clear.
    batch 3 (EN301...)   74 of 80 right, saying yes only once. Written after batch 2 was fixed.

Each miss was then looked at and its cause fixed, so what this prints now is a check that they stay
fixed, not a score. For a new score, new conversations are needed.

Right means: at the end the TMS record is exactly as in "gold", and nothing else in it was touched.
"""
import json
import random
import re
import sys
import unicodedata
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from app import dates
from app.db import Conversation, Database
from app.service import Service
from app.tms import RateLimiter, TmsClient, TmsUnavailable
from evals.fake_tms import FakeTms

FILE = Path(__file__).with_name("fresh.jsonl")
FIELDS = ("payment_mode", "next_attempt", "address", "status", "opted_out")
# A landmark is the same with or without these.
AROUND = ("near", "opposite", "opp", "behind", "beside", "next to", "above", "the", "landmark",
          "ke paas", "ke pass", "ke samne", "ke saamne", "ke peeche",
          "ke piche", "के पास", "के सामने", "के पीछे", "அருகில்", "பக்கத்துல", "பக்கத்தில்", "எதிரில்", "எதிரே", "pakkathula", "kitta")


def rows(file: Path = FILE) -> list[dict]:
    return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]


def _plain(text: str | None, without: tuple[str, ...] = ()) -> str:
    """Lower case, no punctuation, single spaces."""
    text = unicodedata.normalize("NFC", text or "").lower()
    text = " ".join("".join(" " if unicodedata.category(ch)[0] in "PSZC" else ch for ch in text).split())
    for words in without:
        text = re.sub(rf"(?<!\S){re.escape(_plain(words))}(?!\S)", " ", text)
    return " ".join(text.split())


def _address_is(got: dict, want: dict) -> bool:
    return (got.get("pincode") == want["pincode"] and _plain(got.get("line1")) in map(_plain, want["line1"])
            and _plain(got.get("landmark"), AROUND) in [_plain(v, AROUND) for v in want["landmark"]])


def play(row: dict, faults: bool = False) -> list[str]:
    """Hold the conversation, and return what is wrong at the end of it."""
    real_now, start = dates.now, datetime.fromisoformat(row["now"]).astimezone(dates.IST)
    dates.now = lambda: start
    try:
        return _play(row, faults)
    finally:
        dates.now = real_now


def _play(row: dict, faults: bool) -> list[str]:
    fake = FakeTms()
    fake.unserviceable |= set(row.get("unserviceable", []))
    awb = fake.add("A1", row["reason_code"], None, row["city"], "111111", brand=row["brand"])
    before = json.loads(json.dumps(fake.shipments[awb]))
    if faults:
        fake.faults = random.Random(row["conversation_id"]).choices(["500", "lost", None], [2, 1, 6], k=200)
    tms = TmsClient("http://tms", "k", transport=fake.transport, limiter=RateLimiter(10_000), sleep=lambda _: None)
    db = Database("sqlite://")
    service = Service(db, lambda _: tms, timedelta(hours=1), None)
    try:
        chat, _ = service.start(awb, "k")
    except TmsUnavailable:  # seven faults in a row. The background job then tries again
        chat, _ = service.start(awb, "k")
    replies = [service.receive(chat, turn) for turn in row["customer_turns"]]
    with db.session() as s:
        status = s.get(Conversation, chat).status

    after, gold = fake.shipments[awb], row["gold"]
    want = {**gold["tms"], **({"status": "REATTEMPT_SCHEDULED"} if "next_attempt" in gold["tms"] else {})}
    wrong = [f"{k} is {after[k]}" for k in FIELDS
             if not (_address_is(after[k], want[k]) if k == "address" and k in want else after[k] == want.get(k, before[k]))]
    if len(fake.events(awb, "REATTEMPT_SCHEDULED")) > gold.get("max_bookings", 1):
        wrong.append("booked twice")
    if want.get("opted_out") and service.receive(chat, "hello?"):
        wrong.append("answered after STOP")
    if gold.get("needs_desk") and status != "needs_desk":
        wrong.append(f"not passed to the desk, but {status}")
    if not want and not all(replies):
        wrong.append("a message got no answer")
    return wrong


def main(file: Path = FILE) -> None:
    faults, right, total = "--faults" in sys.argv, Counter(), Counter()
    for row in rows(file):
        wrong = play(row, faults)
        for group in ("all", row["language"], row["category"]):
            total[group] += 1
            right[group] += not wrong
        if wrong:
            print("WRONG", row["conversation_id"], row["customer_turns"], *wrong, sep="\n    ")
    for group, n in total.items():
        print(f"{group:<20} {right[group]}/{n}")


if __name__ == "__main__":
    main()
