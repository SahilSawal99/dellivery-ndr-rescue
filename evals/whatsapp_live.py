"""
Is the REAL WhatsApp ready for us? Everything else about WhatsApp in this project is tested against a pretend one.

    python -m evals.whatsapp_live                                   # our number and our templates, asked from Meta
    python -m evals.whatsapp_live --server https://YOUR-URL         # also: does the running server take only Meta's webhooks?
    python -m evals.whatsapp_live --send-to 919876543210            # also: one real reminder. ONLY to your own phone. It costs money

Needs the WHATSAPP_ settings of docs/whatsapp.md, and WHATSAPP_BUSINESS_ACCOUNT_ID for the templates. Without them it says
BLOCKED and ends with 2, so that nobody mistakes it for a pass. 0: all passed. 1: something failed.
The rest needs a person with a phone, and is listed at the end. Written from Meta's documentation; never run against Meta yet.
"""
import argparse
import os
import sys
import uuid

import httpx

from app import whatsapp
from evals.fake_whatsapp import signed

NEEDED = ("WHATSAPP_TOKEN", "WHATSAPP_PHONE_NUMBER_ID", "WHATSAPP_APP_SECRET", "WHATSAPP_VERIFY_TOKEN")
BY_HAND = ("the message arrives, and the console says \"arrived\", then \"read\"", "you answer, book a day and say yes: the TMS has it once",
           "you write STOP, and a new failed delivery for that number stays silent",
           "airplane mode for an hour: the console says \"sent\", then \"arrived\"")
Found = list[tuple[str, bool, str]]


def ask_meta(meta: httpx.Client, phone_id: str, account: str) -> Found:
    number = meta.get(f"/{phone_id}", params={"fields": "verified_name,quality_rating,code_verification_status"})
    found = [("the token opens our number", number.status_code == 200, f"HTTP {number.status_code}")]
    if not account:
        return [*found, ("our templates are approved", False, "set WHATSAPP_BUSINESS_ACCOUNT_ID to check them")]
    approved, after = set(), ""
    while True:
        page = meta.get(f"/{account}/message_templates", params={"fields": "name,language,status", "limit": 100, "after": after})
        if page.status_code != 200:
            return [*found, ("our templates are approved", False, f"HTTP {page.status_code}")]
        rows = page.json()
        approved |= {(t["name"], t["language"]) for t in rows["data"] if t["status"] == "APPROVED"}
        after = ((rows.get("paging") or {}).get("cursors") or {}).get("after", "") if (rows.get("paging") or {}).get("next") else ""
        if not after:
            break
    missing = sorted({(t["name"], t["language"]) for t in whatsapp.templates()} - approved)
    return [*found, ("our templates are approved", not missing, f"missing: {missing}" if missing else f"all {len(whatsapp.templates())}")]


def ask_server(server: httpx.Client, phone_id: str, secret: str, verify: str) -> Found:
    path, word = "/api/webhooks/whatsapp", uuid.uuid4().hex
    hello = lambda token: server.get(path, params={"hub.mode": "subscribe", "hub.verify_token": token, "hub.challenge": word})
    good, bad = hello(verify), hello("wrong")
    body, headers = signed({"statuses": []}, phone_id, secret)
    real, forged = server.post(path, content=body, headers=headers), server.post(path, content=body, headers=signed({}, phone_id, "wrong")[1])
    return [("the server answers Meta's challenge", good.status_code == 200 and good.text == word, f"HTTP {good.status_code}"),
            ("and refuses one with a wrong word", bad.status_code == 403, f"HTTP {bad.status_code}"),
            ("it takes a signed webhook", real.status_code == 200, f"HTTP {real.status_code}"),
            ("and refuses a forged one", forged.status_code in (401, 403), f"HTTP {forged.status_code}")]


def main(args: list[str] | None = None) -> int:
    options = argparse.ArgumentParser()
    options.add_argument("--server")
    options.add_argument("--send-to")
    chosen = options.parse_args(args)
    if missing := [name for name in NEEDED if not os.getenv(name)]:
        print(f"BLOCKED: nothing was sent to Meta and nothing was checked. Not set: {', '.join(missing)}. See docs/whatsapp.md.")
        return 2
    token, phone_id, secret, verify = (os.environ[name] for name in NEEDED)
    version = os.getenv("WHATSAPP_API_VERSION") or "v27.0"
    with httpx.Client(base_url=f"{whatsapp.URL}/{version}", headers={"Authorization": f"Bearer {token}"}, timeout=20) as meta:
        found = ask_meta(meta, phone_id, os.getenv("WHATSAPP_BUSINESS_ACCOUNT_ID", ""))
    if chosen.server:
        with httpx.Client(base_url=chosen.server, timeout=90) as server:
            found += ask_server(server, phone_id, secret, verify)
    if chosen.send_to:
        try:
            whatsapp.Client(token, phone_id, version).send(chosen.send_to, whatsapp.template("reminder", "en", "Snitch"))
            found.append(("WhatsApp accepted one reminder", True, "accepted is not arrived: look at the phone"))
        except (whatsapp.NotSent, whatsapp.Unknown, whatsapp.Refused) as exc:
            found.append(("WhatsApp accepted one reminder", False, str(exc)))
    for name, ok, why in found:
        print(f"{'PASS' if ok else 'FAIL'}  {name} ({why})")
    print("\nStill to do by hand, with your own phone:", *BY_HAND, sep="\n  - ")
    return int(not all(ok for _, ok, _ in found))


if __name__ == "__main__":
    sys.exit(main())
