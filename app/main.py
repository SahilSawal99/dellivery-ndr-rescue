"""The web server. Endpoints are plain functions, so FastAPI runs each in a thread."""
import hashlib
import hmac
import logging
import re
import threading
import time
from contextlib import asynccontextmanager, contextmanager, nullcontext
from datetime import date as Date
from datetime import timedelta
from functools import partial
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

import anyio.to_thread
import httpx
from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import AfterValidator, BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError

from . import channel, dates, logs, migrate, webhooks, whatsapp
from .auth import COOKIE, HOURS, Auth
from .config import DEMO_PASSWORD, PRODUCTION, Settings, refuse_bad, settings
from .db import AuditLog, Database
from .desk import Desk, NeedsConfirmation, NotAllowed, Taken
from .limits import caller
from .links import LinkEnded, NoLink
from .monitor import Monitor, to_chat
from .reader import Reader
from .replies import when
from .sample import Samples
from .service import SAMPLE, SHARED, NotFound, Service
from .shared import Busy, Counts, SharedLimit, SharedTmsLimiter
from .tms import TmsClient, TmsError
from .vault import Vault

logs.set_up()
log = logging.getLogger(__name__)

STATIC = Path(__file__).parent / "static"
WORKER_SECONDS, POLL_SECONDS, AWAKE_SECONDS, TIDY_SECONDS = 30, 60, 10 * 60, 10 * 60
NIGHT_ENDS = 8  # o'clock in India; it starts at midnight
THREADS = 200  # a customer waiting for a slow TMS holds one; the default of 40 ran out
HOOKS_AT_ONCE = 100  # the test hooks take any TMS key, so they may never use up all the threads
MAX_BODY = 64 * 1024
WHATSAPP_PATH, WHATSAPP_BODY, WHATSAPP_SECONDS = "/api/webhooks/whatsapp", 3 * 1024 * 1024, 3  # Meta sends up to 3 MB at once
WRONG_LINKS = 20  # in 5 minutes, from one address
CHAT_ID = re.compile("[0-9a-f]{32}")
Reason = Literal["CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "FUTURE_DELIVERY_REQUESTED", "CUSTOMER_REFUSED", "COD_NOT_READY"]


class StartRequest(BaseModel):
    awb: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    tms_api_key: str = Field(min_length=1, max_length=200)


def _storable(text: str) -> str:
    """Without NUL, which PostgreSQL does not take."""
    text = text.replace("\x00", "")
    if not text.strip():
        raise ValueError("the message is empty")
    return text


class Trial(BaseModel):
    """What a visitor of the front page wrote so far."""
    texts: list[Annotated[str, Field(min_length=1, max_length=300), AfterValidator(_storable)]] = Field(min_length=1, max_length=6)


class MessageRequest(BaseModel):
    text: Annotated[str, Field(min_length=1, max_length=4000), AfterValidator(_storable)]


class DeskMessage(MessageRequest):
    sure: bool = False


class SignIn(BaseModel):
    name: str = Field("", max_length=30)
    password: str = Field(max_length=200)


class NewAddress(BaseModel):
    line1: Annotated[str, Field(min_length=3, max_length=200), AfterValidator(_storable)]
    landmark: str = Field("", max_length=100)
    pincode: str = Field(max_length=10)


class DeskAction(BaseModel):
    action: Literal["reattempt", "rto", "address", "prepaid"]
    date: Date | None = None
    slot: Literal["morning", "afternoon", "evening"] | None = None
    address: NewAddress | None = None


class BusinessRule(BaseModel):
    asks: list[Annotated[str, Field(max_length=150)]] = Field(max_length=40)
    says: dict[Literal["en", "hinglish", "hi", "ta"], Annotated[str, Field(max_length=400)]]
    person: bool = False


class BrandChoice(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    tone: Literal["friendly", "formal"]
    languages: list[Literal["en", "hinglish", "hi", "ta"]] = Field(min_length=1, max_length=4)
    actions: list[Literal["prepaid", "address", "rto"]] = Field(max_length=3)
    answers: list[BusinessRule] | None = Field(None, max_length=20)  # None: leave them as they are
    notes: str | None = Field(None, max_length=1500)


class BrandName(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class Assignment(BaseModel):
    to: str = Field(max_length=30)


class CaseStep(BaseModel):
    take_from: str = Field("", max_length=30)  # yes, from this colleague
    resolution: Literal["", "booked", "returned", "informed", "brand_takes_over", "not_reached", "duplicate", "other"] = ""


class CasePriority(BaseModel):
    priority: Literal["normal", "high"]


class NewNote(BaseModel):
    text: Annotated[str, Field(min_length=1, max_length=1000), AfterValidator(_storable)]


class BrandTrial(BrandChoice):
    answers: list[BusinessRule] = Field([], max_length=20)
    notes: str = Field("", max_length=1500)
    text: str = Field("", max_length=1000)


async def raw_body(request: Request) -> bytes:
    """As it was sent, because a signature is about the exact bytes."""
    return await request.body()


class TestShipment(BaseModel):
    reason: Reason
    brand: str = Field("", max_length=100)  # one of ours; empty for whichever the sandbox picks
    language: Literal["en", "hi", "ta"]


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


def _version() -> str:
    """Changes when any file of the pages does."""
    return hashlib.sha256(b"".join(f.read_bytes() for f in sorted(STATIC.glob("*.*")))).hexdigest()[:12]


VERSION = _version()


def _page(name: str) -> tuple[str, str]:
    """The page, with the version in the address of each file it loads, and its ETag."""
    html = re.sub(r'(/static/[\w-]+\.(?:m?js|css|svg|webp))"', rf'\1?v={VERSION}"', (STATIC / name).read_text(encoding="utf-8"))
    return html, f'"{hashlib.sha256(html.encode()).hexdigest()[:16]}"'


def _audit(service: Service, by: str, action: str) -> None:
    with service.db.session() as s:
        service.audit(s, by if re.fullmatch(r"[a-z0-9_-]{0,30}", by) else "?", action)


def _from_elsewhere(request: Request) -> bool:
    """
    Did another website make the browser send this? The cookie is SameSite=Strict, so it would
    not come along anyway; this is the second lock. A script outside a browser sends neither header.
    """
    site, origin = request.headers.get("sec-fetch-site", ""), request.headers.get("origin", "")
    return site not in ("", "same-origin", "none") or bool(origin and urlsplit(origin).netloc != request.headers.get("host", ""))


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
    connect = lambda key: TmsClient(config.tms_base_url, key, limiter=SharedTmsLimiter(counts, vault.fingerprint(key)),
                                     watch=partial(monitor.timed, "tms"))
    return Service(db, connect, timedelta(minutes=config.reminder_after_minutes), reader, vault, counts, monitor, config.chat_link_days)


def create_app(config: Settings = settings, service: Service | None = None) -> FastAPI:
    service = service or _own_service(config)
    desk, pace = Desk(service, config.prices, config.desk_sla_minutes), Pace(config.sleepy_database)
    auth = Auth(config.ops_password, config.app_secret, config.ops_users, service.limit)
    per_chat, per_caller, for_everyone = service.limit("chat", 60), service.limit("caller", 300), service.limit("test shipments", 10)  # a minute
    wrong_links = service.limit("wrong chat link", WRONG_LINKS, 300)
    webhook_part = webhooks.secret_part(config.app_secret)
    hooks_free = threading.BoundedSemaphore(HOOKS_AT_ONCE)
    if config.whatsapp_token and service.channel is None:
        if not (config.whatsapp_phone_number_id and config.whatsapp_app_secret and config.whatsapp_verify_token):
            raise RuntimeError("WhatsApp needs WHATSAPP_PHONE_NUMBER_ID, WHATSAPP_APP_SECRET and WHATSAPP_VERIFY_TOKEN too: docs/whatsapp.md")
        channel.make(service, whatsapp.Client(config.whatsapp_token, config.whatsapp_phone_number_id, config.whatsapp_api_version,
                                              watch=partial(service.monitor.timed, "whatsapp")), config.whatsapp_phone_number_id, config.whatsapp_to)

    def opened_chat(request: Request, x_chat_key: Annotated[str, Header()] = "") -> str:
        """The conversation behind the link's key. Only wrong keys are counted, so that nobody can lock a customer out."""
        try:
            return service.links.open(x_chat_key)
        except (NoLink, LinkEnded) as exc:
            wrong_links.check(caller(request))
            if isinstance(exc, LinkEnded):
                raise HTTPException(410, "This link has ended. Please ask for a new one.") from None
            raise NotFound("chat link") from None

    def allow_message(conversation_id: str, request: Request) -> None:
        if not CHAT_ID.fullmatch(conversation_id):
            raise NotFound(conversation_id)
        per_caller.check(caller(request))
        per_chat.check(conversation_id)

    @contextmanager
    def hook():
        if not hooks_free.acquire(blocking=False):
            raise HTTPException(429, "Too many requests at once. Please try again.", {"Retry-After": "5"})
        try:
            yield
        finally:
            hooks_free.release()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        anyio.to_thread.current_default_thread_limiter().total_tokens = THREADS
        stop = threading.Event()

        def background(seconds: int, name: str, *jobs) -> None:
            threading.Thread(target=_every, args=(seconds, stop, name, pace, service.db, *jobs), daemon=True).start()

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
            background(TIDY_SECONDS, "checking for trouble", watch, service.monitor.forget_old)
            if config.retention_days:
                background(TIDY_SECONDS, "deleting old personal data", lambda: service.forget_old(
                    config.retention_days, config.queue_retention_days, config.audit_retention_days), service.counts.forget_old)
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
        yield
        stop.set()
        _run("saving figures", service.monitor.save)

    in_production = config.app_env == PRODUCTION
    app = FastAPI(title="Dellivery NDR Rescue", lifespan=lifespan, openapi_url=None if in_production else "/openapi.json")  # no /docs without it
    app.state.service = service

    @app.middleware("http")
    async def log_and_catch(request: Request, call_next):
        """One log line per request, and a readable answer when something unexpected breaks."""
        request_id, started = logs.new_request_id(), time.monotonic()
        logs.request_id.set(request_id)
        try:
            response = await limits_and_headers(request, call_next)
        except Exception:
            log.exception("request failed")
            response = JSONResponse({"detail": f"Something went wrong. Please try again. Reference: {request_id}"}, 500)
        response.headers["X-Request-ID"] = request_id
        path = getattr(request.scope.get("route"), "path", "")  # never the real address: it can hold a chat's key
        if path not in ("/health", "/static"):
            log.info("request", extra={"fields": {"method": request.method, "route": path or "unknown", "status": response.status_code,
                                                  "ms": round(1000 * (time.monotonic() - started))}})
        return response

    async def limits_and_headers(request: Request, call_next):
        if request.url.path.startswith("/api/"):
            pace.used()
        if request.method == "POST":
            if request.url.path.startswith("/api/ops/") and _from_elsewhere(request):
                return JSONResponse({"detail": "This must come from the console itself."}, 403)
            # Counted as it arrives, because some clients stream without a Content-Length.
            body = bytearray()
            async for chunk in request.stream():
                body += chunk
                if len(body) > (WHATSAPP_BODY if service.channel and request.url.path == WHATSAPP_PATH else MAX_BODY):
                    return JSONResponse({"detail": "Request body too large"}, 413)
            request._body = bytes(body)  # where Starlette keeps a body that was already read
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"  # chat links are private
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        # A page is checked for a newer version each time. The files it names have their version in the address (_page),
        # so the browser keeps them, and a deploy still never mixes old with new.
        kept = request.url.path.endswith(".woff2") or request.url.query == f"v={VERSION}"
        response.headers["Cache-Control"] = ("no-store" if request.url.path.startswith("/api/") else
                                             "public, max-age=31536000, immutable" if kept else "no-cache")
        if not request.url.path.startswith("/docs"):
            response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
        return response

    @app.exception_handler(NotFound)
    def not_found(_: Request, __: NotFound) -> JSONResponse:
        return JSONResponse({"detail": "Not found"}, 404)

    @app.exception_handler(Busy)
    def busy(_: Request, exc: Busy) -> JSONResponse:
        log.warning("%s: another server has %s", type(exc).__name__, str(exc).partition(":")[0] if ":" in str(exc) else "this conversation")
        return JSONResponse({"detail": "This conversation is busy. Please try again in a moment."}, 503, {"Retry-After": "5"})

    @app.exception_handler(Taken)
    def taken(_: Request, exc: Taken) -> JSONResponse:
        return JSONResponse({"detail": str(exc), "owner": exc.owner}, 409)

    @app.exception_handler(NotAllowed)
    def not_allowed(_: Request, exc: NotAllowed) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, 409)

    @app.exception_handler(NeedsConfirmation)
    def needs_confirmation(_: Request, exc: NeedsConfirmation) -> JSONResponse:
        return JSONResponse({"detail": str(exc), "confirm": True}, 409)

    @app.exception_handler(RequestValidationError)
    def not_valid(_: Request, exc: RequestValidationError) -> JSONResponse:
        """Which field is wrong and why, without repeating what was sent."""
        return JSONResponse({"detail": [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]}, 422)

    # -- pages --------------------------------------------------------------------

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    pages = {name: _page(name) for name in ("home.html", "console.html", "chat.html")}

    def page(name: str, request: Request) -> Response:
        html, etag = pages[name]
        same = request.headers.get("if-none-match", "").removeprefix("W/") == etag
        return Response(status_code=304, headers={"ETag": etag}) if same else HTMLResponse(html, headers={"ETag": etag})

    @app.get("/", include_in_schema=False)
    def home(request: Request) -> Response:
        """The front page is for visitors of the demo. In production only colleagues come here."""
        return RedirectResponse("/console") if in_production else page("home.html", request)

    if not in_production:
        visitors = service.limit("front page", 30)

        @app.post("/api/try")
        def try_agent(body: Trial, request: Request) -> dict:
            visitors.check(caller(request))
            return desk.try_agent(body.texts)

    @app.get("/console", include_in_schema=False)
    def console_page(request: Request) -> Response:
        return page("console.html", request)

    @app.get("/chat", include_in_schema=False)
    @app.get("/chat/{old}", include_in_schema=False)  # our first links looked like this; the page says that they have ended
    def chat_page(request: Request) -> Response:
        return page("chat.html", request)

    @app.get("/health")
    async def health() -> dict:
        """For the host's frequent checks. Needs no thread and no database, so a slow TMS cannot make us look dead."""
        return {"status": "ok"}

    @app.get("/ready")
    def ready() -> dict:
        """For monitoring: 503 if the database is gone or a TMS write has waited too long."""
        try:
            stuck = service.stuck_writes()
        except SQLAlchemyError:
            log.exception("the database does not answer")
            raise HTTPException(503, "The database does not answer") from None
        if stuck:
            raise HTTPException(503, f"{stuck} TMS writes have waited over an hour")
        if service.outreach_is_stuck():
            raise HTTPException(503, "New failed deliveries could not be read for over an hour")
        ai = "off" if service.reader is None else "paused after errors" if service.reader.paused else "on"
        return {"status": "ready", "database": service.db.engine.dialect.name, "ai_reader": ai, "outreach": service.outreach,
                "whatsapp": "on" if service.channel else "off"}

    # -- the customer's chat. The key in their link opens it, and only this one (links.py). ----------

    @app.get("/api/chat")
    def chat_messages(conversation_id: str = Depends(opened_chat)) -> dict:
        c = desk.conversation(conversation_id)
        if c["forgotten"]:
            raise NotFound(conversation_id)
        booked = c["booked"] if c["outcome"] in ("", "booked", "out_for_delivery") else None  # what the TMS confirmed, never a wish
        if booked:
            booked = {**booked, "when": when(Date.fromisoformat(booked["date"]), booked["slot"], c["language"])}
        return {"brand": c["brand"], "booked": booked, "item": c["order"]["item"], "amount": c["order"]["amount"], "language": c["language"],
                "closed": c["status"] == "opted_out" or c["source"] == SAMPLE, "with_person": c["status"] == "human", "suggestions": c["suggestions"],
                "messages": [{"id": m["id"], "from": m["sender"], "text": m["text"], "at": m["at"]} for m in c["messages"]]}

    @app.post("/api/chat/messages")
    def chat_send(body: MessageRequest, request: Request, conversation_id: str = Depends(opened_chat)) -> dict:
        allow_message(conversation_id, request)
        service.receive(conversation_id, body.text)
        return chat_messages(conversation_id)

    # -- news from the TMS --------------------------------------------------------------------

    @app.post("/api/webhooks/tms/{part}", status_code=202)
    def tms_webhook(part: str, body: Annotated[bytes, Depends(raw_body)], request: Request) -> dict:
        """Stored and answered at once. The background job then asks the TMS what happened."""
        per_caller.check(caller(request))
        if not hmac.compare_digest(part.encode(), webhook_part.encode()):
            service.monitor.count("webhook_refused")
            raise NotFound(part)
        if config.tms_webhook_secret and not webhooks.is_signed(config.tms_webhook_secret, body, request.headers.get("x-webhook-signature", "")):
            service.monitor.count("webhook_refused")
            raise HTTPException(401, "The signature is missing, wrong or too old.")
        try:
            news = webhooks.read(body)
        except ValueError as exc:
            log.warning("a webhook we cannot read: %s", exc)
            service.monitor.count("webhook_refused")
            raise HTTPException(422, "This names no parcel.") from None
        new = service.take_news(news)
        service.monitor.count("webhook_repeated", not new)
        return {"new": new}

    # -- WhatsApp ---------------------------------------------------------------------------

    if service.channel:
        @app.get(WHATSAPP_PATH, include_in_schema=False)
        def whatsapp_hello(request: Request) -> Response:
            """Meta asks once, while the webhook is set up, whether this address is really ours."""
            asked = request.query_params
            known = hmac.compare_digest(asked.get("hub.verify_token", "").encode(), config.whatsapp_verify_token.encode())
            if asked.get("hub.mode") != "subscribe" or not config.whatsapp_verify_token or not known:
                raise HTTPException(403, "Wrong verify token.")
            return PlainTextResponse(asked.get("hub.challenge", "")[:200])

        @app.post(WHATSAPP_PATH)
        def whatsapp_webhook(body: Annotated[bytes, Depends(raw_body)], request: Request, after: BackgroundTasks) -> dict:
            """Stored and answered at once; the reply is worked out right after. All customers come through here, so no limit per caller."""
            if not whatsapp.is_signed(config.whatsapp_app_secret, body, request.headers.get("x-hub-signature-256", "")):
                service.monitor.count("webhook_refused")
                raise HTTPException(401, "The signature is missing or wrong.")
            if service.channel.take(body):
                after.add_task(_run, "WhatsApp", service.channel.work_and_send)
            return {"ok": True}

    # -- ops console ----------------------------------------------------------------------

    @app.get("/api/ops/sign-in")
    def sign_in_hint() -> dict:
        """What the sign-in page should show: a name field, and the public demo password. Never any other password."""
        return {"names": auth.has_names, "demo_password": DEMO_PASSWORD if config.ops_password == DEMO_PASSWORD else None}

    @app.post("/api/ops/sign-in")
    def sign_in(body: SignIn, request: Request, response: Response) -> dict:
        if not auth.enabled:
            raise HTTPException(503, "The console has no password yet. Set OPS_PASSWORD on the server.")
        audit = partial(_audit, service, body.name.strip().lower() if auth.has_names else "")
        if auth.too_many_tries(caller(request)):
            raise HTTPException(429, "Too many wrong passwords. Try again in 5 minutes.")
        cookie = auth.sign_in(body.password, body.name, caller(request))
        if cookie is None:
            audit("SIGN_IN_FAILED")
            raise HTTPException(401, "Wrong name or password." if auth.has_names else "Wrong password.")
        audit("SIGNED_IN")
        https = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
        response.set_cookie(COOKIE, cookie, max_age=HOURS * 3600, httponly=True, samesite="strict", secure=https)
        return {"ok": True}

    def signed_in(ops_session: str | None = Cookie(None)) -> str:
        """Who is asking. Every console endpoint below needs it."""
        name = auth.who(ops_session)
        if name is None:
            raise HTTPException(401, "Please sign in.")
        return name

    def may(role: str):
        """For endpoints that not everybody may use. Hands over the name, as signed_in does."""
        def check(name: str = Depends(signed_in)) -> str:
            if not auth.may(name, role):
                raise HTTPException(403, f"Your login may not do this. It needs the role {role}.")
            return name
        return check
    agent, admin = may("agent"), may("admin")
    is_demo = config.ops_password == DEMO_PASSWORD  # everybody has this password, so it cannot delete anything
    people = [*auth.names, *([SHARED] if config.ops_password else [])]
    workers = [name for name in people if auth.may(name, "agent")]  # who a case can be given to

    ops = APIRouter(prefix="/api/ops", dependencies=[Depends(signed_in)])

    @ops.get("/me")
    def me(name: str = Depends(signed_in)) -> dict:
        return {"name": name or SHARED, "role": auth.role(name), "people": people, "workers": workers, "sla_minutes": config.desk_sla_minutes,
                "sample": config.sample_data, "start": SAMPLE if config.sample_data else desk.best_view(),
                "environment": config.app_env, "can_try": bool(config.tms_api_key) and not in_production,
                "may_delete": auth.may(name, "admin") and not (is_demo and not name)}

    @ops.get("/system")
    def system() -> dict:
        return desk.system()

    @ops.get("/audit")
    def audit_log(before: int = 0, _: str = Depends(admin)) -> dict:
        return {"entries": desk.audit_log(before)}

    @ops.post("/sign-out")
    def sign_out(response: Response) -> dict:
        response.delete_cookie(COOKIE)
        return {"ok": True}

    @ops.get("/conversations")
    def list_conversations(status: str = "", reason: str = "", language: str = "", brand: str = "",
                           search: str = "", source: Literal["pilot", "test", "demo"] = "pilot", only: Literal["", "mine", "late"] = "",
                           limit: Annotated[int, Query(ge=1, le=1000)] = 100, by: str = Depends(signed_in)) -> dict:
        return desk.conversations(status=status, reason=reason, language=language, brand=brand, search=search, source=source, only=only, by=by,
                                  limit=limit)

    @ops.get("/metrics")
    def metrics(source: Literal["pilot", "test", "demo"] = "pilot") -> dict:
        return desk.metrics(source)

    @ops.get("/dashboard")
    def dashboard(source: Literal["pilot", "test", "demo"] = "pilot") -> dict:
        return desk.dashboard(source)

    @ops.get("/brands")
    def brands() -> dict:
        return desk.brands()

    @ops.post("/brands")
    def set_brand(body: BrandChoice, by: str = Depends(admin)) -> dict:
        desk.set_brand(**body.model_dump(), by=by)
        return desk.brands()

    @ops.post("/brands/add")
    def add_brand(body: BrandName, by: str = Depends(admin)) -> dict:
        return {"added": desk.add_brand(body.name, by), **desk.brands()}

    @ops.post("/brands/remove")
    def remove_brand(body: BrandName, by: str = Depends(admin)) -> dict:
        desk.remove_brand(body.name, by)
        return desk.brands()

    @ops.post("/brands/try")
    def try_brand(body: BrandTrial) -> dict:
        """What the agent would say with these settings. Nothing is saved."""
        return desk.try_brand(**body.model_dump())

    @ops.get("/conversations/{conversation_id}")
    def one_conversation(conversation_id: str) -> dict:
        return desk.conversation(conversation_id)

    @ops.post("/conversations/{conversation_id}/messages")
    def desk_message(conversation_id: str, body: DeskMessage, by: str = Depends(agent)) -> dict:
        desk.send(conversation_id, body.text, body.sure, by)
        return desk.conversation(conversation_id)

    @ops.post("/conversations/{conversation_id}/actions")
    def desk_action(conversation_id: str, body: DeskAction, by: str = Depends(agent)) -> dict:
        desk.act(conversation_id, body.action, body.date, body.slot, by, body.address and body.address.model_dump())
        return desk.conversation(conversation_id)

    @ops.post("/conversations/{conversation_id}/assign")
    def assign(conversation_id: str, body: Assignment, by: str = Depends(agent)) -> dict:
        desk.assign(conversation_id, body.to, workers, by)
        return desk.conversation(conversation_id)

    @ops.post("/conversations/{conversation_id}/chat-link")
    def make_link(conversation_id: str, by: str = Depends(agent)) -> dict:
        """The only answer that holds a link's key."""
        return desk.make_link(conversation_id, by)

    @ops.post("/conversations/{conversation_id}/revoke-links")
    def revoke_links(conversation_id: str, by: str = Depends(agent)) -> dict:
        return {"revoked": desk.revoke_links(conversation_id, by)}

    @ops.post("/conversations/{conversation_id}/delete-personal-data")
    def delete_personal_data(conversation_id: str, by: str = Depends(admin)) -> dict:
        if is_demo and not by:
            raise HTTPException(403, "The public demo login cannot delete anything.")
        desk.forget(conversation_id, by)
        return desk.conversation(conversation_id)

    @ops.post("/conversations/{conversation_id}/notes")
    def add_note(conversation_id: str, body: NewNote, by: str = Depends(agent)) -> dict:
        desk.add_note(conversation_id, body.text, by)
        return desk.conversation(conversation_id)

    @ops.post("/conversations/{conversation_id}/priority")
    def set_priority(conversation_id: str, body: CasePriority, by: str = Depends(agent)) -> dict:
        desk.set_priority(conversation_id, body.priority, by)
        return desk.conversation(conversation_id)

    @ops.post("/conversations/{conversation_id}/{step}")
    def change_owner(conversation_id: str, step: Literal["take-over", "hand-back", "resolve"], body: CaseStep | None = None,
                     by: str = Depends(agent)) -> dict:
        """409 with the owner's name if a colleague has it. Sent again with `take_from`, it is taken from them."""
        body = body or CaseStep()
        {"take-over": partial(desk.take_over, take_from=body.take_from), "hand-back": desk.hand_back,
         "resolve": partial(desk.resolve, resolution=body.resolution)}[step](conversation_id, by)
        return desk.conversation(conversation_id)

    @ops.get("/given-up")
    def given_up() -> dict:
        return desk.given_up()

    @ops.post("/given-up/{kind}/{item}/{step}")
    def decide(kind: Literal["writes", "webhooks"], item: str, step: Literal["again", "set-aside"], by: str = Depends(agent)) -> dict:
        desk.decide(kind, item, step == "again", by)
        return desk.given_up()

    @ops.post("/test-shipments")
    def test_shipment(body: TestShipment, by: str = Depends(agent)) -> dict:
        """Create a fresh failed delivery in the sandbox and contact the customer at once."""
        if not config.tms_api_key:
            raise NotAllowed("Set TMS_API_KEY on the server to create test shipments.")
        if in_production:
            raise NotAllowed("Test deliveries cannot be made in production.")
        if body.brand and not any(b["name"] == body.brand and b["active"] for b in desk.brands()["brands"]):
            raise NotAllowed("That brand is not on the list.")
        for_everyone.check()  # they all share our 30 TMS requests a minute
        try:
            ndr = service.tms(config.tms_api_key).create_test_ndr(body.reason, body.language, "Asha Kumar")
            if body.brand:  # the sandbox picks one of its own, and cannot be asked for another
                ndr["brand"] = body.brand
            conversation_id, _ = service.start(ndr["awb"], config.tms_api_key, ndr=ndr, source="test")
        except TmsError as exc:
            log.warning("test shipment failed: %s", exc)
            raise HTTPException(502, "The TMS did not answer. Please try again.") from None
        return {"id": conversation_id, **desk.make_link(conversation_id, by)}

    app.include_router(ops)

    # -- hooks for the contest's automated tests ---------------------------------------------

    if config.eval_hooks_enabled:
        @app.post("/api/eval/conversations")
        def eval_start(request: StartRequest, http: Request) -> dict:
            per_caller.check(caller(http))
            try:
                with hook():
                    conversation_id, texts = service.start(request.awb, request.tms_api_key, source="test", standard_rules=True)
            except TmsError as exc:
                log.warning("could not read the NDR: %s", exc)
                raise HTTPException(502, "The TMS did not return the NDR") from None
            return {"conversation_id": conversation_id, "messages": [{"text": t} for t in texts]}

        @app.post("/api/eval/conversations/{conversation_id}/messages")
        def eval_message(conversation_id: str, request: MessageRequest, http: Request) -> dict:
            allow_message(conversation_id, http)
            with hook():
                return {"messages": [{"text": t} for t in service.receive(conversation_id, request.text)]}

    return app


app = create_app()
