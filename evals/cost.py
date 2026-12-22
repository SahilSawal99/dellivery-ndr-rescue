"""
Cost per rescued shipment: measured on the 300 samples, then worked out for a month.

    python -m evals.cost path/to/sample_conversations.jsonl

In the samples 93% of customers reply. Real customers will reply less often, and
everyone who does not reply ends up with the desk, so the second table shows how
the cost changes with the reply rate.
"""
import json
import sys

from app.costs import Prices, cost
from evals.run_samples import play

PRICES = Prices()
NDRS_PER_MONTH = 12_000  # the client's file has 2,000 in 5 days
HOSTING_PER_MONTH = 4_500  # paid server and database, about $45, rounded up
REACHED_BY_PHONE = 0.35  # from the client brief
COUNTS = ("contacted", "messages_sent", "handed_to_desk", "rescued")


def add_up(metrics: list[dict]) -> dict[str, int]:
    return {name: sum(m[name] for m in metrics) for name in COUNTS}


def month(replied: dict, silent: dict, reply_rate: float) -> dict:
    """A month in which this share of customers reply, each behaving like the samples did."""
    mix = lambda name: NDRS_PER_MONTH * (reply_rate * replied[name] / replied["contacted"]
                                         + (1 - reply_rate) * silent[name] / silent["contacted"])
    rescued = mix("rescued")
    money = cost(PRICES, messages=mix("messages_sent"), desk_cases=mix("handed_to_desk"), rescued=rescued)
    hosting = HOSTING_PER_MONTH / rescued
    return {"rescued": rescued, "running": money["per_rescue"] + hosting, "with_desk": money["per_rescue_with_desk"] + hosting}


def main() -> None:
    with open(sys.argv[1], encoding="utf-8") as f:
        samples = [json.loads(line) for line in f if line.strip()]
    played = [(sample["gold"]["action"] != "no_reply", play(sample, faults=False)[2]) for sample in samples]
    replied, silent = (add_up([m for r, m in played if r is wanted]) for wanted in (True, False))
    total = {name: replied[name] + silent[name] for name in COUNTS}
    money = cost(PRICES, messages=total["messages_sent"], desk_cases=total["handed_to_desk"], rescued=total["rescued"])

    print("Measured on the samples")
    for name, value in {**total, **money}.items():
        print(f"  {name:22} {value}")
    print(f"\nA month with {NDRS_PER_MONTH:,} failed deliveries, hosting included\n"
          f"  {'reply rate':>10} {'rescued':>9} {'Rs per rescue':>14} {'with desk time':>15}")
    for rate in (0.35, 0.5, 0.7, 0.9):
        m = month(replied, silent, rate)
        print(f"  {rate:>10.0%} {m['rescued']:>9,.0f} {m['running']:>14.2f} {m['with_desk']:>15.2f}")
    call = PRICES.desk_minute * PRICES.desk_minutes_per_case
    rescued_if_reached = replied["rescued"] / replied["contacted"]
    print(f"\nToday, phoning everyone: Rs {call / REACHED_BY_PHONE / rescued_if_reached:.0f} per rescue at the same prices, "
          "if a call rescued as often as a chat does")


if __name__ == "__main__":
    main()
