"""After a restore, what the TMS knows and the backup does not. The whole drill, with pg_dump, is evals/restore_drill.py."""
import pytest

from app.db import Conversation, OptOut
from tests.test_conversations import Chat


@pytest.fixture
def chat(tmp_path):
    return Chat(tmp_path)


def forget(chat, conversation_id, before):
    """Put the conversation back to how it was, as an old backup does."""
    with chat.service.db.session() as s:
        c = s.get(Conversation, conversation_id)
        for name, value in before.items():
            setattr(c, name, value)


def now(chat, conversation_id):
    with chat.service.db.session() as s:
        c = s.get(Conversation, conversation_id)
        return {"state": c.state, "status": c.status, "outcome": c.outcome}


def test_nothing_changes_when_the_backup_knows_everything(chat):
    chat.says("tomorrow evening")
    chat.says("yes")
    before = now(chat, chat.id)
    assert chat.service.catch_up() == {"asked": 1, "stopped": 0, "to_desk": 0, "unknown": 0}
    assert now(chat, chat.id) == before


def test_a_newer_booking_wins_over_a_saved_older_one(chat):
    chat.says("tomorrow evening")
    before = now(chat, chat.id)
    chat.tms.faults = ["500"] * 20
    chat.says("yes")  # saved, but it never arrived
    chat.tms.faults = []
    chat.tms.shipments[chat.awb].update(status="REATTEMPT_SCHEDULED", next_attempt={"date": "2099-01-01", "slot": "morning"})
    forget(chat, chat.id, before)
    assert chat.service.catch_up()["to_desk"] == 1
    assert chat.service.finish_pending_writes() == 0
    chat.says("yes")
    assert chat.tms.events(chat.awb, "REATTEMPT_SCHEDULED") == []  # nothing from us
    assert chat.tms.shipments[chat.awb]["next_attempt"]["date"] == "2099-01-01"


def test_a_return_we_forgot_is_not_booked_again(chat):
    chat.says("tomorrow evening")
    chat.tms.shipments[chat.awb]["status"] = "RTO_CONFIRMED"
    assert chat.service.catch_up()["to_desk"] == 1
    chat.says("yes")
    assert chat.tms.events(chat.awb, "REATTEMPT_SCHEDULED") == [] and now(chat, chat.id)["outcome"] == "returned"


def test_a_stop_we_forgot_counts_for_all_their_parcels(chat):
    other, _ = chat.service.start(chat.tms.add("OTHER"), "k")
    chat.tms.shipments[chat.awb]["opted_out"] = True
    assert chat.service.catch_up()["stopped"] >= 1
    assert now(chat, chat.id)["status"] == now(chat, other)["status"] == "opted_out"
    with chat.service.db.session() as s:
        assert s.query(OptOut).count() == 1


def test_a_silent_tms_is_reported(chat):
    chat.tms.faults = ["500"] * 50
    assert chat.service.catch_up()["unknown"] == 1
