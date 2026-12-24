"""
The whole answer in one message: "Flat 8, Rose Villa, Baner Road, near Orchid Hotel, 411045. Come tomorrow evening".

What is the address, where does it end, and what is said about it or about the day? Each line of addresses_with_a_day.txt
is a message, and what we have to read out before the customer says yes:

    message | house and street | landmark | pincode | day of the month and part of the day

"Now" is Monday 21 December 2026, 10:00. The lines were written while the rules were being improved, so they show that
something stays right, and say nothing about new wording (for that: docs/ai-evaluation.md).
"""
from pathlib import Path

import pytest

from app import agent
from app.agent import CITY_PINS, Order
from evals.fresh import AROUND, _plain

LINES = [line.split(" | ") for line in (Path(__file__).parent / "addresses_with_a_day.txt").read_text(encoding="utf-8").splitlines()]


@pytest.mark.parametrize("reason", ["ADDRESS_ISSUE", "CUSTOMER_NOT_REACHABLE"])
@pytest.mark.parametrize("message, line1, landmark, pincode, when", LINES, ids=[line[0][:60] for line in LINES])
def test_all_of_it_is_understood_at_once(message: str, line1: str, landmark: str, pincode: str, when: str, reason: str) -> None:
    city = next(city for city, start in CITY_PINS.items() if start == pincode[:3])
    order = Order(brand="Plum", item="Kurta", amount=399, reason=reason, remark="", name="Asha", line1="B-12, Palm Grove, Wakad", city=city)
    state = {**agent.new_state(), "awaiting": "start"}
    step, _ = agent.handle(order, state, message, "en", lambda pincode: True)
    found = state["address"]
    assert (_plain(found.get("line1")), _plain(found.get("landmark"), AROUND)) == (_plain(line1), _plain(landmark, AROUND))
    assert found["pincode"] == pincode
    assert f"{int(state['day'][-2:])} {state['slot']}" == when
    assert state["awaiting"] == "confirm" and not step.writes  # read out to them, and nothing is written before their yes
