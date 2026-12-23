"""The testers' conversations, held from start to end against the pretend TMS. See evals/fresh.py."""
import pytest

from evals import fresh

STILL_ASKS_AGAIN = {"TA220"}  # "super, idhaye fix pannunga" is a yes, but not a clear one to us. Nothing is written.


@pytest.mark.parametrize("faults", [False, True], ids=["", "faults"])
@pytest.mark.parametrize("row", fresh.rows(), ids=lambda row: row["conversation_id"])
def test_the_tms_ends_up_right(row, faults):
    wrong = fresh.play(row, faults)
    assert wrong == (["next_attempt is None", "status is NDR"] if row["conversation_id"] in STILL_ASKS_AGAIN else [])
