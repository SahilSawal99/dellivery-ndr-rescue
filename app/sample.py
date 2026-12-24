"""
The console's "Sample" view: two weeks of made-up customers, so that somebody who
looks at the demo sees how a working desk looks. evals/make_sample.py says how they
were made. The chats are the agent's own. The customers, and what became of the
parcels, are invented, and the console says so.

They are kept apart by their source, "demo": no reminder, no TMS call, no figure of
the pilot ever includes them, and nobody can change them. Only with SAMPLE_DATA,
which is on by itself for the public demo password.
"""
import hashlib
import json
import re
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import delete, insert, select

from . import dates
from .db import Conversation, Database, Event, Message, TmsWrite, utc
from .replies import day_name
from .service import BOOKED, ON_ITS_WAY, SAMPLE
from .vault import Vault

FILE = Path(__file__).with_name("sample.jsonl")
MONDAY = date(2026, 12, 7)  # the file's first day; it holds 14, so a weekday always stays the same weekday
DAYS = 14
STARTS = {"morning": 9, "afternoon": 12, "evening": 16}
OPEN_SINCE = (4, 11, 74, 19, 2, 26, 43)  # minutes since the last message of each case that is open "now". One is late on purpose
OPEN_FOR = timedelta(minutes=30)  # then their times move on
MOVED = re.compile(r"\{(-?\d+)(?::(\w+))?\}")
NOT_A_KEY = "sample data, not a TMS key"


def _until_told(n: int) -> timedelta:
    """Invented too: we ask the TMS every minute, and now and then it is down for a while."""
    return timedelta(seconds=40 + n * 37 % 120) if n % 19 else timedelta(minutes=34 + n % 23)


def _name(*parts: Any) -> str:
    return hashlib.sha256(":".join(map(str, ("sample", *parts))).encode()).hexdigest()[:32]


class Samples:
    def __init__(self, db: Database, vault: Vault) -> None:
        self._db, self._vault = db, vault

    def refresh(self) -> tuple[int, int]:
        """Bring the last 14 days up to this moment. Returns how many customers were written, and how many removed."""
        wanted = {row["id"]: row for row in self._wanted(dates.now())}
        with self._db.session() as s:
            there = {c.id: c for c in s.execute(select(
                Conversation.id, Conversation.outcome, Conversation.updated_at, Conversation.failed_at,
                Conversation.order["pincode"].as_string().label("pincode")).where(Conversation.source == SAMPLE))}
            new = [row for key, row in wanted.items() if key not in there or row["outcome"] != there[key].outcome
                   or row["updated_at"] - utc(there[key].updated_at) > OPEN_FOR
                   or there[key].failed_at is None or not there[key].pincode]  # written by a version that did not know this yet
            gone = [key for key in there if key not in wanted]
            self._delete(s, gone + [row["id"] for row in new if row["id"] in there])
            if new:
                self._write(s, new)
        return len(new), len(gone)

    def clear(self) -> None:
        with self._db.session() as s:
            self._delete(s, list(s.scalars(select(Conversation.id).where(Conversation.source == SAMPLE))))

    @staticmethod
    def _delete(s, ids: list[str]) -> None:
        if ids:
            for table in (Message, TmsWrite, Event):
                s.execute(delete(table).where(table.conversation_id.in_(ids)))
            s.execute(delete(Conversation).where(Conversation.id.in_(ids)))

    def _write(self, s, rows: list[dict[str, Any]]) -> None:
        key = self._vault.store(s, NOT_A_KEY)
        parts = {table: [part for row in rows for part in row.pop(table.__tablename__)] for table in (Message, Event, TmsWrite)}
        s.execute(insert(Conversation), [row | {"credential_id": key} for row in rows])
        for table, listed in parts.items():
            if listed:
                s.execute(insert(table), listed)

    # -- from the file to today ------------------------------------------------------------

    def _wanted(self, now: datetime) -> Iterator[dict[str, Any]]:
        today = now.date()
        days = {(day.toordinal() - MONDAY.toordinal()) % DAYS: day for day in (today - timedelta(days=n) for n in range(DAYS))}
        still_open = 0
        with FILE.open(encoding="utf-8") as lines:
            for case in map(json.loads, lines):
                day = days[case["day"]]
                start = datetime.combine(day, datetime.min.time(), dates.IST)
                if case["open"]:
                    if day != today:
                        continue
                    start = now - timedelta(minutes=case["last"] + OPEN_SINCE[still_open % len(OPEN_SINCE)])
                    still_open += 1
                elif start + timedelta(minutes=case["last"]) > now:
                    continue  # later today
                yield self._moved(case, day, start, now)

    @staticmethod
    def _moved(case: dict[str, Any], day: date, start: datetime, now: datetime) -> dict[str, Any]:
        at = lambda minutes: None if minutes is None else (start + timedelta(minutes=minutes)).astimezone(UTC)

        def put(found: re.Match) -> str:
            that_day = day + timedelta(days=int(found[1]))
            return day_name(that_day, found[2]) if found[2] else that_day.isoformat()
        text = lambda told: MOVED.sub(put, told)
        data = lambda told: json.loads(text(json.dumps(told, ensure_ascii=False)))

        c, key = case["c"], _name(case["n"], day)
        row = {name: at(value) if name.endswith("_at") or name == "desk_since" else value for name, value in c.items()}
        row |= {"id": key, "source": SAMPLE, "phone_hash": _name("phone"), "failed_at": row["created_at"] - _until_told(case["n"]),
                "state": data(c["state"]), "outcome_checked_at": None}
        of = {"conversation_id": key}
        events = [{**of, "awb": c["awb"], "type": kind, "at": at(when), "detail": text(detail)} for kind, when, detail in case["events"]]
        if row["outcome"] == BOOKED:
            booked = row["state"]["booked"]
            comes = datetime.combine(date.fromisoformat(booked["date"]), datetime.min.time(), dates.IST) + timedelta(hours=STARTS[booked["slot"]])
            arrives = comes + timedelta(minutes=30 + case["n"] * 37 % 180)
            for outcome, when in ((ON_ITS_WAY, comes), (case["fate"], arrives)):
                if when <= now:
                    row["outcome"], row["outcome_at"] = outcome, when.astimezone(UTC)
                    events.append({**of, "awb": c["awb"], "type": f"PARCEL_{outcome.upper()}", "at": row["outcome_at"], "detail": ""})
        row["messages"] = [{**of, "sender": sender, "at": at(when), "text": text(said)} for sender, when, said in case["messages"]]
        row["events"] = events
        row["tms_writes"] = [{**of, "awb": c["awb"], "action": action, "payload": data(payload), "status": "ok", "attempts": 1, "problem": "",
                              "idempotency_key": _name(key, n), "created_at": at(when)} for n, (action, when, payload) in enumerate(case["writes"])]
        return row
