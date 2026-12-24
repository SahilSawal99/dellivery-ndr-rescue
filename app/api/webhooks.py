"""News from the TMS and from WhatsApp. Both are checked, stored and answered at once; the work is done later."""
import hmac
import logging
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from fastapi.responses import PlainTextResponse

from .. import webhooks, whatsapp
from ..background import _run
from ..limits import caller
from ..service import NotFound
from .site import WHATSAPP_PATH, Site

log = logging.getLogger(__name__)


async def raw_body(request: Request) -> bytes:
    """As it was sent, because a signature is about the exact bytes."""
    return await request.body()


def routes(site: Site) -> APIRouter:
    api, config, service, webhook_part = APIRouter(), site.config, site.service, site.webhook_part

    @api.post("/api/webhooks/tms/{part}", status_code=202)
    def tms_webhook(part: str, body: Annotated[bytes, Depends(raw_body)], request: Request) -> dict:
        """Stored and answered at once. The background job then asks the TMS what happened."""
        site.per_caller.check(caller(request))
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
        @api.get(WHATSAPP_PATH, include_in_schema=False)
        def whatsapp_hello(request: Request) -> Response:
            """Meta asks once, while the webhook is set up, whether this address is really ours."""
            asked = request.query_params
            known = hmac.compare_digest(asked.get("hub.verify_token", "").encode(), config.whatsapp_verify_token.encode())
            if asked.get("hub.mode") != "subscribe" or not config.whatsapp_verify_token or not known:
                raise HTTPException(403, "Wrong verify token.")
            return PlainTextResponse(asked.get("hub.challenge", "")[:200])

        @api.post(WHATSAPP_PATH)
        def whatsapp_webhook(body: Annotated[bytes, Depends(raw_body)], request: Request, after: BackgroundTasks) -> dict:
            """Stored and answered at once; the reply is worked out right after. All customers come through here, so no limit per caller."""
            if not whatsapp.is_signed(config.whatsapp_app_secret, body, request.headers.get("x-hub-signature-256", "")):
                service.monitor.count("webhook_refused")
                raise HTTPException(401, "The signature is missing or wrong.")
            if service.channel.take(body):
                after.add_task(_run, "WhatsApp", service.channel.work_and_send)
            return {"ok": True}
    return api
