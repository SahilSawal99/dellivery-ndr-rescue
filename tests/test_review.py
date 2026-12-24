"""The conversations of our own review, held from start to end against the pretend TMS. See evals/review.py."""
import pytest

from evals import fresh, review

# "Leave it with the security guard tomorrow afternoon, I'll tell him". The review expected a booking.
# The client has not said whether a parcel may be left with others, so we promise nothing: a person decides.
A_PERSON_DECIDES = {"R66"}


@pytest.mark.parametrize("faults", [False, True], ids=["", "faults"])
@pytest.mark.parametrize("row", fresh.rows(review.FILE), ids=lambda row: row["conversation_id"])
def test_the_tms_ends_up_right(row, faults):
    wrong = fresh.play(row, faults)
    assert wrong == (["next_attempt is None", "status is NDR"] if row["conversation_id"] in A_PERSON_DECIDES else [])
