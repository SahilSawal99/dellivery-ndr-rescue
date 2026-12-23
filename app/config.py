"""Settings, read from environment variables once at startup."""
import os
from dataclasses import dataclass

from .costs import Prices

DEMO_PASSWORD = "ndr-desk-demo"  # noqa: S105 (public: it is in the README)


def _flag(name: str, default: str) -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    tms_base_url: str
    database_url: str
    eval_hooks_enabled: bool
    reminder_after_minutes: int
    worker_enabled: bool
    tms_api_key: str = ""
    tms_webhook_secret: str = ""
    max_auto_contacts: int = 100
    ops_password: str = ""
    ops_users: str = ""
    sample_data: bool = False
    retention_days: int = 90
    queue_retention_days: int = 10
    audit_retention_days: int = 365
    chat_link_days: int = 7
    desk_sla_minutes: int = 60
    credential_keys: str = ""
    app_secret: str = "local-development"  # noqa: S105 (main.py refuses it with a real database)
    sleepy_database: bool = False
    keep_awake_until: str = ""
    keep_awake_nights_until: str = ""
    public_url: str = ""
    prices: Prices = Prices()
    openrouter_api_key: str = ""
    ai_model: str = "anthropic/claude-haiku-5.5"
    ai_readings_per_day: int = 1000
    whatsapp_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_app_secret: str = ""
    whatsapp_verify_token: str = ""
    whatsapp_to: str = ""
    whatsapp_api_version: str = "v27.0"
    alert_url: str = ""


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
        tms_api_key=os.getenv("TMS_API_KEY", ""),
        tms_webhook_secret=os.getenv("TMS_WEBHOOK_SECRET", ""),
        max_auto_contacts=int(os.getenv("MAX_AUTO_CONTACTS", "100")),
        ops_password=os.getenv("OPS_PASSWORD", ""),
        ops_users=os.getenv("OPS_USERS", ""),
        sample_data=_flag("SAMPLE_DATA", str(os.getenv("OPS_PASSWORD") == DEMO_PASSWORD)),
        retention_days=int(os.getenv("RETENTION_DAYS", "90")),
        queue_retention_days=int(os.getenv("QUEUE_RETENTION_DAYS", "10")),
        audit_retention_days=int(os.getenv("AUDIT_RETENTION_DAYS", "365")),
        chat_link_days=int(os.getenv("CHAT_LINK_DAYS", "7")),
        desk_sla_minutes=int(os.getenv("DESK_SLA_MINUTES", "60")),
        credential_keys=os.getenv("CREDENTIAL_KEYS", ""),
        app_secret=os.getenv("APP_SECRET", "local-development"),
        sleepy_database=_flag("SLEEPY_DATABASE", "false"),
        keep_awake_until=os.getenv("KEEP_AWAKE_UNTIL", ""),
        keep_awake_nights_until=os.getenv("KEEP_AWAKE_NIGHTS_UNTIL", ""),
        public_url=os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/"),  # set by Render itself
        prices=Prices(message=float(os.getenv("MESSAGE_PRICE_RS", Prices.message)),
                      desk_minute=float(os.getenv("DESK_MINUTE_RS", Prices.desk_minute)),
                      desk_minutes_per_case=float(os.getenv("DESK_MINUTES_PER_CASE", Prices.desk_minutes_per_case)),
                      ai_reading=float(os.getenv("AI_READING_RS", Prices.ai_reading))),
        openrouter_api_key=os.getenv("OPENROUTER_API_KEY", "").strip(),
        ai_model=os.getenv("AI_MODEL", "").strip() or Settings.ai_model,
        ai_readings_per_day=int(os.getenv("AI_READINGS_PER_DAY", str(Settings.ai_readings_per_day))),
        whatsapp_token=os.getenv("WHATSAPP_TOKEN", "").strip(),
        whatsapp_phone_number_id=os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip(),
        whatsapp_app_secret=os.getenv("WHATSAPP_APP_SECRET", "").strip(),
        whatsapp_verify_token=os.getenv("WHATSAPP_VERIFY_TOKEN", "").strip(),
        whatsapp_to=os.getenv("WHATSAPP_TO", "").strip(),
        whatsapp_api_version=os.getenv("WHATSAPP_API_VERSION", "").strip() or Settings.whatsapp_api_version,
        alert_url=os.getenv("ALERT_URL", "").strip(),
    )


settings = load()
