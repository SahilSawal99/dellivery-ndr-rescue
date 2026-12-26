"""
An in-memory TMS that behaves like the sandbox, faults included.

The rules were copied from what the real sandbox was seen to do, e.g. a reused
idempotency key returns the first result even if the body changed, and a
booking is accepted after an RTO. `faults` is a list consumed one per request:
"500" (nothing applied), "lost" (a change was applied, then the response is lost), "429".
"""
import json
import re
from datetime import timedelta

import httpx

from app import dates


def tomorrow_evening() -> str:
    """What a customer says today, by India's calendar. On a Saturday tomorrow is a Sunday, when nobody delivers, so they say Monday."""
    return "Monday evening" if dates.today().weekday() == dates.SUNDAY - 1 else "tomorrow evening"


class FakeTms:
    def __init__(self) -> None:
        self.ndrs: dict[str, dict] = {}
        self.shipments: dict[str, dict] = {}
        self.unserviceable = {"999999"}
        self.faults: list[str] = []
        self.gives_links = True  # to pay online
        self.requests: list[tuple[str, str]] = []
        self._by_key: dict[str, tuple[int, dict]] = {}

    def add(self, awb: str, reason: str = "CUSTOMER_NOT_REACHABLE", language: str | None = "en",
            city: str = "Pune", pincode: str = "411001", remark: str = "", brand: str = "Snitch") -> str:
        address = {"line1": "108, Civil Lines", "city": city, "pincode": pincode}
        self.ndrs[awb] = {
            "ndr_id": f"NDR-{awb}", "awb": awb, "brand": brand, "reason_code": reason,
            "courier_remark": remark, "attempt_no": 1, "payment_mode": "COD", "cod_amount": 399,
            "customer": {"name": "Test Person", "phone": "9876543210", "preferred_language": language},
            "address": address, "items": [{"sku": "S1", "name": "Kurta", "qty": 1}],
        }
        self.shipments[awb] = {
            "awb": awb, "status": "NDR", "payment_mode": "COD", "payment_link": None,
            "address": dict(address), "next_attempt": None, "opted_out": False,
            "timeline": [{"event": "DELIVERY_FAILED", "detail": reason}],
        }
        return awb

    def events(self, awb: str, name: str) -> list[dict]:
        return [e for e in self.shipments[awb]["timeline"] if e["event"] == name]

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self._handle)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append((request.method, request.url.path))
        reads = request.method == "GET" and self.faults[:1] == ["lost"]  # a read applies nothing, so "lost" waits for the next change
        fault = self.faults.pop(0) if self.faults and not reads else None
        if fault == "500":
            return httpx.Response(500, json={"error": {"code": "INTERNAL"}})
        if fault == "429":
            return httpx.Response(429, headers={"Retry-After": "2"})
        status, body = self._route(request)
        if fault == "lost":
            raise httpx.ReadTimeout("response lost", request=request)
        return httpx.Response(status, json=body)

    def _route(self, request: httpx.Request) -> tuple[int, dict]:
        path, query = request.url.path, request.url.params
        if path == "/v1/sandbox/ndr":
            body = json.loads(request.content)
            return 201, self.ndrs[self.add(f"T{len(self.ndrs)}", body["reason_code"], body["language"])]
        if path == "/v1/ndr":
            rows = list(self.ndrs.values())
            if awb := query.get("awb"):
                return 200, {"data": [r for r in rows if r["awb"] == awb], "next_page": None}
            page, size = int(query.get("page", 1)), int(query.get("per_page", 50))
            return 200, {"total": len(rows), "data": rows[(page - 1) * size: page * size],
                         "next_page": page + 1 if page * size < len(rows) else None}
        if m := re.fullmatch(r"/v1/pincodes/(\w+)", path):
            pin = m[1]
            valid = bool(re.fullmatch(r"\d{6}", pin))
            return 200, {"pincode": pin, "valid": valid, "serviceable": valid and pin not in self.unserviceable}
        m = re.fullmatch(r"/v1/shipments/([^/]+)(?:/([a-z-]+))?", path)
        if not m or m[1] not in self.shipments:
            return 404, _error("NOT_FOUND")
        shipment = self.shipments[m[1]]
        if request.method == "GET":
            return 200, json.loads(json.dumps(shipment))
        key = request.headers.get("Idempotency-Key")
        if key and key in self._by_key:
            return self._by_key[key]
        status, error = self._apply(shipment, m[2], json.loads(request.content or b"{}"))
        result = (status, json.loads(json.dumps(error or shipment)))
        if key and status < 400:
            self._by_key[key] = result
        return result

    def _apply(self, shipment: dict, action: str, body: dict) -> tuple[int, dict | None]:
        def log(event: str, detail: str = "") -> None:
            shipment["timeline"].append({"event": event, "detail": detail})

        if action == "opt-out":
            shipment["opted_out"] = True
            log("OPTED_OUT")
        elif action == "reattempt":
            if shipment["opted_out"]:
                return 409, _error("OPTED_OUT")
            today = dates.today()
            allowed = {(today + timedelta(days=n)) for n in range(4)}
            if body.get("date") not in {d.isoformat() for d in allowed if d.weekday() != 6}:
                return 422, _error("BAD_DATE")
            if body.get("slot") not in ("morning", "afternoon", "evening"):
                return 422, _error("BAD_SLOT")
            shipment["status"] = "REATTEMPT_SCHEDULED"
            shipment["next_attempt"] = {"date": body["date"], "slot": body["slot"]}
            log("REATTEMPT_SCHEDULED", f"{body['date']} {body['slot']}")
        elif action == "address":
            if not re.fullmatch(r"\d{6}", str(body.get("pincode", ""))):
                return 422, _error("BAD_PINCODE")
            if body["pincode"] in self.unserviceable:
                return 422, _error("NOT_SERVICEABLE")
            shipment["address"] = body
            log("ADDRESS_UPDATED")
        elif action == "payment-mode":
            shipment["payment_mode"] = "PREPAID_PENDING"
            shipment["payment_link"] = f"https://pay.example/{shipment['awb']}" if self.gives_links else None
            log("PAYMENT_MODE_CHANGED")
        elif action == "rto":
            shipment["status"], shipment["next_attempt"] = "RTO_CONFIRMED", None
            log("RTO_CONFIRMED")
        else:
            return 404, _error("NOT_FOUND")
        return 200, None


def _error(code: str) -> dict:
    return {"error": {"code": code, "message": code}}
