"""Figures, the state of everything we depend on, the audit log, and work that was given up."""
from datetime import date as Date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import Field, StringConstraints

from .. import dates
from ..charts import PICKS
from .models import NO_NUL, Finding, NewConsent, Numbers, Pause
from .site import Site

Source = Literal["pilot", "test", "demo"]
Brand = Annotated[str, Query(max_length=100, pattern=NO_NUL)]
Day = Annotated[Date, Field(ge=Date(2020, 1, 1), le=Date(2100, 1, 1))]
Picked = Annotated[str, StringConstraints(max_length=150, pattern=NO_NUL)]


def routes(site: Site) -> APIRouter:
    ops, desk, agent, admin = site.ops(), site.desk, site.may("agent"), site.may("admin")

    @ops.get("/metrics")
    def metrics(source: Source = "pilot", brand: Brand = "", since: Day | None = None, until: Day | None = None) -> dict:
        return desk.metrics(source, brand, since, until)

    @ops.get("/dashboard")
    def dashboard(source: Source = "pilot", brand: Brand = "", since: Day | None = None, until: Day | None = None) -> dict:
        """The days are days in India, both included, and count when the parcel came to us."""
        return desk.dashboard(source, brand, since, until)

    @ops.get("/cases")
    def cases(source: Source = "pilot", brand: Brand = "", since: Day | None = None, until: Day | None = None,
              pick: Annotated[list[Picked] | None, Query(max_length=len(PICKS))] = None,
              limit: Annotated[int, Query(ge=1, le=200)] = 20) -> dict:
        """The cases behind a part of a chart, each in a few sentences. `pick` is what was clicked, such as `stage:booked`; several must all fit."""
        picks = [(by, value) for by, _, value in (one.partition(":") for one in pick or [])]
        if any(by not in PICKS or not value for by, value in picks):
            raise HTTPException(422, f"A pick is one of {', '.join(PICKS)}, a colon and a value.")
        return desk.cases(source, brand, since, until, picks, limit)

    @ops.get("/pilot")
    def pilot(source: Literal["pilot", "test"] = "pilot") -> dict:
        """Is the agent paused, what went wrong, and how the pilot compares with before."""
        return site.pilot.report_card(desk.metrics(source, site.config.pilot_brand if source == "pilot" else ""), source, site.config)

    @ops.post("/automation")
    def automation(body: Pause, by: str = Depends(admin)) -> dict:
        """Stop the agent, or let it go on. STOP and changes that are not confirmed yet are always worked on."""
        site.not_the_public_login(by, "pause the agent")
        site.pilot.pause(body.reason or "no reason given", by) if body.paused else site.pilot.resume(by)
        return {"paused": site.pilot.paused()}

    @ops.post("/incidents/{incident_id}/close")
    def close_incident(incident_id: Annotated[int, Path(ge=1, le=2**31 - 1)], body: Finding, by: str = Depends(admin)) -> dict:
        site.not_the_public_login(by, "close an incident")
        site.pilot.close(incident_id, body.finding, by)
        return site.pilot.incidents()

    @ops.get("/daily")
    def daily(source: Literal["pilot", "test"] = "pilot", days: Annotated[int, Query(ge=1, le=31)] = 7) -> dict:
        """One line for each day in India, today first."""
        return {"days": site.daily.days(dates.today(), days, source, site.config.pilot_brand if source == "pilot" else "")}

    @ops.get("/consents")
    def consents() -> dict:
        """How many people's yes to WhatsApp is recorded. Whose, nobody can read back: only hashes are stored."""
        return site.consents.figures()

    @ops.post("/consents")
    def record_consents(body: NewConsent, by: str = Depends(admin)) -> dict:
        site.not_the_public_login(by, "record a consent")
        return site.consents.record(body.numbers, body.source, body.agreed_on, by)

    @ops.post("/consents/withdraw")
    def withdraw_consents(body: Numbers, by: str = Depends(admin)) -> dict:
        site.not_the_public_login(by, "change a consent")
        return site.consents.withdraw(body.numbers, by)

    @ops.get("/system")
    def system() -> dict:
        return desk.system()

    @ops.get("/audit")
    def audit_log(before: Annotated[int, Query(ge=0, le=2**31 - 1)] = 0, _: str = Depends(admin)) -> dict:
        return {"entries": desk.audit_log(before)}

    @ops.get("/given-up")
    def given_up() -> dict:
        return desk.given_up()

    @ops.post("/given-up/{kind}/{item}/{step}")
    def decide(kind: Literal["writes", "webhooks"], item: str, step: Literal["again", "set-aside"], by: str = Depends(agent)) -> dict:
        desk.decide(kind, item, step == "again", by)
        return desk.given_up()
    return ops
