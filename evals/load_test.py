"""
Many customers at once while the TMS is slow. Uses the pretend TMS, so it cannot harm the sandbox.

    python -m evals.load_test [customers] [seconds the TMS takes] [--limit]

With --limit the TMS takes only 30 requests a minute, as the real one does. The customers are then a queue, so
time runs four times as fast; 100 of them take about a minute.

TEST_DATABASE_URL runs it on PostgreSQL (its tables are filled, so use a throwaway one).
"""
import os
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import httpx
import uvicorn

from app.config import Settings
from app.db import Database
from app.main import create_app
from app.service import Service
from app.tms import SPREAD, RateLimiter, TmsClient
from evals.fake_tms import FakeTms, tomorrow_evening

PORT = 8098
FAST = 4  # so many times, with --limit


class SlowTms(httpx.BaseTransport):
    def __init__(self, fake: FakeTms) -> None:
        self.fake, self.seconds = fake, 0.0

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        time.sleep(self.seconds)
        return self.fake.transport.handle_request(request)


def main() -> int:
    limited = "--limit" in sys.argv
    given, fast = [word for word in sys.argv[1:] if word != "--limit"], FAST if limited else 1
    customers = int(given[0]) if given else 100
    fake = FakeTms()
    tms = SlowTms(fake)
    client = TmsClient("http://tms", "k", transport=tms, limiter=RateLimiter(10**6), sleep=lambda s: time.sleep(s / fast),
                       clock=lambda: time.monotonic() * fast)
    url = os.getenv("TEST_DATABASE_URL") or f"sqlite:///{tempfile.mkdtemp()}/load.db"
    service = Service(Database(url), lambda _: client, timedelta(hours=1))
    chats = [service.start(fake.add(f"L{n}"), "k")[0] for n in range(customers)]
    seconds = float(given[1]) if len(given) > 1 else 3.0
    tms.seconds = seconds / fast
    if limited:
        client._limiter = RateLimiter(spread=SPREAD)

    with service.db.session() as s:
        keys = {c: service.links.make(s, c)[0] for c in chats}

    server = uvicorn.Server(uvicorn.Config(create_app(Settings("http://tms", "", False, 60, False), service), port=PORT, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)

    # A connection for each customer. Sharing one client made the test itself the slow part.
    browsers = {c: httpx.Client(base_url=f"http://127.0.0.1:{PORT}", timeout=120) for c in [*chats, "monitor"]}
    with ThreadPoolExecutor(customers + 1) as pool:
        def timed(call) -> tuple[float, int]:
            started = time.monotonic()
            status = call().status_code
            return fast * (time.monotonic() - started), status

        def say(text: str) -> list[tuple[float, int]]:
            post = lambda c: browsers[c].post("/api/chat/messages", json={"text": text}, headers={"X-Chat-Key": keys[c]})
            return list(pool.map(lambda c: timed(lambda: post(c)), chats))

        asked = say(tomorrow_evening())  # needs no TMS
        done = threading.Event()

        def watch() -> list[tuple[float, int]]:
            seen = []
            while not done.wait(0.2):
                seen.append(timed(lambda: browsers["monitor"].get("/health")))
            return seen
        watching = pool.submit(watch)
        began, bookings = time.monotonic(), lambda: [len(fake.events(f"L{n}", "REATTEMPT_SCHEDULED")) for n in range(customers)]
        booked = say("yes")  # each waits for the TMS
        done.set()
        health = watching.result()
    server.should_exit = True

    def show(name: str, calls: list[tuple[float, int]]) -> None:
        times = sorted(t for t, _ in calls)
        print(f"{name:34} typical {times[len(times) // 2]:.2f} s, slowest {times[-1]:.2f} s, failed {sum(s != 200 for _, s in calls)}")

    print(f"{customers} customers at once, TMS taking {seconds:g} s, {service.db.engine.dialect.name}")
    show("a question (no TMS)", asked)
    show("a booking (waits for the TMS)", booked)
    show("health check during the bookings", health)
    if limited:
        print(f"booked in the first answer: {bookings().count(1)}. The others heard \"not confirmed yet\"")
        while 0 in bookings() and time.monotonic() - began < 120:
            service.finish_pending_writes()  # what the background job does
            time.sleep(1)
        print(f"everybody was booked after {fast * (time.monotonic() - began) / 60:.1f} minutes")
    print(f"booked exactly once: {bookings().count(1)}/{customers}")
    return 0 if bookings() == [1] * customers and all(s == 200 for _, s in asked + booked + health) else 1


if __name__ == "__main__":
    sys.exit(main())
