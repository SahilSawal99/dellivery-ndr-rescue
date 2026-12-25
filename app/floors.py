"""
The wing, the floor, the tower, the lane: details of an address that have a number or a letter.

People leave them out and send them alone: "2nd floor", "you forgot the wing, it's B, not A". Each one replaces its own kind
in the address that we had, or is put where it belongs, and everything else stays. correct.py asks here first.
"""
import re

from .address import CALLED, ONLY_THIS, has_time, is_talk, names_a_house
from .words import FLOORS, NTH, WORDS, rx

_NO = r"(?:numbers?|nambar|no\.?|num|नंबर|नम्बर|எண்|நம்பர்)"
_N = r"\d{1,3}[a-z]?(?![a-z\d/])"
_ONES = "one|two|three|four|five|six|seven|eight|nine|ten"
_LETTERS = {"ए": "A", "बी": "B", "सी": "C", "डी": "D", "ई": "E", "एफ": "F", "जी": "G", "ஏ": "A", "பி": "B", "சி": "C", "டி": "D", "ஈ": "E", "எஃப்": "F"}
_L = rf"(?:[a-z](?![a-z\d'])|(?:{'|'.join(sorted(_LETTERS, key=len, reverse=True))})(?![\u0900-\u0963\u0B80-\u0BFF]))"
_END = r"(?![a-z\u0900-\u0963])"  # Tamil adds its endings: "மாடில"
_START = r"(?<![a-z\d\u0900-\u0963\u0B80-\u0BFF'’/-])"  # "it's wing B" has no "s wing"

# Its words, whether a letter can name one ("B wing", but no "lane B"), and where it goes in an address that has none.
KINDS = {
    "floor": (FLOORS, False, "house"),
    "wing": (r"wing|विंग|விங்", True, "house"),
    "block": (r"block|blk|ब्लॉक|பிளாக்|ப்ளாக்", True, "house"),
    "tower": (r"tower|टावर|टॉवर|டவர்", True, "house"),
    "building": (r"building|bldg|बिल्डिंग|பில்டிங்", True, "house"),
    "lane": (r"lane|gali|galli|gully|लेन|गली|சந்து", False, "street"),
    "cross": (r"cross|क्रॉस|கிராஸ்", False, "street"),
    "main": (r"main|மெயின்", False, "street"),
    "sector": (r"sector|सेक्टर|செக்டர்", False, "end"),
    "phase": (r"phase|stage|फेज़|फेज|ஃபேஸ்", False, "end"),
    "ward": (r"ward|वार्ड", False, "end"),
    "gate": (r"gate|गेट|கேட்", False, "end"),
}


def _ways(kind: str) -> str:
    words, lettered, _ = KINDS[kind]
    if kind == "main":
        return rf"{NTH} (?:{words})"  # "main 22 ko aaunga" is "I"
    ways = [rf"(?:{words}) ?-?(?:{_NO} ?)?-?(?:{_N}|(?:{_ONES})(?![a-z]){f'|{_L}' if lettered else ''})", rf"{NTH} ?-?(?:{words})", rf"\d{{1,3}} {_NO} (?:{words})"]
    if kind == "floor" or lettered:
        ways.append(rf"{_N} ?(?:{words})")
    return "|".join([*ways, *([rf"(?!a tower){_L}[ -]?(?:{words})"] if lettered else [])])


_UNIT = (r"(?:flat|house|door|plot|shop|room|makan|फ्लैट|मकान|பிளாட்|ப்ளாட்|கதவு|வீட்டு)\.? ?"
         rf"(?:(?:ka |का )?{_NO} ?)?(?:[a-z][ -]?)?\d{{1,4}}[a-z]?(?![a-z\d/])")
DETAIL = re.compile(
    _START + "(?:" + "|".join(rf"(?P<{kind}>(?:{_ways(kind)}){_END})" for kind in KINDS) +
    rf"|(?P<unit>{_UNIT}))", re.I)
ONE_DETAIL = rf"(?:{'|'.join(_ways(kind) for kind in KINDS)}){_END}"  # for other patterns, without names
_WORD = "|".join(words for words, _, _ in KINDS.values())
_VALUE = rf"(?:{NTH}|{_N}|{_L}|(?:{_ONES})(?![a-z]))"
# "Not A", "not the 3rd", "A nahi", "2 ki jagah": what it is not. Only the detail that is right counts.
_NOT_IT = rf"(?:the |in |on |at )*{_VALUE}(?: ?-?(?:{_WORD}))?{_END}(?: (?:wal[aei]|mein|me|pe|par|में|पर))?"
IT_IS_NOT = re.compile(
    rf"[\s,.]*(?<![a-z])(?:(?:and|but|aur) )?(?:not|instead of|rather than) {_NOT_IT}(?: (?:hai|h|है))?|"
    rf"(?:[\s,.]+|^)(?:{_NOT_IT}|(?:{_WORD}) {_VALUE}) (?:nahi+n?|nahin|nhi|illai?|नहीं|இல்லை|இல்ல|(?:ki|ke) (?:jagah|badle)|की जगह|के बदले|k?ku badh?ila|க்கு பதிலா)(?: (?:hai|h|है))?(?![a-z\u0900-\u0963])[\s,.]*", re.I)
# "You forgot the wing, it's B", "the tower is 3", "wing: B"
NAMED_FIRST = re.compile(
    rf"(?<![a-z\d])(?P<word>{_WORD}){_END}(?: {_NO})?(?P<gap>[^\d,.:=]{{0,40}}[,.]?) ?(?P<says>(?:(?:it'?s|it is|its|is|should be|must be|hai|ye|yeh|है|यह|அது)(?![a-z])|:|=) ?)+(?:the )?(?P<value>{_VALUE})(?!\w)", re.I)
NOT_WRITTEN = rx(r"(?:did ?n'?t|did not|have ?n'?t|have not|has ?n'?t|has not|is ?n'?t|is not|not) (?:been )?(?:write|written|mention\w*|put|add\w*|include\w*|noted?|there)|"
                 r"(?:nah?i?n?|nhi) (?:likh\w*|daa?la|diya|bataya|mention\w*|hai usme)|(?:reh|rah|chh?oo?t) ga?y\w*|(?:ezhudh?a|podu?a|sol)la\w*",
                 "नहीं (?:लिख|डाल|बता)[\u0900-\u0963]*|(?:रह|छूट) गय[ाीे]|எழுதல\\S*|சொல்லல\\S*|விட்டுட்ட\\S*")
FILLER = set("""
    i im am are is it its this that these a an my our in on at of from and but also too plus with there here where actually sorry oh hey
    u you your forgot forgotten forget missed miss missing left out add added adding put include included mention mentioned write wrote written note noted detail details also
    live lives stay stays staying living located flat house home building society door side number no lift wrong leave drop keep incorrect mistake correct correction
    mein me main mai pe par pr hu hun hoon rehta rehte rehti raha rahe bhi aur lekin magar bhool bhul gaye gaya gayi likhna likhiye likho likh lo do diya dijiye jod jodo jodiye karo kar kardo daal daalo dalo na to toh chhod chhodna chhodo chhodiye chod chodna rakhna rakho rakhiye dena de
    wala wali wale hamara hamari mera meri naam galat sahi hamare la le laye iruku irukku iruken irukken irukkom irukom enga en veedu veetu marandhuten serthukonga sethukonga podunga dhaan than
    में पर है हैं हूँ हूं रहता रहते रहती भी और भूल गए गया लिखना लिखो लिखिए लिख लो जोड़ जोड़ो दो दीजिए करो कर तो ना वाला वाली वाले हमारा मेरा मेरी हमारी का की के
    ல லே இருக்கு இருக்கேன் இருக்கோம் எங்க என் வீடு வீட்டு மறந்துட்டேன் சேர்த்துக்கோங்க சேர்த்துக்கங்க போடுங்க தான் மற்றும்""".split())


def _is_filler(text: str) -> bool:
    low = ONLY_THIS.sub(" ", NOT_WRITTEN.sub(" ", text.lower()).replace("'", ""))
    left = " ".join(word for word in WORDS.findall(low) if word not in FILLER)
    return not left or is_talk(left)


def _named(m: re.Match) -> str:
    return _together(m["word"], m["value"]) if _is_filler(m["gap"]) else m.group()


def _together(word: str, value: str) -> str:
    return f"{value} {word}" if re.fullmatch(NTH, value, re.I) else f"{word} {value}"


def only_the_right_one(text: str) -> str:
    """"You forgot the wing, it's B, not A" is "you forgot the wing B"."""
    if not re.search(_WORD, text, re.I):
        return text
    text = NAMED_FIRST.sub(_named, text)
    without = IT_IS_NOT.sub(" , ", text)
    return without.strip(" ,") if without != text and DETAIL.search(without) and not re.search(r"(?<![a-z])(?:not|nahi+n?|nhi)(?![a-z])|नहीं", without, re.I) else text


FORGOTTEN = rx(r"forgot(?:ten)?|missed|missing|left out|not there|bhool|bhul|marandh\w*|maranth\w*|wrong|incorrect|galat|thappu|tappu", "भूल|गलत|ग़लत|மறந்|தப்பு|தவறு")


def forgets_one(part: str) -> bool:
    """"You forgot the wing", "floor nahi likha": what it is, they have not said yet."""
    named = re.search(rf"{_START}(?:{_WORD}){_END}", part, re.I)
    return bool(named) and (bool(FORGOTTEN.search(part.lower())) or bool(NOT_WRITTEN.search(part.lower()))) and \
        not DETAIL.search(part) and _is_filler(FORGOTTEN.sub(" ", f"{part[:named.start()]} {part[named.end():]}".lower()))


def is_an_address(text: str) -> bool:
    """"Makan no 45, gali no 3": a house in a lane. With a pincode or a landmark beside it, that is no correction of another one."""
    kinds = {m.lastgroup for m in DETAIL.finditer(text)}
    return "unit" in kinds and any(KINDS[kind][2] != "house" for kind in kinds - {"unit"})


def details_in(part: str) -> tuple[list[tuple[str, str]], str]:
    """([("wing", "B wing"), ("floor", "2nd floor")], "") for "B wing mein, 2nd floor pe", and what they say beside it about the time."""
    found = [(m.lastgroup, " ".join(m.group().split())) for m in DETAIL.finditer(part)]
    rest = DETAIL.sub(" , ", part)
    beside = rest
    for kind, _ in found:  # "you missed the floor, 2nd floor"
        beside = beside if kind == "unit" else re.sub(rf"{_START}(?:{KINDS[kind][0]}){_END}", " ", beside, flags=re.I)
    if all(kind == "unit" for kind, _ in found) or not _is_filler(beside) or re.match(r"\W*(?:is (?:it|this|that)|kya)(?![a-z]).*\?", part, re.I):
        return [], part
    return found, rest.strip(" ,") if has_time(rest.lower()) else ""


_A_WING = "|".join(KINDS[kind][0] for kind in ("wing", "block", "tower"))
WITH_A_LETTER = re.compile(rf"(?<![a-z])(?:(?:{_A_WING})[ -]?(?P<a>[a-z])|(?P<b>[a-z])[ -]?(?:{_A_WING}))(?![a-z])", re.I)


def one_value(wrong: str, right: str) -> str:
    """"Wing B", for "wing A" that should be "B", or for a "wing" that should be "B"."""
    found = details_in(wrong)[0]
    if not re.fullmatch(_VALUE, right, re.I) or len(found) > 1 or (found and found[0][0] == "unit"):
        return right
    if found:
        return re.sub(rf"(?<![a-z\d]){_VALUE}", right, found[0][1], count=1, flags=re.I)
    return _together(wrong, right) if re.fullmatch(_WORD, wrong, re.I) else right


def _letter(said: str) -> str:
    m = re.search(rf"{_START}{_L}|(?<=[ -]){_L}", said, re.I)
    return _LETTERS.get(m.group(), m.group().upper()) if m else ""


def _put_in(line1: str, kind: str, said: str) -> str:
    parts, place = line1.split(", "), KINDS[kind][2]
    house = next((n for n, part in enumerate(parts) if names_a_house(part)), -1)
    if place == "end":
        at = len(parts)
    elif place == "street":
        at = next((n for n, part in enumerate(parts) if n > house and CALLED["street"].search(part.lower()) and not DETAIL.fullmatch(part)), len(parts))
    else:
        at = house + 1
        while at < len(parts) and (m := DETAIL.fullmatch(parts[at])) and KINDS[m.lastgroup][2] == place:
            at += 1  # "Flat 8, wing B", and now the floor
    return ", ".join([*parts[:at], said, *parts[at:]])


def with_detail(line1: str, kind: str, said: str) -> str:
    """`line1` with this wing, floor or lane in place of its own, or beside the house number if it had none."""
    letter = _letter(said) if KINDS[kind][1] and not re.search(rf"\d|{_ONES}", said, re.I) else ""
    if letter:
        said = re.sub(rf"(?<![a-z]){letter}(?![a-z])", letter, said, count=1, flags=re.I)
        if m := WITH_A_LETTER.search(line1):
            start, end = m.span("a" if m["a"] else "b")
            return line1[:start] + letter + line1[end:]
        if m := re.search(r"(?<![^\s,])[a-z](?=[ -]?\d)", line1, re.I):
            return line1[:m.start()] + letter + line1[m.end():]  # "A-204"
    same = next((m for m in DETAIL.finditer(line1) if m.lastgroup == kind), None)
    return line1[:same.start()] + said + line1[same.end():] if same else _put_in(line1, kind, said)
