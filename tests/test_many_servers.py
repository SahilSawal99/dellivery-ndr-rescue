"""
Two servers on one database. Each Service here is a server of its own: they share
no memory, only the tables. evals/cluster.py does the same with real processes.
"""
import threading
from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app import migrate, shared
from app.auth import Auth
from app.config import Settings
from app.db import Claim, Conversation, Database, Lease, TmsWrite
from app.main import _own_service
from app.service import Service
from app.shared import Busy, Counts, LockLost, Locks, SharedLimit, SharedTmsLimiter
from tests.test_conversations import Chat, clean_database


@pytest.fixture
def chat(tmp_path):
    return Chat(tmp_path)


def another_server(chat) -> Service:
    return Service(chat.service.db, lambda _: chat.client, timedelta(hours=1))


def together(*jobs):
    """All at the same moment. Gives back what each returned or raised."""
    start, results = threading.Barrier(len(jobs)), [None] * len(jobs)

    def run(n, job):
        start.wait()
        try:
            results[n] = job()
        except Exception as exc:
            results[n] = exc
    threads = [threading.Thread(target=run, args=(n, job)) for n, job in enumerate(jobs)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    return results


def conversations(chat):
    with chat.service.db.session() as s:
        return list(s.scalars(select(Conversation)))


# -- one conversation at a time ------------------------------------------------------------

def test_yes_on_two_servers_at_the_same_moment_books_once(chat):
    servers = [chat.service, another_server(chat), another_server(chat)]
    chat.says("tomorrow evening")
    together(*(lambda s=s: s.receive(chat.id, "yes") for s in servers * 2))
    assert chat.count("REATTEMPT_SCHEDULED") == 1


def test_two_different_wishes_at_the_same_moment_do_not_mix(chat):
    chat.says("tomorrow evening")
    together(lambda: chat.service.receive(chat.id, "yes"), lambda: another_server(chat).receive(chat.id, "no, Thursday morning"))
    # In whichever order they came, there is one booking, and it is for what we last asked them to confirm.
    asked = [text for text in chat.agent_texts if text.startswith("Please confirm")]
    day = "Tuesday 22 Dec, evening" if chat.booked[0] == "2026-12-22" else "Thursday 24 Dec, morning"
    assert chat.count("REATTEMPT_SCHEDULED") == 1 and any(day in text for text in asked)


def test_a_dead_server_does_not_block_the_customer_for_ever(chat):
    with chat.service.db.session() as s:
        s.add(Lease(name=chat.id, token="of a server that crashed", until=s.scalar(select(shared._now(s))) + 0.5))
    assert "Which day" not in " ".join(chat.service.receive(chat.id, "tomorrow evening"))


def test_who_waits_too_long_is_told_so(chat):
    with chat.service.locks.hold(chat.id), pytest.raises(Busy), another_server(chat).locks.hold(chat.id, patience=0):
        pass


def test_a_server_that_lost_its_lock_writes_nothing(chat):
    """It stood still for a minute, and another one has taken over since."""
    chat.says("tomorrow evening")
    handle, stolen = chat.service._pincode_check, []

    def stands_still(tms):
        with chat.service.db.session() as s:
            stolen.append(s.execute(update(Lease).where(Lease.name == chat.id).values(token="of another server")).rowcount)
        return handle(tms)
    chat.service._pincode_check = stands_still
    with pytest.raises(LockLost):
        chat.service.receive(chat.id, "yes")
    assert stolen == [1] and chat.booked is None


def test_a_long_job_keeps_its_lock(chat):
    locks = Locks(chat.service.db)
    with locks.hold("job"):
        with chat.service.db.session() as s:
            s.execute(update(Lease).where(Lease.name == "job").values(until=shared._now(s) + 1))
        locks._renew()
        with chat.service.db.session() as s:
            assert s.scalar(select(Lease.until - shared._now(s))) > shared.LEASE - 5
    with chat.service.db.session() as s:
        assert s.get(Lease, "job") is None


# -- one conversation for one NDR -----------------------------------------------------------

def ndr(chat, awb="B2", number="NDR-B2"):
    if awb not in chat.tms.ndrs:
        chat.tms.add(awb)
    return {**chat.tms.ndrs[awb], "ndr_id": number}


def test_the_same_ndr_on_every_server_opens_one_conversation(chat):
    new = ndr(chat)
    results = together(*(lambda s=s: s.start("B2", "k", ndr=new, once=True) for s in [another_server(chat) for _ in range(4)]))
    assert len({conversation_id for conversation_id, _ in results}) == 1
    assert len(conversations(chat)) == 2  # with the first one, of A1


def test_the_claim_alone_is_enough_when_the_lock_fails(chat, monkeypatch):
    """The second line of defence: nobody waits for anybody, and still one conversation."""
    new, servers = ndr(chat), [another_server(chat) for _ in range(4)]
    for server in servers:
        monkeypatch.setattr(server, "_lock", lambda *_, **__: threading.Lock())
    results = together(*(lambda s=s: s.start("B2", "k", ndr=new, once=True) for s in servers))
    assert len({conversation_id for conversation_id, _ in results}) == 1 and len(conversations(chat)) == 2


def test_an_ndr_that_comes_again_later_opens_nothing_new(chat):
    new = ndr(chat)
    first, _ = chat.service.start("B2", "k", ndr=new, once=True)
    chat.service.receive(first, "tomorrow evening")
    chat.service.receive(first, "yes")
    assert chat.service.start("B2", "k", ndr=new, once=True)[0] == first and len(conversations(chat)) == 2


def test_a_second_failure_joins_the_chat_that_is_still_open(chat):
    first, _ = chat.service.start("B2", "k", ndr=ndr(chat), once=True)
    chat.service.receive(first, "hello")
    assert chat.service.start("B2", "k", ndr=ndr(chat, number="NDR-B2-second"), once=True) == (first, [])
    assert "DELIVERY_FAILED_AGAIN" in [e["event"] for e in chat.service.timeline("B2")]
    chat.service.receive(first, "tomorrow evening")
    chat.service.receive(first, "yes")
    third, said = chat.service.start("B2", "k", ndr=ndr(chat, number="NDR-B2-third"), once=True)
    assert third != first and said  # that one was finished, so this is a new case


def test_a_start_that_failed_can_be_tried_again(chat):
    new = ndr(chat)
    chat.tms.shipments["B2"], shipment = None, chat.tms.shipments["B2"]
    with pytest.raises(Exception):  # noqa: B017
        chat.service.start("B2", "k", ndr=new, once=True)
    with chat.service.db.session() as s:
        assert not s.scalars(select(Claim).where(Claim.name.like("%B2"))).all()
    chat.tms.shipments["B2"] = shipment
    assert chat.service.start("B2", "k", ndr=new, once=True)[1]


# -- a restart ---------------------------------------------------------------------------------

def test_another_server_finishes_what_a_crashed_one_began(chat):
    """The TMS booked it, then our server died before it knew. The next one repeats the same key."""
    chat.says("tomorrow evening")
    chat.service._send = lambda *_: (_ for _ in ()).throw(SystemExit("killed"))
    with pytest.raises(SystemExit):
        chat.service.receive(chat.id, "yes")
    with chat.service.db.session() as s:
        [write] = s.scalars(select(TmsWrite))
        chat.client.write(write.awb, write.action, write.payload, write.idempotency_key)  # it had arrived
    assert another_server(chat).finish_pending_writes() == 1
    assert chat.count("REATTEMPT_SCHEDULED") == 1 and chat.status == "resolved" and "booked for" in chat.agent_texts[-1]


# -- limits -------------------------------------------------------------------------------------

def test_a_limit_counts_the_calls_on_all_servers(tmp_path):
    db = clean_database(tmp_path)
    limits = [SharedLimit(Counts(db), "chat", 3) for _ in range(2)]
    assert [limit.wait("a") for limit in (*limits, limits[0])] == [0, 0, 0]
    assert 55 < limits[1].wait("a") <= 61 and limits[1].wait("b") == 0


def test_the_tms_is_never_asked_more_often_than_it_allows(tmp_path):
    db = clean_database(tmp_path)
    limiters = [SharedTmsLimiter(Counts(db), "k", limit=10, window=60) for _ in range(4)]
    waits = [w for part in together(*(lambda x=x: [x.wait_time(0) for _ in range(5)] for x in limiters)) for w in part]
    assert waits.count(0.0) == 10 and all(50 < w <= 60 for w in waits if w)
    assert SharedTmsLimiter(Counts(db), "another key").wait_time(0) == 0


def test_the_last_requests_of_a_minute_are_spread_for_all_servers_together(tmp_path):
    db = clean_database(tmp_path)
    limiters = [SharedTmsLimiter(Counts(db), "k", limit=9, window=60, spread=3) for _ in range(3)]
    waits = [w for part in together(*(lambda x=x: [x.wait_time(0) for _ in range(5)] for x in limiters)) for w in part]
    assert waits.count(0.0) == 6 and all(10 < w <= 15 for w in waits if w)  # and not a minute


def test_every_server_knows_that_a_key_is_busy(tmp_path):
    db = clean_database(tmp_path)
    here, there, other = (SharedTmsLimiter(Counts(db), key, limit=4) for key in ("k", "k", "another key"))
    assert not there.busy(0)
    here.wait_time(0), here.wait_time(0)
    assert not there.busy(0)
    here.wait_time(0)
    other.pause(0, 1)
    assert there.busy(0) and other.busy(0) and not SharedTmsLimiter(Counts(db), "a third").busy(0)


def test_the_app_itself_spreads_its_requests(tmp_path):
    config = Settings("http://tms", f"sqlite:///{tmp_path}/own.db", False, 60, False, app_secret="s")
    limiter = _own_service(config).tms("k")._limiter
    assert isinstance(limiter, SharedTmsLimiter) and (limiter.limit, limiter.window, limiter.spread) == (30, 60, 10)


def test_when_the_tms_says_slow_down_every_server_does(tmp_path):
    db = clean_database(tmp_path)
    SharedTmsLimiter(Counts(db), "k").pause(0, 20)
    assert 19 < SharedTmsLimiter(Counts(db), "k").wait_time(0) <= 20


def test_wrong_passwords_are_counted_on_all_servers(tmp_path):
    counts = Counts(clean_database(tmp_path))
    first, second = (Auth("right", "secret", make_limit=lambda *a: SharedLimit(counts, *a)) for _ in range(2))
    for n in range(10):
        (first, second)[n % 2].sign_in("wrong", caller="stranger")
    assert first.too_many_tries("stranger") and second.too_many_tries("stranger") and not second.too_many_tries("desk")


def test_the_database_does_not_show_who_called(tmp_path):
    db = clean_database(tmp_path)
    SharedLimit(Counts(db, "secret"), "caller", 5).wait("203.0.113.9")
    with db.session() as s:
        assert "203.0.113.9" not in str(s.execute(select(shared.RateLimit)).mappings().all()[0]["RateLimit"].name)
    Counts(db).forget_old(-1)
    with db.session() as s:
        assert not s.scalars(select(shared.RateLimit)).all()


def test_servers_that_start_together_upgrade_the_database_once(tmp_path):
    url = f"sqlite:///{tmp_path}/new.db"
    together(*(lambda: migrate.upgrade(Database(url, create_tables=False)) for _ in range(3)))
    db = Database(url, create_tables=False)
    migrate.upgrade(db)
    with db.session() as s:
        assert s.scalars(select(Conversation)).all() == []
