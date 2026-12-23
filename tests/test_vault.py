"""TMS keys are never stored in the clear, and their master key can be changed."""
import base64
import os

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select, text

from app import migrate
from app.db import Conversation, Credential, Database
from app.vault import Vault, VaultError
from tests.test_conversations import Chat, clean_database

KEY = "tms-key-that-must-stay-secret"


def master() -> str:
    return base64.b64encode(os.urandom(32)).decode()


def rows(db):
    with db.session() as s:
        return list(s.scalars(select(Credential)))


def test_a_key_is_stored_once_and_cannot_be_read_in_the_database(tmp_path):
    db = clean_database(tmp_path)
    vault = Vault(db)
    with db.session() as s:
        first, second, other = vault.store(s, KEY), vault.store(s, KEY), vault.store(s, "another key")
    assert first == second != other and len(rows(db)) == 2
    assert KEY not in str([vars(row) for row in rows(db)])
    assert Vault(db).open(first) == KEY  # a server that starts later


def test_a_new_master_key_takes_over_and_the_old_one_can_go(tmp_path):
    db, old, new = clean_database(tmp_path), master(), master()
    with db.session() as s:
        key_id = Vault(db, f"old={old}").store(s, KEY)
    before = rows(db)[0]
    assert Vault(db, f"new={new},old={old}").rotate() == 1
    after = rows(db)[0]
    assert (before.master, after.master) == ("old", "new") and before.secret == after.secret  # only the data key was locked again
    assert Vault(db, f"new={new}").open(key_id) == KEY
    with pytest.raises(VaultError):
        Vault(db, f"old={old}").open(key_id)


def test_the_first_own_master_key_replaces_the_one_from_app_secret(tmp_path):
    db = clean_database(tmp_path)
    with db.session() as s:
        key_id = Vault(db, app_secret="s").store(s, KEY)
    vault = Vault(db, f"mine={master()}", "s")
    assert vault.rotate() == 1 and vault.rotate() == 0 and vault.open(key_id) == KEY


def test_a_wrong_or_missing_master_key_opens_nothing_and_loses_nothing(tmp_path):
    db = clean_database(tmp_path)
    with db.session() as s:
        key_id = Vault(db, app_secret="right").store(s, KEY)
    assert Vault(db, f"new={master()}", "wrong").rotate() == 0
    with pytest.raises(VaultError):
        Vault(db, app_secret="wrong").open(key_id)
    assert Vault(db, app_secret="right").open(key_id) == KEY


def test_a_row_copied_over_another_one_does_not_open(tmp_path):
    db = clean_database(tmp_path)
    vault = Vault(db)
    with db.session() as s:
        ids = [vault.store(s, KEY), vault.store(s, "the key of somebody else")]
        mine, theirs = (s.get(Credential, i) for i in ids)
        mine.data_key, mine.secret = theirs.data_key, theirs.secret
    with pytest.raises(VaultError):
        vault.open(ids[0])


@pytest.mark.parametrize("listed", ["short=abcd", "=" + base64.b64encode(b"x" * 32).decode(), "name", "n=***"])
def test_a_badly_written_master_key_stops_the_server(listed):
    with pytest.raises(ValueError):
        Vault(None, listed)


def test_a_key_is_deleted_with_the_last_conversation_that_needs_it(tmp_path):
    chat = Chat(tmp_path)
    chat.service.start("A1", "their key", source="test")
    with chat.service.db.session() as s:
        s.get(Conversation, chat.id).updated_at = chat.service._now().replace(year=2025)
    assert len(rows(chat.service.db)) == 2
    chat.service.forget_old(90)
    [left] = rows(chat.service.db)
    assert left.fingerprint == chat.service.vault.fingerprint("their key")


def test_the_migration_encrypts_the_keys_we_already_had_and_can_be_undone(tmp_path):
    """On SQLite: PostgreSQL's own run of the migrations is in checks.yml."""
    db = Database(f"sqlite:///{tmp_path}/old.db", create_tables=False)
    config = Config()
    config.set_main_option("script_location", str(migrate.Path(migrate.__file__).parent / "migrations"))
    insert = ("INSERT INTO conversations (id, awb, ndr_id, source, tms_api_key, phone_hash, \"order\", state, "
              "language, status, created_at, updated_at) "
              "VALUES (:id, 'A', 'N', 'test', :key, '', '{}', '{}', 'en', 'waiting', '2026-12-20', '2026-12-20')")
    with db.engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "0003")
        connection.execute(text(insert), [{"id": "1", "key": KEY}, {"id": "2", "key": KEY}, {"id": "3", "key": ""}])
        command.upgrade(config, "0004")
        stored = connection.execute(text("SELECT id, credential_id FROM conversations ORDER BY id")).all()
        assert stored[0][1] == stored[1][1] and stored[2][1] is None
        assert KEY not in str(connection.execute(text("SELECT * FROM credentials")).all())
        command.downgrade(config, "0003")
        assert connection.execute(text("SELECT tms_api_key FROM conversations ORDER BY id")).scalars().all() == [KEY, KEY, ""]
