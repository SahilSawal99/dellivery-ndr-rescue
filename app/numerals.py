"""
Numbers the way people write them: "paanch baje", "कल पाँच बजे", "ஐந்து மணிக்கு", "twenty third", "24 ko bhej do".

`plain_numbers()` writes hours and dates so that the rules in when.py can read them: "5 baje", "24th", "24 dec". It leaves
alone what counts something else: "2 packets", "2 மணி நேரம்" (two hours), "do log" (two people).
"""
import re
from datetime import timedelta

from . import dates
from .when import DAY_IN_A_NAME, WEEKDAYS, find_day
from .words import MONTH


def _one_of(words) -> str:
    return "|".join(sorted(map(re.escape, words), key=len, reverse=True))


_LETTER = r"a-z\u0900-\u0963\u0B80-\u0BFF"
_STARTS, _ENDS = rf"(?<![{_LETTER}\d:.])", rf"(?![{_LETTER}])"

# One to twelve, as they stand before "baje", "pm" or "மணி". A half counts as the hour before it: "dhai baje" is 2:30.
HOURS = {word: hour for hour, words in {
    1: "one ek oru onnu ondru dedh derh एक डेढ़ ஒரு ஒன்று ஒண்ணு ஒன்றரை",
    2: "two do rendu irandu rendarai dhai dhaai adhai दो ढाई இரண்டு ரெண்டு இரண்டரை ரெண்டரை",
    3: "three teen tin moonu munu moondru moonarai तीन மூன்று மூணு மூன்றரை மூணரை",
    4: "four chaar char naalu nalu naangu naalarai चार நான்கு நாலு நான்கரை நாலரை",
    5: "five paanch panch paach anju aindhu ainthu anjarai पाँच पांच पाच ஐந்து அஞ்சு ஐந்தரை அஞ்சரை",
    6: "six chhe chheh chhah che aaru aru aararai छह छः छे छै ஆறு ஆறரை",
    7: "seven saat sat ezhu yezhu elu ezharai सात ஏழு ஏழரை",
    8: "eight aath ath ettu ettarai आठ எட்டு எட்டரை",
    9: "nine nau onbathu onbadhu ombathu ombadhu ombodhu नौ ஒன்பது ஒம்பது ஒன்பதரை",
    10: "ten das dus pathu paththu patharai pattharai दस பத்து பத்தரை",
    11: "eleven gyarah gyaarah gyara gyaara pathinonnu padhinonnu pathinoru padhinoru ग्यारह பதினொன்று பதினொரு பதினோரு பதினொண்ணு பதினொன்றரை",
    12: "twelve barah baarah bara baara pannendu pannandu pannirendu pannirandu बारह பன்னிரண்டு பன்னிரெண்டு பன்னெண்டு பன்னிரண்டரை",
}.items() for word in words.split()}
# From thirteen on it can only be a date.
_DATES = {word: day for day, words in {
    13: "thirteenth terah तेरह", 14: "fourteenth chaudah चौदह", 15: "fifteenth pandrah पंद्रह पन्द्रह", 16: "sixteenth solah सोलह",
    17: "seventeenth satrah सत्रह", 18: "eighteenth atharah attharah अठारह", 19: "nineteenth unnis unnees उन्नीस", 20: "twentieth bees बीस",
    21: "ikkis ikkees इक्कीस", 22: "bais baais bayis बाईस बाइस", 23: "teis teyis tais तेईस तेइस", 24: "chaubis chaubees chobis चौबीस",
    25: "pachis pachees pacchis पच्चीस पचीस", 26: "chhabbis chabbis chhabbees छब्बीस", 27: "sattais sattaais सत्ताईस सत्ताइस",
    28: "atthais atthaais athais अट्ठाईस अट्ठाइस अठाईस", 29: "untis unatis untees उनतीस उन्तीस", 30: "thirtieth tees तीस", 31: "ikattis ikatis इकतीस इकत्तीस",
}.items() for word in words.split()}
_ONES = "one two three four five six seven eight nine".split()
_ORDINALS = "first second third fourth fifth sixth seventh eighth ninth".split()
_NTH = {word: n + 1 for n, word in enumerate([*_ORDINALS, "tenth", "eleventh", "twelfth"])}
_TAMIL_ONES = {stem: n + 1 for n, stems in enumerate("ஒன்|ஒண்|onn|ondr ரெண்|இரண்|rend|irand மூ|moon|mun நா|naal|nal|naan அஞ்|ஐந்|anj|aind|aint ஆ|aar|aru ஏழ|ezh|elu எட்ட|ett ஒன்பத|ஒம்பத|onba|omba".split())
               for stem in stems.split("|")}

_HOUR = rf"(?:{_one_of(HOURS)})"
_ENGLISH_HOUR = "(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
_HALF = r"(?:thirty|fifteen|forty ?five)"
_UNIT = r"(?:baje?y?|bje|bajk[ae]r?|o'?clock|[ap]\.?m|mani(?!\w* ?ner)\w*|बजे|बजकर|மணி(?!\S* ?நேர))"
_NAMES = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_MONTHS_INDIC = dict(zip(("जनवरी|ஜனவரி", "फ़रवरी|फरवरी|பிப்ரவரி", "मार्च|மார்ச்", "अप्रैल|ஏப்ரல்", "मई|மே", "जून|ஜூன்", "जुलाई|ஜூலை", "अगस्त|ஆகஸ்ட்",
                          "सितंबर|सितम्बर|செப்டம்பர்", "अक्टूबर|அக்டோபர்", "नवंबर|नवम्बर|நவம்பர்", "दिसंबर|दिसम्बर|டிசம்பர்"), _NAMES, strict=True))
_TAREEKH = r"(?:tareekh|tarikh|tareek|date|th?e+[iy]?(?:dh?|th)i|तारीख|तारीख़|தேதி)"
_PART = (r"(?:morning|afternoon|evening|night|subah|savere|dopahar|sha+m|raat|kaalai\w*|maalai\w*|saayang?a+la\w*|sayang?a+la\w*|mathiya\w*|"
         r"सुबह|सवेरे|दोपहर|शाम|रात|காலை|மதிய|மாலை|சாயங்கால|சாயந்தி?ர|இரவு)")
_NOT_A_DATE = r"(?! ?(?:floor|main|cross|street|block|phase|stage|avenue|lane|sector|wing|time|attempt|person|caller)(?![a-z]))"
# "Flat 5 ko de do" is a neighbour, and "Rs 24 ko" is money.
_FREE = r"(?<![\w/:.,₹-])(?<!rs )(?<!rs\. )(?<!flat )(?<!room )(?<!house )(?<!shop )(?<!gate )(?<!no )(?<!no\. )(?<!number )(?<!block )(?<!sector )"
_DAY = r"(?:[12]?\d|3[01])"

_BEFORE_UNIT = re.compile(  # "paanch baje", "chaar se paanch baje", "saadhe 5 baje", "five thirty pm"
    rf"{_STARTS}(?:(?P<part>saa?dh?e|sa[vw]a|paune|साढ़े|सवा|पौने) )?(?P<number>{_HOUR}|\d{{1,2}})(?: {_HALF})?"
    rf"(?=(?: ?(?:se|to|ya|or|and|-|से|या) ?(?:{_HOUR}|\d{{1,2}})(?: {_HALF})?)? ?{_UNIT})")
_RANGE = re.compile(  # "teen se chaar ke beech"
    rf"{_STARTS}(?P<number>{_HOUR}|\d{{1,2}}) (?P<to>se|to|से) (?P<until>{_HOUR}|\d{{1,2}})(?= (?:ke bee?ch|tak|के बीच|तक){_ENDS})")
_AFTER_A_WORD = re.compile(  # "at five", "after six", "around four thirty", "between four and five"
    rf"(?<![a-z])(?P<lead>after|before|by|around|about|at|between|from|till?|until) (?:(?P<first>\d{{1,2}}|{_ENGLISH_HOUR}) (?P<to>and|to|or) )?"
    rf"(?P<number>{_ENGLISH_HOUR})(?: {_HALF})?"  # but "from one side", "in two days"
    r"(?= ?(?:$|[.,;!?\n]|(?:and|or|to|on|if|in the|is|works?|would|will|sharp|please|pls|then|when|as|because|so|but|only|onwards|today|tomorrow|kal|thanks?|thank)(?![a-z])))")
_HALF_PAST = re.compile(rf"(?<![a-z])(?:at )?(?:a )?(?:half|quarter) (?P<to>past|to) (?P<number>{_ENGLISH_HOUR}|\d{{1,2}}){_ENDS}")
# "In the second half": so offices count the day, before and after lunch. Not "the first half of the month".
_HALF_A_DAY = re.compile(r"(?<![a-z\d])(?:the )?(?:(?P<first>1 ?st|first|pehl[ae]|pahl[ae])|2 ?nd|second|sec|dusr[ae]|doosr[ae])[ -]?half(?: of (?:the |my )?day)?(?! of)(?![a-z])")
_DATE_IN_WORDS = re.compile(
    rf"{_STARTS}(?:(?P<tens>twenty|thirty)[ -]?(?:(?P<nth>{_one_of(_ORDINALS)})(?![a-z]){_NOT_A_DATE}|(?P<one>{_one_of(_ONES)})(?=(?: of)? {MONTH}(?![a-z])))|"
    rf"(?P<day>{_one_of(_DATES)})(?: ?{_TAREEKH}{_ENDS}|(?= (?:ko|ki|ke|को|की|के|{_PART}|(?:of )?{MONTH}){_ENDS})|(?<=th)(?![a-z]){_NOT_A_DATE})|"
    rf"(?P<hour>{_HOUR})(?: {_TAREEKH}{_ENDS}|(?:(?<!do)|(?<=^do))(?= {MONTH}(?![a-z])))|"
    rf"(?:இருபத்(?:தி|து)?|irub\w{{2,6}}) ?(?P<tamil>{_one_of(_TAMIL_ONES)})[a-z\u0B80-\u0BFF]*(?: ?{_TAREEKH})?)")
_NTH_WORD = _one_of(_NTH)
_ORDINAL_DATE = re.compile(  # "the first of January", "January first", "on the fifth", but not "on the first floor"
    rf"(?<![a-z])(?:(?P<month>{MONTH}) (?:the )?(?P<last>{_NTH_WORD})(?![a-z])|(?<!twenty.)(?<!thirty.)(?P<first>{_NTH_WORD})(?= (?:of )?{MONTH}(?![a-z]))|"
    rf"on (?:the )?(?P<on>{_NTH_WORD})(?=\s*(?:$|[.,;!?]|(?:at|after|before|please|pls|if|or|and|is|would|will|works?|in the|{_PART})(?![a-z]))))")
_WEEKDAY_AND_NUMBER = [re.compile(rf"(?P<day>{day.pattern})(?P<gap>,? (?:the )?)(?P<n>{_DAY})(?![\d/:.-]*\d|\w| ?{_UNIT})") for day in WEEKDAYS]
_DATE_IN_DIGITS = re.compile(
    rf"{_FREE}(?P<n>{_DAY})(?:-| )?(?:(?:ம்|ஆம்|வது|aam|am|th|st|nd|rd) ?)?{_TAREEKH}{_ENDS}|"
    rf"{_FREE}(?P<n2>{_DAY})(?: (?=(?:ko|को){_ENDS})|(?=(?:ko|को){_ENDS})| ?(?=அன்[றன]))|"
    rf"(?<![a-z])(?:on(?: the)?|(?:for|by) the) (?P<n3>{_DAY})(?=\s*(?:$|[.,;!?](?!\d)|(?:at|in|please|pls|{_PART}|after|before|between|around|if|and|or|instead|only|itself|ok|okay|is|would|will|works?|for)(?![a-z])))")
_LATE_DATE = re.compile(  # "24 evening", "evening 24", "24 ki shaam", "24 ke baad", "23 tak": no hour is that high
    rf"{_FREE}(?P<n>1[3-9]|2\d|3[01])(?=(?: (?:ko|ki|ke|को|की|के))? {_PART}| ?(?:ku|kku|க்கு)(?![a-z])| (?:ke baa?d|se pehle|tak|onwards?|के बाद|से पहले|तक|அப்புறம்)(?![a-z]))|"
    rf"(?P<part>{_PART}) (?P<n2>1[3-9]|2\d|3[01])(?![\d/:.-]*\d|\w| ?{_UNIT})")
_DAY_AND_MONTH = re.compile(rf"(?<![\w/:.-])(?P<n>{_DAY})(?P<sign>[-./])(?P<month>1[0-2]|0?[1-9])(?:[-./](?:20)?\d\d)?(?![\d/:-]|\.\d| ?(?:{_UNIT}|ke bee?ch|के बीच))")
_MONTH_FIRST = re.compile(rf"(?<![a-z])({MONTH}) (?:the )?({_DAY})(?:st|nd|rd|th)?(?![\w:/-])")


_HOURS_OF_A_DAY = re.compile(rf"(?<![\d/])({_DAY}(?:st|nd|rd|th| {MONTH}(?![a-z])),? )(\d{{1,2}}) ?- ?(\d{{1,2}})(?![\w/:.-])")  # "29th 10-12"
# A date beside an address, as they wrote it: "31 Dec", "28/12/2026", "26 ko". "15 August Road" is a street, and "28/12" alone a house.
_ANY_MONTH = rf"(?:{MONTH}(?![a-z])|{'|'.join(_MONTHS_INDIC)})"
_YEAR = r"(?:,? ?(?:20)2\d(?!\d))?"
_NO_STREET = r"(?! ?(?:road|rd|marg|chowk|street|st|nagar|colony|maidan|park|ground|society|lane|gali|main|cross)(?![a-z]))"
_WRITTEN_DATES = [re.compile(pattern) for pattern in (
    rf"{_FREE}{_DAY}[- ]?(?:st|nd|rd|th)?(?: of)?[- ]?{_ANY_MONTH}{_YEAR}{_NO_STREET}", rf"{_STARTS}{_ANY_MONTH} ?(?:the )?{_DAY}(?:st|nd|rd|th)?(?![\w:/-]){_YEAR}{_NO_STREET}",
    rf"{_FREE}0?{_DAY}(?:(?P<sign>[-./])(?:1[0-2]|0?[1-9])(?P=sign)20\d\d|/(?:1[0-2]|0?[1-9])/2[5-9])(?!\d)", rf"(?<![a-z])(?:on|come) 0?{_DAY}/(?:1[0-2]|0?[1-9])(?![\d/])",
    rf"{_FREE}0?{_DAY}/(?:1[0-2]|0?[1-9])(?= (?:ko|को|{_PART}){_ENDS})", rf"{_FREE}{_DAY}(?:st|nd|rd|th)(?![a-z]){_NOT_A_DATE}{_NO_STREET}")]


def dates_in(text: str) -> list[tuple[int, int]]:
    """Where dates stand in `text`, which is in small letters and as they wrote it."""
    found, text = [], DAY_IN_A_NAME.sub(lambda m: "." * len(m.group()), text)
    if not (re.search(r"\d", text) or _DATE_IN_WORDS.search(text) or _ORDINAL_DATE.search(text)):
        return []
    for pattern in (*_WRITTEN_DATES, _DATE_IN_WORDS, _ORDINAL_DATE, _DATE_IN_DIGITS, _LATE_DATE, *_WEEKDAY_AND_NUMBER):
        for m in [*pattern.finditer(text)][:6]:
            end = re.compile(rf"(?: ?(?:ko|ku|kku|को|க்கு){_ENDS})?(?:,? \d{{1,2}} ?- ?\d{{1,2}}(?![\w/:.-]| ?{_UNIT}))?").match(text, m.end())
            start, end = m.start(), end.end()  # "26 ko", "29th 10-12"
            if find_day(plain_numbers(text[start:end].strip())):
                found.append((start, end))
    return sorted(found)


def _hour(m: re.Match) -> str:
    hour = HOURS.get(m["number"]) or int(m["number"])
    return str(hour - 1 or 12 if m["part"] in ("paune", "पौने") else hour)  # "paune paanch" is 4:45


def _after_a_word(m: re.Match) -> str:
    first = f"{HOURS.get(m['first'], m['first'])} {m['to']} " if m["first"] else ""
    return f"{m['lead']} {first}{HOURS[m['number']]}"


def _half_past(m: re.Match) -> str:
    hour = HOURS.get(m["number"]) or int(m["number"])
    return f"at {hour if m['to'] == 'past' else hour - 1 or 12}"


def _date_in_words(m: re.Match) -> str:
    if m["tens"]:
        ones = _ORDINALS.index(m["nth"]) if m["nth"] else _ONES.index(m["one"])
        day = {"twenty": 21, "thirty": 31}[m["tens"]] + ones
    elif m["tamil"]:
        day = 20 + _TAMIL_ONES[m["tamil"]]
    else:
        day = _DATES.get(m["day"]) or HOURS[m["hour"]]
    return f"{day}th" if day < 32 else m.group()


def _ordinal_date(m: re.Match) -> str:
    n = _NTH[m["last"] or m["first"] or m["on"]]
    return f"{n}th {m['month']}" if m["last"] else f"{n}th" if m["first"] else f"on {n}th"


def _dates_after_weekdays(text: str) -> str:
    """"Friday 1" is the 1st if that is a Friday, and one o'clock if it is not."""
    for weekday, pattern in enumerate(_WEEKDAY_AND_NUMBER):
        days = {d.day for d in (dates.today() + timedelta(days=n) for n in range(14)) if d.weekday() == weekday}
        text = pattern.sub(lambda m, days=days: f"{m['day']}{m['gap']}{m['n']}th" if int(m["n"]) in days else m.group(), text)
    return text


def _day_and_month(m: re.Match) -> str:
    """"24-12" is Christmas Eve, "10-12" are hours and "4-1" are not, and "17/3" is a house, unless that is a day in the next weeks."""
    day, month = int(m["n"]), int(m["month"])
    if m["sign"] != "/" and day < 13 and 1 <= (month - day) % 12 <= 5 and m.group().count(m["sign"]) == 1:
        return m.group()
    near = any((d.day, d.month) == (day, month) for d in (dates.today() + timedelta(days=n) for n in range(-7, 32)))
    return f"{day} {_NAMES[month - 1]}" if near else m.group()


def plain_numbers(text: str) -> str:
    """`text` is in small letters. Hours come out as "5 baje", dates as "24th" or "24 dec"."""
    if re.search("[\u0900-\u0D7F]", text):
        for words, name in _MONTHS_INDIC.items():
            text = re.sub(rf"(?<![\u0900-\u0963\u0B80-\u0BFF])(?:{words})(?![\u0900-\u0963\u0B80-\u0BFF])", name, text)
    text = _HALF_A_DAY.sub(lambda m: "morning" if m["first"] else "afternoon", text)
    text = _BEFORE_UNIT.sub(_hour, _HALF_PAST.sub(_half_past, text))
    text = _RANGE.sub(lambda m: f"{HOURS.get(m['number'], m['number'])} {m['to']} {HOURS.get(m['until'], m['until'])}", text)
    text = _DATE_IN_WORDS.sub(_date_in_words, _AFTER_A_WORD.sub(_after_a_word, _ORDINAL_DATE.sub(_ordinal_date, text)))
    if not re.search(r"\d", text):
        return text
    text = _MONTH_FIRST.sub(r"\2 \1", _DAY_AND_MONTH.sub(_day_and_month, _dates_after_weekdays(text)))
    text = _DATE_IN_DIGITS.sub(lambda m: f"{m['n']}th" if m["n"] else f"{m['n2']}th " if m["n2"] else f"on {m['n3']}th", text)
    text = _LATE_DATE.sub(lambda m: f"{m['n']}th" if m["n"] else f"{m['part']} {m['n2']}th", text)
    return _HOURS_OF_A_DAY.sub(r"\1\2 to \3 baje", text)
