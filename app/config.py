"""
Settings, read from environment variables once at startup.

APP_ENV says what this server is for: "development" on somebody's computer, "demo" for
the public site with its public password, or "production" for real customers. In
production the server does not start with anything that is only fit for the other two.
"""
import os
from dataclasses import dataclass

from .costs import Prices

DEMO_PASSWORD = "ndr-desk-demo"  # noqa: S105 (public: it is in the README)


ENVIRONMENTS = DEVELOPMENT, DEMO, PRODUCTION = ("development", "demo", "production")
KNOWN_SECRETS = {"", "local-development", "change-me"}  # from this file and .env.example


class BadSettings(RuntimeError):
    """The server must not start like this. The text names the settings, and never repeats a value."""


def _number(name: str, default: float, least: float = 0, kind: type = int) -> float:
    try:
        value = kind(os.getenv(name, "").strip() or default)
    except ValueError:
        raise BadSettings(f"{name} must be a number.") from None
    if not least <= value < float("inf"):
        raise BadSettings(f"{name} must be {least} or more.")
    return value


def _environment(url: str) -> str:
    """Without APP_ENV, a real database means real customers, unless the password is the public one."""
    told = os.getenv("APP_ENV", "").strip().lower()
    if told and told not in ENVIRONMENTS:
        raise BadSettings(f"APP_ENV must be one of {', '.join(ENVIRONMENTS)}.")
    return told or (DEMO if os.getenv("OPS_PASSWORD") == DEMO_PASSWORD else PRODUCTION if url.startswith("postgres") else DEVELOPMENT)


def _flag(name: str, default: str) -> bool:
    return (os.getenv(name, "").strip() or default).lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    tms_base_url: str
    database_url: str
    eval_hooks_enabled: bool
    reminder_after_minutes: int
    worker_enabled: bool
    app_env: str = DEVELOPMENT
    eval_hooks_in_production: bool = False
    tms_api_key: str = ""
    tms_webhook_secret: str = ""
    max_auto_contacts: int = 100
    ops_password: str = ""
    ops_users: str = ""
    ops_totp: str = ""
    pilot_brand: str = ""
    pilot_baseline_percent: str = ""
    sample_data: bool = False
    retention_days: int = 90
    queue_retention_days: int = 10
    audit_retention_days: int = 365
    chat_link_days: int = 7
    desk_sla_minutes: int = 60
    credential_keys: str = ""
    app_secret: str = "local-development"  # noqa: S105 (refused below with a real database)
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
    whatsapp_consent_required: bool = False
    auto_stop: bool = False
    alert_url: str = ""


def load() -> Settings:
    url = os.getenv("DATABASE_URL", "sqlite:///ndr.db")
    environment = _environment(url)
    # Hosts hand out postgres:// or postgresql://; SQLAlchemy needs the driver named.
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            url = "postgresql+psycopg://" + url[len(prefix):]
    return Settings(
        tms_base_url=os.getenv("TMS_BASE_URL", "https://d2fx6o52qv8n2b.cloudfront.net").rstrip("/"),
        database_url=url,
        eval_hooks_enabled=_flag("EVAL_HOOKS_ENABLED", "false"),
        reminder_after_minutes=_number("REMINDER_AFTER_MINUTES", 60, 1),
        worker_enabled=_flag("WORKER_ENABLED", "true"),
        app_env=environment,
        eval_hooks_in_production=_flag("EVAL_HOOKS_IN_PRODUCTION", "false"),
        tms_api_key=os.getenv("TMS_API_KEY", ""),
        tms_webhook_secret=os.getenv("TMS_WEBHOOK_SECRET", ""),
        max_auto_contacts=_number("MAX_AUTO_CONTACTS", 100),
        ops_password=os.getenv("OPS_PASSWORD", ""),
        ops_users=os.getenv("OPS_USERS", ""),
        ops_totp=os.getenv("OPS_TOTP", ""),
        pilot_brand=os.getenv("PILOT_BRAND", "").strip(),
        pilot_baseline_percent=str(_number("PILOT_BASELINE_PERCENT", 0, kind=float)) if os.getenv("PILOT_BASELINE_PERCENT", "").strip() else "",
        sample_data=_flag("SAMPLE_DATA", str(os.getenv("OPS_PASSWORD") == DEMO_PASSWORD)),
        retention_days=_number("RETENTION_DAYS", 90),
        queue_retention_days=_number("QUEUE_RETENTION_DAYS", 10, 1),
        audit_retention_days=_number("AUDIT_RETENTION_DAYS", 365, 1),
        chat_link_days=_number("CHAT_LINK_DAYS", 7, 1),
        desk_sla_minutes=_number("DESK_SLA_MINUTES", 60, 1),
        credential_keys=os.getenv("CREDENTIAL_KEYS", ""),
        app_secret=os.getenv("APP_SECRET", "local-development"),
        sleepy_database=_flag("SLEEPY_DATABASE", "false"),
        keep_awake_until=os.getenv("KEEP_AWAKE_UNTIL", ""),
        keep_awake_nights_until=os.getenv("KEEP_AWAKE_NIGHTS_UNTIL", ""),
        public_url=os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/"),  # set by Render itself
        prices=Prices(message=_number("MESSAGE_PRICE_RS", Prices.message, kind=float),
                      desk_minute=_number("DESK_MINUTE_RS", Prices.desk_minute, kind=float),
                      desk_minutes_per_case=_number("DESK_MINUTES_PER_CASE", Prices.desk_minutes_per_case, kind=float),
                      ai_reading=_number("AI_READING_RS", Prices.ai_reading, kind=float)),
        openrouter_api_key=os.getenv("OPENROUTER_API_KEY", "").strip(),
        ai_model=os.getenv("AI_MODEL", "").strip() or Settings.ai_model,
        ai_readings_per_day=_number("AI_READINGS_PER_DAY", Settings.ai_readings_per_day),
        whatsapp_token=os.getenv("WHATSAPP_TOKEN", "").strip(),
        whatsapp_phone_number_id=os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip(),
        whatsapp_app_secret=os.getenv("WHATSAPP_APP_SECRET", "").strip(),
        whatsapp_verify_token=os.getenv("WHATSAPP_VERIFY_TOKEN", "").strip(),
        whatsapp_to=os.getenv("WHATSAPP_TO", "").strip(),
        whatsapp_api_version=os.getenv("WHATSAPP_API_VERSION", "").strip() or Settings.whatsapp_api_version,
        whatsapp_consent_required=_flag("WHATSAPP_CONSENT_REQUIRED", "true"),
        auto_stop=_flag("AUTO_STOP", str(environment == PRODUCTION)),
        alert_url=os.getenv("ALERT_URL", "").strip(),
    )


def _names(pairs: str) -> set[str]:
    return {pair.strip().partition("=")[0] for pair in pairs.split(",") if pair.strip()}


def _admins_without_a_code(config: Settings) -> bool:
    """An admin can read, change and delete everything, so in production a stolen password must not be enough."""
    admins = {name for name, _, role in (who.partition(":") for who in _names(config.ops_users)) if role in ("", "admin")}
    return bool(admins - _names(config.ops_totp))


def problems(config: Settings) -> list[str]:
    """Why this server must not start. Empty if all is well."""
    if config.app_env != PRODUCTION:
        weak = config.database_url.startswith("postgres") and config.app_secret in KNOWN_SECRETS
        return ["Set APP_SECRET to a long random string: it signs the logins and hides the phone numbers."] if weak else []
    return [text for wrong, text in (
        (not config.database_url.startswith("postgres"), "DATABASE_URL must be a PostgreSQL database."),
        (config.app_secret in KNOWN_SECRETS or len(config.app_secret) < 32, "APP_SECRET must be a random string of 32 or more characters."),
        (not config.credential_keys, "CREDENTIAL_KEYS must be set, so that the TMS keys are not locked with APP_SECRET."),
        (config.ops_password, "OPS_PASSWORD is a login that people share. Remove it, and give everybody their own in OPS_USERS."),
        (not config.ops_users, "OPS_USERS must name the people who may use the console."),
        (_admins_without_a_code(config), "OPS_TOTP must hold a one-time code for every admin in OPS_USERS. Make one with: python -m app.auth name"),
        (DEMO_PASSWORD in config.ops_users, "OPS_USERS holds the password of the public demo."),
        (config.whatsapp_token and not config.whatsapp_consent_required, "WHATSAPP_CONSENT_REQUIRED must be on."),
        (config.sample_data, "SAMPLE_DATA must be off: made-up customers do not belong beside real ones."),
        (config.eval_hooks_enabled and not config.eval_hooks_in_production,
         "EVAL_HOOKS_ENABLED opens the test hooks to everybody. If that is really meant, set EVAL_HOOKS_IN_PRODUCTION=true too."),
        (not config.tms_base_url.startswith("https://"), "TMS_BASE_URL must begin with https://."),
    ) if wrong]


def refuse_bad(config: Settings) -> None:
    if found := problems(config):
        raise BadSettings(f"This server is set up for {config.app_env} and does not start like this:\n- " + "\n- ".join(found))


settings = load()
