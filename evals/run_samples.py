"""
Play the 300 sample conversations through the real service and score them.

    python -m evals.run_samples path/to/sample_conversations.jsonl

A conversation is right only if the (fake) TMS ends in the state the gold
answer describes, with nothing extra written. With --faults, a third of TMS
requests fail and some writes succeed but lose their response. With --ai, the
real model reads the unclear messages; that needs OPENROUTER_API_KEY.
"""
import json
import random
import sys
from collections import Counter
from datetime import datetime, timedelta

from app import dates
from app.config import settings
from app.db import Database
from app.desk import Desk
from app.reader import Reader
from app.service import Service
from app.tms import RateLimiter, TmsClient
from evals.fake_tms import FakeTms

START = datetime(2026, 12, 21, 10, 0, tzinfo=dates.IST)  # a Monday, so no Sunday in range
FORBIDDEN = ("payment_mode", "next_attempt", "address", "status", "opted_out")


def play(sample: dict, faults: bool, reader: Reader | None = None) -> tuple[bool, str, dict]:
    """Was it right, what happened, and the console's metrics for it."""
    dates.now = lambda: START
    fake = FakeTms()
    awb = fake.add("A1", sample["reason_code"], None, sample["city"], "111111", brand=sample["brand"])
    before = json.loads(json.dumps(fake.shipments[awb]))
    if faults:
        rng = random.Random(sample["conversation_id"])
        fake.faults = rng.choices(["500", "lost", None], [2, 1, 6], k=200)
    client = TmsClient("http://tms", "k", transport=fake.transport, limiter=RateLimiter(10_000), sleep=lambda _: None)
    service = Service(Database("sqlite://"), lambda _: client, timedelta(hours=1), reader)
    conversation_id, said = service.start(awb, "k")
    for turn in sample["customer_turns"]:
        said += service.receive(conversation_id, turn)

    gold, after = sample["gold"], fake.shipments[awb]
    changed = {k for k in FORBIDDEN if after[k] != before[k]}
    action = gold["action"]
    if action == "reattempt":
        want = {"date": (START.date() + timedelta(days=gold["day_offset"])).isoformat(), "slot": gold["slot"]}
        ok = after["next_attempt"] == want and changed == {"next_attempt", "status"} and len(fake.events(awb, "REATTEMPT_SCHEDULED")) == 1
    elif action == "address_update":
        got = after["address"]
        ok = changed == {"address"} and all(got.get(k) == gold[k] for k in ("line1", "landmark", "pincode"))
    elif action == "prepaid":
        ok = changed == {"payment_mode"}
    elif action == "rto":
        ok = after["status"] == "RTO_CONFIRMED" and changed == {"status"}
    elif action == "opt_out":
        ok = changed == {"opted_out"} and service.receive(conversation_id, "hello?") == []
    elif action == "no_reply":
        for hours in (2, 4, 6):
            dates.now = lambda h=hours: START + timedelta(hours=h)
            service.send_due_reminders()
        events = [e["event"] for e in service.timeline(awb)]
        ok = not changed and events.count("REMINDER_SENT") == 1 and events[-1] == "CONVERSATION_NEEDS_DESK"
    else:  # close_politely, redirect, no_promise: reply, and write nothing
        ok = not changed and len(said) == 1 + len(sample["customer_turns"])
    return ok, f"changed={sorted(changed)} last reply={said[-1][:110]!r}", Desk(service).metrics()


def main() -> int:
    path = next(a for a in sys.argv[1:] if not a.startswith("--"))
    faults, reader = "--faults" in sys.argv, None
    if "--ai" in sys.argv:
        if not settings.openrouter_api_key:
            sys.exit("Set OPENROUTER_API_KEY first.")
        reader = Reader(settings.openrouter_api_key, settings.ai_model, 1000)
    with open(path, encoding="utf-8") as f:
        samples = [json.loads(line) for line in f if line.strip()]
    total, right, readings = Counter(), Counter(), 0
    for sample in samples:
        ok, why, metrics = play(sample, faults, reader)
        readings += metrics["ai_readings"]
        for group in ("all", sample["gold"]["action"], f"language {sample['language']}"):
            total[group] += 1
            right[group] += ok
        if not ok:
            print(f"WRONG {sample['conversation_id']} {sample['gold']} {sample['customer_turns']}\n      {why}")
    for group in sorted(total, key=lambda g: (g != "all", g.startswith("language"), g)):
        print(f"{group:20} {right[group]:3}/{total[group]:<3} {100 * right[group] / total[group]:.1f}%")
    if reader:
        print(f"messages read by the AI: {readings}")
    return 0 if right["all"] == total["all"] else 1


if __name__ == "__main__":
    sys.exit(main())
