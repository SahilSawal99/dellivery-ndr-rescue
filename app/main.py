"""The web server. Endpoints are plain functions, so FastAPI runs each in a thread."""
import logging
import threading
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .config import Settings, settings
from .db import Database
from .masking import MaskingFilter
from .service import NotFound, Service
from .tms import TmsClient, TmsError

handler = logging.StreamHandler()
handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
handler.addFilter(MaskingFilter())
logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger(__name__)

WORKER_SECONDS = 30


class StartRequest(BaseModel):
    awb: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    tms_api_key: str = Field(min_length=1, max_length=200)


class MessageRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


def _worker(service: Service, stop: threading.Event) -> None:
    while not stop.wait(WORKER_SECONDS):
        for job in (service.finish_pending_writes, service.send_due_reminders):
            try:
                job()
            except Exception:
                log.exception("background job %s failed", job.__name__)


def create_app(config: Settings = settings, service: Service | None = None) -> FastAPI:
    service = service or Service(
        Database(config.database_url), lambda key: TmsClient(config.tms_base_url, key),
        timedelta(minutes=config.reminder_after_minutes))

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        stop = threading.Event()
        if config.worker_enabled:
            threading.Thread(target=_worker, args=(service, stop), daemon=True).start()
        yield
        stop.set()

    app = FastAPI(title="Dellivery NDR Rescue", lifespan=lifespan)
    app.state.service = service

    @app.get("/health")
    def health() -> dict:
        with service.db.engine.connect():
            return {"status": "ok"}

    if config.eval_hooks_enabled:
        @app.post("/api/eval/conversations")
        def eval_start(request: StartRequest) -> dict:
            try:
                conversation_id, texts = service.start(request.awb, request.tms_api_key, check_phone_opt_out=False)
            except NotFound:
                raise HTTPException(404, "No NDR for that AWB") from None
            except TmsError as exc:
                log.warning("could not read the NDR: %s", exc)
                raise HTTPException(502, "The TMS did not return the NDR") from None
            return {"conversation_id": conversation_id, "messages": [{"text": t} for t in texts]}

        @app.post("/api/eval/conversations/{conversation_id}/messages")
        def eval_message(conversation_id: str, request: MessageRequest) -> dict:
            try:
                return {"messages": [{"text": t} for t in service.receive(conversation_id, request.text)]}
            except NotFound:
                raise HTTPException(404, "No such conversation") from None

    return app


app = create_app()
