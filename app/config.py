"""Settings, read from environment variables once at startup."""
import os
from dataclasses import dataclass


def _flag(name: str, default: str) -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    tms_base_url: str
    database_url: str
    eval_hooks_enabled: bool
    reminder_after_minutes: int
    worker_enabled: bool


def load() -> Settings:
    url = os.getenv("DATABASE_URL", "sqlite:///ndr.db")
    # Hosts hand out postgres:// or postgresql://; SQLAlchemy needs the driver named.
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            url = "postgresql+psycopg://" + url[len(prefix):]
    return Settings(
        tms_base_url=os.getenv("TMS_BASE_URL", "https://d2fx6o52qv8n2b.cloudfront.net").rstrip("/"),
        database_url=url,
        eval_hooks_enabled=_flag("EVAL_HOOKS_ENABLED", "false"),
        reminder_after_minutes=int(os.getenv("REMINDER_AFTER_MINUTES", "60")),
        worker_enabled=_flag("WORKER_ENABLED", "true"),
    )


settings = load()
