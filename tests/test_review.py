"""The conversations of our own reviews, held from start to end against the pretend TMS. See evals/review.py."""
import pytest

from evals import fresh, review


@pytest.mark.parametrize("faults", [False, True], ids=["", "faults"])
@pytest.mark.parametrize("row", fresh.rows(review.FILE), ids=lambda row: row["conversation_id"])
def test_the_tms_ends_up_right(row, faults):
    assert fresh.play(row, faults) == []
