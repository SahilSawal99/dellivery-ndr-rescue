"""
Days and times in what the customer wrote. "Tomorrow evening", "parso", "after 5", and what does NOT suit them.

understand.py calls these in order: `plainly()` takes out what only sounds like a "no" and writes "before 12" as the part of
the day it means, `without_refused()` takes out the days and times that do not suit and names them, and `find_day()` and
`find_slot()` read what is left.
"""
import re
from datetime import date, timedelta

from . import dates
from .words import ABOUT_DELIVERY, FINE, HELLO, PLAIN, SAYS_LATER, WORDS, hindi, rx

# -- the words -------------------------------------------------------------------

KIZHAMAI = r"(?: ?k+i[zl]h?a+mai\w*)?"  # Tamil adds "day", as in "vellikizhamai"
WEEKDAYS = [
    rx("mondays?|mon|som(?:vaa?r|waa?r)|thingal" + KIZHAMAI, "सोमवार|திங்கள்|திங்கட்"),
    rx("tuesdays?|tues?|mangal(?:vaa?r|waa?r)?|sevvaa?i" + KIZHAMAI, "मंगलवार|செவ்வாய்"),
    rx("wednesdays?|wed|budh(?:vaa?r|waa?r)?|(?:budh|puth|pudh)an" + KIZHAMAI, "बुधवार|புதன்"),
    rx("thursdays?|thu(?:rs?)?|thrs|guru(?:vaa?r|waa?r)|(?:veer|vir|bir)(?:vaa?r|waa?r)|brihaspati(?:vaa?r)?|v[iy]+[ay]*(?:zh|l)a(?:n|k+i[a-z]*)", "गुरुवार|गुरूवार|वीरवार|बृहस्पतिवार|வியாழ"),
    rx("fridays?|fri|shukra(?:vaa?r|waa?r)|velli" + KIZHAMAI, "शुक्रवार|வெள்ளி"),
    rx("saturdays?|sat|shani(?:vaa?r|waa?r)|sani" + KIZHAMAI, "शनिवार|சனி"),
    rx("sundays?|ravi(?:vaa?r|waa?r)|itwaa?r", "रविवार|इतवार|ஞாயிறு|ஞாயிற்று"),
]
MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec"
MONTHS_INDIC = {
    "jan": "जनवरी|ஜனவரி", "feb": "फ़रवरी|फरवरी|பிப்ரவரி", "mar": "मार्च|மார்ச்", "apr": "अप्रैल|ஏப்ரல்", "may": "मई|மே(?![\u0B80-\u0BFF])",
    "jun": "जून|ஜூன்", "jul": "जुलाई|ஜூலை", "aug": "अगस्त|ஆகஸ்ட்", "sep": "सितंबर|सितम्बर|செப்டம்பர்", "oct": "अक्टूबर|அக்டோபர்",
    "nov": "नवंबर|नवम्बर|நவம்பர்", "dec": "दिसंबर|दिसम्बर|டிசம்பர்"}
RELATIVE = [  # longest first: "day after tomorrow" contains "tomorrow"
    (2, rx(r"day after (?:tomorrow|tmrw|tmr)|day after|overmorrow|parso+n?|na+lai ?marunaal|na+lan?n[ai]+k*[ui]", "परसों|परसो|நாளை\\s*மறுநாள்|நாளை\\s*மறுதினம்|மறுநாள்|நாளன்ன?[ிை]க்கு|நாளான்னைக்கு")),
    (1, rx("next day|agle din|tomm?orr?ow|tmrw|tmr|tom|2moro|(?<!aaj )(?<!aaj-)(?<!aj )kal|na+la[iy]?k*[uei]|naalaikke|na+lai", hindi("अगले दिन|(?<!आज)(?<!आज[ -])कल") + "|அடுத்த நாள்|நாளைக்கு|நாளை")),
    (0, rx("today|tonight|aaj(?![ -]?kal)|aj(?= (?:hi|shaam|sham|subah|dopahar|raat|ke|ko|mat|nahi|nhi))|inn[ai]+k*[ui]|indru", hindi("आज(?![ -]?कल)") + "|இன்று|இன்னைக்கு|இன்றைக்கு")),
]
LATER = rx(r"next (?:week|month)|after (?:a|one|1) week|agle (?:hafte|mahine)|(?:ek|1) hafte.*",
            "अगले (?:हफ्ते|हफ़्ते|सप्ताह|महीने)|அடுத்த (?:வாரம்|மாதம்)")
SLOT_WORDS = {
    "morning": rx("morning|subah|subha|savere|kaalai\\w*|kalai(?:la|yil)|before (?:noon|lunch)|(?:lunch|khaa?ne) se p[aeh]+le|first thing(?! (?:is|was|first|i|we|you|that))", hindi("सुबह|सवेरे|मॉर्निंग") + "|(?:लंच|खाने) से पहले|காலை|மார்னிங்"),
    "afternoon": rx("afternoon|(?<!before )noon|(?:after|post) lunch|(?:around|at|by) lunch ?time|(?:lunch|khaa?ne) ke baa?d|dopahar|dopeher|dupahar|ma(?:th|dh|t|d)iya\\w*|mathiyaana\\w*",
                     "दोपहर|आफ्टरनून|(?:लंच|खाने) के बाद|மதிய|பிற்பகல்|மத்தியான|ஆஃப்டர்நூன்"),
    "evening": rx("evening|eve|shaam|sham|shyam|night|tonight|raat|after (?:work|office|college|school|duty)(?: hours?)?|(?:office|kaam|duty) ke baa?d|maalai\\w*|malaila|saayang?a+la\\w*|sayang?a+la\\w*|saayandh?[ai]ra\\w*|sayandh?[ai]ra\\w*",
                   hindi("शाम|रात|इवनिंग|ईवनिंग") + "|(?:ऑफिस|ऑफ़िस|दफ़्तर|काम) के बाद|மாலை|இரவு|சாயங்கால|சாயந்தி?ர|ஈவ்னிங்|ராத்திரி"),
}
GREETING = rx("(?:good|gud|gd|shubh) ?(?:morning|afternoon|evening|night|prabhat|sandhya)(?: (?:ji|sirji))?|(?:have|hv) an? (?:very )?(?:nice|good|great|lovely|wonderful|pleasant) (?:day|evening|afternoon|morning|night|weekend|week|one)(?: ahead)?",  # "ji" alone is a yes
               "(?:शुभ (?:प्रभात|संध्या)|सुप्रभात|गुड ?(?:मॉर्निंग|मार्निंग|मोर्निंग|इवनिंग|ईवनिंग|आफ्टरनून|नाइट))(?: जी)?|(?:காலை|மாலை|மதிய) வணக்கம்|குட் ?(?:மார்னிங்|ஈவினிங்|நைட்)")
# "Shaniwar Peth" and "Morning Star Apartments" are places.
DAY_IN_A_NAME = re.compile(r"(?<![a-z])(?:\w+(?:vaa?r|waa?r)|\w+day|morning|evening|noon|shyam) (?=(?:peth|pet|bazaa?r|market|road|marg|chowk|street|nagar|star|heights|towers?|apartments?|society|villa|vihar|colony|bha[vw]an|ni[vw]as|kunj|sundar|complex|plaza|residency|enclave|lane|gali)(?![a-z]))", re.I)
NEGATION = rx(r"not|can'?t|cannot|won'?t|will not|unavailable|nah?i?n?|mat|vendam", "नहीं|मत|வேண்டாம்|முடியாது|இல்லை|மாட்டேன்")
OR = rx("or|ya", r"(?<![\u0900-\u0963])या(?![\u0900-\u0963])|அல்லது")
# Hindi has one word for tomorrow and yesterday. The verb tells: "kal main ghar pe nahi tha", "कल मैं माँ को डॉक्टर के पास लेकर गया था".
KAL = re.compile("kal|parso[n]?|कल|परसों")
_WAS = r"(?:(?<![a-z])(?:tha|thi|(?:nah?i?n?|ga?ye|hue|rahe|log|aaye|aye) the|aaya hi nah?i?n?|nah?i?n? (?:aaya|aaye|mila))(?![a-z])|(?:था|थी|थे|नहीं (?:आया|आए|मिला))(?![\u0900-\u0963]))"
THEN_IT_WAS = re.compile(rf"(?! ke liye| के लिए)(?:(?!(?<![a-z])(?:aur|lekin|magar|isliye|kyu?n?ki)(?![a-z])|(?:(?<=na)|(?<=ao)|(?<=do)|(?<=iye)|(?<=jo)) par(?![a-z])|और|लेकिन|मगर|इसलिए|क्योंकि|(?:(?<=ना)|(?<=ओ)|(?<=दो)|(?<=िए)) पर)[^.,;:!?।\n]){{0,120}}?{_WAS}")
IT_WAS_THEN = re.compile(r"(?:(?<![a-z])(?:tha|thi)|था|थी|थे) $")
THE_END = re.compile(r"\s*(?:[.,;:!?।\n]|$)")
NOT_THERE = re.compile(r"(?<!was )(?<!were )(?<![a-z])(?:busy|away|unavailable|out|not (?:at )?(?:home|available|free|there|in))\s+(?:on |all )?$")  # "I am busy on" Wednesday
_IT_WAS = re.compile(r"\s*(?:\S+ ){0,2}?(?:(?:aaya|aaye|aayi|aya|aye|ayi|mila|mili|mile|tha|thi|the|hua|hui|kiya|gaya|gayi|diya|laya|laye|bola|kaha|uthaya)(?![a-z])|(?:आया|आए|आये|आई|मिला|मिली|मिले|था|थी|थे|हुआ|हुई|किया|गया|गई|दिया|लाया|लाए|कहा|उठाया)(?![\u0900-\u0963]))")
ANY_TIME = rx(r"any ?time|any ?day|any other (?:day|time)(?= (?:is |are |will be |would be )?(?:fine|ok|okay|good|works?|suits?|will do|possible))|whenever|asap|as soon as possible|immediately|right away|"
               r"jaldi|kabhi bhi|(?:koi|kis+i) bhi (?:din|time|waqt|samay)|turant|(?:ep+o|ep+a|(?:endha|entha) (?:naal|neram)) ?(?:ve+n(?:um?n?)?a+lum|vendumana+lum)|(?:endha|entha) naal+um",
               "कभी भी|(?:कोई|किसी) भी (?:दिन|समय|टाइम|वक़्त|वक्त)|जल्दी|तुरंत|(?:எப்போது|எப்போ|எப்ப|எந்த நாள்|எந்த நேரம்) ?(?:வேண்டுமானாலும்|வேணும்னாலும்|வேணாலும்|வேண்ணாலும்)|எந்த (?:நாளும்|நேரமும்)|சீக்கிரம்|உடனே")
NO_HURRY = rx(r"(?:no|not (?:in )?a(?:ny)?) (?:hurry|rush)|not (?:urgent|immediately|right away)|jaldi (?:\w+ )?(?:mat|nah?i?n?)|(?:do not|don'?t) (?:\w+ ){1,3}(?:immediately|right away|so soon)", "जल्दी (?:मत|नहीं)|அவசரம் இல்ல")
# "Thursday, same time": the time of the delivery that is booked.
SAME_TIME = rx(r"(?:at |in |around )?(?:the )?same (?:time|timing|slot)|(?:us+i|wahi|wohi) (?:time|samay|waqt|slot)|adh?e (?:neram|time)", "(?:उसी|वही|सेम) (?:समय|टाइम|वक़्त|वक्त)|அதே (?:நேரம்|நேரத்|டைம்)")
NONE_OF_THEM = rx(
    r"(?:none|neither|not (?:any|one)) of (?:these|those|them|the)(?: (?:days?|dates?|times?|slots?|options?|above|two|three|four))?|(?:these|those) (?:days|dates|times|slots) (?:are not|aren'?t|do not|don'?t|will not|won'?t)|"
    r"(?:can'?t|cannot|won'?t|not) (?:\w+ ){0,3}?(?:any|either) of (?:these|those|them|the (?:days|dates|times|slots))|in ?m(?:e|ein) se (?:koi|ek)(?: bhi)?(?: (?:din|time|slot))? nah?i?n?|(?:koi|kis+i) (?:bhi )?(?:din|slot) nah?i?n?|"
    r"in dino(?: (?:me|mein|to|toh|possible|theek|ghar|pe|par))* nah?i?n?|(?:endha|entha) naal+um (?:mudiya\w*|vendam|sari ?(?:illa|vara)\w*)|(?:idh?u|adh?u|edh?u)la (?:edh?uvum|endha naal+um) \w+",
    "इन ?में से (?:कोई|एक)(?: भी)?(?: दिन)? नहीं|(?:कोई|किसी) (?:भी )?दिन नहीं|इन दिनों(?: (?:में|तो|घर|पर|ठीक|संभव))* नहीं|எந்த நாளும் (?:முடியாது|வேண்டாம்|சரி ?(?:இல்ல|வரா)[\u0B80-\u0BFF]*)|இந்த நாட்கள[\u0B80-\u0BFF]* (?:முடியாது|வேண்டாம்|சரி ?(?:இல்ல|வரா)[\u0B80-\u0BFF]*)|"
    "(?:இதுல|இதில்|இவற்றில்) (?:எதுவும்|எந்த நாளும்) (?:முடியாது|வேண்டாம்|சரி ?(?:இல்ல|வரா)[\u0B80-\u0BFF]*|இல்ல[\u0B80-\u0BFF]*)")


# -- the day and the part of the day that they name ------------------------------

def find_day(text: str, refused: set[str] | None = None) -> date | None:
    text = DAY_IN_A_NAME.sub(lambda m: " " * len(m.group()), text)
    for name, words in MONTHS_INDIC.items():
        text = re.sub(words, name, text)
    today, found, rest = dates.today(), [], text

    def take(pattern: re.Pattern, value) -> None:
        nonlocal rest
        for m in pattern.finditer(rest):
            day = value(m) if callable(value) else value
            if day:
                found.append((m.start(), m.end(), day))
        rest = pattern.sub(lambda m: " " * len(m.group()), rest)  # keep positions the same

    def on(day: int, month: int) -> date | None:
        for year in (today.year, today.year + 1):
            try:
                if (d := date(year, month, day)) >= today - timedelta(days=31):
                    return d
            except ValueError:
                return None
        return None

    def day_of_month(m: re.Match) -> date | None:
        number = int(m[1])
        return next((d for d in (today + timedelta(days=n) for n in range(31)) if d.day == number), None)

    month = lambda name: MONTHS.split("|").index(name[:3]) + 1
    take(re.compile(rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)?\s*(?:of\s+)?({MONTHS})[a-z]*"), lambda m: on(int(m[1]), month(m[2])))
    take(re.compile(rf"(?<![a-z])({MONTHS})[a-z]*\s+(\d{{1,2}})(?!\d)"), lambda m: on(int(m[2]), month(m[1])))
    take(re.compile(r"(?<![\d/])(\d{1,2})/(\d{1,2})(?:/\d{2,4})?(?![\d/])"), lambda m: on(int(m[1]), int(m[2])))
    take(re.compile(r"(?<!\d)(\d{1,2})\s*(?:tarikh|tareekh|तारीख|तारीख़|ஆம் தேதி|தேதி|(?:st|nd|rd|th)(?![a-z]))"), day_of_month)
    take(re.compile(r"(?<!\d)(\d{1,2})\s*(?:days?|din|दिन|நாள்|நாட்கள்)"), lambda m: today + timedelta(days=int(m[1])))
    for number, words in ((2, r"(?<![a-z])(?:two|do)|दो|ரெண்டு|இரண்டு"), (3, r"(?<![a-z])(?:three|teen)|तीन|மூணு|மூன்று")):
        take(re.compile(rf"(?:{words})\s+(?:days?(?![a-z])|din(?![a-z])|दिन|நாள்|நாட்கள்)"), today + timedelta(days=number))
    dated = bool(found)
    take(LATER, today + timedelta(days=7))
    for offset, pattern in RELATIVE:
        take(pattern, today + timedelta(days=offset))
    for weekday, pattern in enumerate(WEEKDAYS):
        if dated:
            break  # "Monday 21 Dec" is that Monday; the weekday alone would mean the next one
        take(pattern, today + timedelta(days=(weekday - today.weekday() - 1) % 7 + 1))
    # "kal ghar pe nahi tha" is about yesterday: Hindi uses one word for both.
    found = [f for f in found if not re.match(
        r"\s*(?:[^\s.,;!?।]+\s+){0,4}?(?:nah?i?n?|नहीं|busy|out|band|बाहर|बंद|bahar)\s*(?:tha|thi|the|था|थी|थे|aaya|आया)(?![a-z])", text[f[1]:])
             and not NOT_THERE.search(text[:f[0]]) and not (KAL.fullmatch(text[f[0]:f[1]]) and (THEN_IT_WAS.match(text, f[1]) or IT_WAS_THEN.search(text[:f[0]]) and THE_END.match(text, f[1])))]
    return _pick(found, text, refused, narrower=tuple(SLOT_WORDS.values()))


# "After 2 days", "by 3 people", "before 24 Dec": a number, but no hour.
_NOT_AN_HOUR = (r"(?! ?(?:(?:st|nd|rd|th|days?|din|hours?|hrs?|ghante?|min\w*|weeks?|haft\w*|months?|mahin\w*|times?|baar|attempts?|tries|calls?|people|persons?|orders?|items?|pieces?|pcs|rs|rupees?|"
                rf"(?:{MONTHS})[a-z]*)(?![a-z])|दिन|घंट|मिनट|हफ|महीन|बार|நாள்|நாட்|நிமிஷ|நிமிட|வார|மாச|மாத|மணி நேர))")


def find_slot(text: str, refused: set[str] | None = None) -> str | None:
    text = DAY_IN_A_NAME.sub(lambda m: " " * len(m.group()), GREETING.sub(lambda m: " " * len(m.group()), text))
    found = [(m.start(), m.end(), slot) for slot, rx in SLOT_WORDS.items() for m in rx.finditer(text)]
    if found:
        return _pick(found, text, refused)
    m = re.search(r"(?<!\d)(\d{1,2})(?:[:.]\d\d)?\s*(?:(?:to|-|and|se|till|until)\s*(\d{1,2})(?:[:.]\d\d)?\s*)?(am|pm|a\.m|p\.m|baje|bje|o'?clock|mani(?=k*u?(?![a-z]))|बजे|மணி)", text) \
        or re.search(rf"(?<![a-z])(?:after|before|by|around|at|between|from)\s+(\d{{1,2}})(?![\d/]){_NOT_AN_HOUR}()()", text) or re.search(r"(?<![\d/-])(\d{1,2}) (?:to|se) (\d{1,2})(?![\d/-])()", text)
    if not m or not 1 <= int(m[1]) <= 23:
        return None
    hour, until, half = int(m[1]), int(m[2] or 0), m[3]
    if until == 12 or hour > until > 0:
        half = ""  # "10 to 12 pm", "11 to 2 pm": the time they are there from counts, and that is before noon
    return _part_of_day(_hour(hour, half, bool(re.search(r"after\s+$", text[:m.start(1)]) or re.match(r"\s*(?:ke baad|के बाद|க்கு மேல|க்கு அப்புறம்)", text[m.end():]))))


def _hour(hour: int, half: str, after: bool) -> int:
    """"5 baje" for a delivery is 5 pm, not 5 am, and "after 7" is when they are home from work."""
    is_pm = half.startswith("p") and hour < 12 or not half.startswith("a") and (1 <= hour <= 6 or (after and 7 <= hour <= 8))
    return hour + 12 if is_pm else hour


def _part_of_day(hour: int) -> str:
    return next((slot for slot in dates.SLOTS if hour < dates.SLOT_ENDS[slot]), dates.SLOTS[-1])


def _pick(found: list[tuple[int, int, object]], text: str, refused: set[str] | None = None, narrower: tuple[re.Pattern, ...] = ()) -> object | None:
    """
    The one the customer means, when a message names several.

    Drops any that are negated ("kal nahi, parso"; "not tomorrow"), then takes
    the last, because people correct themselves at the end. With "or" between
    them the first is offered, and the confirmation step settles it.

    `narrower` are words a "no" may be about instead: in "tomorrow morning
    won't work, evening is fine" it is the morning that is refused, not tomorrow.
    What is negated goes into `refused`.
    """
    found = sorted(found, key=lambda f: f[0])
    dropped: set[int] = set()
    in_the_past: set[int] = set()  # "kal nahi aaye" is about yesterday, and refuses nothing
    for neg in NEGATION.finditer(text):
        after = next((i for i, f in enumerate(found) if f[0] >= neg.end()
                      and re.fullmatch(r"\s*(?:on |for |in the |this |available )?", text[neg.end():f[0]])), None)
        before = [i for i, f in enumerate(found) if f[1] <= neg.start()
                  and not re.search(r"[,.;!?।]\s|(?<![a-z])(?:but|lekin|magar)(?![a-z])|लेकिन|मगर|ஆனா", text[f[1]:neg.start()])]
        # "not tomorrow" is English word order; in Hindi, Hinglish and Tamil the "no" comes after.
        if after is not None and neg.group() in {"not", "can't", "cannot", "won't"}:
            dropped.add(after)
        elif before and not (len(found) == 1 and any(
                rx.search(text[found[before[-1]][1]:neg.start()]) for rx in narrower)):
            dropped.add(before[-1])
            if _IT_WAS.match(text, neg.end()):
                in_the_past.add(before[-1])
    kept = [f for i, f in enumerate(found) if i not in dropped]
    if refused is not None:
        refused |= {str(found[i][2]) for i in dropped - in_the_past} - {str(f[2]) for f in kept}
    if not kept:
        return None
    if len(kept) > 1 and OR.search(text[kept[-2][1]:kept[-1][0]]):
        return kept[-2][2]
    return kept[-1][2]


# -- a "no" that is none ---------------------------------------------------------

# "I'm not busy tomorrow", "kal aana bhoolna mat", "why not tomorrow?", "kal nahi aa sakte kya?": there is a "no" in it, and it means the opposite.
NO_PROBLEM = rx(r"no (?:problem|issues?|worries)(?: at all)?|not (?:a|any|an) (?:problem|issue)|(?:koi baat|(?:koi )?(?:dikkat|problem|issue|pareshani|tension|mushkil)) nah?i?n?(?: (?:hai|hogi|hoga))?|"
                 r"(?:prach+an[ae]i?|problem|kashtam) (?:onnum |edh?uvum )?illai?|parava+[iy]*l+ai?",
                 "(?:कोई बात|(?:कोई )?(?:दिक्कत|परेशानी|समस्या|मुश्किल|टेंशन)) नहीं(?: (?:है|होगी|होगा))?|பரவாயில்ல(?:ை)?|(?:பிரச்சனை|பிரச்சினை|கஷ்டம்) ?(?:எதுவும் |ஒன்னும் )?இல்ல(?:ை)?")
NOT_BUSY = rx(r"(?:not|won'?t be|will not be|isn'?t|aren'?t|ain'?t) (?:busy|away|out|unavailable|travell?ing|going (?:anywhere|out))(?! (?:for|of))|no (?:work|plans?|meetings?|office|exams?|class(?:es)?|college)|nothing (?:on|planned|else|to do)|"
               r"(?:koi )?(?:kaam|office|exam|meeting|class|velai?) (?:nah?i?n?(?: hai)?|illai?)|kah(?:i|in|een) nah?i?n? ja\w*(?: (?:raha|rahi|rahe))?(?: (?:hu|hun|hoon|hoo|hai|hain))?|(?:busy|bahar|baahar) nah?i?n?(?: (?:hu|hun|hoon|hoo|hai|hain|rahunga|rahungi|rahenge|jana|jaana))?|busy illai?",
               "(?:कोई )?(?:काम|ऑफिस|मीटिंग|परीक्षा) नहीं(?: है)?|कहीं नहीं जा\\S*(?: (?:रहा|रही|रहे))?(?: (?:हूँ|हूं|हैं))?|(?:எந்த )?வேலை(?:யும்)? ?இல்ல(?:ை)?|(?:व्यस्त|बिज़ी|बिजी|बाहर) नहीं(?: (?:हूँ|हूं|हैं|रहूँगा|रहूंगा|रहूँगी|रहूंगी|रहेंगे|जाना))?|(?:பிஸி|பிசி) ?இல்ல(?:ை)?")
DONT_FORGET = rx(r"(?:do not|don'?t|never) forget(?: to)?|bhoo?l(?:na|iyega|iye|o)? (?:mat|nahi)|(?:mat|na) bhoo?l\w*|maraka+(?:dh|th)ee?nga|marakka+(?:dh|th)ee?nga", "भूल(?:ना|िएगा|िए|ो)? (?:मत|नहीं)|मत भूल(?:ना|िएगा|िए|ो)|மறக்காதீங்க|மறக்காதீர்கள்|மறக்காம(?:ல்)?")
CANT_YOU = re.compile(r"(?<![a-z])not(?= (?:be )?(?:possible|ok|okay|fine|available|feasible|doable|good|work\w*|suit\w*)[^.!?]*\?)|(?<![a-z])why (?:not|can'?t|don'?t)(?: (?:you|it|we|he))?(?![a-z])|(?<![a-z])nah?i?n?(?= (?:\w+ )?(?:sakt[aei]|sakoge|sakenge|hoga|aaoge|aaenge|milega)(?: \w+){0,2} ?(?:kya(?![a-z])|\?))|"
                      r"नहीं(?= (?:\S+ )?(?:सकते|सकता|सकती|सकोगे|सकेंगे|होगा|आओगे|आएँगे|आएंगे|मिलेगा)(?: \S+){0,2} ?(?:क्या|\?))")
# "I won't be home tomorrow, but my wife will": then tomorrow is fine. "Come tomorrow, or else don't come" is no refusal of tomorrow either.
SOMEBODY_IS = rx(r"(?:but|though|par|pr|lekin|magar)(?: (?:my|our|the|a|meri|mera|mere|hamari|hamara|some|ghar (?:pe|par)))* (?:wife|husband|mother|mom|mummy|mum|father|dad|papa|brother|sister|son|daughter|parents|family|roommate|flatmate|"
                  r"neighbou?rs?|guard|watchman|maid|someone|somebody|everyone|others|biwi|pati|bhai|behe?n|didi|maa|koi (?:aur|na koi))(?! (?:\w+ )?(?:nah?i?n?|not|won'?t|isn'?t|can'?t))",
                  "(?:लेकिन|मगर|पर)(?: (?:मेरी|मेरा|मेरे|हमारी|घर|पर|में))* (?:पत्नी|पति|माँ|मां|मम्मी|पापा|भाई|बहन|बेटा|बेटी|परिवार|पड़ोसी|गार्ड|कोई)(?! (?:\\S+ )?नहीं)|(?:ஆனா|ஆனால்)(?: (?:என்|எங்க|வீட்ல|வீட்டில்))* (?:மனைவி|கணவர்|அம்மா|அப்பா|அண்ணன்|தம்பி|அக்கா|தங்கச்சி|பையன்|பொண்ணு)")
OR_ELSE = rx(r"(?:warna|varna|otherwise|or else)(?: \w+){0,4}", "(?:वरना|नहीं तो)(?! (?:परसों|कल))(?: \\S+){0,4}")


def plainly(text: str) -> str:
    """The message without what sounds like a "no" and is none, and with "before 5" as the part of the day that it means."""
    text = DONT_FORGET.sub(" please ", NO_PROBLEM.sub(" yes ", text))
    if re.search("[@#]", _mark(text)):
        text = OR_ELSE.sub(" ", text)
        if other := SOMEBODY_IS.search(text):
            text = NEGATION.sub(" ", text[:other.start()]) + text[other.start():]
        text = CANT_YOU.sub(" can ", NOT_BUSY.sub(" free ", text))
    return _plain_hours(text)


# -- days and times that do not suit ---------------------------------------------

# "I can't make it tomorrow", "don't come on Monday", "Wednesday doesn't suit": the day they name is the one that does NOT suit.
# In these patterns "@" is a day and "#" a part of the day: _mark() writes them so.
_TIMES = r"(?:(?:on|for|in|the|this|by|at|early|late|coming|next) )*[@#]~*(?:ம்|யும்)?(?: (?:or |and |nor |aur |ya |और |या |ko |in the |the |on )*[@#]~*(?:ம்|யும்)?){0,3}"
_TAMIL = r"[\u0B80-\u0BFF]*"  # the endings that Tamil adds to a word


def _mark(text: str) -> str:
    """The text with "@~~~" for each day and "#~~~" for each part of the day. No other character moves."""
    text = DAY_IN_A_NAME.sub(lambda m: "." * len(m.group()), GREETING.sub(lambda m: " " * len(m.group()), re.sub("[@#~]", " ", text)))
    text = re.sub(rf"(?<!\d)\d{{1,2}}(?:(?:st|nd|rd|th)(?: (?:of )?(?:{MONTHS})[a-z]*)?| (?:{MONTHS})[a-z]*)(?![a-z])", lambda m: "@" + "~" * (len(m.group()) - 1), text)
    for sign, patterns in (("@", (*(pattern for _, pattern in RELATIVE), *WEEKDAYS)), ("#", SLOT_WORDS.values())):
        for pattern in patterns:
            text = pattern.sub(lambda m, sign=sign: sign + "~" * (len(m.group()) - 1), text)
    return text


_THE_PARCEL = r"(?:it|this|that|you|him|them|anyone|anybody|someone|(?:the |my |a |any )?(?:parcel|delivery|order|package|time))"
REFUSES = re.compile(
    rf"(?<!why )(?<!is it )(?<!can you )(?<!could you )(?<![a-z])(?:can'?t|cannot|can not|won'?t|will not|do not|don'?t|couldn'?t|not)(?: (?:really|even|going to|gonna))?"
    rf"(?: (?:be able to|able to|want(?: {_THE_PARCEL})? to|possible|convenient))?(?: (?:be(?! late)|make|do|manage|take|get|receive|accept|collect|meet|come|deliver|send|bring|visit|attempt|try|want|need|have)(?: {_THE_PARCEL})?"
    rf"(?: (?:here|over|by|again|around|to (?:my|the) (?:house|home|place)))*)? {_TIMES}(?!\s*\?)|"
    rf"{_TIMES}(?: (?:i|we|it|that|this|also|too|for me|for us|unfortunately))?(?: (?:am|are|is))?(?: (?:isn'?t|not|doesn'?t|does not|don'?t|won'?t|will not|wouldn'?t|would not|can'?t|cannot))(?: (?:be|really|going to|gonna|even|quite|so|very|a|able to))*"
    r" (?:possible|work(?:ing)?|suit(?:able)?|good|ok|okay|convenient|fine|happen|great|feasible|make it|do it|manage|take it|receive it|have time)(?![a-z])(?: (?:day|time))?(?: (?:for|with) (?:me|us))?(?!\s*\?)|"
    rf"(?<![a-z])(?:skip|avoid|leave out|rule out|forget(?: about)?|no (?:point|use)(?: in)? (?:coming|sending|trying|delivering)|(?:do not|don'?t) bother(?: (?:to|coming|come|sending|send|trying|try|delivering|deliver|him|it|anyone))*) {_TIMES}|(?<![a-z])leave {_TIMES} out(?![a-z])|"
    rf"{_TIMES}(?: (?:is|are|will be|would be|looks|seems))+(?: (?:a|a bit|a little|really|very|quite|too|so|just|completely|totally|both|all))* (?:out(?= (?:for|of the)(?! delivery)|\W*$|[,.])|bad|terrible|awful|difficult|tough|hard|tricky|impossible|problem|hectic|packed|no good|inconvenient|out of the question)(?![a-z])"
    rf"(?: (?:for|with) (?:me|us))?(?:,? (?:and )?(?:so (?:is|are)|same (?:for|with)) {_TIMES})?|"
    rf"{_TIMES}\? ?(?:no way|no chance|never|impossible|nope|no|nah?i?n?|नहीं|முடியாது|வேண்டாம்)(?![a-z])|"
    rf"{_TIMES}(?: (?:ka din|ka|ko|ke liye|to|toh|thoda|thodi|bahut|me|mein|dono|din|wala))* (?:re?hne d\w+|(?<=din )ch+od d\w+|(?:mushkil|dikkat|problem|impossible)(?: (?:hai|h|hoga|hogi|rahega|rahegi))*)(?![a-z])|"
    rf"{_TIMES}(?: (?:को|का|का दिन|तो|थोड़ा|बहुत|में|दोनों|दिन))* (?:रहने (?:दो|दीजिए|दें)|(?:मुश्किल|दिक्कत|परेशानी|असंभव)(?: (?:है|होगा|होगी|रहेगा|रहेगी))*)(?![\u0900-\u0963])|"
    # "kal mat aana", "shaam ko nahi", but not "kal nahi aaye the" (they did not come yesterday)
    rf"{_TIMES}(?: (?:ko|me|mein|mai|tak|bhi|to|toh|hi|main|hum|mujhe|dono|din|bilkul|ghar (?:pe|par|me|mein)))* (?:mat|nah?i?n?|nhi)(?![a-z])(?! (?:\w+ )?(?:aaya|aaye|aayi|mila|mili|tha|thi|the|hua|hui|kiya|gaya|diya|bola|kaha)(?![a-z]))"
    r"(?: (?:aana|aao|aaiye|aaiyega|bhej\w*|lana|laana|lao|chahiye|ho ?pa\w+|ho ?sak\w+|hoga|ho|chaleg\w*|milung\w|milenge|rahung\w|rahenge|paung\w|payenge|theek|thik|sahi|possible|karna|karo|hai|h|hu|hoon)(?![a-z]))*|"
    rf"{_TIMES}(?: (?:को|में|तक|भी|तो|ही|मैं|हम|मुझे|दोनों|दिन|बिल्कुल|घर पर|घर में))* (?:मत|नहीं|न|ना)(?![\u0900-\u0963])(?! (?:\S+ )?(?:आया|आए|आई|मिला|मिली|था|थी|थे|हुआ|हुई|किया|गया|दिया|कहा)(?![\u0900-\u0963]))"
    r"(?: (?:आना|आओ|आइए|आइएगा|आएँ|आएं|भेज[\u0900-\u0963]*|लाना|लाओ|लाइए|चाहिए|हो|पाएगा|पाएगी|सकता|सकेगा|होगा|चलेगा|मिलूँगा|मिलूंगा|मिलूँगी|मिलूंगी|मिलेंगे|रहूँगा|रहूंगा|रहूँगी|रहूंगी|रहेंगे|पाऊँगा|पाऊंगा|ठीक|सही|हूँ|हूं|है|हैं|करना|करो)(?![\u0900-\u0963]))*|"
    rf"{_TIMES}[\u0B80-\u0BFF]*(?: (?:எனக்கு|எங்களுக்கு|நான்|நாங்க|நாங்கள்|வீட்ல|வீட்டில்|வீட்டுல|வந்தா|வந்தால்|யாரும்|மட்டும்|நேரம்|ஊர்ல|ஊரில்|ரெண்டு நாளும்|இரண்டு நாளும்)){{0,3}}(?: (?:வர|கொண்டு வர|அனுப்ப|எடுக்க|வாங்க|இருக்க))? ?"
    r"(?:வேண்டாம்|வேணாம்|முடியாது|வராதீங்க|வராதீர்கள்|கொண்டு வராதீங்க|அனுப்பாதீங்க|அனுப்பாதீர்கள்|மாட்டேன்|மாட்டோம்|மாட்டாங்க|மாட்டார்கள்|இல்ல|இல்லை|வசதிப்படாது|சரிப்படாது|சரி ?வராது|சரிவராது|ஒத்து ?வராது|கஷ்டம்)(?![\u0B80-\u0BFF])|"
    rf"{_TIMES}(?: (?:enakku|enaku|engalukku|naan|naanga|veetla|veetula|oorla|oorula|vandh?a|vantha|neram|yaarum|yarum|mattum)){{0,3}}(?: (?:vara|anuppa|kondu vara|edukka|vaanga|iruk+a))? (?:vendam|venda|venam|mudiya(?:th|dh)u|vara+dh?ee?nga|varathinga|anuppa+dh?ee?nga|illai?|(?:iruk+a ?)?maa?t+(?:en|om|a+nga)|kashtam|sari ?vara(?:th|dh)u|set aa?ga(?:th|dh)u)(?![a-z])")
# "I'm out tomorrow": not tomorrow, unless they add when they are back.
_BE = r"(?:'ll be| will be|'m| am|'re| are|'s| is)"
_FAMILY_IS = r"(?:my|our)(?: whole| entire)? (?:family|wife|husband|mother|father|mom|dad|brother|sister|son|daughter|parents|roommate|flatmate|maid)"
_US = rf"(?:i|we|he|she|they|everyone|everybody|{_FAMILY_IS}|(?:both|all) of us)"
_ELSEWHERE = (r"(?:working(?! from home)|travell?ing|flying|leaving|driving|shifting|attending|visiting|going(?! to (?:be|stay|need|want|have))|off to|heading|on (?:duty|a (?:trip|flight|train))|stuck|busy|away|out(?! for delivery)|"
              r"(?:at|in)(?= \w)(?! (?:home|the house|(?:my|our)(?: (?:new|own|old|other))? (?:house|home|place|flat|room|address)|town|the (?:morning|afternoon|evening))))")
# "church me rahenge", "दुकान पर रहूँगा", "சர்ச்ல இருப்போம்". Whoever is "chhutti pe" (on leave) is at home.
_SOMEWHERE = (r"(?<![a-z'-])(?:(?!(?:ghar|yaha|yahan|yahin|idhar|building|society|colony|shehar|shahar|city|town|time|chh?utt?i|leave|holiday|wfh)(?![a-z]))[a-z'-]+|\w+ ke ghar) (?:me|mein|mai|pe|par)(?: hi)? "
              r"(?:hu|hun|hoon|hain|rahunga|rahungi|rahenge|hunga|hungi|honge)(?![a-z])|"
              r"(?<![\u0900-\u0963])(?:(?!(?:घर|यहाँ|यहां|इधर|बिल्डिंग|सोसाइटी|सोसायटी|कॉलोनी|शहर|छुट्टी|टाइम|समय) )[\u0900-\u0963]+|\S+ के घर) (?:में|पर|पे)(?: ही)? (?:हूँ|हूं|हैं|रहूँगा|रहूंगा|रहूँगी|रहूंगी|रहेंगे|होंगे)(?![\u0900-\u0963])|"
              r"(?<![\u0B80-\u0BFF])(?!வீட்|இங்க|ஊர்|லீவ்)[\u0B80-\u0BFF]+(?:ல|ல்)(?: தான்)? (?:இருப்பேன்|இருப்போம்|இருக்கேன்|இருக்கோம்|இருக்கிறேன்)")
_NOT_THERE = r"(?!.*(?:(?<![a-z])(?:there|wahan?|vahan?|udhar)(?![a-z])|वहाँ|वहां|उधर|அங்க))"
# The same without a day: "we'll be at church", "ghar pe koi nahi milega".
AWAY_THEN = re.compile(
    rf"(?<![a-z]){_US}{_BE}(?: (?:also|all|both|probably))* {_ELSEWHERE}(?: [\w'-]+){{0,4}}|(?<![a-z])(?:nobody|no one|noone|none of us)(?:'s| is|'ll be| will be| will| can)(?: \w+){{0,3}}|"
    rf"(?:(?<!\S)(?:hum|main|mai|sab|log|हम|मैं|सब|लोग|நாங்க|நான்|நாங்கள்) ){{0,3}}(?:{_SOMEWHERE})|"
    r"(?<![a-z])(?:ghar (?:pe|par|me|mein) )?koi (?:bhi )?(?:na+h[ie]+n?|nhi) (?:hoga|hogi|honge|milega|milegi|milenge|rahega|rahegi|rahenge)(?![a-z])|"
    rf"(?:घर (?:पर|में|पे) )?कोई (?:भी )?नहीं (?:होगा|होगी|होंगे|मिलेगा|मिलेगी|मिलेंगे|रहेगा|रहेगी|रहेंगे)|(?:வீட்ல|வீட்டில்|வீட்டுல) யாரும் (?:இருக்க மாட்|இல்ல){_TAMIL}")
# "Tomorrow is Christmas, we'll be at church". But "tomorrow please, I'm in a meeting" is a wish, so `_away_that_day` looks at what is said of the day.
_ADDRESS = rx("addres+|pat[ae]|location", "पत[ाे]|एड्रेस|லொகேஷன்|முகவரி|அட்ரஸ|விலாச")
DAY_THEN_AWAY = re.compile(rf"@~*(?! ?#)(?P<said>(?: [^\s.,;:!?।@#]+){{1,4}}) ?[.,;!।] ?(?:{AWAY_THEN.pattern})")
AWAY = re.compile(rf"(?<![a-z]){_US}{_BE}(?: (?:also|still|again|both|all|actually|probably))* {_ELSEWHERE}(?: [\w'-]+){{0,4}}? {_TIMES}(?!.*(?<![a-z])there(?![a-z]))|"
                  rf"{_TIMES}(?: [^\s.,;:!?।@#]+){{0,3}}? (?:{_SOMEWHERE}){_NOT_THERE}|"
                  rf"{_TIMES},? {_US}{_BE}(?: (?:also|still|again|both|all|actually|probably))* {_ELSEWHERE}(?: [\w'-]+){{0,4}}?(?= ?(?:[.,;!?\n]|$|(?:so|but|and|then)(?![a-z])))(?!.*(?<![a-z])there(?![a-z]))|"
                  rf"(?<![a-z])(?:nobody|no one|noone|none of us)(?:'s| is|'ll be| will be| will| would be| can| could)(?: \w+){{0,3}}? {_TIMES}|{_TIMES},? (?:nobody|no one|noone|none of us)(?:'s| is|'ll be| will be| will| would be| can| could)(?: \w+){{0,3}}|"
                  rf"(?<![a-z])(?:house|home|flat|gate|shop|office|door)(?: is| will be| stays| remains)+ (?:locked|closed|shut|empty) {_TIMES}|{_TIMES},? (?:(?:the|my|our) )?(?:house|home|flat|gate|shop|office|door)(?: is| will be| stays| remains)+ (?:locked|closed|shut|empty)|"
                  rf"{_TIMES}(?: (?:ko|to|toh|main|mai|hum|log|dono|din|pura|poora|sara|bhi|hi|pure|poore|tak|sheh?a?r se|ghar se|town se))* (?:busy|bahar|baahar|travel\w*)(?: (?:hu|hun|hoon|hoo|hai|hain|rahunga|rahungi|rahenge|rahna|jana|jaana|jaunga|jaungi|ja raha|ja rahi|ja rahe|kar raha|kar rahi|kar rahe))+(?![a-z])|"
                  rf"{_TIMES}(?: (?!nah?i?n?(?![a-z])|mat(?![a-z])|le(?![a-z]))\w+){{0,4}}? (?:ja|nikal) (?:raha|rahi|rahe) (?:hu|hun|hoon|hoo|hai|hain)(?![a-z])|"
                  rf"{_TIMES}(?: (?:ko|to|toh|ghar|gate|dukaan|dukan|office|pe|par|me|mein|mera|hamara|pura|din))* (?:band|bandh|taa?la|locked?)(?: laga)? (?:hai|hoga|hogi|rahega|rahegi|rahenge)(?![a-z])|"
                  rf"{_TIMES}(?: (?:को|तो|मैं|हम|लोग|दोनों|दिन|पूरा|सारा|पूरे|भी|ही|तक|शहर से|घर से))* (?:बाहर|व्यस्त|बिज़ी|बिजी)(?: (?:हूँ|हूं|हैं|है|रहूँगा|रहूंगा|रहूँगी|रहूंगी|रहेंगे|जाना|जा रहा|जा रही|जा रहे))+(?![\u0900-\u0963])|"
                  rf"{_TIMES}(?: (?!नहीं|मत|ले )[^\s.,!?।]+){{0,4}}? (?:जा|निकल) (?:रहा|रही|रहे) (?:हूँ|हूं|हैं|है)(?![\u0900-\u0963])|"
                  rf"{_TIMES}(?: (?:को|तो|घर|गेट|दुकान|ऑफिस|पर|में|मेरा|हमारा|दिन))* (?:बंद|ताला|लॉक)(?: लगा)? (?:है|होगा|होगी|रहेगा|रहेगी|रहेंगे)(?![\u0900-\u0963])|"
                  rf"{_TIMES}{_TAMIL}(?: [^\s.,!?]+){{0,3}}? (?:போறேன்|போறோம்|போகிறேன்|போகிறோம்|போவேன்|போவோம்|போகணும்|கிளம்புறேன்|கிளம்புறோம்)|{_TIMES}(?: \w+){{0,3}}? (?:poren|porom|pogiren|pogirom|poven|poganum|kelamburen|kelamburom)(?![a-z])|"
                  rf"(?<!was )(?<!were )(?<![a-z])(?:busy|away|unavailable|out(?: of (?:town|station|city))?|(?:not|won'?t be|can'?t be) (?:at )?(?:home|available|free|there|in|around|in town))(?: (?:all|the whole))? {_TIMES}")
# "I have an exam tomorrow", "kal office hai", "I'll let you know tomorrow", if they say nothing else.
_BUSY_WITH = r"(?:work|office|duty|shift|exams?|tests?|papers?|meetings?|class(?:es)?|college|school|function|wedding|shaa?di|marriage|appointments?|interviews?|flight|train|trip|surgery|operation|poo?ja|party|kaam|pariksha)"
NOT_THEN = re.compile(
    rf"(?<![a-z])(?:i|we)(?:'ve| have)?(?: got)?(?: to (?:go to|attend|be at))?(?: (?:an?|my|some|the|lots of|a lot of))?(?: [\w']+)? {_BUSY_WITH}(?: to (?:do|attend))?(?: all day)? {_TIMES}|"
    rf"{_TIMES},?(?: (?:i|we)(?:'ve| have|'m| am|'re| are)?(?: got)?| is| there is| there's)(?: (?:an?|my|some|the))?(?: \w+)? {_BUSY_WITH}(?![a-z])|"
    rf"(?<![a-z])(?:i|we)(?:'m| am|'re| are)(?: \w+)? (?:working|travell?ing|flying|leaving|going \w+|in (?:the )?office|at (?:the )?(?:work|office)|on duty)(?: (?:for|to) \w+)? {_TIMES}|"
    rf"(?<![a-z])(?:(?:i|we)(?:'ll| will| shall)|will|let me|(?:i|we) can only)(?: (?:just|only|surely))? (?:let (?:you|u) know|(?:tell|inform|update|message|text)(?: (?:you|u))?|confirm|get back|check|decide|think)(?: (?:it|you|u|this|to you|about it|and tell you|and let you know))* {_TIMES}|"
    rf"{_TIMES}(?: (?:ko|to|toh|hi|bhi))?(?: (?:mera|meri|mere|hamara|hamari|mujhe|main|mai|enakku|enaku|engalukku|naan))?(?: \w+){{0,3}}? (?:{_BUSY_WITH}|velai?|kalyanam)(?: (?:hai|h|hain|jana|jaana|jaunga|jaungi|mein|me|pe|rahunga|rahungi|hoon|hu|hun|mera|meri|mere|irukku|iruku|poganum))+(?![a-z])|"
    rf"{_TIMES}(?: (?:ko|tak|to|main|mai|hum|soch ?ke|naan))* (?:bata(?:ta|ti|te) (?:hu|hun|hoon|hai|hain|h)|bata(?:u|un|oo|oon)g[ai]|batayenge|bata (?:dunga|dungi|denge|du)|bolunga|bolungi|solre(?:n|m|en)|sol+ur[ae]n|sol+uven|sol+rom)(?![a-z])|"
    rf"{_TIMES}(?: (?:को|तो|ही|भी|तक))?(?: (?:मेरा|मेरी|मेरे|हमारा|हमारी|मुझे|मैं|हम))?(?: [^\s@#]+){{0,3}}? (?:(?:परीक्षा|एग्जाम|एग्ज़ाम|पेपर|ऑफिस|ऑफ़िस|दफ़्तर|मीटिंग|शादी|काम|ड्यूटी|क्लास|इंटरव्यू|फ्लाइट|फ़्लाइट|ट्रेन)(?: (?:है|हैं|में|पर|जाना|रहूँगा|रहूंगा|रहूँगी|रहूंगी|हूँ|हूं))+|बता(?:ता|ती|ते) (?:हूँ|हूं|हैं)|बता(?:ऊँ|ऊं)ग[ाी]|बता(?:एँ|एं)गे|बता (?:दूँ|दूं|दें)ग[ाीे])|"
    rf"{_TIMES}[\u0B80-\u0BFF]*(?: (?:எனக்கு|எங்களுக்கு|நான்|என்|எங்க))?(?: [^\s@#]+){{0,3}}? (?:(?:வேலை|ஆபீஸ்|ஆபிஸ்|மீட்டிங்|பரீட்சை|எக்ஸாம்|கல்யாணம்|டியூட்டி)[\u0B80-\u0BFF]*(?: (?:இருக்கு|இருக்குது|இருக்கிறது|போகணும்))*|சொல்(?:றேன்|றோம்|கிறேன்|லுறேன்|லறேன்|லுவேன்|வேன்))")
# "Any day but tomorrow", "after Wednesday", "guruvaar se pehle": the day they name is the edge of what suits them, and not the day they want.
_A_DAY = r"(?:(?:the|this|coming|next) )*@~*"
EDGES = {
    "except": re.compile(
        rf"(?<![a-z])(?:except|excluding|other than|apart from|aside from|besides|instead of|rather than|si[wv]a+y?e?)(?: for)? {_TIMES}(?: ke(?![a-z]))?|"
        rf"(?<![a-z])(?:any|every|all) ?(?:days?|time|thing|slot) but {_TIMES}(?! (?:is|would be|will be|works?|suits?) (?:\w+ )?(?:best|better|ideal|perfect|prefer\w*))|"
        rf"{_TIMES} (?:ki jagah?|ke bajaye?|ke badle)(?![a-z])|{_TIMES} (?:की जगह|के बजाय|के बदले)(?![\u0900-\u0963])|"
        rf"{_TIMES}(?: (?:ko|ke))? (?:ala+[wv]a+|si[wv]a+y?e?|ch+o[dr]h? ?(?:ke|kar|kr)(?! ja))(?![a-z])|"
        rf"{_TIMES}(?: (?:को|के))? (?:अलावा|अलावे|सिवाय?|छोड़ ?(?:कर|के)(?! जा))(?![\u0900-\u0963])|(?:सिवाय|सिवा) {_TIMES}(?: के(?![\u0900-\u0963]))?|"
        rf"{_TIMES}{_TAMIL} ?தவிர{_TAMIL}|{_TIMES}[a-z]* t?h?avir\w*"),
    "after": re.compile(
        rf"(?<![a-z])(?:after|once|when) {_A_DAY} (?:is |has )?(?:over|done|past|passed|gone)(?![a-z])|(?<![a-z])after {_A_DAY}(?! ?[@#])|@~*(?: ke| k) baa?dh?(?![a-z])(?! m)|@~* ?के बाद(?! मे)|@~*{_TAMIL} ?(?:அப்புறம்|அப்பறம்|பிறகு|பின்(?:னர்|பு|னாடி)?)(?![\u0B80-\u0BFF])|@~*[a-z]*(?: ku)? (?:ap+[ua]?r[ao]m|piragu)(?![a-z])"),
    "until": re.compile(
        rf"(?<![a-z])(?:busy|away|out(?: of (?:town|station|the city))?|travell?ing|unavailable|(?:not|won'?t be) (?:at )?(?:home|available|free|here|there|around|in town)|(?:nobody|no one)(?:'s| is| will be)? (?:at )?(?:home|here|there))(?: (?:in \w+|at \w+))?"
        rf" (?:till|until|untill|til|up ?to) {_TIMES}"),
    "before": re.compile(
        rf"(?<![a-z])before {_A_DAY}(?! ?[@#])|@~* se p(?:eh|ah|eha|he|h)le?y?(?![a-z])|@~* ?से पहले|@~*{_TAMIL} ?முன்(?:னாடி|பு|னர்|னால்|னாலே)?(?![\u0B80-\u0BFF])|@~*[a-z]*(?: ku)? (?:mun+a+di|munbu)(?![a-z])"),
}
_SO_FAR = r"[.,;:!?।\n]|(?<![a-z])(?:but|and|so|then|lekin|magar|aur)(?![a-z])|लेकिन|मगर|और|ஆனா"
# "Don't come before Monday", "no day but Monday", "I'm away after Monday": then it is what lies inside the edge that does not suit.
_NOT_INSIDE = rx(rf"no|not|never|nothing|none|nobody|cannot|(?:do|does|is|are|ca|wo|could|would)n'?t|nah?i?n?|mat|vendam|venam|mudiya\w*|illa\w*|busy|away|out|unavailable|closed|leaving|travell?ing|bahar|baahar|{_BUSY_WITH}",
                  "नहीं|मत|बाहर|व्यस्त|बिज़ी|வேண்டாம்|வேணாம்|முடியாது|இல்ல|மாட்டே|வராதீ|வெளியூர்|பிஸி")
_DID = re.compile(r"(?<![a-z])(?:did|has|have|had|was|were) $")
# What people write beside that without adding anything to it.
_AND_SO = set("actually sorry but oh because as since so no hey lekin par magar kyunki cant cannot wont not able be possible will लेकिन क्योंकि सॉरी पर ஆனா சாரி".split())


def _named(text: str, marked: str, start: int, end: int) -> set[str]:
    """The days and times that are named between these two places, as `Understanding.refused` holds them."""
    days, slots = set(), set()
    for m in re.finditer("[@#]~*", marked[start:end]):
        word = text[start + m.start():start + m.end()]
        day, slot = find_day(word) if m.group()[0] == "@" else None, find_slot(word)
        if day == dates.today() + timedelta(days=7):
            day = dates.today()  # "not on Monday", said on a Monday
        if day:
            days.add(f"{day} {slot}" if slot else str(day))  # "tonight" is both
        elif slot:
            slots.add(slot)
    return {f"{day} {slot}" for day in days for slot in slots if " " not in day} or days or slots


def _without_edges(text: str, marked: str) -> tuple[str, str, set[str], str]:
    """The message without "any day but tomorrow", "after Wednesday" and "before Monday", what that rules out, and what we have to ask for."""
    unsuitable, ask, week = set(), "", {str(dates.today() + timedelta(days=n)) for n in range(8)}
    for edge, pattern in EDGES.items():
        for m in pattern.finditer(marked):
            start, end = m.span()
            if not (named := _named(text, marked, start, end)):
                continue
            if edge == "until":  # back on that day, or after it if they say "till Tuesday night"
                last = max(named)[:10]
                unsuitable |= {day for day in week if day < last or (day == last and max(named).endswith("evening"))} | {what for what in named if " " in what}
                if max(named).endswith("evening"):
                    ask = "day"
                elif "@" in m.group():
                    end = start + m.group().rindex("@")  # "nobody is home until Wednesday": then Wednesday it is
                text, marked = (t[:start] + " " * (end - start) + t[end:] for t in (text, marked))
                continue
            inside = {day for day in week if (day not in named if edge == "except" else day > max(named) if edge == "after" else day < min(named))}
            if _NOT_INSIDE.search(re.split(_SO_FAR, marked[:start])[-1] + " / " + re.split(_SO_FAR, marked[end:])[0]):
                unsuitable |= inside if named <= week else set()
                continue  # and the day they name stays in the message: that one suits them
            unsuitable |= named if edge == "except" else week - inside
            ask = "day" if "@" in m.group() or ask == "day" else "slot"
            text, marked = (t[:start] + " " * (end - start) + t[end:] for t in (text, marked))
    return text, marked, unsuitable, ask


def without_refused(text: str) -> tuple[str, str, set[str]]:
    """
    The message without the days and times that do not suit them. If that leaves none, also what we have to ask for:
    "day" or "slot". And all that they refused. In "don't come tomorrow morning" it is the morning that does not suit, so tomorrow stays.
    """
    marked = _mark(text)
    if not re.search("[@#]", marked) or SOMEBODY_IS.search(text):
        return text, "", set()
    left = NOT_THEN.sub(" ", marked)
    left = re.sub(r"(?<![a-z])(?:can'?t|cannot|won'?t|will not|not)(?: be)?(?: at)? (?:home|there|available|around|in|free)(?![a-z])", " ", AWAY_THEN.sub(" ", left) if left != marked else left)
    if NOT_THEN.search(marked) and not re.search("[@#]", left) and not set(WORDS.findall(left.replace("'", ""))) - PLAIN - HELLO - _AND_SO:
        return "", "day", {what for m in NOT_THEN.finditer(marked) if not SAYS_LATER.search(m.group()) for what in _named(text, marked, *m.span())}
    text, marked, unsuitable, ask = _without_edges(text, marked)
    refused = [*REFUSES.finditer(marked), *(away := [*AWAY.finditer(marked), *_away_that_day(marked)])]
    refused_at = {}
    for m in refused:
        before = text[max(0, m.start() - 6):m.start()]
        if not _DID.search(before):  # "I did not get it today" is no refusal
            unsuitable |= (named := _named(text, marked, *m.span()))
            refused_at |= {} if re.search(r"(?<![a-z])(?:if|agar) $", before) else dict.fromkeys(named, m.start())
    for m in re.finditer("@~*", marked) if refused_at else ():
        if any(m.start() < refused_at.get(day, 0) for day in _named(text, marked, *m.span())):
            text = text[:m.start()] + " " * len(m.group()) + text[m.end():]  # "kal late aaunga, kal mat bhejo": no wish for "kal"
    for m in refused:
        part_of_day, kept = "#" in m.group(), [" "] * len(m.group())
        if part_of_day:
            for day in re.finditer("@~*", m.group()):
                kept[day.start():day.end()] = text[m.start() + day.start():m.start() + day.end()]
        without = text[:m.start()] + "".join(kept) + text[m.end():]
        if part_of_day or m not in away or not find_slot(without):
            text = without
    if not (refused or ask) or find_day(text) or find_slot(text):
        return text, "", unsuitable
    return text, "day" if ask == "day" or any("@" in m.group() for m in refused) else "slot", unsuitable


def _away_that_day(marked: str) -> list[re.Match]:
    """
    "Tomorrow is Christmas, we'll be at church": the day in one part of the message, and that they are away in the next.
    What only says that the day suits, or speaks of the delivery or its address, makes it a wish.
    """
    return [m for m in DAY_THEN_AWAY.finditer(marked)
            if set(WORDS.findall(m["said"].replace("'", ""))) - PLAIN - HELLO and not any(wish.search(m["said"]) for wish in (ABOUT_DELIVERY, FINE, _ADDRESS))]


# -- hours: "before 5", "5 baje ke baad mat aana", "at work till 5" --------------

# The hour they name is where their time starts or ends, and not when they want us.
HOUR = re.compile(rf"(?<![\w/:.,-])(\d{{1,2}})(?:[:.][0-5]\d)?(?![\d/]){_NOT_AN_HOUR}(?: ?(am|pm|a\.m\.?|p\.m\.?|o'?clock|noon|baje|bje|बजे|mani|மணி))?|(?<![a-z])noon(?![a-z])")
_AT = r"(?:%+|#~*)"  # an hour, or a part of the day
EDGE_OF_DAY = re.compile(
    rf"(?P<before>(?<![a-z])(?:before|earlier than|latest by|(?:no|not) later than) (?:the )?{_AT}|(?<![a-z])by (?:the )?%+|"
    rf"{_AT}(?: se| ke| k)? p(?:eh|ah|eha|he|h)le?y?(?![a-z])|{_AT} ?(?:से |के )?पहले|{_AT}{_TAMIL} ?முன்(?:னாடி|பு|னர்|னால்|னாலே)?(?![\u0B80-\u0BFF])|"
    rf"%+{_TAMIL}க்குள்{_TAMIL}|{_AT}[a-z]*(?: ku)? (?:mun+a+di|munbu)(?![a-z])|%+[a-z]*kul+a?(?![a-z]))|"
    rf"(?P<after>(?<![a-z])(?:after|post|past) %+|%+(?: ke| k)? baa?dh?(?![a-z])(?! me(?:in)?(?![a-z]))|%+ ?(?:के )?बाद(?! मे)|"
    rf"%+{_TAMIL} ?(?:மேல{_TAMIL}|அப்புறம்|அப்பறம்|பிறகு)|%+[a-z]*(?: ku)? (?:mela?|ap+[ua]?r[ao]m|piragu)(?![a-z]))|"
    rf"(?P<till>(?<![a-z])(?:till?|until+|up ?to) %+|%+ ta?k(?![a-z])|%+ ?तक|%+{_TAMIL} ?வரை{_TAMIL}|%+[a-z]*(?: ku)? varai\w*)")
_AT_WORK = rf"(?:busy|unavailable|away|out|leaving|travell?ing|sleeping|asleep|closed|locked|bahar|baahar|(?:(?:at|in|have|got)(?: an?| the| my)? )?(?:\w+ )?{_BUSY_WITH})"
_AT_WORK_INDIC = "बाहर|व्यस्त|बिज़ी|ऑफिस|ऑफ़िस|दफ़्तर|काम|ड्यूटी|வெளிய|வெளியூர்|பிஸி|ஆபீஸ்|ஆபிஸ்|வேலை"
# "Till 5": is that when we should come, or when they come home? "5 baje tak aa jana", "5 baje tak aa jaunga".
_UNTIL_THEN = re.compile(r"(?<![a-z\u0900-\u0963\u0B80-\u0BFF])(?:(?:only|sirf|home|free|available|here|there|around|ghar|veetla|veetu?la|irup+\w*|iruk+\w*|come|deliver\w*|send|bring|reach|drop|aa|aana|aao|aaye|aaiye|bh[ei]j\w*|"
                         r"de|dena|la|lao|laana|pah?u?n?ch\w*|vaanga|va|anup+\w*|kudu\w*)(?![a-z])|सिर्फ|घर|आ|भेज|दे|ला|पहुँच|पहुंच|வீட்ல|வீட்டில்|வீட்டுல|வா|அனுப்ப|குடு|கொடு)")
_FROM_THEN = re.compile(r"(?<![a-z\u0900-\u0963\u0B80-\u0BFF])(?:(?:aa|laut|lout|wapas|vaapas|pah?u?n?ch|free ho)\w*(?: (?:aa|ja|ho)\w*)?(?<=[uo])n?g[ai](?![a-z])|var(?:u?v)?en(?![a-z])|van?dh?i?u?(?:du|ru)?ven(?![a-z])|"
                        r"(?:आ|लौट|वापस|पहुँच|पहुंच|फ्री हो)\S*(?: (?:आ|जा|हो)\S*)?ग[ाी](?![\u0900-\u0963])(?<!ओगा)(?<!एगा)(?<!येगा)|(?:लौट|वापस) आ(?:एँ|एं|ये)गे|(?:வரு|வந்துடு|வந்துரு|வந்துவிடு)வேன்)")
_NOT_THAT_PART = re.compile(r"(?<![a-z])(?:not?|never|(?:do|ca|wo)n'?t(?: \w+){0,2})(?: (?:in|on|at|the))* #~*|#~*(?: \w+)?(?: (?:not|(?:is|are|do|does|wo|ca)n'?t|na+h[ie]+n?|nhi|nai|mat|venam|vendam)(?![a-z])| ?(?:नहीं|मत|வேண்டாம்|வேணாம்))")
_BEFORE_THAT = re.compile(  # "I leave at 1, so come before that": then 1 is where their time ends
    r"(?<![a-z])(?:before (?:that|then)|(?:us|is) ?(?:se|ke) p[aeh]+le|adh?ukku (?:mun+a+di|munbu))(?![a-z])|(?:उस|इस) ?(?:से|के) पहले|அ(?:துக்கு|தற்கு) ?முன்(?:னாடி|பு|னால)?")
_EDGE_WORD = re.compile("before|by|earlier|later|after|past|post|till?|until|up ?to|baa?d|p[aeh]+le|ta?k|mun|kul|mel|ap\\w*r|piragu|varai|पहले|बाद|तक|முன்|க்குள்|மேல|அப்|பிறகு|வரை")
# In English the "no" comes first ("don't come after 5"), in Hindi and Tamil after it ("5 baje ke baad mat aana").
NOT_AT_THAT_HOUR = re.compile(
    r"(?<![a-z])(?:not|never|nobody|no ?one|none of us|cannot|(?:do|does|is|are|ca|wo|could|would)n'?t)"
    r"(?: (?!(?:at|in|home|available|here|there|free|around|tomorrow)(?![a-z]))\w+(?: (?!come|deliver|send|bring|call)\w+){0,2}?)?"
    r"(?: (?:be|is|will|would|can|at|home|available|possible|there|here|free|around|in|anyone|anybody|him|them|it|me|us|please|ok|okay|fine|ready))*(?P<day> @~*)? ?$")
AT_WORK_THEN = re.compile(rf"(?<![a-z]){_AT_WORK}(?: (?:at|in|with|for|of)(?: \w+){{1,2}})?(?P<day> @~*)? ?$")
THEN_NOT = re.compile(
    r" ?(?:(?!(?:pehle|pahle|before|earlier|baad|ya|or|but|and|lekin|par|aur) )[^\s@#%.,;:!?।]+ ){0,4}?"
    r"(?:(?:na+h[ie]+n?|nhi|nai|mat|(?:not|never|(?:do|does|is|are|ca|wo|could|would)n'?t|cannot)(?! (?:before|earlier))|nobody|no ?one|vendam|venam|mudiya\w*|illa\w*|maat+[ae]+\w*|\w*a+dh?ee?ng[ae]?)(?![a-z])|"
    rf"नहीं|मत|வேண்டாம்|வேணாம்|முடியாது|இல்ல{_TAMIL}|மாட்ட{_TAMIL}|{_TAMIL}ாதீ{_TAMIL})(?: (?:works?|suits?|possible|good|ok|okay|fine|home|available|free|be|at|for|me|us|will)(?![a-z]))*")
THEN_AT_WORK = re.compile(rf" ?(?:[^\s@#%.,;:!?।]+ ){{0,3}}?(?:{_SOMEWHERE}|{_AT_WORK}(?![a-z])|(?:{_AT_WORK_INDIC}){_TAMIL})(?: (?:me|mein|mai|pe|par|में|पर|ला)(?![a-z]))?")


def _plain_hours(text: str) -> str:
    """The message with "before 5", "5 baje ke baad mat aana" and "at work till 5" written as the part of the day that suits them."""
    if not _EDGE_WORD.search(text):
        return text
    if (that := _BEFORE_THAT.search(text)) and (hours := [*HOUR.finditer(text, 0, that.start())]):
        slot, marks = _over_by(hours[-1], text, "before"), "%" * len(hours[-1].group())
        marked = text[:hours[-1].start()] + marks + text[hours[-1].end():that.start()]
        whole = next((m for m in EDGE_OF_DAY.finditer(marked) if marks in m.group()), hours[-1])
        text = f"{text[:whole.start()]} {text[whole.end():that.start()]} {slot} {text[that.end():]}"
    marked = _mark(HOUR.sub(lambda m: "%" * len(m.group()), text))
    for m in reversed([*EDGE_OF_DAY.finditer(marked)][:4]):
        (start, end), edge, near = m.span(), m.lastgroup, (max(0, m.start() - 80), m.start())
        lead, then = NOT_AT_THAT_HOUR.search(marked, *near), THEN_NOT.match(marked, end, end + 80)
        if edge != "before" and not (lead or then):
            lead, then = AT_WORK_THEN.search(marked, *near), THEN_AT_WORK.match(marked, end, end + 80)
        if edge == "till":
            if not (lead or then) and not _UNTIL_THEN.search(marked[near[0]:start] + " / " + marked[end:end + 40]):
                continue
            edge = "after" if lead or then or _FROM_THEN.search(marked, end, end + 40) else "before"
        elif lead or then:
            edge = "after" if edge == "before" else "before"
        elif marked.startswith("by", start) and re.search(r"(?<![a-z])(?:home|back|free|available|there|here|(?<!it's )(?<!it is )(?<!be )(?<!get it )done|over|(?:reach|return|finish)\w*) (?:@~* )?$", marked[near[0]:start]):
            edge = "after"  # "home by 6"
        at = re.search(_AT, m.group())
        hour = HOUR.fullmatch(text[start + at.start():start + at.end()])
        slot = _over_by(hour, text, edge) if hour else _next_to(find_slot(text[start + at.start():start + at.end()]), edge)
        if lead:
            start = lead.start()
        if then:
            end = then.end()
        others = f"{marked[:start]} / {marked[end:]}"
        named = "#" in _NOT_THAT_PART.sub(" ", others)
        if not (lead or then) and (named or (edge == "after" and "%" in others)):
            continue  # "tomorrow evening, before 8", "home by 6, so 7 is fine"
        if named or (EDGE_OF_DAY.search(others) if m.lastgroup == edge == "before" else "%" in others):
            slot = ""  # "tomorrow evening, but not after 8", "after 12 and before 5", "home by 2, and there till 3"
        day = lead["day"] or "" if lead else ""
        kept = text[lead.start("day"):lead.end("day")] if day else ""
        text = f"{text[:start]}{kept} {slot} {text[end:]}"
        marked = f"{marked[:start]}{day} {'#' + '~' * (len(slot) - 1) if slot else ''} {marked[end:]}"
    return text


def _over_by(m: re.Match, text: str, edge: str) -> str:
    """The part of the day that is over by that hour, or for "after" the one it is in."""
    hour = _hour(int(m[1] or 12), m[2] or "", edge == "after")
    if edge == "after":
        return _part_of_day(hour)
    return next((slot for slot in reversed(dates.SLOTS) if dates.SLOT_ENDS[slot] <= hour), dates.SLOTS[0])


def _next_to(slot: str, edge: str) -> str:
    """"Before the evening" is the afternoon, "not before the evening" the evening itself."""
    return dates.SLOTS[max(0, dates.SLOTS.index(slot) - 1)] if edge == "before" else slot
