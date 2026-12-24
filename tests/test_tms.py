"""The TMS client under the failures the brief warns about."""
from itertools import pairwise

import httpx
import pytest

from app.tms import SPREAD, RateLimiter, TmsClient, TmsRejected, TmsUnavailable
from evals.fake_tms import FakeTms

BOOK = {"slot": "evening", "note": ""}


class Clock:
    """Time that only moves when the client sleeps, so tests are instant."""
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.t += seconds


@pytest.fixture
def tms():
    fake = FakeTms()
    fake.add("A1")
    return fake


def client(fake, clock=None, **kw):
    clock = clock or Clock()
    return TmsClient("http://tms", "key", transport=fake.transport, limiter=kw.pop("limiter", RateLimiter()),
                     sleep=clock.sleep, clock=clock, **kw)


def booking():
    from app import dates
    return {**BOOK, "date": dates.bookable_days()[-1].isoformat()}


def test_random_500s_are_retried(tms):
    tms.faults = ["500", "500", "500"]
    assert client(tms).get_shipment("A1")["awb"] == "A1"
    assert len(tms.requests) == 4


def test_a_write_whose_response_was_lost_is_booked_once(tms):
    tms.faults = ["lost", "500", "lost"]
    result = client(tms).write("A1", "reattempt", booking(), "decision-1")
    assert result["status"] == "REATTEMPT_SCHEDULED"
    assert len(tms.events("A1", "REATTEMPT_SCHEDULED")) == 1


def test_a_write_without_an_idempotency_key_is_refused(tms):
    with pytest.raises(ValueError):
        client(tms).write("A1", "reattempt", booking(), "")
    assert tms.requests == []


def test_a_rejection_is_not_retried(tms):
    with pytest.raises(TmsRejected) as caught:
        client(tms).write("A1", "reattempt", {**booking(), "slot": "night"}, "k")
    assert caught.value.code == "BAD_SLOT"
    assert len(tms.requests) == 1


def test_it_gives_up_when_the_tms_stays_down(tms):
    tms.faults = ["500"] * 50
    with pytest.raises(TmsUnavailable):
        client(tms).get_shipment("A1")
    assert len(tms.requests) == 7


def test_429_waits_as_long_as_the_server_asks(tms):
    tms.faults, clock = ["429"], Clock()
    client(tms, clock).get_shipment("A1")
    assert clock.t >= 2


def many_requests(tms, limiter):
    """95 in a row, and when each was sent."""
    clock, sent = Clock(), []

    def record(request):
        sent.append(clock.t)
        return tms.transport.handler(request)
    c = TmsClient("http://tms", "key", transport=httpx.MockTransport(record), limiter=limiter, sleep=clock.sleep, clock=clock)
    for _ in range(95):
        c.get_shipment("A1")
    return sent


def test_the_last_requests_of_a_minute_are_spread_so_that_nobody_waits_for_all_of_it(tms):
    longest = lambda sent: max(after - before for before, after in pairwise(sent))
    at_once, spread = many_requests(tms, RateLimiter()), many_requests(tms, RateLimiter(spread=SPREAD))
    assert max(sum(1 for t in spread if start <= t < start + 60) for start in spread) == 30
    assert longest(at_once) == 60 and longest(spread) < 6 and spread[-1] <= at_once[-1] + 6, "and all of them together take as long"


def test_on_a_quiet_key_nothing_waits(tms):
    assert many_requests(tms, RateLimiter(spread=SPREAD))[:20] == [0.0] * 20


def test_a_key_is_busy_from_half_of_its_limit_on_and_after_a_429(tms):
    clock = Clock()
    c = client(tms, clock)
    for _ in range(15):
        c.get_shipment("A1")
    assert not c.busy()
    c.get_shipment("A1")
    assert c.busy()
    clock.t += 61
    assert not c.busy()
    tms.faults = ["429"]  # somebody else uses this key too
    c.get_shipment("A1")
    assert c.busy()


def test_a_look_at_a_parcel_is_remembered_for_two_minutes(tms):
    clock = Clock()
    c = client(tms, clock)
    assert c.heard_lately("A1") == ""
    c.get_shipment("A1")
    clock.t += 100
    c.write("A1", "reattempt", booking(), "k")
    assert c.heard_lately("A1") == "NDR"  # a write is no look: a key that is used again gets the old answer
    clock.t += 21
    assert c.heard_lately("A1") == ""


def test_never_more_than_30_requests_in_any_minute(tms):
    clock, sent = Clock(), []
    inner = tms.transport

    def record(request):
        sent.append(clock.t)
        return inner.handler(request)

    c = TmsClient("http://tms", "key", transport=httpx.MockTransport(record), limiter=RateLimiter(),
                  sleep=clock.sleep, clock=clock)
    for _ in range(95):
        c.get_shipment("A1")
    assert max(sum(1 for t in sent if start <= t < start + 60) for start in sent) == 30


def test_pagination_returns_every_ndr_once(tms):
    for n in range(119):
        tms.add(f"B{n}")
    assert len({r["awb"] for r in client(tms).iter_ndrs()}) == 120
    assert len(tms.requests) == 3


def test_a_lookup_for_an_unknown_awb_is_none(tms):
    assert client(tms).get_ndr("NOPE") is None
