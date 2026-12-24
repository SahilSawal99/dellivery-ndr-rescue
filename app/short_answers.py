"""
Answers that say something only next to our question: "24" to "Which day?", "5" or "the last one" to "What time?".

`in_full()` writes them the way the rules read them: "24th", "5 baje", "evening". A message that says more than that stays
as it is. Whatever comes out is read back to the customer before anything is booked.
"""
import re
from datetime import date

from .address import is_talk
from .numerals import HOURS, plain_numbers
from .when import NOT_AN_HOUR, find_day, find_slot
from .words import WORDS, fix_typos, normalise

_NUMBER = re.compile(r"(?<![\w/:.,₹-])(?P<n>\d{1,2})(?P<minutes>[:.][0-5]\d)?(?P<until>(?: ?- ?| to | se | से )\d{1,2}(?:[:.][0-5]\d)?)?"
                     rf"(?![\w/:-]|[.,]\d| ?(?:baje|[ap]\.?m|o'?clock|noon|बजे|மணி|mani)){NOT_AN_HOUR}")
_BESIDE = set("or ya and between from to at by after before till until ke baad se pehle not no nahi nahin nhi mat instead rather sharp around about onwards illa venam vendam या नहीं मत அல்லது இல்ல இல்லை வேண்டாம்".split())
_NTH = {word: n for n, words in {
    0: "first 1st pehla pehle pehli पहला पहले पहली முதல் முதலாவது mudhal", 1: "second 2nd doosra dusra doosre dusre दूसरा दूसरे இரண்டாவது ரெண்டாவது rendavadhu",
    2: "third 3rd teesra tisra teesre तीसरा तीसरे மூன்றாவது மூணாவது moonavadhu", 3: "fourth 4th chautha chauthe चौथा चौथे நான்காவது நாலாவது",
    -1: "last final aakhri akhri aakhiri akhiri आखिरी आख़िरी आखरी கடைசி kadaisi"}.items() for word in words.split()}
# "The second one", "option 2", "aakhri wala"
_WHICH = re.compile(rf"\W*(?:(?:the|wo|woh|that|haan|han|yes|ok|okay|please|pls|sir|bhai|हाँ|ஆமா) )*(?:(?:option|number|no\.?|choice) (?P<n>\d)|(?P<nth>{'|'.join(_NTH)}))"
                    r"(?: (?:one|option|choice|day|date|slot|time|din|दिन|நாள்|wala|wali|vala|वाला|वाली|please|pls|is|fine|ok|okay|hai|theek|thik|chalega|rahega|है|ठीक))*\W*")


_OF_THEM = re.compile(r"one|option|choice|slot|wal[aei]|वाल|last|final|a+[a-z]*khri")


_SUITS = re.compile(r"\W*(?:(?:ok|okay|yes|haan|no|nahi|the|हाँ|नहीं|சரி)[ ,]+)*(?P<n>\d{1,2})(?:st|nd|rd|th)?(?:[ ,]+(?:is|it|will|would|be|works?|suits|for|me|fine|ok|okay|good|perfect|theek|thik|hai|rahega|chalega|"
                    r"ठीक|है|चलेगा|रहेगा|ओके|சரி|ஓகே))+\W*", re.I)


def a_day_that_suits(text: str, days: list[date]) -> str:
    """"26 is fine", beside an address in which a number may be the house: only if we can come on that day."""
    m = _SUITS.fullmatch(normalise(text))
    return f"{int(m['n'])}th" if m and int(m["n"]) in {day.day for day in days} else text


def in_full(text: str, asked: str | None, days: list[date], slots: list[str]) -> str:
    """`asked` is the question they answer: "day", "slot", "start" (day and time), or "confirm", "what" and "change" about a day we have read out."""
    if asked not in ("day", "slot", "start", "confirm", "what", "change"):
        return text
    low = plain_numbers(fix_typos(normalise(text).lower()))
    dated, offered = {day.day for day in days}, days if asked == "day" else slots if asked == "slot" else []
    if re.search(r"(?:doosr|dusr)[ae] din|दूसर[ाे] दिन", low):
        return text  # another day than those we offered
    if offered and (m := _WHICH.fullmatch(low)) and not (asked == "day" and find_day(low) in days):
        n = int(m["n"]) - 1 if m["n"] else _NTH[m["nth"]]
        if asked == "day" and n + 1 in dated and not (m["n"] or _OF_THEM.search(low)):
            return f"{n + 1}th"  # "the second", on 30 December
        return _name(offered[n]) if n < len(offered) else text
    if asked == "slot" and len(alone := [word for word in WORDS.findall(low) if word in HOURS]) == 1 and alone[0] != "do" and is_talk(low.replace(alone[0], " ")):
        return f"{HOURS[alone[0]]} baje"  # "five", "paanch"
    beside = " ".join(word for word in WORDS.findall(_NUMBER.sub(" ", low)) if word not in _BESIDE)
    if not _NUMBER.search(low) or not is_talk(re.sub(r"(?<!\d)\d{1,2}(?:st|nd|rd|th)(?![a-z])", " ", beside)):
        return text

    day_known, slot_known = bool(find_day(low)), bool(find_slot(low))

    def write(m: re.Match) -> str:
        nonlocal day_known
        n = int(m["n"])
        if m["minutes"] or m["until"]:
            return f"{m.group()} baje" if n < 24 else m.group()
        if n > 12 or (n in dated and not day_known and (asked == "day" or (asked != "slot" and not slot_known))):
            day_known = True
            return f"{n}th"
        if asked == "day" and not day_known:
            return _name(days[n - 1]) if 0 < n <= len(days) else m.group()
        return f"{n} baje" if n and not (asked == "confirm" and n == 1) else m.group()  # some write "1" for yes

    return _NUMBER.sub(write, low)


def _name(offered: date | str) -> str:
    return offered if isinstance(offered, str) else f"{offered.day}th"
