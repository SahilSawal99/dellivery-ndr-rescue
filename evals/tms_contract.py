"""
What we rely on in the TMS, checked against the REAL sandbox: the shape of its answers, what it
refuses, and what it does with a key that comes twice.

    python -m evals.tms_contract      # its own new keys and test shipments; about 15 seconds

tests/test_contracts.py runs the same table against evals/fake_tms.py. So when the sandbox and this table
agree, the pretend TMS that all the other tests use behaves like the real one, at least in these points.
It is the sandbox, not the production TMS: that needs a production key from Dellivery.
"""
import sys
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any, NamedTuple

import httpx

from app import dates
from app.tms import TmsClient, TmsRejected

SANDBOX = "https://d2fx6o52qv8n2b.cloudfront.net"
PARTS = 4


class Check(NamedTuple):
    what: str
    ask: Callable[["Shop"], Any]
    expected: Any


class Shop:
    """One client, and as many fresh failed deliveries as the checks need."""

    def __init__(self, tms: TmsClient) -> None:
        self.tms = tms
        self.day, self.last = dates.bookable_days()[-1].isoformat(), {}

    def parcel(self, reason: str = "CUSTOMER_NOT_REACHABLE") -> str:
        return self.tms.create_test_ndr(reason, "en", "Contract Test")["awb"]

    def write(self, awb: str, action: str, payload: dict | None = None, key: str = "") -> dict:
        return self.tms.write(awb, action, payload or {}, key or uuid.uuid4().hex)

    def book(self, awb: str, slot: str = "evening", day: str = "", key: str = "") -> dict:
        return self.write(awb, "reattempt", {"date": day or self.day, "slot": slot, "note": "contract"}, key)


def said(ask: Callable[[], Any]) -> str:
    """How it was refused, such as "422", or "accepted". The code after the number is only for people."""
    try:
        ask()
        return "accepted"
    except TmsRejected as exc:
        return str(exc.status)


def types(value: dict, *names: str) -> dict[str, str]:
    return {name: type(value.get(name)).__name__ for name in names}


def bookings(shipment: dict) -> int:
    return sum(e["event"] == "REATTEMPT_SCHEDULED" for e in shipment["timeline"])


def same_key_twice(shop: Shop) -> tuple:
    awb, key = shop.parcel(), uuid.uuid4().hex
    shop.book(awb, "evening", key=key)
    shop.book(awb, "evening", key=key)
    return bookings(shop.tms.get_shipment(awb)), "booking"


def same_key_other_wish(shop: Shop) -> str:
    awb, key = shop.parcel(), uuid.uuid4().hex
    shop.book(awb, "evening", key=key)
    shop.book(awb, "morning", key=key)
    return shop.tms.get_shipment(awb)["next_attempt"]["slot"]


def after_return(shop: Shop) -> str:
    awb = shop.parcel()
    shop.write(awb, "rto", {"reason": "contract"})
    return said(lambda: shop.book(awb))


def after_stop(shop: Shop) -> str:
    awb = shop.parcel()
    shop.write(awb, "opt_out")
    return said(lambda: shop.book(awb))


def paid(shop: Shop) -> dict:
    awb = shop.parcel()
    shop.write(awb, "prepaid", {"mode": "prepaid"})
    shipment = shop.tms.get_shipment(awb)
    return {"mode": shipment["payment_mode"], **types(shipment, "payment_link")}


def moved_house(shop: Shop) -> dict:
    awb, address = shop.parcel(), {"line1": "Plot 9, Lane 4", "landmark": "school", "city": "Mumbai", "pincode": "400021"}
    shop.write(awb, "address", address)
    kept = shop.tms.get_shipment(awb)["address"]
    return {name: kept[name] for name in address}


def ndr_shape(shop: Shop) -> dict:
    ndr = shop.tms.get_ndr(shop.parcel())
    return {**types(ndr, "awb", "ndr_id", "brand", "reason_code", "cod_amount", "address", "items", "customer"),
            **types(ndr["customer"], "name", "phone")}


def shipment_shape(shop: Shop) -> dict:
    shipment = shop.tms.get_shipment(shop.parcel())
    return {**types(shipment, "awb", "status", "next_attempt", "opted_out", "payment_mode", "timeline"), "is": shipment["status"]}


CHECKS = [
    Check("a failed delivery has what we read from it", ndr_shape, {
        "awb": "str", "ndr_id": "str", "brand": "str", "reason_code": "str", "cod_amount": "int", "address": "dict", "items": "list",
        "customer": "dict", "name": "str", "phone": "str"}),
    Check("a shipment has its status, booking and history", shipment_shape, {
        "awb": "str", "status": "str", "next_attempt": "NoneType", "opted_out": "bool", "payment_mode": "str", "timeline": "list", "is": "NDR"}),
    Check("a parcel that does not exist", lambda shop: said(lambda: shop.tms.get_shipment("NO-SUCH-PARCEL")), "404"),
    Check("a booking is confirmed with its day and slot", lambda shop: (lambda s: (s["status"], s["next_attempt"]["slot"]))(shop.book(shop.parcel())),
          ("REATTEMPT_SCHEDULED", "evening")),
    Check("the same key twice books once", same_key_twice, (1, "booking")),
    Check("the same key with another wish keeps the OLD booking, so each decision needs a new key", same_key_other_wish, "evening"),
    Check("yesterday", lambda shop: said(lambda: shop.book(shop.parcel(), day=(dates.today() - timedelta(days=1)).isoformat())), "422"),
    Check("a week ahead", lambda shop: said(lambda: shop.book(shop.parcel(), day=(dates.today() + timedelta(days=7)).isoformat())), "422"),
    Check("a slot that does not exist", lambda shop: said(lambda: shop.book(shop.parcel(), slot="midnight")), "422"),
    Check("a new address is kept as it was sent", moved_house, {
        "line1": "Plot 9, Lane 4", "landmark": "school", "city": "Mumbai", "pincode": "400021"}),
    Check("an address with half a pincode", lambda shop: said(lambda: shop.write(shop.parcel(), "address", {
        "line1": "Plot 9", "landmark": "", "city": "Mumbai", "pincode": "4000"})), "422"),
    Check("a pincode that is served", lambda shop: shop.tms.is_serviceable("400021"), True),
    Check("half a pincode is not served", lambda shop: shop.tms.is_serviceable("4000"), False),
    Check("paying online gives a link", paid, {"mode": "PREPAID_PENDING", "payment_link": "str"}),
    Check("a booking after STOP", after_stop, "409"),
    Check("a booking for a parcel that goes back is ACCEPTED, so we look first (bookings._over)", after_return, "accepted"),
]


def main() -> int:
    def part(n: int) -> list:  # the limit of 30 requests a minute is for each key
        key = httpx.post(f"{SANDBOX}/v1/sandbox/tenants", json={"name": f"contract-{uuid.uuid4().hex[:6]}"}, timeout=30).json()["api_key"]
        shop = Shop(TmsClient(SANDBOX, key))
        return [(check, check.ask(shop)) for check in CHECKS[n::PARTS]]

    wrong = 0
    print("The REAL TMS sandbox (not the production TMS):")
    with ThreadPoolExecutor(PARTS) as pool:
        results = [result for found in pool.map(part, range(PARTS)) for result in found]
    for check, found in results:
        wrong += found != check.expected
        print(f"  {'ok   ' if found == check.expected else 'WRONG'}  {check.what}" + ("" if found == check.expected else f": {found}, not {check.expected}"))
    stranger = said(lambda: TmsClient(SANDBOX, "not-a-key").get_shipment("X"))
    wrong += stranger != "401"
    print(f"  {'ok   ' if stranger == '401' else 'WRONG'}  a wrong key is refused with {stranger}")
    print(f"{len(CHECKS) + 1 - wrong} of {len(CHECKS) + 1} as expected")
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
