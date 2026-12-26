"""
Client for the Dellivery TMS.

The TMS allows 30 requests a minute per key, fails at random, and can apply a
write and then lose the response. So:

* every request waits its turn in a per-key rate limiter, which spreads the last ones of a minute,
  so that nobody has to wait for the whole of it;
* timeouts, 5xx and 429 are retried with growing, jittered waits;
* every write needs an idempotency key, and retries reuse the SAME key, so a
  write that already happened is not repeated.

Beware: the TMS answers 200 to a reused key even when the body is different,
and silently keeps the old booking. A changed decision needs a new key. The
caller (bookings.py) owns that, because only it knows what a new decision is.
"""
import random
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator, Sequence
from typing import Any

import httpx

LIMIT_PER_MINUTE = 30
SPREAD = LIMIT_PER_MINUTE // 3  # so many of them are not sent at once: until_a_place
JUST_NOW = 120.0  # seconds: heard_lately


class TmsError(Exception):
    """Base class for TMS problems."""


class TmsUnavailable(TmsError):
    """Gave up retrying. For a write, it is UNKNOWN whether it was applied."""


class TmsRejected(TmsError):
    """The TMS understood the request and said no (4xx). Retrying cannot help."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(f"{status} {code}: {message}")
        self.status, self.code = status, code


def until_a_place(sent: Sequence[float], now: float, limit: int, window: float, spread: int = 0) -> float:
    """
    Seconds until one more request may go, after those of the last `window` seconds. The last `spread` places are
    shared out over the time that is left. Used up at once, they would make the next customer wait for almost a minute.
    """
    left = limit - len(sent)
    if not sent or left > spread:
        return 0.0
    oldest_ends = window - (now - sent[0])
    wait = oldest_ends if left <= 0 else oldest_ends / (left + 1) - (now - sent[-1])
    return max(0.001, wait) if wait > 0 else 0.0  # never so little that a clock does not move


def is_busy(sent: Sequence[float], paused_until: float, now: float, limit: int, window: float) -> bool:
    """More than half of this minute's requests are used, or the TMS told us to slow down: one more may make somebody wait."""
    return paused_until > now - window or 2 * sum(now - at < window for at in sent) > limit


class RateLimiter:
    """At most `limit` requests in any `window` seconds, shared between threads."""

    def __init__(self, limit: int = LIMIT_PER_MINUTE, window: float = 60.0, spread: int = 0) -> None:
        self.limit, self.window, self.spread = limit, window, spread
        self._sent: deque[float] = deque()
        self._paused_until = -window
        self._lock = threading.Lock()

    def wait_time(self, now: float) -> float:
        """Reserve a place and return 0, or return how long to wait first."""
        with self._lock:
            if now < self._paused_until:
                return self._paused_until - now
            while self._sent and now - self._sent[0] >= self.window:
                self._sent.popleft()
            if wait := until_a_place(self._sent, now, self.limit, self.window, self.spread):
                return wait
            self._sent.append(now)
            return 0.0

    def busy(self, now: float) -> bool:
        with self._lock:
            return is_busy(self._sent, self._paused_until, now, self.limit, self.window)

    def pause(self, now: float, seconds: float) -> None:
        with self._lock:
            self._paused_until = max(self._paused_until, now + seconds)


# The limit belongs to the key, not to one client object, so limiters are shared.
_limiters: dict[str, RateLimiter] = {}
_limiters_lock = threading.Lock()


def limiter_for(api_key: str) -> RateLimiter:
    with _limiters_lock:
        return _limiters.setdefault(api_key, RateLimiter())


class TmsClient:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        transport: httpx.BaseTransport | None = None,
        limiter: RateLimiter | None = None,
        max_attempts: int = 7,
        deadline_seconds: float = 75.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        watch: Callable[[bool, float], None] = lambda ok, ms: None,
    ) -> None:
        """`watch` is told of every single try: did the TMS answer properly, and after how many milliseconds."""
        self._http = httpx.Client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=httpx.Timeout(10.0),
            transport=transport,
        )
        self._limiter = limiter or limiter_for(api_key)
        self._max_attempts = max_attempts
        self._deadline_seconds = deadline_seconds
        self._sleep, self._clock, self._watch = sleep, clock, watch
        self._heard: dict[str, tuple[float, str]] = {}  # parcel: when we last looked at it, and its status
        self._guard = threading.Lock()

    def close(self) -> None:
        self._http.close()

    # -- one request, with retries ------------------------------------------

    def _request(self, method: str, path: str, *, params: dict | None = None,
                 body: dict | None = None, idempotency_key: str | None = None,
                 still_wanted: Callable[[], None] = lambda: None) -> dict[str, Any]:
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else {}
        deadline = self._clock() + self._deadline_seconds
        problem = "no attempt was made"

        for attempt in range(1, self._max_attempts + 1):
            waited = attempt > 1
            while (wait := self._limiter.wait_time(self._clock())) > 0:
                self._sleep_before(deadline, wait, problem)
                waited = True
            if waited:
                still_wanted()
            started = self._clock()
            try:
                response = self._http.request(method, path, params=params, json=body, headers=headers)
            except httpx.TransportError as exc:
                self._watch(False, 1000 * (self._clock() - started))
                problem = type(exc).__name__
            else:
                self._watch(response.status_code < 500 and response.status_code != 429, 1000 * (self._clock() - started))
                if response.status_code == 429:
                    problem = "rate limited"
                    self._limiter.pause(self._clock(), _retry_after(response))
                    continue  # the limiter now does the waiting
                if response.status_code < 400:
                    if isinstance(answer := _read(response), dict):
                        return answer
                    problem = "unreadable response"
                elif response.status_code < 500:
                    raise _rejection(response)
                else:
                    problem = f"HTTP {response.status_code}"
            if attempt < self._max_attempts:
                backoff = min(8.0, 0.4 * 2 ** (attempt - 1))
                self._sleep_before(deadline, backoff * random.uniform(0.5, 1.0), problem)
        raise TmsUnavailable(f"{method} failed after {self._max_attempts} attempts ({problem})")

    def _sleep_before(self, deadline: float, seconds: float, problem: str) -> None:
        if self._clock() + seconds > deadline:
            raise TmsUnavailable(f"out of time ({problem})")
        self._sleep(seconds)

    # -- reads ----------------------------------------------------------------

    def get_ndr(self, awb: str) -> dict[str, Any] | None:
        rows = self._request("GET", "/v1/ndr", params={"awb": awb}).get("data") or []
        return rows[0] if rows else None

    def iter_ndrs(self, status: str = "open") -> Iterator[dict[str, Any]]:
        """Every NDR, following next_page. Skips repeats if rows shift between pages."""
        page, seen = 1, set()
        while page:
            result = self._request("GET", "/v1/ndr",
                                   params={"status": status, "page": page, "per_page": 50})
            for row in result.get("data") or []:
                if row["ndr_id"] not in seen:
                    seen.add(row["ndr_id"])
                    yield row
            page = result.get("next_page")

    def newest_page(self, page: int | None = None) -> tuple[list[dict[str, Any]], int]:
        """
        One page of open NDRs, newest first, and its page number. The TMS adds
        new NDRs at the END of its list, so the newest are on the last page.
        """
        if page is None:
            total = self._request("GET", "/v1/ndr", params={"status": "open", "page": 1, "per_page": 1})["total"]
            page = max(1, -(-total // 50))
        rows = self._request("GET", "/v1/ndr", params={"status": "open", "page": page, "per_page": 50})
        return list(reversed(rows.get("data") or [])), page

    def create_test_ndr(self, reason: str, language: str, name: str) -> dict[str, Any]:
        """Sandbox only: a fresh failed delivery to try the agent on."""
        return self._request("POST", "/v1/sandbox/ndr",
                             body={"reason_code": reason, "language": language, "customer_name": name})

    def register_webhook(self, url: str) -> None:
        self._request("POST", "/v1/webhooks", body={"url": url})

    def get_shipment(self, awb: str) -> dict[str, Any]:
        shipment = self._request("GET", f"/v1/shipments/{awb}")
        with self._guard:
            self._heard.pop(awb, None)
            self._heard[awb] = self._clock(), str(shipment.get("status") or "")
            if len(self._heard) > 1000:
                del self._heard[next(iter(self._heard))]
        return shipment

    def heard_lately(self, awb: str) -> str:
        """The parcel's status when we looked at it, if that is less than two minutes ago. Otherwise nothing."""
        with self._guard:
            at, status = self._heard.get(awb, (0.0, ""))
        return status if status and self._clock() - at < JUST_NOW else ""

    def busy(self) -> bool:
        return self._limiter.busy(self._clock())

    def is_serviceable(self, pincode: str) -> bool:
        result = self._request("GET", f"/v1/pincodes/{pincode}")
        return bool(result.get("valid") and result.get("serviceable"))

    # -- writes: the key is a required argument on purpose --------------------

    PATHS = {"address": "address", "prepaid": "payment-mode",
             "reattempt": "reattempt", "rto": "rto", "opt_out": "opt-out"}

    def write(self, awb: str, action: str, payload: dict[str, Any], idempotency_key: str,
              still_wanted: Callable[[], None] = lambda: None) -> dict[str, Any]:
        """`still_wanted` is called before every further try, and stops us by raising: a minute may have passed since the first one."""
        if not idempotency_key:
            raise ValueError("a TMS write needs an idempotency key")
        return self._request("POST", f"/v1/shipments/{awb}/{self.PATHS[action]}",
                             body=payload, idempotency_key=idempotency_key, still_wanted=still_wanted)


def _retry_after(response: httpx.Response) -> float:
    try:
        return min(60.0, max(1.0, float(response.headers.get("Retry-After", "5"))))
    except ValueError:
        return 5.0


def _read(response: httpx.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        return None


def _rejection(response: httpx.Response) -> TmsRejected:
    """Its reason, in whatever shape it comes: a customer must not go without an answer because of {"error": "text"}."""
    answer = _read(response)
    error = answer.get("error") if isinstance(answer, dict) else None
    error = error if isinstance(error, dict) else {"message": error or ""}
    return TmsRejected(response.status_code, str(error.get("code") or "UNKNOWN"), str(error.get("message") or "")[:200])
