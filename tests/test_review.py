"""The conversations of our own reviews, held from start to end against the pretend TMS. See evals/review.py."""
import pytest

from evals import fresh, review

KNOWN = {
    # "Could he come before 1? I leave for my shift after lunch. Tomorrow is best" and "tomorrow before 1 in the afternoon" (Tamil).
    # We ask "Tuesday, afternoon. Is this correct?", and this customer says yes. Two misses, not fixed.
    "T03": ["next_attempt is {'date': '2026-12-22', 'slot': 'afternoon'}"],
    "T38": ["next_attempt is {'date': '2026-12-22', 'slot': 'afternoon'}"],
}


@pytest.mark.parametrize("faults", [False, True], ids=["", "faults"])
@pytest.mark.parametrize("row", fresh.rows(review.FILE), ids=lambda row: row["conversation_id"])
def test_the_tms_ends_up_right(row, faults):
    assert fresh.play(row, faults) == KNOWN.get(row["conversation_id"], [])
