"""The customer's chat. The key in their link opens it, and only this one (links.py)."""
from datetime import date as Date

from fastapi import APIRouter, Depends, Request

from ..replies import when
from ..service import SAMPLE, NotFound
from .models import MessageRequest
from .site import Site


def routes(site: Site) -> APIRouter:
    api, service, desk, opened_chat = APIRouter(), site.service, site.desk, site.opened_chat

    @api.get("/api/chat")
    def chat_messages(conversation_id: str = Depends(opened_chat)) -> dict:
        c = desk.conversation(conversation_id)
        if c["forgotten"]:
            raise NotFound(conversation_id)
        booked = c["booked"] if c["outcome"] in ("", "booked", "out_for_delivery") else None  # what the TMS confirmed, never a wish
        if booked:
            booked = {**booked, "when": when(Date.fromisoformat(booked["date"]), booked["slot"], c["language"])}
        return {"brand": c["brand"], "booked": booked, "item": c["order"]["item"], "amount": c["order"]["amount"], "language": c["language"],
                "closed": c["status"] == "opted_out" or c["source"] == SAMPLE, "with_person": c["status"] == "human",
                "asked_for_person": c["status"] == "needs_desk", "suggestions": c["suggestions"],
                "messages": [{"id": m["id"], "from": m["sender"], "text": m["text"], "at": m["at"]} for m in c["messages"]]}

    @api.post("/api/chat/messages")
    def chat_send(body: MessageRequest, request: Request, conversation_id: str = Depends(opened_chat)) -> dict:
        site.allow_message(conversation_id, request)
        service.receive(conversation_id, body.text)
        return chat_messages(conversation_id)
    return api
