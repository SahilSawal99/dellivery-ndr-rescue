"""
What the agent may tell a customer who asks something on the side.

* ABOUT: seven questions any customer may ask. The answers are facts about this
  service, written in replies.py as about_...
* Answer (brands.py): a brand's own business rule, written on the Brands page.

The agent says these words exactly as they were written, then repeats its own
open question. It never makes an answer up: if nothing fits, it says so.
"""
import json
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

from .brands import Answer
from .nearby import same_word, words

# The words for our timeline, and the explanation for the AI model.
ABOUT = {
    "robot": ("asks if this is a robot", "asks whether a machine or a person is writing"),
    "genuine": ("asks if this is genuine", "doubts that this is real, or fears a fraud"),
    "sunday": ("asks about Sundays", "asks if we deliver on a Sunday or a holiday"),
    "exact_time": ("asks for the exact time", "asks at which hour exactly, how long it takes, or for a call before"),
    "change_later": ("asks about changing it later", "asks if the day can still be changed afterwards"),
    "privacy": ("asks about their data", "asks where we have their number from, or what happens with their data"),
    "why": ("asks why it failed", "asks why the parcel was not delivered"),
}
COMMON = Path(__file__).with_name("common_words.json")  # how little each word tells, from evals/train_reader.py
ENOUGH = 0.75


@lru_cache(maxsize=1)
def _weights() -> dict[str, float]:
    return json.loads(COMMON.read_text(encoding="utf-8"))


@lru_cache(maxsize=5_000)
def _telling(line: str) -> tuple[tuple[str, float], ...]:
    """The words of a rule's line, and how much each one tells: "size" a lot, "the" nearly nothing."""
    rare = _weights()[""]
    return tuple((word, _weights().get(word, rare) ** 2) for word in dict.fromkeys(words(line)))


def found_in(line: str, message: Sequence[str]) -> float:
    """How much of this line is in the message, from 0 to 1, whatever the order of the words."""
    line_words = _telling(line)
    found = sum(weight for word, weight in line_words if any(same_word(word, written) for written in message))
    return found / (sum(weight for _, weight in line_words) or 1)


def find(text: str, answers: Sequence[Answer]) -> Answer | None:
    """The brand's rule for this message: the one with the line that is most fully in it."""
    message = list(dict.fromkeys(words(text)))
    best, answer = max(((max(found_in(line, message) for line in answer.asks), answer) for answer in answers),
                       key=lambda pair: pair[0], default=(0.0, None))
    return answer if best >= ENOUGH else None
