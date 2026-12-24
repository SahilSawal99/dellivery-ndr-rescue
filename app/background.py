"""What the server does by itself: finishing changes, reminders, polling, tidying up."""
import logging
import threading
import time
from contextlib import nullcontext
from datetime import date as Date
from functools import partial

import httpx

from . import dates, logs
from .db import Database
from .monitor import to_chat
from .sample import Samples
from .tms import TmsError

log = logging.getLogger(__name__)
WORKER_SECONDS, POLL_SECONDS, AWAKE_SECONDS, TIDY_SECONDS, WHATSAPP_SECONDS = 30, 60, 10 * 60, 10 * 60, 3
PATIENCE = 15  # seconds for the jobs to end when we are stopped. Render kills us after 30, and requests get 12 of them
NIGHT_ENDS = 8  # o'clock in India; it starts at midnight


class Pace:
    """
    Decides whether the background jobs should run now.

    Normally always. With a "sleepy" database (Neon's free plan sleeps after 5
    idle minutes and allows about 400 waking hours a month) asking every 30
    seconds would keep it awake and use the month up in 17 days. So when nobody
    has used the app for 15 minutes, the jobs run every half hour instead.
    """
    ACTIVE_FOR, IDLE_EVERY = 15 * 60, 30 * 60

    def __init__(self, sleepy: bool, clock=time.monotonic) -> None:
        self._sleepy, self._clock = sleepy, clock
        self._used = clock()
        self._ran: dict[str, float] = {}

    def used(self) -> None:
        self._used = self._clock()

    def due(self, job: str) -> bool:
        now = self._clock()
        if self._sleepy and now - self._used > self.ACTIVE_FOR and now - self._ran.get(job, now - self.IDLE_EVERY) < self.IDLE_EVERY:
            return False
        self._ran[job] = now
        return True


def stay_awake(url: str, until: str, get=httpx.get, nights_until: str = "") -> bool:
    """
    Visit our own public address, because a free Render service sleeps after 15
    quiet minutes and takes a minute to wake. Not for ever, and at night only up
    to an earlier date: hours awake count against the 750 free ones a month,
    shared by the whole workspace, and when those run out Render stops every
    service in it. After a night asleep, .github/workflows/uptime.yml wakes us.
    """
    over = lambda last_day: not last_day or dates.today() > Date.fromisoformat(last_day)
    if not url or over(until) or (dates.now().hour < NIGHT_ENDS and over(nights_until)):
        return False
    get(f"{url}/health", timeout=30)
    return True


def _every(seconds: int, stop: threading.Event, name: str, pace: Pace | None, db: Database | None, *jobs) -> None:
    """Run the jobs for ever. One that fails is logged and tried again next time. With a database, only one server runs them."""
    while not stop.wait(seconds):
        if pace and not pace.due(name):
            continue
        try:
            with db.only_one(name) if db else nullcontext(True) as ours:
                for job in jobs if ours else ():
                    if stop.is_set():
                        break
                    logs.request_id.set(f"job-{logs.new_request_id()}")  # one id for each run, on each of its lines
                    _run(name, job)
        except Exception:
            log.exception("background job failed: %s", name)


def _run(name: str, job) -> None:
    try:
        job()
    except TmsError as exc:
        log.warning("background job stopped by the TMS: %s: %s", name, exc)
    except Exception:
        log.exception("background job failed: %s", name)


def start(site, stop: threading.Event) -> list[threading.Thread]:
    """Start every job this server should do, each in a thread of its own, until `stop`. Returns those worth waiting for."""
    threads = []
    config, service, desk, pace, webhook_part = site.config, site.service, site.desk, site.pace, site.webhook_part

    def background(seconds: int, name: str, *jobs) -> None:
        threads.append(threading.Thread(target=_every, args=(seconds, stop, name, pace, service.db, *jobs), daemon=True, name=name))
        threads[-1].start()

    samples = Samples(service.db, service.vault)

    def first_samples() -> None:
        with service.db.only_one("sample data") as ours:
            if ours:
                samples.refresh() if config.sample_data else samples.clear()
    if config.worker_enabled:
        threading.Thread(target=_run, daemon=True, args=("sample data", first_samples)).start()
        if config.sample_data:
            background(TIDY_SECONDS, "sample data", samples.refresh)
        watch = partial(desk.watch, to_chat(config.alert_url)) if config.alert_url else desk.system
        brake = [site.pilot.stop_if_unsafe] if config.auto_stop else []
        report = [partial(site.daily.tell, to_chat(config.alert_url), config.pilot_brand)] if config.alert_url else []
        background(TIDY_SECONDS, "checking for trouble", *brake, watch, *report, service.monitor.forget_old)
        if config.retention_days:
            background(TIDY_SECONDS, "deleting old personal data", lambda: service.forget_old(
                config.retention_days, config.queue_retention_days, config.audit_retention_days), service.counts.forget_old, site.sessions.forget_old)
        background(WORKER_SECONDS, "writes and reminders", service.finish_pending_writes, service.send_due_reminders)
        if service.channel:
            background(WHATSAPP_SECONDS, "WhatsApp", service.channel.work, service.channel.send_waiting)
        if config.tms_api_key:
            background(WORKER_SECONDS, "news from the TMS", lambda: service.work_on_news(config.tms_api_key, config.max_auto_contacts))
            background(POLL_SECONDS, "polling", lambda: service.poll_ndrs(config.tms_api_key, max_contacts=config.max_auto_contacts),
                       service.check_outcomes)
            if config.public_url:
                threading.Thread(target=_run, daemon=True, args=("registering the webhook", lambda: service.tms(
                    config.tms_api_key).register_webhook(f"{config.public_url}/api/webhooks/tms/{webhook_part}"))).start()
    threading.Thread(target=_every, daemon=True, args=(  # without the database: asking it would keep it awake too
        AWAKE_SECONDS, stop, "stay awake", None, None,
        lambda: stay_awake(config.public_url, config.keep_awake_until, nights_until=config.keep_awake_nights_until))).start()
    threading.Thread(target=_every, daemon=True, args=(  # every server saves its own figures, and only if there are new ones
        WORKER_SECONDS, stop, "saving figures", None, None, service.monitor.save)).start()
    return threads


def finish(threads: list[threading.Thread], seconds: float = PATIENCE) -> bool:
    """
    Let the jobs end what they are doing. One that takes too long is cut off, which is safe: every change was
    saved before it was sent, and the next server clears it up with the same key.
    """
    until = time.monotonic() + seconds
    for thread in threads:
        thread.join(max(0.0, until - time.monotonic()))
    if left := [t.name for t in threads if t.is_alive()]:
        log.warning("stopped in the middle of: %s", ", ".join(left))
    return not left
