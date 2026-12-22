"""The web server. Endpoints are plain functions, so FastAPI runs each in a thread."""
import logging
import threading
from contextlib import asynccontextmanager
from datetime import date as Date, timedelta
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .auth import COOKIE, HOURS, Auth
from .config import Settings, settings
from .db import Database
from .desk import Desk, NeedsConfirmation, NotAllowed
from .masking import MaskingFilter
from .service import NotFound, Service
from .tms import TmsClient, TmsError

handler = logging.StreamHandler()
handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
handler.addFilter(MaskingFilter())
logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger(__name__)

STATIC = Path(__file__).parent / "static"
WORKER_SECONDS, POLL_SECONDS = 30, 60
MAX_BODY = 64 * 1024
Reason = Literal["CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "FUTURE_DELIVERY_REQUESTED", "CUSTOMER_REFUSED", "COD_NOT_READY"]


class StartRequest(BaseModel):
    awb: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    tms_api_key: str = Field(min_length=1, max_length=200)


class MessageRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class DeskMessage(MessageRequest):
    sure: bool = False


class SignIn(BaseModel):
    password: str = Field(max_length=200)


class DeskAction(BaseModel):
    action: Literal["reattempt", "rto"]
    date: Date | None = None
    slot: Literal["morning", "afternoon", "evening"] | None = None


class TestShipment(BaseModel):
    reason: Reason
    language: Literal["en", "hi", "ta"]


def _every(seconds: int, stop: threading.Event, *jobs) -> None:
    """Run the jobs for ever. One that fails is logged and tried again next time."""
    while not stop.wait(seconds):
        for job in jobs:
            try:
                job()
            except TmsError as exc:
                log.warning("background job stopped by the TMS: %s", exc)
            except Exception:
                log.exception("background job failed")


def create_app(config: Settings = settings, service: Service | None = None) -> FastAPI:
    service = service or Service(
        Database(config.database_url), lambda key: TmsClient(config.tms_base_url, key),
        timedelta(minutes=config.reminder_after_minutes))
    desk, auth = Desk(service), Auth(config.ops_password, config.app_secret)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        stop = threading.Event()

        def background(seconds: int, *jobs) -> None:
            threading.Thread(target=_every, args=(seconds, stop, *jobs), daemon=True).start()

        if config.worker_enabled:
            background(WORKER_SECONDS, service.finish_pending_writes, service.send_due_reminders)
            if config.tms_api_key:
                background(POLL_SECONDS, lambda: service.poll_ndrs(config.tms_api_key, max_contacts=config.max_auto_contacts))
        yield
        stop.set()

    app = FastAPI(title="Dellivery NDR Rescue", lifespan=lifespan)
    app.state.service = service

    @app.middleware("http")
    async def limits_and_headers(request: Request, call_next):
        if request.method == "POST":
            # Counted as it arrives, because some clients stream without a Content-Length.
            body = bytearray()
            async for chunk in request.stream():
                body += chunk
                if len(body) > MAX_BODY:
                    return JSONResponse({"detail": "Request body too large"}, 413)
            request._body = bytes(body)  # where Starlette keeps a body that was already read
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"  # chat links are private
        if not request.url.path.startswith("/docs"):
            response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
        return response

    @app.exception_handler(NotFound)
    def not_found(_: Request, __: NotFound) -> JSONResponse:
        return JSONResponse({"detail": "Not found"}, 404)

    @app.exception_handler(NotAllowed)
    def not_allowed(_: Request, exc: NotAllowed) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, 409)

    @app.exception_handler(NeedsConfirmation)
    def needs_confirmation(_: Request, exc: NeedsConfirmation) -> JSONResponse:
        return JSONResponse({"detail": str(exc), "confirm": True}, 409)

    # -- pages --------------------------------------------------------------------

    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/", include_in_schema=False)
    def home() -> RedirectResponse:
        return RedirectResponse("/console")

    @app.get("/console", include_in_schema=False)
    def console_page() -> FileResponse:
        return FileResponse(STATIC / "console.html")

    @app.get("/chat/{conversation_id}", include_in_schema=False)
    def chat_page(conversation_id: str) -> FileResponse:
        return FileResponse(STATIC / "chat.html")

    @app.get("/health")
    def health() -> dict:
        with service.db.engine.connect():
            return {"status": "ok"}

    # -- the customer's chat. The long random id in the link is the key to it. ----------

    @app.get("/api/chat/{conversation_id}")
    def chat_messages(conversation_id: str) -> dict:
        c = desk.conversation(conversation_id)
        return {"brand": c["brand"], "item": c["order"]["item"], "closed": c["status"] == "opted_out",
                "messages": [{"id": m["id"], "mine": m["sender"] == "customer", "text": m["text"], "at": m["at"]} for m in c["messages"]]}

    @app.post("/api/chat/{conversation_id}/messages")
    def chat_send(conversation_id: str, request: MessageRequest) -> dict:
        service.receive(conversation_id, request.text)
        return chat_messages(conversation_id)

    # -- ops console ----------------------------------------------------------------------

    @app.post("/api/ops/sign-in")
    def sign_in(body: SignIn, request: Request, response: Response) -> dict:
        if not auth.enabled:
            raise HTTPException(503, "The console has no password yet. Set OPS_PASSWORD on the server.")
        if auth.too_many_tries():
            raise HTTPException(429, "Too many wrong passwords. Try again in 5 minutes.")
        cookie = auth.sign_in(body.password)
        if cookie is None:
            raise HTTPException(401, "Wrong password.")
        https = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
        response.set_cookie(COOKIE, cookie, max_age=HOURS * 3600, httponly=True, samesite="strict", secure=https)
        return {"ok": True}

    def signed_in(ops_session: str | None = Cookie(None)) -> None:
        if not auth.valid(ops_session):
            raise HTTPException(401, "Please sign in.")

    ops = APIRouter(prefix="/api/ops", dependencies=[Depends(signed_in)])

    @ops.post("/sign-out")
    def sign_out(response: Response) -> dict:
        response.delete_cookie(COOKIE)
        return {"ok": True}

    @ops.get("/conversations")
    def list_conversations(status: str = "", reason: str = "", language: str = "", brand: str = "",
                           search: str = "", source: Literal["pilot", "test"] = "pilot") -> dict:
        return desk.conversations(status=status, reason=reason, language=language, brand=brand, search=search, source=source)

    @ops.get("/metrics")
    def metrics(source: Literal["pilot", "test"] = "pilot") -> dict:
        return desk.metrics(source)

    @ops.get("/conversations/{conversation_id}")
    def one_conversation(conversation_id: str) -> dict:
        return desk.conversation(conversation_id)

    @ops.post("/conversations/{conversation_id}/messages")
    def desk_message(conversation_id: str, body: DeskMessage) -> dict:
        desk.send(conversation_id, body.text, body.sure)
        return desk.conversation(conversation_id)

    @ops.post("/conversations/{conversation_id}/actions")
    def desk_action(conversation_id: str, body: DeskAction) -> dict:
        desk.act(conversation_id, body.action, body.date, body.slot)
        return desk.conversation(conversation_id)

    @ops.post("/conversations/{conversation_id}/{step}")
    def change_owner(conversation_id: str, step: Literal["take-over", "hand-back", "resolve"]) -> dict:
        {"take-over": desk.take_over, "hand-back": desk.hand_back, "resolve": desk.resolve}[step](conversation_id)
        return desk.conversation(conversation_id)

    @ops.post("/test-shipments")
    def test_shipment(body: TestShipment) -> dict:
        """Create a fresh failed delivery in the sandbox and contact the customer at once."""
        if not config.tms_api_key:
            raise NotAllowed("Set TMS_API_KEY on the server to create test shipments.")
        try:
            ndr = service.tms(config.tms_api_key).create_test_ndr(body.reason, body.language, "Asha Kumar")
            conversation_id, _ = service.start(ndr["awb"], config.tms_api_key, ndr=ndr, source="test")
        except TmsError as exc:
            log.warning("test shipment failed: %s", exc)
            raise HTTPException(502, "The TMS did not answer. Please try again.") from None
        return {"id": conversation_id}

    app.include_router(ops)

    # -- hooks for the contest's automated tests ---------------------------------------------

    if config.eval_hooks_enabled:
        @app.post("/api/eval/conversations")
        def eval_start(request: StartRequest) -> dict:
            try:
                conversation_id, texts = service.start(request.awb, request.tms_api_key, source="test")
            except TmsError as exc:
                log.warning("could not read the NDR: %s", exc)
                raise HTTPException(502, "The TMS did not return the NDR") from None
            return {"conversation_id": conversation_id, "messages": [{"text": t} for t in texts]}

        @app.post("/api/eval/conversations/{conversation_id}/messages")
        def eval_message(conversation_id: str, request: MessageRequest) -> dict:
            return {"messages": [{"text": t} for t in service.receive(conversation_id, request.text)]}

    return app


app = create_app()
