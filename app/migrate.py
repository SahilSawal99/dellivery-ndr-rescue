"""
Brings the database to the current version of the tables, before the server starts.

After changing a table in db.py:
    alembic revision --autogenerate -m "what changed"      # then read what it wrote
"""
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import func, inspect, select

from .db import Database

FIRST = "0001"


def upgrade(db: Database) -> None:
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    with db.engine.begin() as connection:
        # Servers that start together take turns, and a migration that fails halfway leaves nothing behind.
        if connection.dialect.name == "sqlite":
            connection.exec_driver_sql("BEGIN IMMEDIATE")
        else:
            connection.execute(select(func.pg_advisory_xact_lock(func.hashtext("migrations"))))
        config.attributes["connection"] = connection
        tables = inspect(connection).get_table_names()
        if "conversations" in tables and "alembic_version" not in tables:
            command.stamp(config, FIRST)  # made before we had migrations: the tables of 0001 are already there
        command.upgrade(config, "head")
