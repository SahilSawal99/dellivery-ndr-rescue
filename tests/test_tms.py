"""The TMS client under the failures the brief warns about."""
import httpx
import pytest

from app.tms import RateLimiter, TmsClient, TmsRejected, TmsUnavailable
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
