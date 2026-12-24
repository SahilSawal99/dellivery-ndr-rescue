"""What keeps a pilot safe by itself: consent before WhatsApp, a brake, a list that must be complete, and one report a day."""
from dataclasses import replace
from datetime import date, timedelta

import pytest

from app import dates
from app.api.site import Site
from app.config import Settings, problems
from app.consent import Consents
from app.daily import Daily
from app.db import AuditLog, Consent, TmsWrite
from app.desk import NotAllowed
from app.pilot import Pilot
from tests.test_conversations import Chat, set_time
from tests.test_desk_work import web
from tests.test_whatsapp import PHONE, Line

TODAY = date(2026, 12, 21)
READY = Settings("https://tms.example", "postgresql+psycopg://x/y", False, 60, True, "production", tms_api_key="k", whatsapp_token="t",
                 whatsapp_consent_required=True, pilot_brand="Snitch", pilot_baseline_percent="40", auto_stop=True, alert_url="https://chat",
                 ops_users="ritu=long-password-2",
                 ops_totp="ritu=JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP", app_secret="a" * 40, credential_keys="2027=x")


@pytest.fixture
def chat(tmp_path):
    return Chat(tmp_path)


@pytest.fixture
def line(tmp_path):
    line = Line(tmp_path)
    line.service.consent_required = True
    return line


# -- consent --------------------------------------------------------------------------------------------

def test_without_a_recorded_yes_nobody_is_written_to(line):
    chat = line.get(line.fails())
    assert line.phone.sent == [] and line.messages() == []
    assert (chat.status, chat.desk_reason, chat.channel) == ("needs_desk", "no_consent", "web")
    assert line.desk.metrics()["contacted"] == 0


def test_with_one_the_customer_is_written_to(line):
    assert Consents(line.service).record(["+91 98765 43210"], "checkout of Snitch", TODAY, "ritu") == {"recorded": 1, "stopped": 0, "unreadable": 0}
    line.fails()
    assert [m["to"] for m in line.phone.sent] == [PHONE]


def test_a_yes_that_was_taken_back_counts_no_more(line):
    consents = Consents(line.service)
    consents.record([PHONE], "checkout of Snitch", TODAY)
    assert consents.withdraw([PHONE])["withdrawn"] == 1 and consents.figures()["recorded"] == 0
    line.fails()
    assert line.phone.sent == []


def test_stop_is_stronger_than_any_consent(line):
    consents = Consents(line.service)
    consents.record([PHONE], "checkout of Snitch", TODAY)
    line.fails()
    line.says("STOP")
    sent = len(line.phone.sent)
    assert consents.record([PHONE], "asked again later", TODAY) == {"recorded": 0, "stopped": 1, "unreadable": 0}
    assert line.get(line.fails("A2")).status == "opted_out" and len(line.phone.sent) == sent


def test_a_deleted_customer_leaves_no_consent(line):
    consents = Consents(line.service)
    consents.record([PHONE], "checkout of Snitch", TODAY)
    line.desk.forget(line.fails())
    assert consents.figures()["recorded"] == 0


@pytest.mark.parametrize("source, day", [("", TODAY), ("yes", TODAY), ("checkout of Snitch", TODAY + timedelta(days=1))])
def test_a_consent_needs_a_place_and_a_day(chat, source, day):
    with pytest.raises(NotAllowed):
        Consents(chat.service).record([PHONE], source, day)


def test_numbers_are_stored_only_as_a_hash_and_unreadable_ones_are_counted(chat, caplog):
    done = Consents(chat.service).record(["9876543210", "09876543210", "12345", "+1 650 555 1234", " "], "checkout of Snitch", TODAY)
    assert done == {"recorded": 1, "stopped": 0, "unreadable": 2}
    with chat.service.db.session() as s:
        everything = str([vars(row) for table in (Consent, AuditLog) for row in s.query(table)])
    assert "98765" not in everything + caplog.text and "12345" not in everything


def test_only_an_admin_records_a_consent(chat):
    body = {"numbers": [PHONE], "source": "checkout of Snitch", "agreed_on": "2026-12-20"}
    assert web(chat, "anil", "long-password-1").post("/api/ops/consents", json=body).status_code == 403
    ritu = web(chat, "ritu", "long-password-2")
    assert ritu.post("/api/ops/consents", json=body).json()["recorded"] == 1 and ritu.get("/api/ops/consents").json()["recorded"] == 1
    assert ritu.post("/api/ops/consents/withdraw", json={"numbers": [PHONE]}).json()["withdrawn"] == 1


# -- the brake ------------------------------------------------------------------------------------------------

def calls(chat, name, ok, failed):
    for worked, times in ((True, ok), (False, failed)):
        for _ in range(times):
            chat.service.monitor.timed(name, worked, 100)
    chat.service.monitor.save()


@pytest.mark.parametrize("name, ok, failed, stops", [
    ("tms", 9, 11, True), ("tms", 10, 10, False), ("tms", 1, 10, False), ("whatsapp", 2, 3, True), ("whatsapp", 0, 4, False)])
def test_a_broken_integration_stops_the_agent(chat, name, ok, failed, stops):
    pilot = Pilot(chat.service)
    calls(chat, name, ok, failed)
    assert bool(pilot.stop_if_unsafe()) == stops == bool(pilot.paused())
    if stops:
        assert pilot.paused()["by"] == "server" and pilot.stop_if_unsafe() == ""  # once
        chat.tms.add("B1")
        assert chat.service.poll_ndrs("k") == 0


def test_changes_that_are_given_up_stop_it_too(chat):
    with chat.service.db.session() as s:
        s.add_all(TmsWrite(conversation_id=chat.id, awb="A1", action="rto", payload={}, status="dead", tried_at=chat.service._now(),
                           created_at=chat.service._now()) for _ in range(3))
    assert "3 changes" in Pilot(chat.service).stop_if_unsafe()


def test_a_person_lets_it_go_on_and_is_not_overruled_at_once(chat, monkeypatch):
    pilot = Pilot(chat.service)
    calls(chat, "tms", 0, 30)
    pilot.stop_if_unsafe()
    pilot.resume("ritu")
    assert pilot.stop_if_unsafe() == "" and pilot.paused() is None
    set_time(monkeypatch, 2026, 12, 21, 12)
    calls(chat, "tms", 0, 30)
    assert pilot.stop_if_unsafe()  # still broken an hour later


# -- before it may start ---------------------------------------------------------------------------------------

def test_in_production_nobody_is_contacted_until_everything_is_there(chat):
    Site(replace(READY, alert_url=""), chat.service)
    chat.tms.add("B1")
    assert chat.service.poll_ndrs("k") == 0 and chat.service.outreach == "not ready" and not chat.service.outreach_is_stuck()
    Site(READY, chat.service)
    assert chat.service.poll_ndrs("k") == 1


def test_the_list_names_what_is_missing(chat):
    assert all(need["done"] for need in Pilot.needs(READY)) and problems(READY) == []
    sandbox = replace(READY, tms_base_url="https://d2fx6o52qv8n2b.cloudfront.net")
    assert [need["what"] for need in Pilot.needs(sandbox) if not need["done"]] == ["The production TMS, not the sandbox"]


# -- the daily report ----------------------------------------------------------------------------------------------

def test_each_day_counts_what_happened_on_it(chat, monkeypatch):
    chat.says("tomorrow evening", "yes")
    calls(chat, "tms", 3, 1)
    set_time(monkeypatch, 2026, 12, 22, 21)
    chat.shipment["status"] = "DELIVERED"
    chat.service.check_outcomes()
    today, yesterday = Daily(chat.service).days(dates.today(), 2)
    assert (yesterday["day"], yesterday["new"], yesterday["contacted"], yesterday["replied"], yesterday["booked"], yesterday["delivered"]) == (
        "2026-12-21", 1, 1, 1, 1, 0)
    assert (today["delivered"], today["booked"], today["new"]) == (1, 0, 0)  # a booking is not a delivery
    assert yesterday["tms_failed_percent"] == 25.0 and today["tms_failed_percent"] is None


def test_the_report_is_told_once_in_the_morning_and_again_if_it_did_not_arrive(chat, monkeypatch):
    daily, told = Daily(chat.service), []
    set_time(monkeypatch, 2026, 12, 22, 8)
    assert not daily.tell(told.append)
    set_time(monkeypatch, 2026, 12, 22, 9)

    def broken(_):
        raise RuntimeError("the alert could not be sent")
    with pytest.raises(RuntimeError):
        daily.tell(broken)
    assert daily.tell(told.append) and not daily.tell(told.append)
    assert len(told) == 1 and told[0].startswith("2026-12-21: 1 new, 1 contacted") and "Test Person" not in told[0]


def test_integration_failures_are_counted_apart_from_changes_of_mind(chat):
    chat.says("tomorrow evening", "yes", "no, make it Wednesday morning", "yes")
    found = chat.service and web(chat, "ritu", "long-password-2").get("/api/ops/metrics").json()["integration_failures"]
    assert found == {"changes": 2, "changes_failed": 0, "changes_failed_percent": 0.0, "messages_failed_percent": None}
