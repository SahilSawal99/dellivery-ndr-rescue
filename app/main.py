"""
The web server: puts the parts together. The endpoints are in api/, the work they ask for
in service.py and desk.py, and what runs by itself in background.py.

Endpoints are plain functions, so FastAPI runs each in a thread.
"""
import logging
import threading
from contextlib import asynccontextmanager
from datetime import timedelta
from functools import partial

import anyio.to_thread
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from . import background, channel, dates, logs, migrate, whatsapp
from .api import auth, brands, chat, conversations, dashboard, evaluation, guard, pages, webhooks
from .api.pages import STATIC, VERSION
from .api.site import WRONG_LINKS, Site
from .background import Pace, stay_awake
from .config import DEMO_PASSWORD, Settings, refuse_bad, settings
from .db import AuditLog, Database
from .monitor import Monitor
from .reader import Reader
from .service import Service
from .shared import Counts, SharedLimit, SharedTmsLimiter
from .tms import SPREAD, TmsClient
from .vault import Vault

__all__ = ["DEMO_PASSWORD", "STATIC", "VERSION", "WRONG_LINKS", "Pace", "app", "create_app", "stay_awake"]
logs.set_up()
log = logging.getLogger(__name__)
THREADS = 200  # a customer waiting for a slow TMS holds one; the default of 40 ran out


def _own_service(config: Settings) -> Service:
    refuse_bad(config)
    db = Database(config.database_url, create_tables=False)
    migrate.upgrade(db)
    counts, monitor, reader = Counts(db, config.app_secret), Monitor(db), None
    if config.openrouter_api_key and config.ai_readings_per_day > 0:
        reader = Reader(config.openrouter_api_key, config.ai_model, config.ai_readings_per_day, make_limit=partial(SharedLimit, counts),
                        watch=partial(monitor.timed, "ai"))
    vault = Vault(db, config.credential_keys, config.app_secret)
    if moved := vault.rotate():
        log.info("%s TMS keys are now locked with the newest master key", moved)
        with db.session() as s:
            s.add(AuditLog(at=dates.now(), who="server", action="KEYS_ROTATED", target="", detail=f"{moved} TMS keys"))
    connect = lambda key: TmsClient(config.tms_base_url, key, limiter=SharedTmsLimiter(counts, vault.fingerprint(key), spread=SPREAD),
                                     watch=partial(monitor.timed, "tms"))
    return Service(db, connect, timedelta(minutes=config.reminder_after_minutes), reader, vault, counts, monitor, config.chat_link_days)


def _whatsapp(config: Settings, service: Service) -> None:
    if not (config.whatsapp_phone_number_id and config.whatsapp_app_secret and config.whatsapp_verify_token):
        raise RuntimeError("WhatsApp needs WHATSAPP_PHONE_NUMBER_ID, WHATSAPP_APP_SECRET and WHATSAPP_VERIFY_TOKEN too: docs/whatsapp.md")
    channel.make(service, whatsapp.Client(config.whatsapp_token, config.whatsapp_phone_number_id, config.whatsapp_api_version,
                                          watch=partial(service.monitor.timed, "whatsapp")), config.whatsapp_phone_number_id, config.whatsapp_to)


def create_app(config: Settings = settings, service: Service | None = None) -> FastAPI:
    ours = service is None
    service = service or _own_service(config)
    if config.whatsapp_token and service.channel is None:
        _whatsapp(config, service)
    site = Site(config, service)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        anyio.to_thread.current_default_thread_limiter().total_tokens = THREADS
        stop = threading.Event()
        jobs = background.start(site, stop)
        log.info("started", extra={"fields": {"environment": config.app_env, "database": service.db.engine.dialect.name}})
        yield
        stop.set()
        await anyio.to_thread.run_sync(background.finish, jobs)
        background._run("saving figures", service.monitor.save)
        if ours:
            service.db.engine.dispose()
        log.info("stopped")

    app = FastAPI(title="Dellivery NDR Rescue", lifespan=lifespan, openapi_url=None if site.in_production else "/openapi.json")  # no /docs without it
    app.state.service = service
    guard.protect(app, site)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    for part in (pages, chat, webhooks, auth, dashboard, brands, conversations):
        app.include_router(part.routes(site))
    if config.eval_hooks_enabled:
        app.include_router(evaluation.routes(site))
    return app


app = create_app()
