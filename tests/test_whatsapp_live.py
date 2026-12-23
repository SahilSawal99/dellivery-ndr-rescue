"""The checker for the real WhatsApp, itself checked with a pretend Meta. This is NOT a test of the real WhatsApp."""
import httpx
import pytest
from fastapi.testclient import TestClient

from app import whatsapp
from app.config import Settings
from app.main import create_app
from evals import whatsapp_live
from evals.fake_whatsapp import PHONE_ID, SECRET, VERIFY


def test_without_credentials_it_says_blocked_and_never_passes(monkeypatch, capsys):
    for name in whatsapp_live.NEEDED:
        monkeypatch.delenv(name, raising=False)
    assert whatsapp_live.main([]) == 2
    assert "BLOCKED" in capsys.readouterr().out


@pytest.mark.parametrize("status, right", [("APPROVED", True), ("PENDING", False)])
def test_it_reads_every_page_of_templates(status, right):
    ours = [{"name": t["name"], "language": t["language"], "status": "APPROVED"} for t in whatsapp.templates()]
    ours[-1]["status"] = status

    def meta(request):
        if "message_templates" not in request.url.path:
            return httpx.Response(200, json={"id": PHONE_ID})
        first = not request.url.params["after"]
        return httpx.Response(200, json={"data": ours[:5] if first else ours[5:],
                                         "paging": {"cursors": {"after": "p2"}, **({"next": "https://more"} if first else {})}})
    found = whatsapp_live.ask_meta(httpx.Client(base_url="https://meta", transport=httpx.MockTransport(meta)), PHONE_ID, "account")
    assert [ok for _, ok, _ in found] == [True, right]


def test_a_wrong_token_fails():
    meta = httpx.Client(base_url="https://meta", transport=httpx.MockTransport(lambda _: httpx.Response(401, json={})))
    assert not any(ok for _, ok, _ in whatsapp_live.ask_meta(meta, PHONE_ID, "account"))


def test_our_own_server_passes_the_webhook_checks(tmp_path):
    config = Settings("http://tms", f"sqlite:///{tmp_path}/w.db", False, 60, False, whatsapp_token="token", whatsapp_phone_number_id=PHONE_ID,
                      whatsapp_app_secret=SECRET, whatsapp_verify_token=VERIFY)
    found = whatsapp_live.ask_server(TestClient(create_app(config)), PHONE_ID, SECRET, VERIFY)
    assert len(found) == 4 and all(ok for _, ok, _ in found), found
