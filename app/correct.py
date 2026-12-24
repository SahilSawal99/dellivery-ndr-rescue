"""
A correction of one detail in an address that we read out: "No, it's flat 18, not 8", "landmark galat hai, SBI ke paas hai".

`corrected()` works what they say into the address we had. It guesses nothing: what it does not understand it leaves to
address.find_address(), and the customer sees the whole address again before anything is saved.
"""
import re

from .address import HOME_IS_NEAR, LANDMARK, best_pincode, has_time, is_talk, tidy
from .numerals import dates_in

_NAME = "flat|house|door|plot|shop|room|makan|ghar|apartment|apt|unit|फ्लैट|मकान|घर|दुकान|வீட்டு|வீடு|கதவு|பிளாட்|ப்ளாட்"
_NO = r"numbers?|nambar|no\.?|num|नंबर|नम्बर|எண்|நம்பர்"
_LABEL = rf"(?:(?:{_NAME})(?: (?:ka|का))?(?: (?:{_NO}))?|(?:{_NO}))"
_NUMBER = r"(?:[a-z]{1,2}[ -]?)?\d{1,5}(?: ?[a-z](?![a-z]))?(?:[/-][a-z0-9]{1,4}){0,2}"
_IS = r"(?:(?:is|are|hai|h|to|ko|should be|must be|will be|has to be|hona chahiye)(?![a-z])|(?:है|को)(?![\u0900-\u0963])|=|:|-)"  # and not the "H" of "Hope Farm"
_LANDMARK = r"(?:(?:nearest|near ?by|closest|main) )?(?:land ?mark|लैंडमार्क|அடையாளம்|லேண்ட்மார்க்)(?: (?:ka naam|name|का नाम))?"
_WRONG = r"(?:is |was |are )?(?:wrong|incorrect|not (?:right|correct)|galat|thappu|tappu|गलत|ग़लत|தப்பு|தவறு)(?: (?:written|likha|likhi|लिखा|लिखी))?(?: (?:hai|h|है))?"
_CHANGE = r"(?:badal(?:na)?|change|badlo|बदल(?:ना)?|चेंज|மாத்துங்க|மாற்றவும்)(?: (?:do|dijiye|karo|kar do|hai|दो|दीजिए|करो|है))*"
_NOT = r"(?:not|instead of|rather than)"                                            # "18, not 8": the wrong one follows
_NAHI = r"(?:nahi+n?|nahin|nhi|illai?|नहीं|இல்லை|இல்ல)(?: (?:hai|h|है))?"  # "8 nahi, 18": the wrong one comes first

LEAD = re.compile(
    r"^(?:(?:aama|aamam|seri|aana|ஆம்|ஆமா|ஆமாம்|சரி|no|nope|nahi+n?|nahin|nhi|sorry|actually|oh|wait|ok|okay|yes(?! bank)|haan|ji|please|pls|plz|kindly|but|lekin|and|aur|bas|sirf|just|only|small|one|correction|mistake|typo|"
    r"it'?s|it is|this is|that is|that'?s|its|is|the|my|our|ye|yeh|to|change|correct|update|edit|make|make it|should be|it should be|it|here|"
    r"(?:building|society|apartments?|complex|tower|road|street|area|colony|locality)(?: (?:ka )?(?:name|naam))?(?= (?:is|hai|should be|:))|(?:building|society|road|street) (?:ka )?(?:name|naam)(?=[\s:,-]+\S)|"
    r"नहीं|सॉरी|जी|हाँ|हां|बस|सिर्फ|लेकिन|और|यह|ये|मेरा|इल्लै|இல்லை|இல்ல|சாரி|ஆனா|அது|இது|மற்றும்|என்)(?:[\s:,-]+|$))+", re.I)
TAIL = re.compile(
    r"(?:(?:^|\s+)(?:is right|is correct|sahi|also|too|bhi|भी|सही|hai|h|है|please|pls|plz|only|instead|karo|kar do|kar dijiye|kardo|kijiye|karna|hoga|likho|rakho|sir|ji|bhai|thanks|thank you|dhaan|than|pannunga|maathunga|mathunga|"
    r"करो|कर दो|कर दीजिए|कीजिए|होगा|लिखो|जी|தான்|மட்டும்|மாத்துங்க|மாத்திடுங்க|மாற்றவும்|மாற்றுங்கள்|போடுங்க))+$", re.I)
REST_IS_RIGHT = re.compile(
    r"^(?:every ?thing|all|the rest|rest|others?|baa?ki|sab|sab ?kuch|बाकी|सब|सब कुछ|எல்லாம்|மத்தது)(?: (?:else|other|is|are|looks|sab|सब|sahi|theek|thik|correct|right|fine|ok|okay|good|hai|h|सही|ठीक|है|சரி|சரியா|இருக்கு|உள்ளது|எல்லாம்))*"
    r"(?:[ ,]*(?:except|except for|but|only|just|bas|sirf|lekin|par|बस|सिर्फ|लेकिन|पर|ஆனா))?(?:\s+|$)", re.I)
# A new part begins at a comma or full stop, and at "and" only before a detail: "Bread and Butter Cafe" is one landmark.
PARTS = re.compile(rf"\s*[,.;!।\n]+\s*|\s+(?:and|aur|और|மற்றும்|but|lekin|लेकिन)\s+(?=(?:the |my )?(?:{_LABEL}|{_LANDMARK}|pin|पिन|பின்|near|floor)(?![a-z]))", re.I)
UNIT = re.compile(rf"^(?:(?P<label>{_LABEL})(?:\s*{_IS})*\s*)?(?P<number>{_NUMBER})$", re.I)
FLOOR = re.compile(r"(?:\d{1,2}(?:st|nd|rd|th)|ground|first|second|third|fourth|fifth|sixth|top) floor|\d{1,2}(?:வது|ஆவது) (?:மாடி|தளம்)|(?:ग्राउंड|पहली|दूसरी|तीसरी|चौथी|पाँचवीं|\d{1,2}वीं) (?:फ्लोर|मंज़?िल)", re.I)
WING = re.compile(r"(?:(?:wing|block|tower)[ -](?P<a>[a-z])|(?P<b>[a-z])[ -](?:wing|block|tower))", re.I)
BEFORE_PIN = re.compile(r"(?:\s*(?<![a-z])(?:and|aur|the|my|new|correct|right|और|மற்றும்|नया|सही))*\s*$", re.I)  # "Flat 18 and the" pincode is 411007
IS_LABEL, IS_LANDMARK = re.compile(rf"{_LABEL}", re.I), re.compile(_LANDMARK, re.I)
IS_WRONG = re.compile(rf"^(?P<what>.+?)\s+(?:{_WRONG}|{_CHANGE})$", re.I)
WROTE = re.compile(r"^(?:(?:you|i|we) (?:have )?(?:wrote|written|typed|put|said|got|noted)|(?:galti|bhool) se|गलती से)\s+(?P<wrong>.+?)(?: (?:likha|likh diya|likh diya tha|likha tha|लिखा|लिख दिया)(?: (?:hai|है))?)?$", re.I)
NOT_THAT = re.compile(rf"^(?P<right>.*?)\s*(?<![a-z]){_NOT}\s+(?P<wrong>.+)$", re.I)
THAT_NAHI = re.compile(rf"^(?P<wrong>.+?)\s+{_NAHI}(?:\s+(?P<right>.+))?$", re.I)
SAYS_RIGHT = re.compile(r"^(?:is |are )?(?:also |all )?(?:correct|right|same|fine|ok|okay|good|sahi|theek|thik|wahi|सही|ठीक|वही|சரி\S*|அதே)(?:\s|$)|^(?:wrong|incorrect|galat|गलत|தப்பு)", re.I)


def _value(part: str) -> str:
    """"No, it's flat 18 please" is "flat 18"."""
    part = part.strip(" ,.:-")
    while (shorter := TAIL.sub("", LEAD.sub("", REST_IS_RIGHT.sub("", part))).strip(" ,.:-")) != part:
        part = shorter
    return part


def named_place(part: str) -> str:
    """The landmark in "the landmark should be SBI ATM", "near SBI ATM" or "SBI ATM ke paas"."""
    if m := HOME_IS_NEAR.search(part):
        return tidy(m[1])
    part = re.sub(rf"^{_LANDMARK}(?:\s*{_IS})*\s*", "", _value(part), flags=re.I)
    for pattern in LANDMARK:
        if m := pattern.search(part):
            return tidy(m[1])
    return tidy(_value(part))


def _words(text: str) -> list[re.Match]:
    return list(re.finditer(r"[^\s,]+", text))


def _swap(old: str, wrong: str, right: str) -> str | None:
    """`old` with `right` where it says `wrong`, or None if it does not say that."""
    have, look_for = _words(old), [m.group().lower() for m in _words(wrong)]
    names = [m.group().lower() for m in have]
    first = next((n for n in range(len(have)) if names[n:n + len(look_for)] == look_for), None) if look_for else None
    if first is None:
        if len(look_for) == 1:  # the 204 in "B-204"
            for n, name in enumerate(names):
                if m := re.fullmatch(rf"([a-z]{{1,2}}[ -]?)({re.escape(look_for[0])})([a-z]?)", name):
                    whole = bool(re.match("[a-z]", right, re.I))
                    start = have[n].start() + (0 if whole else m.start(2))
                    return old[:start] + right + old[have[n].start() + m.end(2) if not whole else have[n].end():]
        return None
    last, said = first + len(look_for) - 1, {m.group().lower() for m in _words(right)}
    # "21 MG Road, not 12": the rest of what they repeat is replaced with it, as far as it stands next to it.
    while first and names[first - 1] in said and old[have[first - 1].end():have[first].start()].isspace():
        first -= 1
    while last + 1 < len(have) and names[last + 1] in said and old[have[last].end():have[last + 1].start()].isspace():
        last += 1
    return old[:have[first].start()] + right + old[have[last].end():]


def _with_unit(line1: str, label: str, number: str) -> str:
    """Another house number in the same street, or the first one if there was none."""
    named = re.search(rf"(?<![^\s,])(?:{_LABEL})\.?\s*(?P<number>{_NUMBER})(?=$|[\s,])", line1, re.I)
    found = named or re.search(rf"(?<![^\s,])(?P<number>{_NUMBER})(?=$|[\s,])(?! ?(?:floor|மாடி))", line1, re.I)
    if not found:
        return f"{label} {number}, {line1}".strip()
    start, end = found.span("number")
    prefix = re.match(r"[a-z]{1,2}[ -]?(?=\d)", found["number"], re.I)
    if prefix and number[0].isdigit():
        start += prefix.end()  # "it is flat 214", and we had B-204
    return line1[:start] + number + line1[end:]


def _with_floor(line1: str, floor: str) -> str:
    if FLOOR.search(line1):
        return FLOOR.sub(floor, line1, count=1)
    first, comma, rest = line1.partition(",")
    return f"{first}, {floor}{comma}{rest}" if re.search(r"\d", first) else f"{floor}, {line1}"


def _with_wing(line1: str, letter: str) -> str | None:
    if m := WING.search(line1):
        return line1[:m.start()] + re.sub(r"(?<![a-z])[a-z](?![a-z])", letter, m.group(), flags=re.I) + line1[m.end():]
    m = re.search(r"(?<![^\s,])[a-z](?=[ -]?\d)", line1, re.I)
    return line1[:m.start()] + letter + line1[m.end():] if m else None


def _detail(address: dict[str, str], label: str, part: str) -> dict[str, str]:
    """What `part` changes, if all of it is one detail: a house number, a floor, a wing or a landmark."""
    line1, value = address["line1"], _value(part)
    if IS_LANDMARK.fullmatch(label) or (m := IS_LANDMARK.match(value)):
        place = named_place(part)
        said_nothing = not place or SAYS_RIGHT.match(place) or IS_LANDMARK.fullmatch(place)
        return {} if said_nothing else {"landmark": place}
    if m := HOME_IS_NEAR.fullmatch(part.strip()):
        return {"landmark": tidy(m[1])}
    if any(m := pattern.fullmatch(value) for pattern in LANDMARK):
        return {"landmark": tidy(m[1])}
    if m := UNIT.match(value):
        # "It is 18" alone may be a day of the month
        if label or m["label"] or not m["number"].isdigit():
            return {"line1": _with_unit(line1, m["label"] or label, m["number"])}
    elif FLOOR.fullmatch(value):
        return {"line1": _with_floor(line1, value)}
    elif (m := WING.fullmatch(value)) and (new := _with_wing(line1, (m["a"] or m["b"]).upper())):
        return {"line1": new}
    return {}


# What they can call wrong without saying what is right: "the landmark is wrong", "time badalna hai", or just "pincode".
_DELIVERY = "(?:(?:delivery|डिलीवरी|டெலிவரி)(?: (?:ka|ki|का|की))? )?"
DETAILS = {name: re.compile(pattern, re.I) for name, pattern in {
    "time": rf"{_DELIVERY}(?:time|timings?|time ?slot|slot|hour|samay|waqt|neram|समय|टाइम|वक़्त|वक्त|நேரம்|நேரத்தை|டைம்)",
    "day": rf"{_DELIVERY}(?:day|date|din|tareekh|tarikh|tareek|naal|thedhi|दिन|तारीख|डेट|நாள்|தேதி|தேதியை)",
    "address": rf"{_DELIVERY}(?:(?:full|whole|complete|poora|pura|पूरा) )?(?:address|pata|mugavari|पता|एड्रेस|முகவரி|முகவரியை|அட்ரஸ்)",
    "street": r"(?:street|road|area|building|society|locality|colony|gali|गली|सड़क|इलाका|தெரு|பகுதி)(?: (?:ka )?(?:name|naam|का नाम|பெயர்))?",
    "landmark": _LANDMARK,
    "pincode": r"pin ?code|pin|पिन ?कोड|पिन|பின் ?கோடு|பின்",
    "unit": rf"(?:{_NAME})(?: (?:ka|का))?(?: (?:{_NO}))?",
    "number": _NO,
    "all": r"every ?thing|all(?: of (?:it|that))?|sab|sab ?kuch|सब|सब कुछ|எல்லாம்|எல்லாமே",
}.items()}
CALLS_IT_WRONG = re.compile(rf"(?<![a-z])(?:{_WRONG}|{_CHANGE}|update|edit|correct(?= the| my))(?![a-z])|மா(?:த்த|ற்ற)|சரியில்ல", re.I)
WANTS = re.compile(r"^(?:(?:i|we|can|could|may|you|want|need|would like|like|have|mujhe|hame|kya|aap|please|pls|to|मुझे|हमें|क्या|आप|எனக்கு|enakku|enaku)\s+)+", re.I)
TO_BE = re.compile(r"\s+(?:(?:needs?|has|have|should|must) (?:to )?(?:be )?(?:changed?|corrected|different)|(?:sahi|theek|thik) nah?i?n?(?: hai)?|(?:सही|ठीक) नहीं(?: है)?|"
                   r"(?:maa?tha\w*|சரியில்ல\S*|மாத்தணும்|மாத்தனும்|மாற்றணும்|மாற்ற வேண்டும்|மாத்த வேண்டும்)(?: (?:venum|vendum))?)$", re.I)


def named_details(text: str, after_yes: bool = False) -> set[str]:
    """
    Which parts of what we read out they want changed, if they say only that, and not yet what is right.
    `after_yes`: "yes, the address" may well mean that it is right, so there they have to call it wrong.
    """
    found: set[str] = set()
    for part in PARTS.split(text.replace("?", " ")):
        part = part.strip()
        said = _value(TO_BE.sub("", WANTS.sub("", LEAD.sub("", part + " "))))
        if m := IS_WRONG.match(said):
            said = _value(m["what"])
        names = {name for name, pattern in DETAILS.items() if pattern.fullmatch(said) or (name == "all" and pattern.fullmatch(part))}
        if said and not names and not is_talk(said.lower()):
            return set()
        if not after_yes or CALLS_IT_WRONG.search(part):
            found |= names
    return found


def corrected(text: str, address: dict[str, str], asked_number: bool = False) -> tuple[dict[str, str], str]:
    """
    (the parts of the address that they change, the text that was not about that)
    `asked_number`: we have just asked for the house number, so "18" alone is one.
    """
    if not address.get("line1") or dates_in(text.lower())[:1] == [(0, len(text))]:
        return {}, text  # "24/12/2026" is a day. "24/12" alone may be the house, so that one is read out to them
    now, new = dict(address), {}
    text = re.sub(r"[^\S\n]+", " ", text).strip()
    if pin := best_pincode(text):
        digits = re.sub(r"\D", "", pin[1] or pin[2])
        if len(digits) != 6:
            return {}, text
        if digits != address.get("pincode"):
            new["pincode"] = digits
        text = f"{BEFORE_PIN.sub('', text[:pin.start()])}, {text[pin.end():].strip()}"
    parts = [part for part in PARTS.split(text) if part and part.strip()]
    used: set[int] = set()

    def fix(change: dict[str, str], *numbers: int) -> bool:
        change = {key: tidy(value) for key, value in change.items()}
        if not change or any(now.get(key, "").lower() == value.lower() for key, value in change.items()):
            return False
        now.update(change)
        new.update(change)
        used.update(numbers)
        return True

    def neighbour(n: int) -> int | None:
        """The part that says what is right, after or before the one that says what is wrong."""
        return next((k for k in (n + 1, n - 1) if 0 <= k < len(parts) and k not in used and _value(parts[k])), None)

    for n, part in enumerate(parts):
        if n in used:
            continue
        said = _value(part)
        if m := IS_WRONG.match(said):  # "the flat number is wrong, it is 18"
            k, label = neighbour(n), _value(m["what"])
            if k is not None and (IS_LABEL.fullmatch(label) or IS_LANDMARK.fullmatch(label)):
                fix(_detail(now, label, parts[k]), n, k)
                continue
        if IS_LABEL.fullmatch(said) or IS_LANDMARK.fullmatch(said):  # "all is right except the flat number, it's 18"
            if n + 1 < len(parts):
                fix(_detail(now, said, parts[n + 1]), n, n + 1)
            continue
        m = IS_WRONG.match(said) or WROTE.match(said) or NOT_THAT.match(part) or THAT_NAHI.match(LEAD.sub("", part))
        if not m or not said:
            continue
        both, k = {"right": "", **{"wrong" if name == "what" else name: words or "" for name, words in m.groupdict().items()}}, None
        wrong, right = both["wrong"], both["right"]
        if m.re is NOT_THAT and (turn := re.split(r"\s+(?:but|it'?s|it is|should be)\s+", wrong, maxsplit=1))[1:]:
            wrong, right = turn  # "not 8 but 18"
        if not _value(right):
            k = neighbour(n)
            right = parts[k] if k is not None else ""
        wrong, right = _value(wrong), _value(right)
        if (unit := UNIT.match(right)) and re.fullmatch(_NUMBER, bare := re.sub(rf"^{_LABEL}\s+", "", wrong, flags=re.I), re.I):
            wrong, right = bare, unit["number"]
        if not wrong or not right:
            continue
        if (letter := WING.fullmatch(right)) and re.fullmatch("[a-z]", WING.sub(lambda w: w["a"] or w["b"], wrong), re.I):
            fix({"line1": _with_wing(now["line1"], (letter["a"] or letter["b"]).upper()) or ""}, n, *([k] if k is not None else []))
            continue
        for key in ("line1", "landmark"):
            for this in (wrong, re.sub(rf"^{_LABEL}\s+", "", wrong, flags=re.I), named_place(wrong)):
                value = named_place(right) if key == "landmark" else right
                swapped = _swap(now.get(key, ""), this, value)
                if swapped and fix({key: value if key == "landmark" else swapped}, n, *([k] if k is not None else [])):
                    break
            else:
                continue
            break

    if not used:
        # No "not this but that": then every part has to be a detail, or only talk. "Flat 18, Rose Garden" is an address of its own.
        label = "Flat" if asked_number else ""
        details = {n: change for n, part in enumerate(parts) if (change := _detail(now, label, part))}
        if any(_value(part) and n not in details and not (is_talk(part.lower()) or is_talk(_value(part).lower()) or has_time(part.lower()))
               for n, part in enumerate(parts)):
            return {}, text
        for n in details:
            fix(_detail(now, label, parts[n]), n)
    rest = ", ".join(part for n, part in enumerate(parts) if n not in used and _value(part))
    return new, rest
