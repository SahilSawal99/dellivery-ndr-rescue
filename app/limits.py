"""Rate limits, so one caller cannot fill the database or use up the TMS allowance."""
import ipaddress
import os
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable

from fastapi import HTTPException, Request


class Limit:
    """At most `count` calls in any `seconds`, for each key. For this server alone; shared.SharedLimit is for all of them."""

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

    def full(self, key: str = "") -> bool:
        """Would a call be refused now? Counts nothing."""
        with self._lock:
            return sum(self._clock() - t < self._seconds for t in self._calls.get(key, ())) >= self._count


def caller(request: Request) -> str:
    """
    The caller's address. On Render, Cloudflare sets this header itself, so
    unlike X-Forwarded-For a caller cannot choose what it says. Anywhere else
    they could, so there it is not believed. One home has a whole IPv6 /64.
    """
    address = os.getenv("RENDER") and request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "")
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address[:64]
    return str(ipaddress.ip_network(f"{ip}/64", strict=False)) if ip.version == 6 and not ip.ipv4_mapped else str(ip)
