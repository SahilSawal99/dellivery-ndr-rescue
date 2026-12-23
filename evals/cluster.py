"""
Several real servers on one PostgreSQL database, a TMS that loses answers, and one server killed halfway.

    TEST_DATABASE_URL=postgresql+psycopg://... python -m evals.cluster [servers] [customers]

Uses the pretend TMS, and fills the tables of that database: use a throwaway one. About 30 seconds.
Every customer sends the same message to every server at once. It passes if every parcel was booked exactly
once, no NDR got two chats, and the TMS was never asked more often than its limit allows.
"""
import json
import os
import random
import subprocess
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
from sqlalchemy import func, select

from app.db import Claim, Conversation, Database, Message
from evals.fake_tms import FakeTms

TMS, FIRST = 8190, 8191
LIMIT = 30


class Tms:
    """The pretend TMS as a server of its own, for all processes. One in eight answers to a write is lost."""

    def __init__(self) -> None:
        self.fake, self.calls, self.lost = FakeTms(), {}, 0
        self._lock, self._random = threading.Lock(), random.Random(7)
        handler = type("Handler", (BaseHTTPRequestHandler,), {
            "do_GET": lambda h: self.answer(h), "do_POST": lambda h: self.answer(h), "log_message": lambda *_: None, "protocol_version": "HTTP/1.1"})
        self.server = ThreadingHTTPServer(("127.0.0.1", TMS), handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def answer(self, h) -> None:
        body = h.rfile.read(int(h.headers.get("Content-Length", 0)))
        with self._lock:
            self.calls.setdefault(h.headers["Authorization"], []).append(time.monotonic())
            response = self.fake._handle(httpx.Request(h.command, f"http://tms{h.path}", headers=dict(h.headers), content=body))
            lost = h.command == "POST" and self._random.random() < 0.125
            self.lost += lost
        time.sleep(0.05)
        if lost:
            h.close_connection = True
            h.connection.close()
            return
        h.send_response(response.status_code)
        h.send_header("Content-Length", str(len(response.content)))
        h.end_headers()
        h.wfile.write(response.content)

    def busiest_minute(self) -> int:
        return max(sum(0 <= t - first < 60 for t in calls) for calls in self.calls.values() for first in calls)


def main() -> int:
    servers, customers = (int(sys.argv[n]) if len(sys.argv) > n else default for n, default in ((1, 3), (2, 24)))
    url = os.environ["TEST_DATABASE_URL"]
    tms = Tms()
    env = {**os.environ, "DATABASE_URL": url.replace("+psycopg", ""), "TMS_BASE_URL": f"http://127.0.0.1:{TMS}", "APP_SECRET": "cluster-test-only",
           "EVAL_HOOKS_ENABLED": "true", "APP_ENV": "development", "OPS_PASSWORD": "", "TMS_API_KEY": "", "SLEEPY_DATABASE": "false"}
    run = lambda port: subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port), "--log-level", "error", "--no-access-log"],
        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ports = [FIRST + n for n in range(servers)]
    processes = {port: run(port) for port in ports}  # all at once: they also have to agree on who creates the tables
    try:
        return check(tms, ports, processes, customers, Database(url, create_tables=False))
    finally:
        for process in processes.values():
            process.kill()


def check(tms: Tms, ports: list[int], processes: dict, customers: int, db: Database) -> int:
    http = httpx.Client(timeout=100, limits=httpx.Limits(max_connections=None))
    for port in ports:
        for _ in range(100):
            try:
                if http.get(f"http://127.0.0.1:{port}/ready").status_code == 200:
                    break
            except httpx.TransportError:
                time.sleep(0.2)
    # Two parcels for each TMS key, so that its real limit of 30 a minute applies and is still enough.
    parcels = {tms.fake.add(f"C{time.time_ns()}{n}"): f"key {n // 2}" for n in range(customers)}
    pool = ThreadPoolExecutor(customers * len(ports))

    def post(port: int, path: str, body: dict) -> httpx.Response | None:
        try:
            return http.post(f"http://127.0.0.1:{port}{path}", json=body)
        except httpx.TransportError:
            return None  # this server was killed

    def everywhere(calls) -> list:
        return list(pool.map(lambda call: post(*call), calls))

    started = everywhere((port, "/api/eval/conversations", {"awb": awb, "tms_api_key": key}) for awb, key in parcels.items() for port in ports)
    chats = {r.json()["conversation_id"] for r in started if r is not None and r.status_code == 200}
    say = lambda text: everywhere((port, f"/api/eval/conversations/{chat}/messages", {"text": text}) for chat in chats for port in ports)
    say("tomorrow evening" if time.localtime().tm_wday != 5 else "Monday evening")
    threading.Timer(0.6, processes[ports[0]].kill).start()  # while it is booking
    said = Counter(r.status_code if r is not None else "killed" for r in say("yes"))
    bookings = lambda: [len(tms.fake.events(awb, "REATTEMPT_SCHEDULED")) for awb in parcels]
    for _ in range(60):  # what the dead server left is finished by the others, within one lease and one round
        if bookings().count(0) == 0:
            break
        everywhere((ports[-1], f"/api/eval/conversations/{chat}/messages", {"text": "yes"}) for chat in chats)
        time.sleep(2)

    with db.session() as s:
        twice = s.scalar(select(func.count()).select_from(select(Conversation.awb).where(Conversation.awb.in_(parcels)).group_by(
            Conversation.awb).having(func.count() > 1).subquery()))
        greeted = s.scalars(select(func.count()).select_from(Message).where(Message.conversation_id.in_(chats), Message.text.startswith("Hi "))
                            .group_by(
            Message.conversation_id)).all()
        claims = s.scalar(select(func.count()).select_from(Claim).where(Claim.conversation_id.in_(chats)))
    ok = {"every parcel booked exactly once": bookings() == [1] * customers, "one chat for each NDR": len(chats) == customers and twice == 0,
          "every customer greeted once": greeted == [1] * customers, 
          "the TMS limit was kept": tms.busiest_minute() <= LIMIT, "claims": claims == 2 * customers}
    print(f"{len(ports)} servers, {customers} customers, each message sent to every server at once. One server killed. "
          f"{tms.lost} answers of the TMS lost.\nanswers to the yes: {dict(said)}; busiest minute at the TMS: {tms.busiest_minute()} of {LIMIT}")
    for name, passed in ok.items():
        print("PASS" if passed else "FAIL", name)
    if not all(ok.values()):
        print(json.dumps({"bookings": Counter(bookings()), "chats": len(chats), "greeted": Counter(greeted)}, default=str))
    return 0 if all(ok.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
