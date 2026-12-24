"""
One encrypted backup of the database, checked before it counts:

    python -m app.backup                 # every night, on a machine that is not the server
    python -m app.backup open FILE > ndr.dump

Needs pg_dump and pg_restore of the server's version, and in the environment DATABASE_URL, BACKUP_KEY
(openssl rand -base64 32), BACKUP_DIR, and if wanted BACKUP_KEEP_DAYS and ALERT_URL. See docs/operations.md.

A backup is read back from the disk, opened, and its list of tables read, before it gets its name. Only then
are old ones deleted, so a night that goes wrong never costs us a good backup. It ends with an error, and tells
the team's chat, if anything fails. The server warns too when no backup was made for a while: see `overdue`.
"""
import base64
import os
import re
import shlex
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import func, make_url, select

from .db import AuditLog, Base, Database, utc
from .monitor import to_chat

KIND, NONCE = b"ndr-backup-1", 12  # KIND begins the file, and is sealed in
NAME = re.compile(r"ndr-(\d{4}-\d\d-\d\dT\d{6})Z\.backup")
MADE = "BACKUP_MADE"
LATEST = timedelta(hours=36)  # one night may be late


class BackupError(Exception):
    pass


def key_from(text: str) -> bytes:
    try:
        key = base64.b64decode(text.strip(), validate=True)
    except ValueError:
        key = b""
    if len(key) != 32:
        raise BackupError("BACKUP_KEY must be 32 bytes in base64. Make one with: openssl rand -base64 32")
    return key


def lock(data: bytes, key: bytes) -> bytes:
    nonce = os.urandom(NONCE)
    return KIND + nonce + AESGCM(key).encrypt(nonce, data, KIND)


def unlock(data: bytes, key: bytes) -> bytes:
    if not data.startswith(KIND):
        raise BackupError("this is not one of our backups")
    data = data[len(KIND):]
    try:
        return AESGCM(key).decrypt(data[:NONCE], data[NONCE:], KIND)
    except (InvalidTag, ValueError):
        raise BackupError("the backup does not open: another key, or the file is damaged") from None


def tool(name: str, *options: str, url: str = "", data: bytes | None = None) -> bytes:
    """pg_dump or pg_restore. The password goes through the environment, because everybody on a machine can read a command's words."""
    env = dict(os.environ)
    if url:
        where = make_url(url).set(drivername="postgresql")
        env["PGPASSWORD"] = str(where.password or "")
        options = (*options, "--dbname", where._replace(password=None).render_as_string(hide_password=False))
    try:
        words = [*shlex.split(os.getenv("PG_TOOLS", "")), name, *options]
        done = subprocess.run(words, input=data, capture_output=True, env=env)  # noqa: S603 (our own words, and no shell)
    except OSError:
        raise BackupError(f"{name} is not installed here") from None
    if done.returncode:
        raise BackupError(f"{name} failed: {done.stderr.decode(errors='replace').strip()[-300:]}")
    return done.stdout


def make(url: str, folder: Path, key: bytes, keep_days: int = 30, now: datetime | None = None) -> Path:
    if keep_days < 1:
        raise BackupError("BACKUP_KEEP_DAYS must be at least 1")
    now = now or datetime.now(UTC)
    if not make_url(url).drivername.startswith("postgres"):
        raise BackupError("DATABASE_URL must be a PostgreSQL database")
    dump = tool("pg_dump", "--format=custom", "--no-owner", url=url)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    unfinished, path = folder / "unfinished", folder / f"ndr-{now:%Y-%m-%dT%H%M%S}Z.backup"
    unfinished.unlink(missing_ok=True)
    with open(os.open(unfinished, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
        file.write(lock(dump, key))
        file.flush()
        os.fsync(file.fileno())
    check(unlock(unfinished.read_bytes(), key))
    unfinished.rename(path)
    db = Database(url.replace(make_url(url).drivername, "postgresql+psycopg", 1), create_tables=False)
    with db.session() as s:
        s.add(AuditLog(at=datetime.now(UTC), who="backup", action=MADE, target=path.name,
                       detail=f"{path.stat().st_size} bytes, opened and read again"))
    db.engine.dispose()
    oldest = f"{now - timedelta(days=keep_days):%Y-%m-%dT%H%M%S}"
    for old in folder.iterdir():
        if (found := NAME.fullmatch(old.name)) and found[1] < oldest:
            old.unlink()
    return path


def check(dump: bytes) -> None:
    """Every table must be in it, with its data."""
    listed = tool("pg_restore", "--list", data=dump).decode()
    if missing := [name for name in Base.metadata.tables if not re.search(rf"TABLE DATA \S+ {name} ", listed)]:
        raise BackupError(f"the backup lacks tables: {', '.join(missing)}")


def overdue(s, now: datetime) -> bool:
    """Whether the newest checked backup is too old, or there was never one."""
    newest = s.scalar(select(func.max(AuditLog.at)).where(AuditLog.action == MADE))
    return newest is None or utc(newest) < now - LATEST


def main(args: list[str]) -> int:
    try:
        key = key_from(os.getenv("BACKUP_KEY", ""))
        if args[:1] == ["open"] and len(args) == 2:
            sys.stdout.buffer.write(unlock(Path(args[1]).read_bytes(), key))
            return 0
        if args:
            raise BackupError("use it as: python -m app.backup   or   python -m app.backup open FILE")
        if not os.getenv("DATABASE_URL") or not os.getenv("BACKUP_DIR"):
            raise BackupError("DATABASE_URL and BACKUP_DIR must be set")
        path = make(os.environ["DATABASE_URL"], Path(os.environ["BACKUP_DIR"]), key, int(os.getenv("BACKUP_KEEP_DAYS") or 30))
    except Exception as exc:  # also a full disk or a lost database: no night may fail in silence
        why = str(exc) if isinstance(exc, BackupError) else type(exc).__name__
        print(f"NO BACKUP: {why}", file=sys.stderr)
        if os.getenv("ALERT_URL") and args[:1] != ["open"]:
            to_chat(os.environ["ALERT_URL"])("The backup of the database failed. The log of the machine that makes it says why.")
        return 1
    print(f"{path.name}: {path.stat().st_size} bytes, encrypted, opened and read again")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
