"""The documents say what the code does, and their links lead somewhere."""
import re
from pathlib import Path

import pytest

from app.api.site import WHATSAPP_PATH
from app.config import Settings
from app.desk import Desk
from app.main import create_app
from tests.test_conversations import Chat

ROOT = Path(__file__).parent.parent
DOCUMENTS = [ROOT / "README.md", ROOT / "ARCHITECTURE.md", *sorted((ROOT / "docs").glob("*.md"))]


@pytest.fixture
def chat(tmp_path):
    return Chat(tmp_path)


def test_the_api_document_names_every_address_and_no_other(chat):
    app = create_app(Settings("http://tms", "sqlite://", True, 60, False), service=chat.service)
    paths = app.openapi()["paths"]
    real = {(method.upper(), path) for path in paths for method in paths[path]}
    told = re.findall(r"^\| (GET|POST) \| `(/[^`]+)`", (ROOT / "docs/api.md").read_text(encoding="utf-8"), re.M)
    assert len(told) == len(set(told)), "an address is there twice"
    assert {row for row in told if row[1] != WHATSAPP_PATH} == real


def test_the_figures_are_explained(chat):
    dashboard, text = Desk(chat.service).dashboard("test"), (ROOT / "docs/metrics.md").read_text(encoding="utf-8")
    parts = {"desk", "outcomes", "status", "basis"}  # groups of figures, whose parts have their own rows
    names = {n for n in dashboard["now"] if n not in ("booked", "delivered")} | {
        n for n in dashboard["metrics"] if not n.endswith("_percent") and n not in parts}
    missing = {n for n in names if f"`{n}" not in text}
    assert not missing


def test_the_readme_has_what_the_contest_asks_for_and_stays_short():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    for needed in ("## Run it", "(.env.example)", "## Test logins", "## Feature status", "## AI usage log", "/api/eval/conversations"):
        assert needed in text, needed
    assert len(text.split()) < 1800, "details belong in docs/"


def _anchors(document: Path) -> set[str]:
    """As GitHub makes them from the headings."""
    headings = re.findall(r"^#+ (.+)$", re.sub(r"```.*?```", "", document.read_text(encoding="utf-8"), flags=re.S), re.M)
    return {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in headings}


@pytest.mark.parametrize("document", DOCUMENTS, ids=lambda d: d.name)
def test_links_lead_somewhere(document):
    for link in re.findall(r"\]\(([^)\s]+)\)", document.read_text(encoding="utf-8")):
        if re.match(r"https?:|mailto:", link):
            continue
        name, _, anchor = link.partition("#")
        target = (document.parent / name).resolve() if name else document
        assert target.exists(), link
        if anchor and target.suffix == ".md":
            assert anchor in _anchors(target), link
