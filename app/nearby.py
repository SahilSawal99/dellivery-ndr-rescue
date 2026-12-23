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


def _letters(table: str) -> dict[str, str]:
    return dict(pair.split(":") for pair in table.split())


CONSONANTS = _letters(
    "क:k ख:kh ग:g घ:gh ङ:n च:ch छ:chh ज:j झ:jh ञ:n ट:t ठ:th ड:d ढ:dh ण:n त:t थ:th द:d ध:dh न:n प:p फ:f ब:b भ:bh म:m य:y र:r ल:l व:v "
    "श:sh ष:sh स:s ह:h ळ:l க:k ங:ng ச:s ஞ:nj ட:d ண:n த:th ந:n ன:n ப:p ம:m ய:y ர:r ல:l வ:v ழ:zh ள:l ற:r ஜ:j ஷ:sh ஸ:s ஹ:h")
SIGNS = _letters("ा:a ि:i ी:i ु:u ू:u ृ:ri े:e ै:ai ो:o ौ:au ॉ:o ॅ:e \u0bbe:a \u0bbf:i \u0bc0:i \u0bc1:u \u0bc2:u \u0bc6:e \u0bc7:e \u0bc8:ai "
                 "\u0bca:o \u0bcb:o \u0bcc:au") | {"\u094d": "", "\u0bcd": ""}
LETTERS = CONSONANTS | SIGNS | _letters(
    "अ:a आ:a इ:i ई:i उ:u ऊ:u ऋ:ri ए:e ऐ:ai ओ:o औ:au \u0902:n ः:h அ:a ஆ:a இ:i ஈ:i உ:u ஊ:u எ:e ஏ:e ஐ:ai ஒ:o ஓ:o ஔ:au")


def words(text: str) -> list[str]:
    low = normalise(text).lower().replace("'", "")
    for one, other in SAME_SOUND:
        low = low.replace(one, other)
    return WORD.findall(re.sub(r"(.)\1+", r"\1", low))  # "pleaseee", "nahiii"


def by_sound(word: str) -> str:
    """A Hindi or Tamil word in Latin letters, roughly as people type it: "नहीं" is "nahin". Other words stay as they are."""
    if word[0] < "\u0900":
        return word
    found = []
    for letter, after in zip(word, f"{word[1:]} ", strict=True):
        found.append(LETTERS.get(letter, ""))
        if letter in CONSONANTS and after not in SIGNS and (after != " " or letter > "\u0B80"):
            found.append("a")  # which every consonant carries, but in Hindi not at the end of a word
    sound = "".join(found)
    for one, other in SAME_SOUND:
        sound = sound.replace(one, other)
    return re.sub(r"(.)\1+", r"\1", sound)


def pieces(text: str) -> set[str]:
    """
    Every word, every pair of words, and the parts of each word. Hindi and Tamil
    also by their sound, so what was learned in one script helps in the other.
    """
    written = words(text)
    spoken = [by_sound(word) for word in written]
    found = set()
    for each in (written, spoken) if spoken != written else (written,):
        for word in each:
            edged = f"_{word}_"
            found.add(f"={word}")
            found.update(edged[n:n + size] for size in SIZES for n in range(len(edged) - size + 1))
        found.update(f"{a} {b}" for a, b in zip(each, each[1:], strict=False))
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
