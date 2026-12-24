"""
A real browser against the real app, on a real port. Only the TMS is pretended (evals/fake_tms.py).

Server and browser both think it is 10:00 in India on Monday 21 December 2026, so no test depends on the day it runs.
Any error in a page's script, or anything our content policy blocks, fails the test it happened in.
"""
import threading
import time
from datetime import datetime

import pytest
import uvicorn
from playwright.sync_api import Page, expect, sync_playwright

from app.auth import one_time_code
from app.config import Settings
from app.db import Conversation, Switch
from app.main import create_app
from app.pilot import PAUSE
from tests.conftest import monday_morning  # noqa: F401
from tests.test_conversations import Chat

NOW = datetime.fromisoformat("2026-12-21T10:00:00+05:30")
PASSWORDS = {"": "ndr-desk-demo", "vera": "long-password-0", "anil": "long-password-1", "ritu": "long-password-2", "fatima": "long-password-3"}
USERS = "vera:viewer=long-password-0,anil:agent=long-password-1,ritu:agent=long-password-2,fatima:admin=long-password-3"
SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"  # of nobody: made for these tests
expect.set_options(timeout=8000)


class Desk:
    """The app with a few customers, and what a test needs to look behind the page."""

    def __init__(self, tmp_path, **settings):
        self.chat = Chat(tmp_path, brand="Snitch")
        self.tms, self.service = self.chat.tms, self.chat.service
        self.ids = {"A1": self.chat.id}
        config = Settings("http://tms", "sqlite://", False, 60, False, tms_api_key="k", app_secret="s",
                          **{"ops_password": PASSWORDS[""], "ops_users": USERS, **settings})
        self.server = uvicorn.Server(uvicorn.Config(create_app(config, service=self.service), port=0, log_level="error"))
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()
        until = time.monotonic() + 20
        while not self.server.started:
            assert self.thread.is_alive() and time.monotonic() < until, "the server did not start"
            time.sleep(0.02)
        self.url = f"http://127.0.0.1:{self.server.servers[0].sockets[0].getsockname()[1]}"

    def customer(self, name: str, *texts: str, reason="CUSTOMER_NOT_REACHABLE", source="pilot", **ndr) -> str:
        self.tms.add(name, reason, **ndr)
        self.ids[name], _ = self.service.start(name, "k", source=source)
        for text in texts:
            self.service.receive(self.ids[name], text)
        return self.ids[name]

    def delivered(self, name: str) -> None:
        self.tms.shipments[name]["status"] = "DELIVERED"
        self.service._look_up_outcome(self.ids[name], "polling")

    def writes(self, name: str) -> list[str]:
        return [e["event"] for e in self.tms.shipments[name]["timeline"][1:]]

    def _case(self, name: str) -> Conversation:
        with self.service.db.session() as s:
            return s.get(Conversation, self.ids[name])

    def service_owner(self, name: str) -> str:
        return self._case(name).assigned_to

    def service_status(self, name: str) -> str:
        return self._case(name).status

    def service_paused(self) -> bool:
        with self.service.db.session() as s:
            return bool((row := s.get(Switch, PAUSE)) and row.on)

    def link(self, name: str) -> str:
        with self.service.db.session() as s:
            return f"{self.url}/chat#{self.service.links.make(s, self.ids[name])[0]}"

    def stop(self) -> None:
        self.server.should_exit = True
        self.thread.join(20)


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch()
        yield chromium
        chromium.close()


@pytest.fixture
def make_desk(tmp_path):
    made = []

    def make(**settings) -> Desk:
        made.append(Desk(tmp_path, **settings))
        return made[-1]
    yield make
    for desk in made:
        desk.stop()


@pytest.fixture
def desk(make_desk) -> Desk:
    desk = make_desk()
    desk.customer("B1", "tomorrow evening", "yes", brand="Snitch", city="Mumbai", pincode="400001")
    desk.customer("C1", "I want to talk to a person", brand="Plum", language="hi")
    desk.customer("D1", "tomorrow evening", "yes", brand="Plum", reason="COD_NOT_READY")
    desk.delivered("D1")
    return desk


@pytest.fixture
def open_page(browser):
    """Opens pages of any size. At the end, none of them may have had an error."""
    contexts, wrong = [], []

    def open_(url: str = "", width: int = 1440, height: int = 900, **more) -> Page:
        context = browser.new_context(viewport={"width": width, "height": height}, timezone_id="Asia/Kolkata", locale="en-IN", **more)
        contexts.append(context)
        page = context.new_page()
        page.clock.install(time=NOW)
        page.on("pageerror", lambda error: wrong.append(str(error)))
        # A refused request is written to the console by the browser itself. The tests look at those on the page.
        page.on("console", lambda said: said.type == "error" and "Failed to load resource" not in said.text and wrong.append(said.text))
        if url:
            page.goto(url)
        return page
    yield open_
    for context in contexts:
        context.close()
    assert wrong == []


@pytest.fixture
def sign_in(open_page):
    def sign_in_(desk: Desk, name: str = "anil", place: str = "", **size) -> Page:
        page = open_page(f"{desk.url}/console{place}", **size)
        page.get_by_label("Password").wait_for()
        if name:
            page.get_by_label("Name", exact=True).fill(name)
        page.get_by_label("Password").fill(PASSWORDS[name])
        page.get_by_role("button", name="Sign in").click()
        page.locator("#console").wait_for()
        return page
    return sign_in_


def code_now() -> str:
    return one_time_code(SECRET, int(time.time()) // 30)
