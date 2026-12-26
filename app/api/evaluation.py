"""The hooks for the contest's automated tests. Their addresses and fields may not change."""
import logging
import threading
from contextlib import contextmanager

from fastapi import APIRouter, HTTPException, Request

from ..limits import caller
from ..service import NotFound
from ..tms import TmsError
from .models import MessageRequest, StartRequest
from .site import Site

log = logging.getLogger(__name__)
HOOKS_AT_ONCE = 100  # the test hooks take any TMS key, so they may never use up all the threads


def routes(site: Site) -> APIRouter:
    api, service = APIRouter(), site.service
    hooks_free = threading.BoundedSemaphore(HOOKS_AT_ONCE)

    @contextmanager
    def hook():
        if not hooks_free.acquire(blocking=False):
            raise HTTPException(429, "Too many requests at once. Please try again.", {"Retry-After": "5"})
        try:
            yield
        finally:
            hooks_free.release()

    @api.post("/api/eval/conversations")
    def eval_start(request: StartRequest, http: Request) -> dict:
        site.per_caller.check(caller(http))
        try:
            with hook():
                conversation_id, texts = service.start(request.awb, request.tms_api_key, source="test", standard_rules=True)
        except TmsError as exc:
            log.warning("could not read the NDR: %s", exc)
            raise HTTPException(502, "The TMS did not return the NDR") from None
        return {"conversation_id": conversation_id, "messages": [{"text": t} for t in texts]}

    @api.post("/api/eval/conversations/{conversation_id}/messages")
    def eval_message(conversation_id: str, request: MessageRequest, http: Request) -> dict:
        site.allow_message(conversation_id, http)
        if not service.is_a_test(conversation_id):  # a real customer's chat has its own way in
            raise NotFound(conversation_id)
        with hook():
            return {"messages": [{"text": t} for t in service.receive(conversation_id, request.text)]}

    return api
