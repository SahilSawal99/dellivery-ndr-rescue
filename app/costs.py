"""What a rescue costs, in rupees. docs/cost.md says where each price comes from."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Prices:
    message: float = 0.145  # one WhatsApp message to an Indian customer, bought through a reseller
    desk_minute: float = 3.5  # one minute of a desk agent's time (our estimate)
    desk_minutes_per_case: float = 5  # how long one handed-over case takes (our estimate)


def cost(prices: Prices, *, messages: int, desk_cases: int, rescued: int) -> dict[str, float | None]:
    """
    Running cost is what the agent itself spends: messages. It uses no paid AI.
    Desk time is shown separately, because people are by far the larger part
    and a figure without them would look better than the truth.
    """
    running = messages * prices.message
    desk = desk_cases * prices.desk_minutes_per_case * prices.desk_minute
    each = lambda total: round(total / rescued, 2) if rescued else None
    return {"running": round(running, 2), "desk_time": round(desk, 2),
            "per_rescue": each(running), "per_rescue_with_desk": each(running + desk)}
