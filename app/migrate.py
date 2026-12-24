"""
Brings the database to the current version of the tables, before the server starts.

After changing a table in db.py:
    alembic revision --autogenerate -m "what changed"      # then read what it wrote

A new column needs a server_default, and nothing the version before still uses may go in the same step: after a
rollback, that version starts on the newer tables (docs/deployment.md).
"""
import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import func, inspect, select

from .db import Base, Database

FIRST = "0001"
log = logging.getLogger(__name__)


def upgrade(db: Database) -> None:
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    with db.engine.begin() as connection:
        # Servers that start together take turns, and a migration that fails halfway leaves nothing behind.
        if connection.dialect.name == "sqlite":
            connection.exec_driver_sql("BEGIN IMMEDIATE")
        else:
            connection.exec_driver_sql("SET LOCAL statement_timeout = 0")  # waiting for its turn, or a big table, may take longer
            connection.execute(select(func.pg_advisory_xact_lock(func.hashtext("migrations"))))
        config.attributes["connection"] = connection
        tables = inspect(connection).get_table_names()
        if "conversations" in tables and "alembic_version" not in tables:
            command.stamp(config, FIRST)  # made before we had migrations: the tables of 0001 are already there
        found = MigrationContext.configure(connection).get_current_revision()
        if found and found not in {known.revision for known in ScriptDirectory.from_config(config).walk_revisions()}:
            columns = {(t, c["name"]) for t in tables for c in inspect(connection).get_columns(t)}
            if missing := {(t.name, c.name) for t in Base.metadata.sorted_tables for c in t.columns} - columns:
                raise RuntimeError(f"The database is at {found}, which this version does not know, and lacks {sorted(missing)[0]}")
            log.warning("The database is newer (%s) than this version. It has all we need, so we start on it", found)
            return
        command.upgrade(config, "head")
