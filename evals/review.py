"""
673 conversations of our own reviews on 24 and 25 December, in wording that the code had never seen.

    python -m evals.review [--faults]    # free: no AI model, a pretend TMS

They were written by the AI agent (Claude) that also built this. So they are less independent than those in
fresh.py: whoever knows the rules also knows where they may be weak. At first sight:
    R01 to R82, of every kind                                  70 of 82 right
    S01 to S72, only the kinds that the first set showed to    32 of 72 with the code as it was,
                be weak. Sealed before anything was fixed      68 of 72 with the fixes, opened once
    T01 to T48, days and hours that do not suit ("not          28 of 48 with the code that was online,
                tomorrow", "before 12", "5 baje ke baad mat    36 of 48 with the rules for them, opened once
                aana"), written when those rules were done
    J001 to J187, of every kind, after all those fixes         160 of 187 right
    K001 to K124, only the kinds that J showed to be weak.     75 of 124 with the code as it was,
                Sealed before anything was fixed               114 of 124 with the fixes, opened once
    L001 to L160, of every kind, after the fixes for J and K   147 of 160 right

The rest was then looked at and its cause fixed, so what this prints now is a check that it stays fixed, not a score.
Right means the same as in fresh.py: the TMS record at the end is exactly as in "gold".
"""
from pathlib import Path

from evals import fresh

FILE = Path(__file__).with_name("review.jsonl")

if __name__ == "__main__":
    fresh.main(FILE)
