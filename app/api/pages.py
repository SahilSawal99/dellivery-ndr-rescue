"""The three pages, the front page's try-out, and what monitoring asks."""
import hashlib
import logging
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.exc import SQLAlchemyError

from ..limits import caller
from .models import Trial
from .site import Site

log = logging.getLogger(__name__)
STATIC = Path(__file__).parent.parent / "static"


def _version() -> str:
    """Changes when any file of the pages does."""
    return hashlib.sha256(b"".join(f.read_bytes() for f in sorted(STATIC.glob("*.*")))).hexdigest()[:12]


VERSION = _version()


def _page(name: str) -> tuple[str, str]:
    """The page, with the version in the address of each file it loads, and its ETag."""
    html = re.sub(r'(/static/[\w-]+\.(?:m?js|css|svg|webp))"', rf'\1?v={VERSION}"', (STATIC / name).read_text(encoding="utf-8"))
    return html, f'"{hashlib.sha256(html.encode()).hexdigest()[:16]}"'


def routes(site: Site) -> APIRouter:
    api, service, desk, in_production = APIRouter(), site.service, site.desk, site.in_production
    pages = {name: _page(name) for name in ("home.html", "console.html", "chat.html")}

    def page(name: str, request: Request) -> Response:
        html, etag = pages[name]
        same = request.headers.get("if-none-match", "").removeprefix("W/") == etag
        return Response(status_code=304, headers={"ETag": etag}) if same else HTMLResponse(html, headers={"ETag": etag})

    @api.get("/", include_in_schema=False)
    def home(request: Request) -> Response:
        """The front page is for visitors of the demo. In production only colleagues come here."""
        return RedirectResponse("/console") if in_production else page("home.html", request)

    if not in_production:
        visitors = service.limit("front page", 30)

        @api.post("/api/try")
        def try_agent(body: Trial, request: Request) -> dict:
            visitors.check(caller(request))
            return desk.try_agent(body.texts)

    @api.get("/console", include_in_schema=False)
    def console_page(request: Request) -> Response:
        return page("console.html", request)

    @api.get("/chat", include_in_schema=False)
    @api.get("/chat/{old}", include_in_schema=False)  # our first links looked like this; the page says that they have ended
    def chat_page(request: Request) -> Response:
        return page("chat.html", request)

    @api.get("/health")
    async def health() -> dict:
        """For the host's frequent checks. Needs no thread and no database, so a slow TMS cannot make us look dead."""
        return {"status": "ok"}

    @api.get("/ready")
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
    return api
