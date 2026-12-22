"""Run by Alembic. Uses the server's connection, or DATABASE_URL from the command line."""
from alembic import context
from sqlalchemy import create_engine

from app.config import settings
from app.db import Base


def run(connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=connection.dialect.name == "sqlite")
    with context.begin_transaction():
        context.run_migrations()


if given := context.config.attributes.get("connection"):
    run(given)
else:
    with create_engine(settings.database_url).begin() as connection:
        run(connection)
