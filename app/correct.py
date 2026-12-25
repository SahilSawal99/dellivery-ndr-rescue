"""
A correction of one detail in an address that we read out: "No, it's flat 18, not 8", "landmark galat hai, SBI ke paas hai".

`corrected()` works what they say into the address we had. It guesses nothing: what it does not understand it leaves to
address.find_address(), and the customer sees the whole address again before anything is saved.
"""
import re

from .address import A_KIND, CALLED, HOME_IS_NEAR, KINDS, LANDMARK, ONLY_THIS, best_pincode, has_time, is_talk, says_a_name, tidy
from .floors import DETAIL, NOT_WRITTEN, ONE_DETAIL, details_in, forgets_one, is_an_address, one_value, only_the_right_one, with_detail
from .landmark import LANDMARK_WORD, NONE, place_in
from .numerals import dates_in

_NAME = "flat|house|door|plot|shop|room|makan|ghar|apartment|apt|unit|फ्लैट|मकान|घर|दुकान|வீட்டு|வீடு|கதவு|பிளாட்|ப்ளாட்"
_NO = r"numbers?|nambar|no\.?|num|नंबर|नम्बर|எண்|நம்பர்"
_LABEL = rf"(?:(?:{_NAME})(?: (?:ka|का))?(?: (?:{_NO}))?|(?:{_NO}))"
_NUMBER = r"(?:[a-z]{1,2}[ -]?)?\d{1,5}(?: ?[a-z](?![a-z]))?(?:[/-][a-z0-9]{1,4}){0,2}"
_IS = r"(?:(?:(?:(?:should|must|has to|needs to) be )?(?:changed|corrected|updated) to|is|are|hai|h|to|ko|should be|must be|will be|has to be|hona chahiye)(?![a-z])|(?:है|को)(?![\u0900-\u0963])|=|:|-)"  # and not the "H" of "Hope Farm"
_LANDMARK = r"(?:(?:nearest|near ?by|closest|main) )?(?:land ?mark|लैंडमार्क|அடையாளம்|லேண்ட்மார்க்)(?: (?:ka naam|name|का नाम))?"
_WRONG = r"(?:is |was |are )?(?:wrong|incorrect|not (?:right|correct)|galat|thappu|tappu|गलत|ग़लत|தப்பு|தவறு)(?: (?:written|likha|likhi|लिखा|लिखी))?(?: (?:hai|h|है))?"
_CHANGE = r"(?:badal(?:na)?|change|badlo|बदल(?:ना)?|चेंज|மாத்துங்க|மாற்றவும்)(?: (?:do|dijiye|karo|kar do|hai|दो|दीजिए|करो|है))*"
_NOT = r"(?:not|instead of|rather than)"                                            # "18, not 8": the wrong one follows
_NAHI = (r"(?:(?:nahi+n?|nahin|nhi|illai?|नहीं|இல்லை|இல்ல)(?: (?:hai|h|है))?|(?:ki|ke) (?:jagah|badle)(?: (?:pe|par|me|mein))?|(?:की जगह|के बदले)(?: (?:पर|में))?|(?:k?ku )?badh?ila(?:ga)?|(?:க்கு )?பதிலா\S*)"
         r"(?![a-z\u0900-\u0963])")  # "8 nahi, 18", "8 ki jagah 18": the wrong one comes first

LEAD = re.compile(
    r"^(?:(?:aama|aamam|seri|aana|ஆம்|ஆமா|ஆமாம்|சரி|no|nope|nahi+n?|nahin|nhi|sorry|actually|oh|wait|ok|okay|yes(?! bank)|haan|ji|please|pls|plz|kindly|but|lekin|and|aur|bas|sirf|just|only|small|one|correction|mistake|typo|"
    r"it'?s|it is|this is|that is|that'?s|its|is|the|my|our|ye|yeh|to|change|correct|update|edit|make|make it|(?:it )?should (?:be|say|read)|it|here|add|include|mention|write|put|"
    r"(?:building|society|apartments?|complex|tower|road|street|area|colony|locality)(?: (?:ka )?(?:name|naam))?(?= (?:is|hai|should be|:))|(?:building|society|road|street) (?:ka )?(?:name|naam)(?=[\s:,-]+\S)|"
    r"नहीं|सॉरी|जी|हाँ|हां|बस|सिर्फ|लेकिन|और|यह|ये|मेरा|इल्लै|இல்லை|இல்ல|சாரி|ஆனா|அது|இது|மற்றும்|என்)(?:[\s:,-]+|$))+", re.I)
TAIL = re.compile(
    r"(?:(?:^|\s+)(?:is right|is correct|sahi|also|too|bhi|भी|सही|hai|h|है|please|pls|plz|only|instead|karo|kar do|kar dijiye|kardo|kijiye|karna|hoga|likho|rakho|sir|ji|bhai|thanks|thank you|dhaan|than|pannunga|maathunga|mathunga|podunga|podu|ezhudhunga|"
    r"likhiye|likhna|(?:se )?badal (?:do|dijiye|dena)|daa?lo|rakhiye|rakhna|kar dena|kar dijiyega|chahiye|"
    r"करो|कर दो|कर दीजिए|कीजिए|होगा|लिखो|लिखिए|(?:से )?बदल दो|(?:से )?बदल दीजिए|चाहिए|जी|தான்|மட்டும்|மாத்துங்க|மாத்திடுங்க|மாற்றவும்|மாற்றுங்கள்|போடுங்க))+$", re.I)
REST_IS_RIGHT = re.compile(
    r"^(?:every ?thing|all|the rest|rest|others?|baa?ki|sab|sab ?kuch|बाकी|सब|सब कुछ|எல்லாம்|மத்தது)(?: (?:else|other|is|are|looks|sab|सब|sahi|theek|thik|correct|right|fine|ok|okay|good|hai|h|सही|ठीक|है|சரி|சரியா|இருக்கு|உள்ளது|எல்லாம்))*"
    r"(?:[ ,]*(?:except|except for|but|only|just|bas|sirf|lekin|par|बस|सिर्फ|लेकिन|पर|ஆனா))?(?:\s+|$)", re.I)
# A new part begins at a comma or full stop, and at "and" only before a detail: "Bread and Butter Cafe" is one landmark.
PARTS = re.compile(rf"\s*[,.;!।\n]+\s*|\s+(?:and|aur|और|மற்றும்|but|lekin|par|magar|aana|aanal|लेकिन|पर|मगर|ஆனா|ஆனால்)\s+(?=(?:the |my )?(?:(?:{_LABEL}|{_LANDMARK}|pin|पिन|பின்|near|floor)(?![a-z])|(?:{'|'.join(KINDS.values())}) (?:name|naam|ka naam|is|hai|should|का नाम|है|பெயர்|பேர்)|(?:(?:we|i|it)(?:'re|'m|'s| are| am| is) (?:on |in |at )?(?:the )?)?{ONE_DETAIL}))", re.I)
UNIT = re.compile(rf"^(?:(?P<label>{_LABEL})(?:\s*{_IS})*\s*)?(?P<number>{_NUMBER})$", re.I)
BEFORE_PIN = re.compile(r"(?:\s*(?<![a-z])(?:and|aur|the|my|new|correct|right|और|மற்றும்|नया|सही))*\s*$", re.I)  # "Flat 18 and the" pincode is 411007
IS_LABEL, IS_LANDMARK = re.compile(rf"{_LABEL}", re.I), re.compile(_LANDMARK, re.I)
IS_WRONG = re.compile(rf"^(?P<what>.+?)\s+(?:{_WRONG}|{_CHANGE})$", re.I)
WROTE = re.compile(r"^(?:(?:you|i|we) (?:have )?(?:wrote|written|typed|put|said|got|noted)|(?:galti|bhool) se|गलती से)\s+(?P<wrong>.+?)(?: (?:likha|likh diya|likh diya tha|likha tha|लिखा|लिख दिया)(?: (?:hai|है))?)?$", re.I)
NOT_THAT = re.compile(rf"^(?P<right>.*?)\s*(?<![a-z]){_NOT}\s+(?P<wrong>.+)$", re.I)
# "Change 8 to 18", "Baner Road ko Hill Road kar do"
A_TO_B = re.compile(r"^(?:(?:please|pls|kindly|just|can you|could you) )*(?:change|replace|correct|update|edit) (?:the )?(?P<wrong>.+?) (?:to|with|as|by|into) (?P<right>.+)$|"
                    r"^(?P<wrong2>.+?) (?:ko|को) (?P<right2>.+?) (?:(?:se|से) )?(?:kar|karo|kardo|bana|banao|likh|likho|badal|badlo|change|कर|करो|बना|लिख|लिखो|बदल)(?: (?:do|dijiye|dena|karo|kar do|दो|दीजिए|देना|करो))?$", re.I)
THAT_NAHI = re.compile(rf"^(?P<wrong>.+?)(?:க்கு)?\s+{_NAHI}(?:\s+(?P<right>.+))?$", re.I)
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
    whole_part = [n for n in range(len(have)) if names[n:n + len(look_for)] == look_for and (n == 0 or "," in old[have[n - 1].end():have[n].start()])
                  and old[have[n + len(look_for) - 1].end():][:1] in ("", ",")] if look_for else []
    first = whole_part[0] if whole_part else first  # "Baner Road, Baner": the second, if they mean "Baner"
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


def _with_details(line1: str, inside: list[tuple[str, str]]) -> str:
    """"Flat 18, B wing" and "2nd floor", each in its place."""
    for kind, said in inside:
        line1 = _with_unit(line1, "", re.search(r"(?:(?<![a-z])[a-z][ -]?)?\d+[a-z]?$", said, re.I).group()) if kind == "unit" else with_detail(line1, kind, said)
    return line1


def _with_name(line1: str, kind: str, name: str) -> str:
    """Another street, building or area in this address: only that part of it changes."""
    parts = line1.split(", ")
    first = next((n for n, part in enumerate(parts) if re.search(r"\d", part)), -1)  # where the house number is
    at = next((n for n, part in enumerate(parts) if CALLED[kind].search(part.lower())), None)
    rest = [n for n in range(first + 1, len(parts)) if not any(words.search(parts[n].lower()) for words in CALLED.values())]
    if at is None and kind == "building" and len(parts) - first > 2 and rest[:1] == [first + 1]:
        at = first + 1  # "Flat 8, Rose Garden, Baner Road"
    if at is None and kind == "area" and rest and rest[-1] == len(parts) - 1 > first + 1:
        at = rest[-1]  # "Flat 8, Baner Road, Baner"
    if at is None:
        at = first + 1 if kind == "building" else len(parts) if kind == "area" else \
            max((n for n, part in enumerate(parts) if n == first or CALLED["building"].search(part.lower())), default=len(parts) - 1) + 1
        return ", ".join([*parts[:at], name, *parts[at:]])
    number = re.match(r"(?:\S+ ){0,2}?\S*\d(?!\d*(?:st|nd|rd|th)(?![a-z]))\S* (?=\D+$)", parts[at])
    return ", ".join([*parts[:at], f"{number.group() if number else ''}{name}", *parts[at + 1:]])


def in_this_address(line1: str, said: str) -> str:
    """"Hill Road", after we read out "Flat 8, Rose Villa, Baner Road": the flat stays, and so does the building."""
    for part in said.split(", "):
        kind = next((kind for kind, words in CALLED.items() if words.search(part.lower())), None)
        if inside := details_in(part)[0]:
            line1 = _with_details(line1, inside)
        elif part.lower() not in line1.lower().split(", "):
            line1 = _with_name(line1, kind or "area", part)
    return line1


def _named(part: str) -> tuple[str, str] | None:
    """("street", "Hill Road") for "road ka naam Hill Road likhiye", ("street", "") for "the road is dug up"."""
    in_capitals = bool(re.search(r"\S [A-Z][a-z]", part))
    named = says_a_name(TAIL.sub("", part), in_capitals)
    return named if named and named[1] else says_a_name(part, in_capitals)


def _detail(address: dict[str, str], label: str, part: str) -> dict[str, str]:
    """What `part` changes, if all of it is one detail: a house number, a floor, a wing or a landmark."""
    line1, value = address["line1"], _value(part)
    if LANDMARK_WORD.search(part) and place_in(part) == NONE:
        return {"landmark": NONE}  # "there is no landmark"
    if IS_LANDMARK.fullmatch(label) or (m := IS_LANDMARK.match(value)):
        place = named_place(part)
        said_nothing = not place or SAYS_RIGHT.match(place) or IS_LANDMARK.fullmatch(place) or not place_in(place)
        return {} if said_nothing else {"landmark": place}
    if m := HOME_IS_NEAR.fullmatch(part.strip()):
        return {"landmark": tidy(m[1])}
    if inside := details_in(part)[0]:
        return {"line1": _with_details(line1, inside)}
    if (named := _named(part)) and named[1]:
        return {"line1": _with_name(line1, *named)}
    if any(m := pattern.fullmatch(value) for pattern in LANDMARK) and place_in(m[1]) not in ("", NONE):
        return {"landmark": tidy(m[1])}
    if m := UNIT.match(value):
        # "It is 18" alone may be a day of the month
        if label or m["label"] or not m["number"].isdigit():
            return {"line1": _with_unit(line1, m["label"] or label, m["number"])}
    more = {word.group().lower() for word in _words(value)}
    for part in line1.split(", "):  # "it should say Malad West", and we had "Malad"
        if {word.group().lower() for word in _words(part)} < more and len(more) < 5 and value.lower().startswith(part.lower()) and not re.search(r"\d", part):
            return {"line1": ", ".join(value if p == part else p for p in line1.split(", "))}
    return {}


def _calls_wrong(part: str) -> str:
    """"building" in "you got the building wrong" and "there is a mistake in the building name"."""
    at = A_KIND.search(part)
    if not at or not re.search(rf"{_WRONG}|{_CHANGE}|mistake|error|galti|गलती|தப்பு", part, re.I):
        return ""
    return at.group() if is_talk(ONLY_THIS.sub(" ", f"{part[:at.start()]} {part[at.end():]}".lower())) else ""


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
        if forgets_one(part):
            found.add("detail")
            continue
        said = _value(TO_BE.sub("", WANTS.sub("", LEAD.sub("", part + " "))))
        if m := IS_WRONG.match(said):
            said = _value(m["what"])
        names = {name for name, pattern in DETAILS.items() if pattern.fullmatch(said) or (name == "all" and pattern.fullmatch(part))}
        if said and not names and not is_talk(said.lower()):
            return set()
        if not after_yes or CALLS_IT_WRONG.search(part):
            found |= names
    return found


def says_again(text: str, line1: str) -> str | None:
    """"Yes" for "yes, flat 12, B wing", if that is what the address says too. None if it says more, or something else."""
    inside = details_in(text)[0]
    return DETAIL.sub(" ", text) if inside and _with_details(line1, inside).lower() == line1.lower() else None


def corrected(text: str, address: dict[str, str], asked_number: bool = False) -> tuple[dict[str, str], str]:
    """
    (the parts of the address that they change, the text that was not about that)
    `asked_number`: we have just asked for the house number, so "18" alone is one.
    """
    if not address.get("line1") or dates_in(text.lower())[:1] == [(0, len(text))]:
        return {}, text  # "24/12/2026" is a day. "24/12" alone may be the house, so that one is read out to them
    now, new = dict(address), {}
    text = re.sub(r"[^\S\n]+", " ", text).strip()
    if is_an_address(text) and (best_pincode(text) or any(pattern.search(text) for pattern in LANDMARK)):
        return {}, text
    if pin := best_pincode(text):
        digits = re.sub(r"\D", "", pin[1] or pin[2])
        if len(digits) != 6:
            return {}, text
        if digits != address.get("pincode"):
            new["pincode"] = digits
        text = f"{BEFORE_PIN.sub('', text[:pin.start()])}, {text[pin.end():].strip()}"
    text = only_the_right_one(text)
    if (found := details_in(text))[0]:  # "you missed the floor, 2nd floor"
        line1 = tidy(_with_details(address["line1"], found[0]))
        return (new | {"line1": line1} if line1.lower() != address["line1"].lower() else new), found[1]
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
        if n in used or NOT_WRITTEN.search(part.lower()):
            continue  # "floor nahi likha" is no "not the floor, but likha"
        said = _value(part)
        if m := IS_WRONG.match(said):  # "the flat number is wrong, it is 18"
            k, label = neighbour(n), _value(m["what"])
            if k is not None and (IS_LABEL.fullmatch(label) or IS_LANDMARK.fullmatch(label)):
                fix(_detail(now, label, parts[k]), n, k)
                continue
        if kind := _calls_wrong(part):
            k = neighbour(n)  # "the building name is wrong, it's Lotus Heights"
            if k is not None and (named := _named(f"{kind}: {_value(parts[k])}")) and named[1]:
                fix({"line1": _with_name(now["line1"], *named)}, n, k)
                continue
        if IS_LABEL.fullmatch(said) or IS_LANDMARK.fullmatch(said):  # "all is right except the flat number, it's 18"
            if n + 1 < len(parts):
                fix(_detail(now, said, parts[n + 1]), n, n + 1)
            continue
        m = A_TO_B.match(part.strip()) or IS_WRONG.match(said) or WROTE.match(said) or NOT_THAT.match(part) or THAT_NAHI.match(LEAD.sub("", part))
        if not m or not said:
            continue
        both, k = {"right": ""}, None
        for name, words in m.groupdict().items():
            both["wrong" if name == "what" else name.rstrip("2")] = words or both.get(name.rstrip("2"), "")
        wrong, right = both["wrong"], both["right"]
        if m.re is NOT_THAT and (turn := re.split(r"\s+(?:but|it'?s|it is|should be|(?:please )?(?:write|put|use|make it|type|enter|say))\s+", wrong, maxsplit=1))[1:]:
            wrong, right = turn  # "not 8 but 18"
        if not _value(right):
            k = neighbour(n)
            right = parts[k] if k is not None else ""
        wrong, right = _value(wrong), _value(right)
        if (unit := UNIT.match(right)) and re.fullmatch(_NUMBER, bare := re.sub(rf"^{_LABEL}\s+", "", wrong, flags=re.I), re.I):
            wrong, right = bare, unit["number"]
        if not wrong or not right:
            continue
        if inside := details_in(one_value(wrong, right))[0]:  # "change wing A to B"
            fix({"line1": _with_details(now["line1"], inside)}, n, *([k] if k is not None else []))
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
        if any(_value(part) and n not in details and not (
                is_talk(part.lower()) or is_talk(_value(part).lower()) or has_time(part.lower()) or (_named(part) or ("", " "))[1] == "")
               for n, part in enumerate(parts)):
            return {}, text
        for n in details:
            fix(_detail(now, label, parts[n]), n)
            inside, beside = details_in(parts[n])
            parts.append(beside if inside and n in used else "")  # "2nd floor pe aana kal shaam ko": the day is not lost
    rest = ", ".join(part for n, part in enumerate(parts) if n not in used and _value(part))
    return new, rest
