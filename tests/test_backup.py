"""The nightly backup, without PostgreSQL's tools. With them, and with a restore: python -m evals.restore_drill."""
import base64
from datetime import UTC, datetime, timedelta

import pytest

from app import backup
from app.backup import BackupError
from app.db import AuditLog, Base, Database
from app.desk import Desk
from tests.test_conversations import Chat

KEY, NOW = b"k" * 32, datetime(2026, 12, 24, 20, 0, tzinfo=UTC)
URL = "postgresql://ndr:the-password@db.example/ndr?sslmode=require"
ALL_TABLES = "\n".join(f"1; 0 1 TABLE DATA public {name} ndr" for name in Base.metadata.tables)


@pytest.fixture
def pretend(tmp_path, monkeypatch):
    """pg_dump and pg_restore, and a database that the backup is noted in."""
    db = Database(f"sqlite:///{tmp_path}/noted.db")
    said = {"pg_dump": b"every customer", "pg_restore": ALL_TABLES.encode()}
    monkeypatch.setattr(backup, "tool", lambda name, *options, url="", data=None: said[name])
    monkeypatch.setattr(backup, "Database", lambda url, create_tables: db)
    return said, db, tmp_path / "backups"


def test_a_backup_is_encrypted_private_and_noted(pretend):
    _, db, folder = pretend
    path = backup.make(URL, folder, KEY, now=NOW)
    assert path.name == "ndr-2026-12-24T200000Z.backup" and path.stat().st_mode & 0o77 == 0
    assert b"customer" not in path.read_bytes() and backup.unlock(path.read_bytes(), KEY) == b"every customer"
    with db.session() as s:
        assert [(row.who, row.action, row.target) for row in s.query(AuditLog)] == [("backup", "BACKUP_MADE", path.name)]


@pytest.mark.parametrize("spoil", [lambda d: d[:-1] + bytes([d[-1] ^ 1]), lambda d: d[:20], lambda d: b"x" + d, lambda d: b""])
def test_a_damaged_file_does_not_open(spoil):
    with pytest.raises(BackupError):
        backup.unlock(spoil(backup.lock(b"every customer", KEY)), KEY)


def test_another_key_does_not_open_it():
    with pytest.raises(BackupError, match="another key"):
        backup.unlock(backup.lock(b"every customer", KEY), b"o" * 32)


def test_old_ones_go_and_nothing_else_does(pretend):
    _, _, folder = pretend
    folder.mkdir()
    for name in ("ndr-2026-11-01T200000Z.backup", "ndr-2026-12-01T200000Z.backup", "holiday.jpg"):
        (folder / name).write_bytes(b"")
    backup.make(URL, folder, KEY, 30, NOW)
    assert sorted(p.name for p in folder.iterdir()) == ["holiday.jpg", "ndr-2026-12-01T200000Z.backup", "ndr-2026-12-24T200000Z.backup"]


def test_a_backup_without_all_tables_does_not_count_and_costs_no_older_one(pretend):
    said, db, folder = pretend
    folder.mkdir()
    (folder / "ndr-2026-11-01T200000Z.backup").write_bytes(b"")
    said["pg_restore"] = ALL_TABLES.replace("audit_log", "something").encode()
    with pytest.raises(BackupError, match="audit_log"):
        backup.make(URL, folder, KEY, 30, NOW)
    assert [p.name for p in folder.glob("ndr-*")] == ["ndr-2026-11-01T200000Z.backup"]
    with db.session() as s:
        assert s.query(AuditLog).count() == 0


def test_the_password_is_not_among_the_commands_words(monkeypatch):
    seen = {}

    def run(words, input, capture_output, env):
        seen.update(words=words, env=env)
        return type("Done", (), {"returncode": 0, "stdout": b""})
    monkeypatch.setattr(backup.subprocess, "run", run)
    backup.tool("pg_dump", url=URL)
    assert not any("the-password" in word for word in seen["words"]) and seen["env"]["PGPASSWORD"] == "the-password"
    assert seen["words"][-1] == "postgresql://ndr@db.example/ndr?sslmode=require"


def test_a_night_that_goes_wrong_is_told_and_ends_with_an_error(pretend, monkeypatch, tmp_path, capsys):
    told = []
    for name, value in {"DATABASE_URL": URL, "BACKUP_DIR": str(tmp_path), "BACKUP_KEY": base64.b64encode(KEY).decode(), "ALERT_URL": "https://chat"}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(backup, "to_chat", lambda url: told.append)
    assert backup.main([]) == 0 and told == []

    def broken(*_, **__):
        raise OSError("no space left: /secret/place")
    monkeypatch.setattr(backup, "tool", broken)
    assert backup.main([]) == 1 and len(told) == 1 and "backup" in told[0]
    assert "NO BACKUP: OSError" in capsys.readouterr().err


@pytest.mark.parametrize("key", ["", "short", base64.b64encode(b"x" * 16).decode()])
def test_without_a_good_key_nothing_is_saved(key, monkeypatch, capsys):
    monkeypatch.setenv("BACKUP_KEY", key)
    monkeypatch.delenv("ALERT_URL", raising=False)
    assert backup.main([]) == 1 and "BACKUP_KEY" in capsys.readouterr().err


def test_production_says_when_the_last_backup_is_too_old(tmp_path):
    chat = Chat(tmp_path)
    desk = Desk(chat.service)
    missing = lambda: any("No checked backup" in text for text in desk.system()["alerts"])
    assert not missing()  # the demo has none, and says so in the documents
    desk.backups_expected = True
    assert missing()
    note = lambda hours: AuditLog(at=chat.service._now() - timedelta(hours=hours), who="backup", action="BACKUP_MADE")
    with chat.service.db.session() as s:
        s.add(note(40))
    assert missing()
    with chat.service.db.session() as s:
        s.add(note(20))
    assert not missing()
