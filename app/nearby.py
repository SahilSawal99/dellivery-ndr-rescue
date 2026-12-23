"""
Compares texts by their words and pieces of words, so that typos, word endings
and the many spellings of Hinglish matter little. Used to find a brand's own
rule for a message (knowledge.py) and by our own small reader (own_reader.py).
No AI and no network.
"""
import re
from functools import lru_cache

from .understand import normalise

WORD = re.compile(r"[a-z]+|[\u0900-\u0963\u0970-\u097F]+|[\u0B80-\u0BFF]+")
SAME_SOUND = (("ee", "i"), ("oo", "u"), ("ph", "f"), ("w", "v"), ("z", "j"), ("\u0901", "\u0902"), ("\u093c", ""))  # हाँ and हां
SIZES = (2, 3, 4, 5)  # letters in a piece
ALIKE = 0.75


def words(text: str) -> list[str]:
    low = normalise(text).lower().replace("'", "")
    for one, other in SAME_SOUND:
        low = low.replace(one, other)
    return WORD.findall(re.sub(r"(.)\1+", r"\1", low))  # "pleaseee", "nahiii"


def pieces(text: str) -> set[str]:
    """Every word, every pair of words, and the parts of each word."""
    found, all_words = set(), words(text)
    for word in all_words:
        edged = f"_{word}_"
        found.add(f"={word}")
        found.update(edged[n:n + size] for size in SIZES for n in range(len(edged) - size + 1))
    found.update(f"{a} {b}" for a, b in zip(all_words, all_words[1:], strict=False))
    return found


@lru_cache(maxsize=20_000)
def _pairs(word: str) -> frozenset[str]:
    return frozenset(a + b for a, b in zip(f"_{word}", f"{word}_", strict=True))


def same_word(wanted: str, written: str) -> bool:
    """ "waranty" is "warranty", and "bills" is "bill". Short words have to be exact, or they would be found everywhere."""
    if wanted == written or (len(wanted) >= 4 and written.startswith(wanted)):
        return True
    if len(wanted) < 5 or len(written) < 4 or wanted[0] != written[0]:
        return False
    a, b = _pairs(wanted), _pairs(written)
    return 2 * len(a & b) / (len(a) + len(b)) >= ALIKE
