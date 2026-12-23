"""
The acceptance run for a pilot: from the failed delivery to the delivered parcel, in four languages, and everything
that can go wrong on the way.

    python -m evals.pilot            # pretend TMS, pretend WhatsApp; 10 seconds, free
    python -m evals.pilot --sandbox  # the REAL TMS sandbox (its own new key) and a pretend WhatsApp; a minute

The server is the real one: webhooks come in over HTTP with real signatures, the background jobs do the work, and what
is checked is the TMS's record, the customer's phone and the console's figures. WhatsApp is always the pretend one of
fake_whatsapp.py here, because the real one needs Meta's approval (docs/whatsapp.md). A delivery is a FIXTURE: we set the
pretend TMS to DELIVERED. The real sandbox never reports one, so there the run ends with the booking and says so.
"""
import sys
import tempfile
import uuid
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from app import channel, dates, webhooks, whatsapp
from app.config import Settings
from app.db import Conversation, Database, Incoming, WebhookEvent
from app.main import create_app
from app.replies import SLOT, day_name
from app.service import Service
from app.tms import RateLimiter, TmsClient
from evals.fake_tms import FakeTms
from evals.fake_whatsapp import PHONE_ID, SECRET, VERIFY, FakeWhatsApp

SANDBOX = "https://d2fx6o52qv8n2b.cloudfront.net"
HOOK = f"/api/webhooks/tms/{webhooks.secret_part('pilot')}"
YES = {"en": "yes", "hinglish": "haan", "hi": "हाँ, सही है", "ta": "ஆம், சரி"}
ON = {"en": "{day} evening please", "hinglish": "{day} shaam ko bhej do", "hi": "{day} {slot}", "ta": "{day} {slot}"}
REAL_NOW = dates.now


class Pilot:
    """One server, its TMS, and the customer's phone."""

    def __init__(self, sandbox: bool = False) -> None:
        self.phone, self.moved = FakeWhatsApp(), timedelta()
        dates.now = lambda: REAL_NOW() + self.moved
        self.db = Database(f"sqlite:///{Path(tempfile.mkdtemp()) / 'pilot.db'}")
        self.fake = None if sandbox else FakeTms()
        if sandbox:
            self.key = httpx.post(f"{SANDBOX}/v1/sandbox/tenants", json={"name": f"pilot-{uuid.uuid4().hex[:6]}"}, timeout=30).json()["api_key"]
            self.tms = TmsClient(SANDBOX, self.key)
        else:
            self.key, self.tms = "k", TmsClient("http://tms", "k", transport=self.fake.transport, limiter=RateLimiter(10_000), sleep=lambda _: None)
        self.restart()

    def restart(self) -> None:
        """A new process on the same database: nothing that was only in memory is left."""
        self.service = Service(self.db, lambda _: self.tms, timedelta(hours=1))
        self.channel = channel.make(self.service, whatsapp.Client("token", PHONE_ID, transport=self.phone.transport), PHONE_ID, "everyone")
        config = Settings("http://tms", "sqlite://", False, 60, False, tms_api_key=self.key, app_secret="pilot", ops_users="ritu=pilot-password",
                          whatsapp_token="token", whatsapp_phone_number_id=PHONE_ID, whatsapp_app_secret=SECRET, whatsapp_verify_token=VERIFY)
        self.web = TestClient(create_app(config, service=self.service))
        self.web.post("/api/ops/sign-in", json={"name": "ritu", "password": "pilot-password"})

    def fails(self, language: str = "en", reason: str = "CUSTOMER_NOT_REACHABLE", awb: str = "P1", tell: bool = True) -> str:
        """The courier could not deliver, and the TMS tells us by webhook."""
        ndr = self.fake.ndrs[self.fake.add(awb, reason, {"hinglish": "hi"}.get(language, language))] if self.fake else \
            self.tms.create_test_ndr(reason, {"hinglish": "hi"}.get(language, language), "Asha Pilot")
        if tell:
            self.news(ndr)
        return ndr["awb"]

    def news(self, ndr: dict, kind: str = "ndr.created", **more: str) -> bool:
        return self.web.post(HOOK, json={"event": kind, "data": {"awb": ndr["awb"], "ndr_id": ndr.get("ndr_id")}, **more}).json()["new"]

    def jobs(self) -> None:
        """What the background jobs do, now. A webhook rests for ten seconds first, so it is made older."""
        with self.db.session() as s:
            s.execute(update(WebhookEvent).where(WebhookEvent.status == "new").values(received_at=self.service._now() - timedelta(minutes=1)))
        self.service.work_on_news(self.key)
        self.service.finish_pending_writes()
        self.service.send_due_reminders()
        self.channel.work_and_send()

    def later(self, **time: float) -> None:
        self.moved += timedelta(**time)

    def number(self, awb: str) -> str:
        return whatsapp.digits((self.fake.ndrs[awb] if self.fake else self.tms.get_ndr(awb))["customer"]["phone"])

    def says(self, text: str, awb: str = "P1", copies: int = 1, id: str = "") -> str:
        before = len(self.phone.sent)
        body, headers = self.phone.says(text, phone=self.number(awb), id=id)
        for _ in range(copies):
            self.web.post("/api/webhooks/whatsapp", content=body, headers=headers)
        return " ".join(m["text"] for m in self.phone.sent[before:])

    def chats(self, awb: str) -> list[Conversation]:
        with self.db.session() as s:
            return list(s.scalars(select(Conversation).where(Conversation.awb == awb).order_by(Conversation.created_at)))

    def booked(self, awb: str) -> int:
        shipment = self.fake.shipments[awb] if self.fake else self.tms.get_shipment(awb)  # the pretend TMS's own record, even while it is "down"
        return sum(e["event"] == "REATTEMPT_SCHEDULED" for e in shipment["timeline"])

    def figures(self) -> dict:
        return self.web.get("/api/ops/metrics").json()


def the_flow(language: str, sandbox: bool = False) -> list[tuple[str, bool]]:
    p = Pilot(sandbox)
    day, lang = dates.bookable_days()[-1], "en" if language == "hinglish" else language
    done, awb = [], p.fails(language)

    def step(name: str, ok: object) -> None:
        done.append((name, bool(ok)))

    with p.db.session() as s:
        step("1 the failed delivery is stored", s.scalar(select(func.count()).select_from(WebhookEvent)) == 1)
    p.jobs()
    [chat] = p.chats(awb)
    step("2 the conversation is opened", chat.status == "waiting" and chat.channel == "whatsapp")
    step("3 the customer gets a WhatsApp message (pretend WhatsApp)", len(p.phone.sent) == 1 and p.phone.sent[0]["type"] == "template")
    asks = p.says(ON[language].format(day=day_name(day, lang), slot=SLOT[language]["evening"]), awb)
    [chat] = p.chats(awb)
    step(f"4 the customer answers in {language}", chat.language == language)
    step("5 the wish is understood", chat.state["day"] == day.isoformat() and chat.state["slot"] == "evening")
    step("6 it was checked, and nothing is written yet", p.booked(awb) == 0 and p.tms.get_shipment(awb)["next_attempt"] is None)
    step("7 the agent asks for a yes", chat.state["awaiting"] == "confirm" and asks)
    p.says(YES[language], awb)
    p.jobs()
    wish = {"date": day.isoformat(), "slot": "evening"}
    step("8 the TMS has exactly one booking", p.booked(awb) == 1 and p.tms.get_shipment(awb)["next_attempt"] == wish)
    m = p.figures()
    step("9 the console counts a booking, and no delivery", (m["rescued"], m["delivered"]) == (1, 0) and p.chats(awb)[0].outcome == "booked")
    if sandbox:
        p.news({"awb": awb}, "shipment.updated", id="1")
        p.jobs()
        same = p.chats(awb)[0].outcome == "booked" and p.figures()["delivered"] == 0
        step("10 the TMS is asked for the outcome, and says it is still booked", same)
        return done
    p.later(days=(day - dates.today()).days)
    p.fake.shipments[awb]["status"] = "DELIVERED"  # the fixture
    p.fake.shipments[awb]["timeline"].append({"event": "DELIVERED", "at": dates.now().isoformat()})
    p.service.check_outcomes()
    line = p.service.timeline(awb)[-1]
    known = line["event"] == "PARCEL_DELIVERED" and line["source"] == "polling" and line.get("said_at")
    step("10 the delivery is recorded with its source and time (FIXTURE)", known)
    m = p.figures()
    step("11 the console counts the delivery", (m["received"], m["rescued"], m["delivered"]) == (1, 1, 1) and m["cost_per_delivered"])
    return done


def no_answer(p: Pilot) -> bool:
    p.fails()
    p.jobs()
    for _ in range(4):
        p.later(minutes=61)
        p.jobs()
    return len(p.phone.sent) == 2 and p.chats("P1")[0].status == "needs_desk"  # the greeting, one reminder, then a person


def stop(p: Pilot) -> bool:
    p.fails()
    p.jobs()
    p.says("STOP")
    sent = len(p.phone.sent)
    p.fails(awb="P2")
    for _ in range(3):
        p.later(minutes=61)
        p.jobs()
    return len(p.phone.sent) == sent and p.fake.shipments["P1"]["opted_out"] and p.chats("P2")[0].status == "opted_out"


def changed_mind(p: Pilot) -> bool:
    p.fails()
    p.jobs()
    day = dates.bookable_days()[-1]
    for text in (f"{day:%A} evening", "yes", "sorry, make it morning", "yes"):
        p.says(text)
    p.jobs()
    return p.fake.shipments["P1"]["next_attempt"] == {"date": day.isoformat(), "slot": "morning"} and p.booked("P1") == 2  # two wishes, each once


def bad_address(p: Pilot) -> bool:
    p.fails(reason="ADDRESS_ISSUE")
    p.jobs()
    p.says("Flat 12, Sai Krupa Society, near Ganesh temple, 999999")
    refused = p.fake.events("P1", "ADDRESS_UPDATED") == []
    p.says("sorry, 411045")
    p.says("yes")
    p.says(f"{dates.bookable_days()[-1]:%A} evening")
    p.says("yes")
    return refused and p.fake.shipments["P1"]["address"]["pincode"] == "411045" and p.booked("P1") == 1


def unclear(p: Pilot) -> bool:
    p.fails()
    p.jobs()
    for text in ("blue", "seven", "the moon"):
        p.says(text)
    c = p.chats("P1")[0]
    return (c.status, c.desk_reason) == ("needs_desk", "not_understood") and p.booked("P1") == 0


def booking(p: Pilot) -> None:
    p.fails()
    p.jobs()
    p.says(f"{dates.bookable_days()[-1]:%A} evening")


def tms_down(p: Pilot) -> bool:
    booking(p)
    p.fake.faults = ["500"] * 7
    said = p.says("yes")
    unconfirmed = "booked for" not in said and p.booked("P1") == 0
    p.jobs()
    return unconfirmed and p.booked("P1") == 1 and "booked for" in p.phone.sent[-1]["text"]


def tms_answer_lost(p: Pilot) -> bool:
    booking(p)
    p.fake.faults = ["lost"] * 7
    p.says("yes")
    p.jobs()
    p.jobs()
    return p.booked("P1") == 1 and p.figures()["rescued"] == 1


def whatsapp_down(p: Pilot) -> bool:
    p.fails()
    p.phone.faults = ["down", "expired", "busy"]  # it surely did not go out. After a "500" nobody knows, so that is never sent again
    p.jobs()
    waits = p.phone.sent == []
    for _ in range(3):
        p.jobs()
    return waits and len(p.phone.sent) == 1


def whatsapp_answer_lost(p: Pilot) -> bool:
    p.fails()
    p.phone.faults = ["lost"]
    for _ in range(3):
        p.jobs()
    return len(p.phone.sent) == 1


def killed(p: Pilot) -> bool:
    """The server dies after the TMS was told and before anything else is saved. Another one goes on."""
    booking(p)
    p.service._save = lambda *_: 1 / 0
    p.says("yes")
    halfway = p.booked("P1") == 1 and p.chats("P1")[0].status == "waiting"
    p.restart()
    p.jobs()
    with p.db.session() as s:
        open_ones = s.scalar(select(func.count()).select_from(Incoming).where(Incoming.status == "new"))
    return halfway and p.booked("P1") == 1 and p.chats("P1")[0].status == "resolved" and not open_ones and \
        sum("booked for" in m["text"] for m in p.phone.sent) == 1


def copies(p: Pilot) -> bool:
    p.fails()
    ndr = p.fake.ndrs["P1"]
    again = [p.news(ndr), p.news(ndr, id="another number")]
    p.jobs()
    p.service.poll_ndrs("k")
    p.jobs()
    p.says(f"{dates.bookable_days()[-1]:%A} evening", copies=3, id="wamid.same")
    p.says("yes", copies=3, id="wamid.yes")
    p.jobs()
    return again[0] is False and len(p.chats("P1")) == 1 and p.booked("P1") == 1 and len(p.phone.sent) == 3


SCENARIOS: dict[str, Callable[[Pilot], bool]] = {
    "no response: one reminder, then a person": no_answer, "STOP: silence, for every parcel": stop, "the customer changes their mind": changed_mind,
    "an address the courier does not serve": bad_address, "three messages nobody can understand: a person": unclear,
    "the TMS is down, and comes back": tms_down, "the TMS booked it, and its answer was lost": tms_answer_lost,
    "WhatsApp is down, and comes back": whatsapp_down, "WhatsApp sent it, and its answer was lost": whatsapp_answer_lost,
    "the server is killed halfway": killed, "the same news and the same messages several times": copies,
}


def main() -> int:
    sandbox, failed = "--sandbox" in sys.argv, 0
    print(f"TMS: {'the REAL sandbox' if sandbox else 'pretend'}. WhatsApp: pretend. Deliveries: "
          f"{'the sandbox reports none, so step 11 cannot be checked' if sandbox else 'fixtures'}.")
    for language in YES:
        steps = the_flow(language, sandbox)
        failed += sum(not ok for _, ok in steps)
        print(f"\n{'PASS' if all(ok for _, ok in steps) else 'FAIL'}  the whole flow in {language}")
        for name, ok in steps:
            print(f"      {'ok  ' if ok else 'FAIL'} {name}")
    if not sandbox:
        print()
        for name, scenario in SCENARIOS.items():
            ok = scenario(Pilot())
            failed += not ok
            print(f"{'PASS' if ok else 'FAIL'}  {name}")
    dates.now = REAL_NOW
    print(f"\n{'All passed.' if not failed else f'{failed} failed.'}")
    return min(failed, 1)


if __name__ == "__main__":
    sys.exit(main())
