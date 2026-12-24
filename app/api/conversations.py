"""The desk's work on conversations. What may happen is decided in desk.py; here is only who may ask."""
import logging
from functools import partial
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from ..desk import NotAllowed
from ..tms import TmsError
from .models import Assignment, CasePriority, CaseStep, DeskAction, DeskMessage, NewNote, TestShipment
from .site import Site

log = logging.getLogger(__name__)


def routes(site: Site) -> APIRouter:
    ops, config, service, desk, signed_in = site.ops(), site.config, site.service, site.desk, site.signed_in
    agent, admin = site.may("agent"), site.may("admin")
    for_everyone = service.limit("test shipments", 10)  # a minute

    @ops.get("/conversations")
    def list_conversations(status: str = "", reason: str = "", language: str = "", brand: str = "",
                           search: str = "", source: Literal["pilot", "test", "demo"] = "pilot", only: Literal["", "mine", "late"] = "",
                           limit: Annotated[int, Query(ge=1, le=1000)] = 100, by: str = Depends(signed_in)) -> dict:
        return desk.conversations(status=status, reason=reason, language=language, brand=brand, search=search, source=source, only=only, by=by,
                                  limit=limit)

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
        desk.assign(conversation_id, body.to, site.workers, by)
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
        if site.is_demo and not by:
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

    @ops.post("/test-shipments")
    def test_shipment(body: TestShipment, by: str = Depends(agent)) -> dict:
        """Create a fresh failed delivery in the sandbox and contact the customer at once."""
        if not config.tms_api_key:
            raise NotAllowed("Set TMS_API_KEY on the server to create test shipments.")
        if site.in_production:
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
    return ops
