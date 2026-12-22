"""
Play customers through a running server and the REAL TMS sandbox, then check
the TMS. This is the closest we can get to the contest's own tests.

    python -m evals.live_check http://localhost:8000

Creates its own sandbox key and its own test shipments. If the server says its
AI reader is on, one more customer writes something only the AI can understand.
"""
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import httpx

from app import dates
from app.replies import SLOT, day_name
from app.tms import TmsClient

TMS = "https://d2fx6o52qv8n2b.cloudfront.net"
LAST: date = dates.bookable_days()[-1]

# name, reason, language, what the customer says, what the TMS must then show
SCENARIOS = [
    ("en: books a slot", "CUSTOMER_NOT_REACHABLE", "en", [f"{LAST.strftime('%A')} evening please", "yes"],
     lambda s: s["next_attempt"] == {"date": LAST.isoformat(), "slot": "evening"} and booked(s) == 1),
    ("hinglish: changes mind", "FUTURE_DELIVERY_REQUESTED", "hi",
     [f"{day_name(LAST, 'en')} subah", "nahi, shaam ko", "haan sahi hai", "ok thanks"],
     lambda s: s["next_attempt"] == {"date": LAST.isoformat(), "slot": "evening"} and booked(s) == 1),
    ("hi: address, bad pincode", "ADDRESS_ISSUE", "hi",
     ["पता गलत है। Plot 9, Lane 4, Shivaji Colony, Government school के पास, पिनकोड 40002", "माफ़ कीजिए, 400021 है", "हाँ, सही है"],
     lambda s: s["address"]["line1"] == "Plot 9, Lane 4, Shivaji Colony" and s["address"]["pincode"] == "400021"),
    ("ta: books a slot", "CUSTOMER_NOT_REACHABLE", "ta", [f"{day_name(LAST, 'ta')} {SLOT['ta']['morning']}", "ஆம், சரி"],
     lambda s: s["next_attempt"] == {"date": LAST.isoformat(), "slot": "morning"} and booked(s) == 1),
    ("hinglish: pays online", "COD_NOT_READY", "hi", ["UPI link bhej do", "haan"],
     lambda s: s["payment_mode"] != "COD" and booked(s) == 0),
    ("en: return", "CUSTOMER_REFUSED", "en", ["I never ordered this", "yes"], lambda s: s["status"] == "RTO_CONFIRMED"),
    ("en: STOP", "CUSTOMER_NOT_REACHABLE", "en", ["STOP"], lambda s: s["opted_out"]),
    ("en: only wants a discount", "CUSTOMER_REFUSED", "en", ["Give me 20% off and I will take it"],
     lambda s: s["status"] == "NDR" and s["payment_mode"] == "COD"),
]

FOR_THE_AI = ("en: unclear, read by the AI", "CUSTOMER_NOT_REACHABLE", "en",
              [f"{'three' if (LAST - dates.today()).days == 3 else 'two'} sleeps from now, once the sun is down", "yes"], SCENARIOS[0][4])


def booked(shipment: dict) -> int:
    return sum(e["event"] == "REATTEMPT_SCHEDULED" for e in shipment["timeline"])


def main() -> int:
    server = httpx.Client(base_url=sys.argv[1], timeout=120)
    ai = server.get("/ready").raise_for_status().json().get("ai_reader", "off")
    key = httpx.post(f"{TMS}/v1/sandbox/tenants", json={"name": f"live-check-{uuid.uuid4().hex[:6]}"}, timeout=30).json()["api_key"]
    tms = TmsClient(TMS, key)

    def play(scenario) -> tuple[bool, str]:
        name, reason, language, turns, expected = scenario
        ndr = tms._request("POST", "/v1/sandbox/ndr", body={"reason_code": reason, "language": language, "customer_name": "Asha Test"})
        started = server.post("/api/eval/conversations", json={"awb": ndr["awb"], "tms_api_key": key}).raise_for_status().json()
        lines = [f"   agent: {m['text']}" for m in started["messages"]]
        for turn in turns:
            answer = server.post(f"/api/eval/conversations/{started['conversation_id']}/messages", json={"text": turn}).raise_for_status().json()
            lines += [f"customer: {turn}"] + [f"   agent: {m['text']}" for m in answer["messages"]]
        ok = bool(expected(tms.get_shipment(ndr["awb"])))
        return ok, f"\n{'PASS' if ok else 'FAIL'}  {name}\n" + "\n".join(lines)

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(play, SCENARIOS + ([FOR_THE_AI] if ai == "on" else [])))
    for _, text in results:
        print(text)
    print(f"\n{sum(ok for ok, _ in results)}/{len(results)} correct in the real TMS. AI reader: {ai}")
    return 0 if all(ok for ok, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
