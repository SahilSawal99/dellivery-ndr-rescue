"""
What did the customer say? Rules for English, Hinglish, Hindi and Tamil.

`understand()` turns one message into an `Understanding`. It never decides what
to do about it: that is agent.py. It has no AI and no network, so the same
message always gives the same answer and every rule can be tested.
"""
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta

from . import dates


@dataclass
class Understanding:
    language: str | None = None          # en, hinglish, hi, ta; None if it could be any
    stop: bool = False
    abuse: bool = False
    wants_human: bool = False
    wrong_number: bool = False
    already_paid: bool = False
    asks_which_order: bool = False
    asks_discount: bool = False
    rto: bool = False
    prepaid: bool = False
    address_is_right: bool = False
    yes: bool = False
    no: bool = False
    day: date | None = None
    slot: str | None = None
    any_time: bool = False               # "any time", "as soon as possible"
    address: dict[str, str] = field(default_factory=dict)  # line1, landmark, pincode

    @property
    def is_request(self) -> bool:
        """Something about the delivery that we can act on."""
        return bool(self.day or self.slot or self.any_time or self.rto
                    or self.prepaid or self.address or self.address_is_right)


# \b does not work for Hindi and Tamil (vowel signs are not "word" characters),
# so Latin words get explicit boundaries and Indic words match as substrings.
def _rx(latin: str = "", indic: str = "") -> re.Pattern:
    parts = [rf"(?<![a-z])(?:{latin})(?![a-z])"] if latin else []
    return re.compile("|".join(parts + ([indic] if indic else [])))


# -- language -----------------------------------------------------------------

HINGLISH = _rx("hai|hain|nahi|nahin|nhi|kal|parso|parson|subah|shaam|sham|dopahar|haan|kya|karo|kar|kiya|"
               "bhej|bhejo|bhej do|mein|mai|ghar|chahiye|mat|aaj|theek|thik|bhaiya|bhai|abhi|wapas|galat|"
               "paas|toh|raha|rahe|mera|mujhe|tum|aap|kaun|ek|accha|acha|sahi|lunga|lungi|baje|tha|thi|"
               "wala|karna|aana|aao|jao|dena|nahi tha|ji|hoon|hu|aur|lekin|somvar|shaniwar|ravivar")
TAMIL_ROMAN = _rx("naalai|nalai|naalaikku|kaalai|maalai|vendam|venum|vendum|seri|aama|aamam|illai|"
                  "innaiku|indru|vaanga|anuppunga|enaku|enakku|mathiyam|marunaal")
ENGLISH = _rx("the|is|are|i|you|my|it|please|can|will|not|this|tomorrow|today|want|come|deliver|yes|"
              "address|what|send|give|and|near|landmark|cancel|order|never|return|online")


def detect_language(text: str) -> str | None:
    if re.search(r"[\u0B80-\u0BFF]", text):
        return "ta"
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    low = text.lower()
    if TAMIL_ROMAN.search(low):
        return "ta"
    if HINGLISH.search(low):
        return "hinglish"
    return "en" if ENGLISH.search(low) and low.strip() != "stop" else None


# -- intents ------------------------------------------------------------------

STOP_ALONE = re.compile(r"(?:please |pls |just )?(?:stop|unsubscribe|opt out|स्टॉप|ஸ்டாப்)(?: it| now| please| pls| all)?")
STOP_PHRASE = _rx(
    r"stop (?:sending|messaging|texting|contacting|spamming|these|this chat|the messages|all messages|messages|msgs?)(?: .*)?|"
    r"(?:do not|don'?t|never) (?:message|text|msg|contact|whatsapp)(?: me)?|unsubscribe|opt(?: me)? out|"
    r"(?:message|msg|messages) (?:mat|band|bandh|nahi) (?:karo|kar do|kro|karna|bhejo|bhejna)|(?:message |msg |stop )?(?:bhejna|karna) (?:band|bandh) (?:karo|kar do|kijiye).*",
    r"(?:मैसेज|संदेश|मेसेज)\s*(?:मत|बंद|न)\s*(?:भेज|कर)|(?:செய்தி|மெசேஜ்)\S*\s*(?:அனுப்பாதீர்கள்|அனுப்ப வேண்டாம்|அனுப்பாதே|நிறுத்து)|(?:भेजना|करना)\s*(?:बंद|बन्द)\s*(?:कर|कीजिए)|அனுப்புவதை நிறுத்து")

ABUSE = _rx(
    r"idiots?|useless|stupid|fools?|bloody|f+u+c+k\w*|f\*+\w*|shit\w*|bastards?|assholes?|bitch|morons?|go to hell|"
    r"worst|pathetic|rubbish|nonsense|wast(?:e|ing) (?:of )?(?:my )?time|shut up|get lost|"
    r"pagal|bekaa?r|bakwaa?s|chutiy\w*|madarchod|bh?enchod|gaa?ndu?|harami|kutt[ae]|kamin[ae]|nikamm[ae]|"
    r"dimaag mat|dimag mat|pareshan mat|tang mat|baar baar message|bar bar message",
    r"बेकार|पागल|बकवास|परेशान मत|हरामी|कुत्त|कमीन|चूतिय|निकम्म|भाड़ में|दिमाग मत|பயனற்ற|தொல்லை|முட்டாள்|நாயே|கேவல|எரிச்சல்")
# "bewakoof" is an insult, and also the name of a brand (Bewakoof) in this pilot.
BEWAKOOF = _rx("bewakoof|bevkoof|bewkoof", "बेवकूफ|बेवक़ूफ़")

HUMAN = _rx(r"(?:human|real person|customer care|help|supervisor|manager)|(?:talk|speak) (?:to|with) (?:an? )?(?:agent|someone|person|human)|"
            r"(?:kisi|insaan|aadmi) se baat.*|baat kar(?:ni|na|wa|ao)(?: .*)?",
            r"किसी से बात|इंसान|मदद चाहिए|மனிதரிடம்|யாரிடமாவது பேச|உதவி வேண்டும்")
WRONG_NUMBER = _rx("wrong number|wrong person|galat number|not my number", "गलत नंबर|ग़लत नंबर|தவறான எண்|ராங் நம்பர்")
ALREADY_PAID = _rx(r"already paid|paid already|i (?:have )?paid|payment (?:ho gaya|kar diya|done|is done)|pay kar diya|paise de diye",
                   "पैसे दे दिए|भुगतान कर दिया|पेमेंट कर दिया|பணம் செலுத்திவிட்டேன்|பணம் கட்டிவிட்டேன்")
WHICH_ORDER = _rx(r"who (?:is|are) (?:this|you)|(?:which|what) (?:order|parcel|product|item)|kaun ho.*|"
                  r"kaun ?sa (?:order|parcel)|konsa (?:order|parcel)|kis cheez ka|how much (?:is it|do i|to pay|should).*|kitne paise|kitna",
                  "कौन सा ऑर्डर|कौनसा ऑर्डर|आप कौन|कितने पैसे|कितना देना|எந்த ஆர்டர்|நீங்கள் யார்|எவ்வளவு")
DISCOUNT = _rx(r"discounts?|refunds?|cash ?back|coupons?|\d+ ?% off|free delivery|compensation|kam kar(?:o| do)|sasta|paise? (?:wapas|kam)",
               "छूट|डिस्काउंट|रिफंड|रिफ़ंड|पैसे वापस|पैसा वापस|मुआवज|தள்ளுபடி|ரீஃபண்ட்|பணத்தை திருப்பி|இலவச")

RTO_STRONG = _rx(
    r"never ordered|(?:did ?n[o']?t|did not|have ?n'?t|not) order(?:ed)?|(?:is ?n'?t|not) my order|cancel\w*|refuse\w*|"
    r"return (?:it|this|the|my|order|parcel|kar\w*)|(?:take|send) it back|"
    r"order (?:hi )?nah?i?n? (?:kiya|diya|kia)|order (?:kiya|kia|diya) (?:hi )?nah?i?n?|nah?i?n? (?:mangwaya|mangaya|mangvaya)|maine nah?i?n? (?:kiya|mangaya)",
    r"ऑर्डर (?:ही )?नहीं|आर्डर (?:ही )?नहीं|नहीं मंगवाया|नहीं मंगाया|नहीं मँगवाया|रद्द|कैंसिल|कैंसल|लौटा|"
    r"ஆர்டர் செய்யவில்லை|ஆர்டர் பண்ணல|ஆர்டர் பண்ணவில்லை|ரத்து|கேன்சல்|திருப்பி அனுப்ப|திரும்ப எடுத்து")
# These also appear next to a day: "nahi chahiye kal", "kal wapas bhejo" (= send it again).
RTO_WEAK = _rx(
    r"(?:do not|don'?t|no longer|not) (?:want|need)(?! to)(?: it| this| the| them| anymore)*|not interested|"
    r"nah?i?n? (?:chahiye|chaiye|chahie|lena|lunga|lungi|leni)|mat bhej\w*|wapas (?:le|lo|kar|bhej)\w*",
    r"नहीं चाहिए|नहीं लेना|नहीं लूँग|नहीं लूंग|मत भेज|वापस|வேண்டாம்")
NOT_RTO = _rx(r"(?:do not|don'?t|not|never|no need to) (?:cancel|return|refuse)\w*|cancel (?:mat|nahi|na) ?\w*|return (?:mat|nahi) ?\w*",
              r"(?:रद्द|कैंसिल|कैंसल|वापस) मत|मत (?:रद्द|कैंसिल)|ரத்து செய்ய வேண்டாம்|ரத்து செய்யாதீர்கள்|கேன்சல் செய்ய வேண்டாம்")

PREPAID = _rx(r"upi|g ?pay|google pay|phonepe|paytm|bhim|(?:pay(?:ment)?|upi) link|(?:credit|debit) card|net ?banking|prepaid|"
              r"online (?:pay\w*|paise|kar\w*|de\w*)|pay\w* (?:\w+ )?online|(?:by|with|se) card|card se",
              r"ऑनलाइन|यूपीआई|पेटीएम|गूगल पे|फोनपे|पेमेंट लिंक|ஆன்லைன|யுபிஐ|யூபிஐ|ஜிபே|கூகுள் பே")
NOT_PREPAID = _rx(r"(?:can'?t|cannot|can not|won'?t|don'?t|do not|no|not) (?:want to )?(?:pay |do |have )?(?:online|upi|prepaid)(?: pay\w*)?|"
                  r"online (?:pay\w* )?nah?i?n?.*|upi nah?i?n?.*",
                  r"ऑनलाइन (?:\S+ )?(?:नहीं|मत)|ஆன்லைன\S* (?:\S+ )?(?:முடியாது|வேண்டாம்|இல்லை)")

ADDRESS_RIGHT = _rx(r"address (?:is|hi|to|bilkul)? ?(?:\w+ )?(?:correct|right|sahi|same|fine|theek)(?: \w+)?|same address|(?:pata|address) (?:sahi|theek|wahi)",
                    "पता (?:सही|ठीक|वही)|முகவரி (?:சரி|அதே)")

NO_PROBLEM = _rx("no (?:problem|issues?|worries)|koi baat nah?i?n?", "कोई बात नहीं|பரவாயில்லை")
NO = _rx(r"no|nope|nah?i?n?|naa|wrong|galat|incorrect|not (?:right|correct|ok|okay)|vendam|illai", "नहीं|गलत|ग़लत|இல்லை|தவறு|வேண்டாம்")
YES = _rx(r"y|yes|yeah|yep|yup|ya|ok|okay|okey|k|correct|right|sure|confirm(?:ed)?|haa?n?|hanji|haanji|ji|sahi|theek|thik|"
          r"done|fine|go ahead|perfect|aama|aamam|seri|sari|please do", "हाँ|हां|जी|सही|ठीक|ओके|बिल्कुल|ஆம்|ஆமா|சரி|ஓகே|👍|✅")

# -- days and slots -----------------------------------------------------------

WEEKDAYS = [
    _rx("mondays?|som(?:vaa?r|waa?r)", "सोमवार|திங்கள்|திங்கட்"),
    _rx("tuesdays?|tues|mangal(?:vaa?r|waa?r)?", "मंगलवार|செவ்வாய்"),
    _rx("wednesdays?|budh(?:vaa?r|waa?r)?", "बुधवार|புதன்"),
    _rx("thursdays?|thurs|guru(?:vaa?r|waa?r)|brihaspati(?:vaa?r)?", "गुरुवार|गुरूवार|बृहस्पतिवार|வியாழ"),
    _rx("fridays?|shukra(?:vaa?r|waa?r)", "शुक्रवार|வெள்ளி"),
    _rx("saturdays?|shani(?:vaa?r|waa?r)", "शनिवार|சனி"),
    _rx("sundays?|ravi(?:vaa?r|waa?r)|itwaa?r", "रविवार|इतवार|ஞாயிறு|ஞாயிற்று"),
]
MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec"
RELATIVE = [  # longest first: "day after tomorrow" contains "tomorrow"
    (2, _rx(r"day after (?:tomorrow|tmrw|tmr)|day after|overmorrow|parso+n?|naalai ?marunaal", "परसों|परसो|நாளை\\s*மறுநாள்|நாளை\\s*மறுதினம்|மறுநாள்")),
    (1, _rx("tomm?orr?ow|tmrw|tmr|tom|2moro|kal|naalaikku|naalai|nalai", "कल|நாளைக்கு|நாளை")),
    (0, _rx("today|tonight|aaj|innaiku|indru", "आज|இன்று|இன்னைக்கு|இன்றைக்கு")),
]
SLOT_WORDS = {
    "morning": _rx("morning|subah|subha|savere|kaalai", "सुबह|सवेरे|मॉर्निंग|காலை"),
    "afternoon": _rx("afternoon|noon|dopahar|dopeher|dupahar|mathiyam", "दोपहर|மதியம்|பிற்பகல்|மத்தியானம்"),
    "evening": _rx("evening|eve|shaam|sham|shyam|night|tonight|raat|maalai", "शाम|रात|इवनिंग|மாலை|இரவு|சாயங்கால"),
}
GREETING = _rx("good (?:morning|afternoon|evening|night)", "शुभ (?:प्रभात|संध्या)|(?:காலை|மாலை|மதிய) வணக்கம்")
ANY_TIME = _rx(r"any ?time|any ?day|whenever|asap|as soon as possible|immediately|right away|jaldi|kabhi bhi|turant",
               "कभी भी|जल्दी|तुरंत|எப்போது வேண்டுமானாலும்|எப்ப வேணாலும்|சீக்கிரம்|உடனே")
LATER = _rx(r"next (?:week|month)|after (?:a|one|1) week|agle (?:hafte|mahine)|(?:ek|1) hafte.*",
            "अगले (?:हफ्ते|हफ़्ते|सप्ताह|महीने)|அடுத்த (?:வாரம்|மாதம்)")
NEGATION = _rx(r"not|can'?t|cannot|won'?t|will not|unavailable|nah?i?n?|mat|vendam", "नहीं|मत|வேண்டாம்|முடியாது|இல்லை|மாட்டேன்")
OR = _rx("or|ya", "या|அல்லது")
ABOUT_DELIVERY = _rx(r"deliver\w*|come|send|bring|bhej\w*|aa+o?|aana|lao|laana|parcel|order|package|available|free|home|ghar|"
                     r"chahiye|rakh\w*|vaanga|anuppunga|re-?attempt|try", "भेज|आ जा|आइए|आना|डिलीवर|पार्सल|ऑर्डर|घर|வா|அனுப்ப|டெலிவரி|பார்சல்|வீட்ட")
QUESTION = re.compile(r"\?|(?<![a-z])(?:who|what|which|kaun|kya|kisne)(?![a-z])|कौन|क्या|யார்|என்ன")


def _pick(found: list[tuple[int, int, object]], text: str) -> object | None:
    """
    The one the customer means, when a message names several.

    Drops any that are negated ("kal nahi, parso"; "not tomorrow"), then takes
    the last, because people correct themselves at the end. With "or" between
    them the first is offered, and the confirmation step settles it.
    """
    found = sorted(found, key=lambda f: f[0])
    dropped: set[int] = set()
    for neg in NEGATION.finditer(text):
        after = next((i for i, f in enumerate(found) if f[0] >= neg.end()
                      and re.fullmatch(r"\s*(?:on |for |in the |this |available )?", text[neg.end():f[0]])), None)
        before = [i for i, f in enumerate(found) if f[1] <= neg.start()
                  and not re.search(r"[,.;!?।]\s", text[f[1]:neg.start()])]
        # "not tomorrow" is English word order; in Hindi, Hinglish and Tamil the "no" comes after.
        if after is not None and neg.group() in {"not", "can't", "cannot", "won't"}:
            dropped.add(after)
        elif before:
            dropped.add(before[-1])
    kept = [f for i, f in enumerate(found) if i not in dropped]
    if not kept:
        return None
    if len(kept) > 1 and OR.search(text[kept[-2][1]:kept[-1][0]]):
        return kept[-2][2]
    return kept[-1][2]


def _find_day(text: str) -> date | None:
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
    take(LATER, today + timedelta(days=7))
    for offset, pattern in RELATIVE:
        take(pattern, today + timedelta(days=offset))
    for weekday, pattern in enumerate(WEEKDAYS):
        take(pattern, today + timedelta(days=(weekday - today.weekday() - 1) % 7 + 1))
    # "kal ghar pe nahi tha" is about yesterday: Hindi uses one word for both.
    found = [f for f in found if not re.match(
        r"\s*(?:\S+\s+){0,4}?(?:nah?i?n?|नहीं|busy|out|band|बाहर|बंद|bahar)\s*(?:tha|thi|the|था|थी|थे|aaya|आया)(?![a-z])", text[f[1]:])]
    return _pick(found, text)


def _find_slot(text: str) -> str | None:
    text = GREETING.sub(lambda m: " " * len(m.group()), text)
    found = [(m.start(), m.end(), slot) for slot, rx in SLOT_WORDS.items() for m in rx.finditer(text)]
    if found:
        return _pick(found, text)
    m = re.search(r"(?<!\d)(\d{1,2})(?:[:.]\d\d)?\s*(am|pm|a\.m|p\.m|baje|bje|o'?clock|बजे|மணி)", text) \
        or re.search(r"(?:after|before|by|around)\s+(\d{1,2})(?!\d)()", text)
    if not m or not 1 <= int(m[1]) <= 23:
        return None
    hour = int(m[1])
    if m[2].startswith("p") and hour < 12 or not m[2].startswith("a") and 1 <= hour <= 6:
        hour += 12  # "5 baje" for a delivery is 5 pm, not 5 am
    return "morning" if hour < 12 else "afternoon" if hour < 16 else "evening"


# -- address ------------------------------------------------------------------

ADDRESS_WORD = _rx(r"address|pata|flat|house|plot|door|shop|h\.? ?no|nagar|road|street|colony|apartments?|sector|lane|society|"
                   r"cross|layout|block|tower|building|gali|mohalla|village|enclave|residency|extension|floor|landmark|pin ?code|pin",
                   r"पता|मकान|फ्लैट|नगर|रोड|गली|कॉलोनी|पिन|लैंडमार्क|முகவரி|வீட்டு எண்|தெரு|நகர்|பின்\s?கோடு|சாலை")
PIN_LABEL = r"(?:pin ?code|pin|पिन ?कोड|पिन|பின் ?கோடு|பின்)"
PIN = re.compile(rf"{PIN_LABEL}\s*(?:is|hai|no\.?|number|है|:|-|=)*\s*(\d[\d ]{{1,8}}\d)|(?<![\d-])(\d{{3}} \d{{3}}|\d{{4,8}})(?![\d-])", re.I)
SENTENCE = re.compile(r"(?<=[^\W\d_]{3})[.!?]+\s+|(?<=[\u0900-\u0D7F])[.!?]+\s*|[।\n]+")
LEAD_IN = re.compile(
    r"^\s*(?:(?:yes|ok|sorry|no|haan|nahi|please|and|my|mera|hamara|the|new|full|correct|complete|sahi|naya|poora|pura|"
    r"address|pata|house no|it|is|its|it's|hai|ye|yeh|मेरा|नया|सही|पूरा|पता|है|यह|என்|புதிய|சரியான|முகவரி)(?![^\W\d_])[\s:,\-]*)+", re.I)
LANDMARK = [
    re.compile(r"(?:landmark|लैंडमार्क|லேண்ட்மார்க்)\s*(?:is|hai|है|:|-)*\s*(?:near\s+)?([^,.;।\n]+)", re.I),
    re.compile(r"(?<![a-z])near(?: to| by)?\s+([^,.;।\n]+)", re.I),
    re.compile(r"(?<![a-z])((?:opposite|opp\.?|behind|beside|next to|in front of)\s+[^,.;।\n]+)", re.I),
    re.compile(r"([^,.;।\n]+?)\s+ke\s+(?:paas|pass|samne|saamne|peeche|piche|bagal)(?: mein| me)?(?![a-z])", re.I),
    re.compile(r"([^,.;।\n]+?)\s*(?:के पास|के सामने|के पीछे|के बगल)(?: में)?"),
    re.compile(r"([^,.;।\n]+?)\s*(?:அருகில்|பக்கத்தில்|எதிரில்|பின்னால்|அருகே)"),
]


def find_address(text: str, city: str = "") -> tuple[dict[str, str], str]:
    """Return (what was found of line1 / landmark / pincode, the text that was not address)."""
    found: dict[str, str] = {}
    text = re.sub(r"(?<!\d)(?:\+?91[ -]?)?[6-9]\d{4}[ -]?\d{5}(?!\d)", " ", text)  # a phone number is not an address
    if m := PIN.search(text):
        digits = re.sub(r"\D", "", m[1] or m[2])
        if len(digits) <= 8:  # longer is a phone number
            found["pincode"] = digits
            text = text[:m.start()] + text[m.end():]
    for pattern in LANDMARK:
        if m := pattern.search(text):
            landmark = _tidy(m[1])
            if landmark:
                found["landmark"] = landmark
                text = text[:m.start()] + text[m.end():]
                break

    address_parts, other = [], []
    for sentence in SENTENCE.split(text):
        for piece in (sentence.split(",") if sentence else []):
            has_day = bool(_find_day(piece.lower()) or _find_slot(piece.lower()))
            looks_right = bool(re.search(r"\d", piece) or ADDRESS_WORD.search(piece.lower())) and not (
                has_day and not re.search(r"\d", piece))
            # Once an address has started, later parts belong to it: "Flat 302, Shanti Nivas, Andheri".
            (address_parts if looks_right or (address_parts and not has_day) else other).append(piece)
        if address_parts and not re.search(r"\d", "".join(address_parts)):
            other += address_parts  # "The address is wrong." mentions an address but is not one
            address_parts = []
    line1 = _tidy(LEAD_IN.sub("", ", ".join(p.strip() for p in address_parts if p.strip())))
    if city:
        line1 = _tidy(re.sub(rf",\s*{re.escape(city)}\s*$", "", line1, flags=re.I))
    if re.search(r"\d", line1) and re.search(r"[^\W\d_]", line1):
        found["line1"] = line1
    return found, " ".join(other)


def _tidy(part: str) -> str:
    part = re.sub(r"\s*,(?:\s*,)*\s*", ", ", re.sub(r"\s+", " ", part))
    part = re.sub(r"(?:\s+(?:hai|please|pls|है|and|aur|और))+[\s,.]*$", "", part.strip(" ,.;:-"), flags=re.I)
    return part.strip(" ,.;:-")


# -- everything together ------------------------------------------------------

def offers_money(text: str) -> bool:
    """Does this text mention a discount, refund or free delivery? Used to warn the desk."""
    return bool(DISCOUNT.search(normalise(text).lower()))


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFC", text).replace("’", "'").replace("\u200b", "").replace("\ufeff", "")
    # Hindi and Tamil digits to 0-9.
    return "".join(str(unicodedata.digit(c)) if c.isdigit() and not c.isascii() and unicodedata.digit(c, -1) >= 0 else c
                   for c in text).strip()


def understand(raw: str, *, brand: str = "", city: str = "", expects_address: bool = False) -> Understanding:
    text = normalise(raw)
    low = text.lower()
    u = Understanding(language=detect_language(text))
    bare = re.sub(r"[^\w\s\u0900-\u0D7F]", "", low).strip()

    u.stop = bool(STOP_ALONE.fullmatch(bare) or STOP_PHRASE.search(low) or re.match(r"\s*STOP\s*[.!,]", text))
    u.abuse = bool(ABUSE.search(low) or (brand.lower() != "bewakoof" and BEWAKOOF.search(low)))
    u.wants_human = bool(HUMAN.search(low))
    u.wrong_number = bool(WRONG_NUMBER.search(low))
    u.already_paid = bool(ALREADY_PAID.search(low))
    u.asks_which_order = bool(WHICH_ORDER.search(low))
    u.asks_discount = bool(DISCOUNT.search(low))
    u.address_is_right = bool(ADDRESS_RIGHT.search(low))
    u.any_time = bool(ANY_TIME.search(low))

    rest = low
    if not u.address_is_right and (expects_address or ADDRESS_WORD.search(low) or re.search(r"(?<!\d)\d{6}(?!\d)", low)):
        u.address, rest = find_address(text, city)
        rest = rest.lower()

    u.day, u.slot = _find_day(rest), _find_slot(rest)
    if u.day and not u.slot and QUESTION.search(rest) and not ABOUT_DELIVERY.search(rest):
        u.day = None  # "Aaj match kaun jeeta?" names a day but not for a delivery

    keeps_it = bool(NOT_RTO.search(rest))
    without = NOT_RTO.sub(" ", rest)
    u.rto = bool(RTO_STRONG.search(without) or (RTO_WEAK.search(without) and not (u.day or u.slot or u.address)))
    u.prepaid = bool(PREPAID.search(low)) and not NOT_PREPAID.search(low) and not u.already_paid

    answer = NO_PROBLEM.sub(" yes ", rest)
    u.no = bool(NO.search(answer)) and not u.rto
    u.yes = (bool(YES.search(answer)) or keeps_it) and not u.no
    return u
