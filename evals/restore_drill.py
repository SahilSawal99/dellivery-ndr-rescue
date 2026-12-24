"""
Lose the database, bring it back from a backup, and prove that nothing is lost, unlocked or done twice.

    TEST_DATABASE_URL=postgresql+psycopg://... python -m evals.restore_drill

The backup is made by app/backup.py, as every night. Needs an empty throwaway PostgreSQL database, and pg_dump
and pg_restore of the server's version. PG_TOOLS goes before their names, for example "docker exec -i my-postgres".
It makes a second database, "<name>_restored".
"""
import hashlib
import os
import sys
import tempfile
import time
from datetime import timedelta
from pathlib import Path

from sqlalchemy import make_url, select, text

from app import backup
from app.db import Base, Conversation, Database
from app.migrate import upgrade
from app.service import Service
from app.tms import RateLimiter, TmsClient
from app.vault import Vault, VaultError
from evals.fake_tms import FakeTms

KEY, SECRET = "a-secret-tms-key", "restore-drill-only"
LOCK = b"L" * 32
KEYS = "drill=" + "A" * 43 + "="


def contents(db: Database) -> dict[str, tuple[int, str]]:
    """For each table, how many rows it has and a checksum of all of them."""
    found = {}
    with db.session() as s:
        for table in Base.metadata.sorted_tables:
            rows = sorted(repr(tuple(row)) for row in s.execute(select(table)))
            found[table.name] = (len(rows), hashlib.sha256("\n".join(rows).encode()).hexdigest())
    return found


def main() -> int:
    url = make_url(os.environ["TEST_DATABASE_URL"])
    fake = FakeTms()
    tms = TmsClient("http://tms", KEY, transport=fake.transport, limiter=RateLimiter(10**6), sleep=lambda _: None)
    open_service = lambda db, keys=KEYS: Service(db, lambda _: tms, timedelta(hours=1), vault=Vault(db, keys, SECRET))
    db = Database(url.render_as_string(hide_password=False), create_tables=False)
    upgrade(db)
    service = open_service(db)
    chats = {name: service.start(fake.add(name), KEY, source="test")[0] for name in ("DONE", "LOST", "LATER", "STOPS", "QUIET")}
    when = "Monday evening" if time.localtime().tm_wday == 5 else "tomorrow evening"
    for name in ("DONE", "LOST", "LATER"):
        service.receive(chats[name], when)
    service.receive(chats["DONE"], "yes")
    fake.faults = ["lost"] * 20  # the TMS books it, but we never hear so
    service.receive(chats["LOST"], "yes")
    fake.faults = []

    before = contents(db)
    started = time.monotonic()
    with tempfile.TemporaryDirectory() as folder:  # the same command that makes the nightly backups
        file = backup.make(url.render_as_string(hide_password=False), Path(folder), LOCK)
        saved = file.read_bytes()
    with db.session() as s:
        noted = not backup.overdue(s, service._now())
    # What the backup will not know:
    service.receive(chats["LATER"], "yes")
    service.receive(chats["STOPS"], "STOP")

    again = url.set(database=f"{url.database}_restored")
    with db.engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.execute(text(f'drop database if exists "{again.database}" with (force)'))
        connection.execute(text(f'create database "{again.database}"'))
    backup.tool("pg_restore", "--no-owner", "--exit-on-error", url=again.render_as_string(hide_password=False), data=backup.unlock(saved, LOCK))
    seconds = time.monotonic() - started

    new = Database(again.render_as_string(hide_password=False), create_tables=False)
    after = contents(new)
    upgrade(new)  # as the server does when it starts
    restored = open_service(new)
    credential = lambda s: s.scalar(select(Conversation.credential_id).where(Conversation.id == chats["DONE"]))
    with new.session() as s:
        opened = restored.vault.open(credential(s)) == KEY
    try:
        with new.session() as s:
            Vault(new, "drill=" + "B" * 43 + "=", SECRET).open(credential(s))
        locked = False
    except VaultError:
        locked = True

    caught_up = restored.catch_up()
    restored.finish_pending_writes()
    with new.session() as s:
        for_desk = [name for name, chat in chats.items() if s.get(Conversation, chat).status == "needs_desk"]
    for name in ("LOST", "LATER", "DONE"):
        restored.receive(chats[name], "yes")  # the customer sees nothing happen, and says it again
    silent = restored.receive(chats["STOPS"], when) == []
    bookings = {name: len(fake.events(name, "REATTEMPT_SCHEDULED")) for name in chats}
    with new.session() as s:
        status = {name: s.get(Conversation, chat).status for name, chat in chats.items()}
    try:
        backup.unlock(saved, b"B" * 32)
        opens_for_all = True
    except backup.BackupError:
        opens_for_all = False
    ok = {
        "the backup file is encrypted: no name in it, and another key does not open it": not opens_for_all and b"Test Person" not in saved,
        "the server knows that a backup was made": noted,
        "every row of every table came back the same": after == before,
        "the TMS key opens with the right master key": opened,
        "and not with another one: a stolen backup does not give the keys away": locked,
        "a booking whose answer was lost is still one booking": bookings["LOST"] == 1,
        "a booking made after the backup is not made again": bookings["LATER"] == 1,
        "and a person is asked to look at it, and only at it": for_desk == ["LATER"],
        "a STOP said after the backup still holds": silent and status["STOPS"] == "opted_out",
        "nothing else was booked": bookings["DONE"] == 1 and bookings["QUIET"] == bookings["STOPS"] == 0,
    }
    rows = sum(n for n, _ in before.values())
    print(f"{rows} rows in {len(before)} tables, saved and restored in {seconds:.1f} s. The TMS then told us: {caught_up}")
    for name, passed in ok.items():
        print("PASS" if passed else "FAIL", name)
    if not all(ok.values()):
        print({t: (before[t][0], after[t][0]) for t in before if before[t] != after[t]}, bookings, status)
    return 0 if all(ok.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
