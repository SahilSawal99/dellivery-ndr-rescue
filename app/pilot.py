"""
Stopping the agent, and what makes it stop: the rules of a pilot with real customers.

Paused, it writes to nobody by itself. Nobody new is contacted, nobody is reminded, and who
writes is passed to a person. STOP still counts, and a change that the TMS has not confirmed is
still cleared up, because leaving it open would be the greater risk. The contest's test
conversations are not touched.

A serious incident pauses the agent at once. It can only go on when somebody has looked into
each of them. Nothing here ever makes a pilot larger: that is a person's decision.

With AUTO_STOP, which is on in production, the server pauses the agent itself when the TMS or
WhatsApp breaks down. Only a person lets it go on. And in production nobody new is contacted
until everything on the list in `missing` is there.
"""
from datetime import timedelta
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import func, select

from .config import PRODUCTION, Settings
from .db import Conversation, Incident, Switch, TmsWrite, utc
from .desk_core import DeskCore, NotAllowed, iso
from .service import SAMPLE, SHARED, NotFound

PAUSE = "agent paused"
SHOWN = ("id", "conversation_id", "awb", "kind", "note", "by", "closed_by", "finding", "stopped")
STOPS = {  # these pause the agent
    "wrong_booking": "A booking that the customer did not want",
    "duplicate_booking": "The same parcel booked twice",
    "privacy": "Somebody saw personal data that was not theirs to see",
    "unauthorised": "Something was done that nobody had allowed",
    "wrong_message": "The agent told a customer something wrong, or wrote after STOP",
    "integration": "The TMS or WhatsApp did not do what it had confirmed",
}
SANDBOX_HOST = "d2fx6o52qv8n2b.cloudfront.net"
# When the server pauses the agent itself: at least so many calls in the last hour, of which more than half failed.
ENOUGH_CALLS = {"tms": 20, "whatsapp": 5}
TOO_MANY_LOST = 3  # changes given up, or customers' messages that could not be answered
REST = timedelta(hours=1)  # after a person let it go on. The figures of the last hour still hold what was wrong before
KINDS = {**STOPS, "complaint": "The customer complained"}


class Pilot(DeskCore):
    def paused(self) -> dict[str, Any] | None:
        with self.db.session() as s:
            row = s.get(Switch, PAUSE)
            return {"reason": row.reason, "by": row.by, "at": iso(row.at)} if row and row.on else None

    def pause(self, reason: str, by: str = "") -> None:
        with self.db.session() as s:
            self._switch(s, True, reason, by)

    def resume(self, by: str = "") -> None:
        with self.db.session() as s:
            if left := s.scalar(select(func.count(Incident.id)).where(Incident.closed_at.is_(None), Incident.stopped)):
                raise NotAllowed(f"Serious incidents that are still open: {left}. Look into each of them first.")
            self._switch(s, False, "", by)

    def stop_if_unsafe(self) -> str:
        """Pause the agent if what it depends on is broken. Returns why, or nothing."""
        now = self.service._now()
        with self.db.session() as s:
            row = s.get(Switch, PAUSE)
            if row and (row.on or utc(row.at) > now - REST):
                return ""
            lost = s.scalar(select(func.count(TmsWrite.id)).where(TmsWrite.status == "dead", TmsWrite.tried_at > now - timedelta(days=1)))
        hour = self.service.monitor.figures(hours=1)
        broken = lambda name: hour[name]["calls"] >= ENOUGH_CALLS[name] and hour[name]["failed"] > hour[name]["calls"] / 2
        why = next((text for wrong, text in (
            (broken("tms"), "the TMS fails in more than half of our calls"),
            (broken("whatsapp"), "WhatsApp fails in more than half of our calls"),
            (lost >= TOO_MANY_LOST, f"{lost} changes were given up in one day"),
            (hour["whatsapp"]["unanswered"] >= TOO_MANY_LOST, "several customers' messages could not be answered"),
        ) if wrong), "")
        if why:
            self.pause(f"stopped by itself: {why}", "server")
        return why

    @staticmethod
    def needs(config: Settings) -> list[dict[str, Any]]:
        """What has to be there before real customers are contacted, as far as the settings show it. docs/pilot-readiness.md has the rest."""
        return [{"what": what, "done": bool(done)} for what, done in (
            ("A production server of its own, apart from the public demo", config.app_env == PRODUCTION),
            ("The production TMS, not the sandbox", config.tms_api_key and urlsplit(config.tms_base_url).hostname != SANDBOX_HOST),
            ("WhatsApp connected", config.whatsapp_token),
            ("Only customers whose consent is recorded", config.whatsapp_consent_required),
            ("One brand chosen", config.pilot_brand),
            ("The delivery rate from before the pilot", config.pilot_baseline_percent),
            ("A limit on how many customers are contacted", 0 < config.max_auto_contacts <= 500),
            ("The agent stops by itself when an integration breaks", config.auto_stop),
            ("Alerts reach the team's chat", config.alert_url),
        )]

    def _switch(self, s, on: bool, reason: str, by: str) -> None:
        row = s.get(Switch, PAUSE)
        if row is None:
            row = Switch(name=PAUSE)
            s.add(row)
        if bool(row.on) != on:
            self.service.audit(s, by, "AGENT_PAUSED" if on else "AGENT_RESUMED", detail=reason)
            row.on, row.reason, row.by, row.at = on, reason[:200], by or SHARED, self.service._now()

    def report(self, conversation_id: str, kind: str, note: str = "", by: str = "") -> bool:
        """Write down that something went wrong with this customer. True if the agent is paused because of it."""
        if kind not in KINDS:
            raise NotAllowed("Choose what happened.")
        with self.db.session() as s:
            c = self._get_to_change(s, conversation_id)
            stops = kind in STOPS and c.source == "pilot"  # a test shows how it works, and stops nothing
            s.add(Incident(conversation_id=c.id, awb=c.awb, kind=kind, note=note.replace("\x00", "").strip()[:1000], stopped=stops,
                           by=by or SHARED, at=self.service._now()))
            self.service._event(s, c, "INCIDENT_REPORTED", kind.replace("_", " "))
            self.service.audit(s, by, "INCIDENT_REPORTED", c.awb, kind)
            if stops:
                self._switch(s, True, f"incident: {KINDS[kind].lower()}", by)
            return stops

    def close(self, incident_id: int, finding: str, by: str = "") -> None:
        if not finding.strip():
            raise NotAllowed("Write what you found out, and what was done.")
        with self.db.session() as s:
            row = s.get(Incident, incident_id)
            if row is None or row.closed_at:
                raise NotFound(str(incident_id))
            row.closed_at, row.closed_by, row.finding = self.service._now(), by or SHARED, finding.replace("\x00", "").strip()[:1000]
            self.service.audit(s, by, "INCIDENT_CLOSED", row.awb, row.kind)

    def incidents(self, source: str = "pilot") -> dict[str, Any]:
        with self.db.session() as s:
            rows = s.execute(select(Incident).join(Conversation, Incident.conversation_id == Conversation.id).where(
                Conversation.source == source, Conversation.source != SAMPLE).order_by(Incident.id.desc())).scalars().all()
        counts = {kind: sum(r.kind == kind for r in rows) for kind in KINDS}
        return {"kinds": KINDS, "stops": list(STOPS), "counts": counts, "open": sum(r.closed_at is None for r in rows),
                "latest": [{**{name: getattr(r, name) for name in SHOWN}, "at": iso(r.at), "closed_at": iso(r.closed_at) if r.closed_at else None}
                           for r in rows[:50]]}

    def report_card(self, metrics: dict[str, Any], source: str, config: Settings) -> dict[str, Any]:
        """
        The pilot beside how it was before. The figure from before is typed in by a person (PILOT_BASELINE_PERCENT):
        we cannot know it, and without it nobody can say whether the agent helped.
        """
        before, now = float(config.pilot_baseline_percent) if config.pilot_baseline_percent else None, metrics["delivered_percent"]
        found = self.incidents(source)
        ended = metrics["outcomes"]["delivered"] + metrics["outcomes"]["failed_again"] + metrics["returned"]
        return {"paused": self.paused(), "incidents": found, "needs": self.needs(config),
                "brand": config.pilot_brand, "most_customers": config.max_auto_contacts,
                "contacted": metrics["contacted"], "baseline_percent": before, "delivered_percent": now if ended else None,
                "better_by": round(now - before, 1) if before is not None and ended else None, "known_results": ended,
                "median_hours_to_delivery": metrics["recovery"]["median_hours"], "handed_to_desk_percent": metrics["handed_to_desk_percent"],
                "cost_per_delivered": metrics["cost_per_delivered"], "complaints": found["counts"]["complaint"],
                "wrong_actions": sum(found["counts"][kind] for kind in ("wrong_booking", "duplicate_booking", "unauthorised", "wrong_message"))}
