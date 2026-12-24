"""Figures, the state of everything we depend on, the audit log, and work that was given up."""
from typing import Literal

from fastapi import APIRouter, Depends

from .site import Site


def routes(site: Site) -> APIRouter:
    ops, desk, agent, admin = site.ops(), site.desk, site.may("agent"), site.may("admin")

    @ops.get("/metrics")
    def metrics(source: Literal["pilot", "test", "demo"] = "pilot") -> dict:
        return desk.metrics(source)

    @ops.get("/dashboard")
    def dashboard(source: Literal["pilot", "test", "demo"] = "pilot") -> dict:
        return desk.dashboard(source)

    @ops.get("/system")
    def system() -> dict:
        return desk.system()

    @ops.get("/audit")
    def audit_log(before: int = 0, _: str = Depends(admin)) -> dict:
        return {"entries": desk.audit_log(before)}

    @ops.get("/given-up")
    def given_up() -> dict:
        return desk.given_up()

    @ops.post("/given-up/{kind}/{item}/{step}")
    def decide(kind: Literal["writes", "webhooks"], item: str, step: Literal["again", "set-aside"], by: str = Depends(agent)) -> dict:
        desk.decide(kind, item, step == "again", by)
        return desk.given_up()
    return ops
