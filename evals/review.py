"""
154 conversations for a review of our own on 24 December, in wording that the code had never seen.

    python -m evals.review [--faults]    # free: no AI model, a pretend TMS

They were written by the AI agent (Claude) that also built this. So they are less independent than those in
fresh.py: whoever knows the rules also knows where they may be weak. At first sight:
    R01 to R82, of every kind                                  70 of 82 right
    S01 to S72, only the kinds that the first set showed to    32 of 72 with the code as it was,
                be weak. Sealed before anything was fixed      68 of 72 with the fixes, opened once

The rest was then looked at and its cause fixed, so what this prints now is a check that it stays fixed, not a score.
Right means the same as in fresh.py: the TMS record at the end is exactly as in "gold".
"""
from pathlib import Path

from evals import fresh

FILE = Path(__file__).with_name("review.jsonl")

if __name__ == "__main__":
    fresh.main(FILE)
