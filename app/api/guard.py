"""Around every request: one log line, a limit on its size, safe headers, and errors that give nothing away."""
import logging
import time
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.requests import ClientDisconnect

from .. import logs
from ..desk import NeedsConfirmation, NotAllowed, Taken
from ..service import NotFound
from ..shared import Busy
from .pages import VERSION
from .site import WHATSAPP_PATH, Site

log = logging.getLogger(__name__)
MAX_BODY, WHATSAPP_BODY = 64 * 1024, 3 * 1024 * 1024  # Meta sends up to 3 MB at once


def _from_elsewhere(request: Request) -> bool:
    """
    Did another website make the browser send this? The cookie is SameSite=Strict, so it would
    not come along anyway; this is the second lock. A script outside a browser sends neither header.
    """
    site, origin = request.headers.get("sec-fetch-site", ""), request.headers.get("origin", "")
    return site not in ("", "same-origin", "none") or bool(origin and urlsplit(origin).netloc != request.headers.get("host", ""))


def protect(app: FastAPI, site: Site) -> None:
    service, pace = site.service, site.pace

    @app.middleware("http")
    async def log_and_catch(request: Request, call_next):
        """One log line per request, and a readable answer when something unexpected breaks."""
        request_id, started = logs.new_request_id(), time.monotonic()
        logs.request_id.set(request_id)
        try:
            response = await limits_and_headers(request, call_next)
        except ClientDisconnect:
            response = JSONResponse({"detail": "The caller hung up"}, 499)  # nobody reads it, and it is no fault of ours
        except Exception:
            log.exception("request failed")
            service.monitor.count("server_error")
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
