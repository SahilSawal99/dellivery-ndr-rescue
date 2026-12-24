"""
Client for the Dellivery TMS.

The TMS allows 30 requests a minute per key, fails at random, and can apply a
write and then lose the response. So:

* every request waits its turn in a per-key rate limiter;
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
from collections.abc import Callable, Iterator
from typing import Any

import httpx

LIMIT_PER_MINUTE = 30


class TmsError(Exception):
    """Base class for TMS problems."""


class TmsUnavailable(TmsError):
    """Gave up retrying. For a write, it is UNKNOWN whether it was applied."""


class TmsRejected(TmsError):
    """The TMS understood the request and said no (4xx). Retrying cannot help."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(f"{status} {code}: {message}")
        self.status, self.code = status, code


class RateLimiter:
    """At most `limit` requests in any `window` seconds, shared between threads."""

    def __init__(self, limit: int = LIMIT_PER_MINUTE, window: float = 60.0) -> None:
        self.limit, self.window = limit, window
        self._sent: deque[float] = deque()
        self._paused_until = 0.0
        self._lock = threading.Lock()

    def wait_time(self, now: float) -> float:
        """Reserve a place and return 0, or return how long to wait first."""
        with self._lock:
            if now < self._paused_until:
                return self._paused_until - now
            while self._sent and now - self._sent[0] >= self.window:
                self._sent.popleft()
            if len(self._sent) >= self.limit:
                return self.window - (now - self._sent[0])
            self._sent.append(now)
            return 0.0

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

    def close(self) -> None:
        self._http.close()

    # -- one request, with retries ------------------------------------------

    def _request(self, method: str, path: str, *, params: dict | None = None,
                 body: dict | None = None, idempotency_key: str | None = None) -> dict[str, Any]:
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else {}
        deadline = self._clock() + self._deadline_seconds
        problem = "no attempt was made"

        for attempt in range(1, self._max_attempts + 1):
            while (wait := self._limiter.wait_time(self._clock())) > 0:
                self._sleep_before(deadline, wait, problem)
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
                    try:
                        return response.json()
                    except ValueError:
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
        return self._request("GET", f"/v1/shipments/{awb}")

    def is_serviceable(self, pincode: str) -> bool:
        result = self._request("GET", f"/v1/pincodes/{pincode}")
        return bool(result.get("valid") and result.get("serviceable"))

    # -- writes: the key is a required argument on purpose --------------------

    PATHS = {"address": "address", "prepaid": "payment-mode",
             "reattempt": "reattempt", "rto": "rto", "opt_out": "opt-out"}

    def write(self, awb: str, action: str, payload: dict[str, Any], idempotency_key: str) -> dict[str, Any]:
        if not idempotency_key:
            raise ValueError("a TMS write needs an idempotency key")
        return self._request("POST", f"/v1/shipments/{awb}/{self.PATHS[action]}",
                             body=payload, idempotency_key=idempotency_key)


def _retry_after(response: httpx.Response) -> float:
    try:
        return min(60.0, max(1.0, float(response.headers.get("Retry-After", "5"))))
    except ValueError:
        return 5.0


def _rejection(response: httpx.Response) -> TmsRejected:
    try:
        error = response.json().get("error") or {}
    except ValueError:
        error = {}
    return TmsRejected(response.status_code, error.get("code", "UNKNOWN"), error.get("message", ""))
