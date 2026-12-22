"""Rate limits, so one caller cannot fill the database or use up the TMS allowance."""
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable

from fastapi import HTTPException, Request


class Limit:
    """At most `count` calls in any `seconds`, for each key. Kept in memory: one process, as everywhere here."""

    def __init__(self, count: int, seconds: float = 60, clock: Callable[[], float] = time.monotonic) -> None:
        self._count, self._seconds, self._clock = count, seconds, clock
        self._calls: defaultdict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str = "") -> None:
        if seconds := self.wait(key):
            raise HTTPException(429, "Too many requests. Please wait a moment.", {"Retry-After": str(seconds)})

    def wait(self, key: str = "") -> int:
        """Count this call and return 0, or return how many seconds until one is allowed."""
        now = self._clock()
        with self._lock:
            if len(self._calls) > 10_000:  # forget the keys that have gone quiet
                self._calls = defaultdict(deque, {k: v for k, v in self._calls.items() if now - v[-1] < self._seconds})
            calls = self._calls[key]
            while calls and now - calls[0] >= self._seconds:
                calls.popleft()
            if len(calls) >= self._count:
                return int(self._seconds - (now - calls[0])) + 1
            calls.append(now)
            return 0


def caller(request: Request) -> str:
    """
    The caller's address. Render sits behind Cloudflare, which sets this header
    itself, so unlike X-Forwarded-For a caller cannot choose what it says.
    """
    return request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "")
