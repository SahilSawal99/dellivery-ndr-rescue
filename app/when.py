"""
Days and times in what the customer wrote. "Tomorrow evening", "parso", "after 5", and what does NOT suit them.

understand.py calls these in order: `plainly()` takes out what only sounds like a "no" and writes "before 12" as the part of
the day it means, `without_refused()` takes out the days and times that do not suit and names them, and `find_day()` and
`find_slot()` read what is left.
"""
import re
from datetime import date, timedelta

from . import dates
from .words import ABOUT_DELIVERY, FINE, FLOORS, HELLO, MONTH, PLAIN, SAYS_LATER, WORDS, hindi, rx

# -- the words -------------------------------------------------------------------

KIZHAMAI = r"(?: ?k+i[zl]h?a+mai\w*)?"  # Tamil adds "day", as in "vellikizhamai"
WEEKDAYS = [
    rx("mondays?|mon|som(?:vaa?r|waa?r)|thingal" + KIZHAMAI, "सोमवार|திங்க(?:ள்|ட்|ளே|ளு)"),
    rx("tuesdays?|tues?|mangal(?:vaa?r|waa?r)?|sevvaa?i" + KIZHAMAI, "मंगलवार|செவ்வா(?:ய்|யே|யு)"),
    rx("wednesdays?|wed|budh(?:vaa?r|waa?r)?|(?:budh|puth|pudh)an" + KIZHAMAI, "बुधवार|புத(?:ன்|னே|னு)"),
    rx("thursdays?|thu(?:rs?)?|thrs|guru(?:vaa?r|waa?r)|(?:veer|vir|bir)(?:vaa?r|waa?r)|brihaspati(?:vaa?r)?|v[iy]+[ay]*(?:zh|l)a(?:n|k+i[a-z]*)", "गुरुवार|गुरूवार|वीरवार|बृहस्पतिवार|வியாழ"),
    rx("fridays?|fri|shukra(?:vaa?r|waa?r)|velli" + KIZHAMAI, "शुक्रवार|வெள்ளி"),
    rx("saturdays?|sat|shani(?:vaa?r|waa?r)|sani" + KIZHAMAI, "शनिवार|சனி"),
    rx("sundays?|ravi(?:vaa?r|waa?r)|itwaa?r", "रविवार|इतवार|ஞாயி(?:று|ற்று|றே|த்து)"),
]
MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec"
MONTHS_INDIC = {
    "jan": "जनवरी|ஜனவரி", "feb": "फ़रवरी|फरवरी|பிப்ரவரி", "mar": "मार्च|மார்ச்", "apr": "अप्रैल|ஏப்ரல்", "may": "मई|மே(?![\u0B80-\u0BFF])",
    "jun": "जून|ஜூன்", "jul": "जुलाई|ஜூலை", "aug": "अगस्त|ஆகஸ்ட்", "sep": "सितंबर|सितम्बर|செப்டம்பர்", "oct": "अक्टूबर|அக்டோபர்",
    "nov": "नवंबर|नवम्बर|நவம்பர்", "dec": "दिसंबर|दिसम्बर|டிசம்பர்"}
RELATIVE = [  # longest first: "day after tomorrow" contains "tomorrow"
    (2, rx(r"day after (?:tomorrow|tmrw|tmr)|day after|overmorrow|parso+n?|na+lai ?marunaal|na+lan?n[ai]+k*[ui]", "परसों|परसो|நாளை\\s*மறுநாள்|நாளை\\s*மறுதினம்|மறுநாள்|நாளன்ன?[ிை]க்கு|நாளான்னைக்கு")),
    (1, rx("next day|agle din|tomm?orr?ow|tmrw|tmr|tom|2moro|(?<!aaj )(?<!aaj-)(?<!aj )kal|na+la[iy]?k*[uei]|naalaikke|na+lai", hindi("अगले दिन|(?<!आज)(?<!आज[ -])कल") + "|அடுத்த நாள்|நாளைக்கு|நாளை")),
    (0, rx("today|tonight|aaj(?![ -]?kal)|aj(?= (?:hi|shaam|sham|subah|dopahar|raat|ke|ko|mat|nahi|nhi))|inn[ai]+k*[uie]+|indr[ue]", hindi("आज(?![ -]?कल)") + "|இன்று|இன்றே|இன்றை(?:க்க[ுே]|ய)|இன்னை(?:க்க[ுேி]|ல)|இன்னி(?:க்க[ுேி])")),
]
LATER = rx(r"next (?:week|month)|after (?:a|one|1) week|agle (?:hafte|mahine)|(?:ek|1) hafte.*",
            "अगले (?:हफ्ते|हफ़्ते|सप्ताह|महीने)|அடுத்த (?:வாரம்|மாதம்)")
NEXT_ONE = re.compile(r"(?:(?<![a-z])(?:next|coming|agl[aei]|a+ne ?wal[aei]|adutha|vara+)|अगल[ेाी]|आने ?वाल[ेाी]|அடுத்த|வர்?ற) $")
_NO_SHIFT = "(?![ -]?(?:ki )?(?:shift|duty))"  # "I'm on night shift" is no wish for the evening
SLOT_WORDS = {
    "morning": rx(f"morning{_NO_SHIFT}|subah{_NO_SHIFT}|subha|savere|kaalai\\w*|kalai(?:la|yil)|before (?:noon|lunch)|(?:lunch|khaa?ne) se p[aeh]+le|first thing(?! (?:is|was|first|i|we|you|that))", hindi("सुबह|सवेरे|मॉर्निंग") + "|(?:लंच|खाने) से पहले|காலை|மார்னிங்"),
    "afternoon": rx(f"afternoon{_NO_SHIFT}|(?<!before )noon|(?:after|post) lunch|(?:around|at|by) lunch ?time|(?:lunch|khaa?ne) ke baa?d|dopahar|dopeher|dupahar|ma(?:th|dh|t|d)iya\\w*|mathiyaana\\w*",
                     "दोपहर|आफ्टरनून|(?:लंच|खाने) के बाद|மதிய|பிற்பகல்|மத்தியான|ஆஃப்டர்நூன்"),
    "evening": rx(f"evening{_NO_SHIFT}|eve|(?:shaam|sham|shyam|night|raat){_NO_SHIFT}|tonight|after (?:work|office|college|school|duty)(?: hours?)?|(?:office|kaam|duty) ke baa?d|maalai\\w*|malaila|saayang?a+la\\w*|sayang?a+la\\w*|saayandh?[ai]ra\\w*|sayandh?[ai]ra\\w*",
                   hindi("शाम|रात|इवनिंग|ईवनिंग") + "|(?:ऑफिस|ऑफ़िस|दफ़्तर|काम) के बाद|மாலை|இரவு|சாயங்கால|சாயந்தி?ர|ஈவ்னிங்|ராத்திரி"),
}
GREETING = rx("(?:good|gud|gd|shubh) ?(?:morning|afternoon|evening|night|prabhat|sandhya)(?: (?:ji|sirji))?|(?:have|hv) an? (?:very )?(?:nice|good|great|lovely|wonderful|pleasant) (?:day|evening|afternoon|morning|night|weekend|week|one)(?: ahead)?",  # "ji" alone is a yes
               "(?:शुभ (?:प्रभात|संध्या)|सुप्रभात|गुड ?(?:मॉर्निंग|मार्निंग|मोर्निंग|इवनिंग|ईवनिंग|आफ्टरनून|नाइट))(?: जी)?|(?:காலை|மாலை|மதிய) வணக்கம்|குட் ?(?:மார்னிங்|ஈவினிங்|நைட்)")
# "Shaniwar Peth" and "Morning Star Apartments" are places.
# "The 3rd time nobody came", "my 2nd order", "on the 5th floor": that counts something, and is no day. "26th delivery" is one.
_PLACES = rf"{FLOORS}|main|cross|street|st|road|rd|block|blk|phase|stage|avenue|ave|lane|galli|gali|sector|wing|ward|tower|seaward|link|trust"
COUNTED = (r"times?|tym|baar|bar|dafa|attempts?|try|tries|visits?|trip|round|chance|orders?|parcels?|packages?|packets?|delivery|deliveries|shipments?|items?|products?|pieces?|copy|hand|"
           r"messages?|msgs?|sms|mails?|emails?|calls?|reminder|notice|complaints?|tickets?|requests?|mistakes?|issues?|problems?|questions?|reason|things?|steps?|options?|choice|preference|priority|one|slot|shift|"
           r"party|person|people|man|guy|boy|agent|customer|caller|child|baby|kid|son|daughter|brother|sister|years?|yr|sem|semester|class|standard|months?|weeks?|days?(?! ?time)|hours?|"
           r"बार|ऑर्डर|आर्डर|पार्सल|தடவ|முறை|ஆர்டர்|பார்சல்")
_THINGS = rf"{COUNTED}|house|flat|door|shop|building|bldg|gate|room|lift|left|stop|pole|place|position"
DAY_IN_A_NAME = re.compile(
    r"(?<![a-z])kal(?= bh?air)|(?<![a-z])(?:\w+(?:vaa?r|waa?r)|\w+day|morning|evening|noon|shyam) (?=(?:mosque|masjid|mandir|temple|church|peth|pet|bazaa?r|market|road|marg|chowk|street|nagar|star|heights|towers?|apartments?|society|villa|vihar|colony|bha[vw]an|ni[vw]as|kunj|sundar|complex|plaza|residency|enclave|lane|gali)(?![a-z]))|"
    rf"(?<![\d/.:-])(?:\d{{1,2}} ?(?:st|nd|rd|th)(?=[ -]?(?:{_PLACES})(?![a-z]))|\d ?(?:st|nd|rd|th)(?=[ -]?(?:{_THINGS})(?![a-z]))|1 ?st(?= (?:of all|you|u|tell|check|let|ask|show|refund)(?![a-z])))", re.I)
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
NO_HURRY = rx(r"(?:no|not (?:in )?a(?:ny)?|no need (?:to|for)(?: any| a)?) (?:hurry|rush)|not (?:urgent|immediately|right away)|jaldi (?:\w+ ){0,3}?(?:mat|nah?i?n?)|avasaram (?:onnum |edhuvum )?ill?[ae][i]?|(?:mat|na) jaldi|(?:do not|don'?t) (?:\w+ ){1,3}(?:immediately|right away|so soon)", "जल्दी (?:की (?:कोई )?(?:ज़रूरत|जरूरत) )?(?:मत|नहीं)|அவசரம் (?:ஒண்ணும் |எதுவும் )?இல்ல")
# "Send it now", "abhi bhej do": the first time we have. Not "I'm busy now", nor "don't come now".
_NOW = rx(r"(?:send|resend|deliver|redeliver|bring|come|drop|try|attempt|want|need)(?: (?:it|this|that|him|them|over|by|back|again|down|here|the \w+|my \w+|to \w+|please|once|more))* (?:right )?now|"
          r"now(?: (?:you|he|they|please|pls|can|could|u))* (?:send|deliver|bring|come|drop)|"
          r"(?:abhi+|abhee)(?: (?:hi|ke abhi|turant|bhi|please|ek baar|\w+ ko))*(?: (?!se|tak|to)\w+)? (?:bhej\w*|a+ ?ja+\w*|a+o|aaiye|aana|la+o|la+iye|le ?a+\w*|de (?:do|dijiye|jao|dena|dein)|kar (?:do|dijiye|dein)|cha+hiye|deliver)|"
          r"(?:bhej\w*(?: (?:do|dijiye|dena|dein))?|a+ ?ja+\w*|le ?a+o) (?:to )?abhi+|"
          r"ip+o(?:ve+y?|dh?e|the|dhu|thu)?(?: \w+){0,2}? (?:va+nga|va+|anup+\w*|kudu\w*|kodu\w*|kondu\w*|venum|vendum)",
          r"अभी(?: (?:ही|के अभी|भी|प्लीज|प्लीज़))*(?: (?!से|तक|तो)[^\s.,;:!?।]+)? (?:भेज|आ ?जा|आओ|आइए|आना|लाओ|लाइए|ले ?आ|दे (?:दो|दीजिए|जाओ|देना)|कर (?:दो|दीजिए)|चाहिए|डिलीवर)|भेज (?:दो|दीजिए|दें) अभी|"
          r"இப்(?:போவே|போதே|பவே|போது|போ|ப)(?: [^\s.,;:!?]+){0,2}? (?:வாங்க|வா(?=[\s.,!?]|$)|அனுப்|குடு|கொடு|கொண்டு|வேணும்|வேண்டும்)")
_NOT_NOW = rx(r"not|never|cannot|no need|(?:do|does|did|is|are|was|were|ca|wo|could|would|should|have|has|had)n'?t|busy|until|mat|nah?i?n?|nhi|na|cash|money|pais[ae]|ve+ndam|ve+nam|mudiya\w*|illa\w*|address|number", "मत|नहीं|पैस|வேண்டாம்|வேணாம்|முடியா|இல்ல")


# "Abhi nahi kal bhejo", without a comma: the "no" belongs to "now", and not to tomorrow.
_RIGHT_NOW = r"(?:(?:right |just )?now|at (?:the|this) (?:moment|minute)|(?:at )?this (?:moment|minute|instant))"
LATER_THAN_NOW = rx(rf"not {_RIGHT_NOW}|(?:come|deliver|send|bring|try)(?: (?:it|this|the \w+|my \w+|again|back))* (?:later(?! (?:today|than|in|by|on|at|tomorrow|this)(?![a-z]))|after (?:some ?time|a while|a few days)|(?:some|an)?(?: ?other) (?:day|time))|(?:hold|keep|leave)(?: (?:it|this|on|the \w+|my \w+))?(?: with (?:you|the courier))? for now|(?:do not|don'?t|(?:should|must|need) ?n'?t|(?:should|must|need) not|no need (?:to|for)|not (?:possible|able) to|can'?t|cannot)(?: (?:him|you|them))?(?: to)? (?:come|coming|send|deliver|bring|take|receive|collect|accept|attend)(?: (?:it|him|them|this|over|here|by|the \w+|my \w+))* {_RIGHT_NOW}|"
                    r"(?:(?<!ke )(?<!k )baa?d (?:me|mein|mai)|(?:thod[ai]|kuch) (?:der|time|din) (?:ke )?baa?d|phir kabhi|fir kabhi|kis+i aur din) (?:a+na|a+o|aa?iye(?:ga)?|la+na|la+o|bhej(?:na|o|iye| dena| do)|deliver kar(?:na|o))|(?:(?<!ku )(?:ap+[ua]?ra+m|pin+a+di)|konjam neram kazhi[ch]+u|v[ae]ra oru naal) (?:va+nga|anup+unga|kondu ?va+nga)|"
                    r"abhi+ (?:to )?(?:nah?i?n?|nhi|mat)(?: (?:a+na|a+o|aa?iye|la+na|bhej\w*))?|(?:mat|nah?i?n?|nhi) (?:a+na|a+o|aa?iye|la+na|bhej(?:na|o|iye)) abhi+|"
                    r"ip+o(?:dhu|thu)? (?:(?:vara|anuppa|kondu ?vara) ?)?(?:ve+ndam|ve+nam|venda|illa|mudiyathu|mudiyadhu)|(?:vara|anuppa|kondu ?vara) ?(?:ve+ndam|ve+nam|venda) ip+o(?:dhu|thu)?|ip+o(?:dhu|thu)? (?:vara+(?:dh?|th)(?:ee?|ii?)nga|anuppa+(?:dh?|th)(?:ee?|ii?)nga)|(?:vara+(?:dh?|th)(?:ee?|ii?)nga|anuppa+(?:dh?|th)(?:ee?|ii?)nga) ip+o(?:dhu|thu)?",
                    "(?:(?<!के )बाद में|(?:थोड़ी|कुछ) (?:देर|दिन)(?: के)? बाद|फिर कभी|किसी और दिन) (?:आना|आओ|आइए|आइएगा|लाना|लाओ|भेजना|भेजो|भेजिए)|(?:(?<!கு )(?<!க்கு )(?:அப்புறம்|அப்பறம்|பிறகு|பின்னாடி)|வேற ஒரு நாள்) (?:வாங்க|அனுப்புங்க|கொண்டு ?வாங்க)|"
                    "अभी (?:तो )?(?:नहीं|मत)(?: (?:आना|आओ|आइए|लाना|भेजना|भेजो|भेजिए))?|(?:मत|नहीं) (?:आना|आओ|आइए|लाना|भेजना|भेजो|भेजिए) अभी|"
                    "இப்(?:போது|போ|ப) ?(?:(?:வர|அனுப்ப|கொண்டு ?வர) ?)?(?:வேண்டாம்|வேணாம்|இல்ல|முடியாது)|இப்(?:போது|போ|ப) (?:கொண்டு ?)?(?:வராதீங்க|அனுப்பாதீங்க)|(?:(?:வர|அனுப்ப) ?(?:வேண்டாம்|வேணாம்)|(?:கொண்டு ?)?வராதீங்க|அனுப்பாதீங்க) இப்(?:போது|போ|ப)")


def wants_it_now(text: str) -> bool:
    return any(_NOW.search(part) and not _NOT_NOW.search(part) for part in re.split(r"[.,;:!?।\n]", text))


# "Thursday, same time": the time of the delivery that is booked.
SAME_TIME = rx(r"(?:at |in |around )?(?:the )?same (?:time|timing|slot)|(?:us+i|wahi|wohi) (?:time|samay|waqt|slot)|adh?e (?:neram|time)", "(?:उसी|वही|सेम) (?:समय|टाइम|वक़्त|वक्त)|அதே (?:நேரம்|நேரத்|டைம்)")
NONE_OF_THEM = rx(
    r"(?:none|neither|not (?:any|one)) of (?:these|those|them|the)(?: (?:days?|dates?|times?|slots?|options?|above|two|three|four))?|(?:these|those) (?:days|dates|times|slots) (?:are not|aren'?t|do not|don'?t|will not|won'?t)|"
    r"(?:can'?t|cannot|won'?t|not) (?:\w+ ){0,3}?(?:any|either) of (?:these|those|them|the (?:days|dates|times|slots))|in ?m(?:e|ein) se (?:koi|ek)(?: bhi)?(?: (?:din|time|slot))? nah?i?n?|(?:koi|kis+i) (?:bhi )?(?:din|slot) nah?i?n?|"
    r"in dino(?: (?:me|mein|to|toh|possible|theek|ghar|pe|par))* nah?i?n?|(?:endha|entha) naal+um (?:mudiya\w*|vendam|sari ?(?:illa|vara)\w*)|(?:idh?u|adh?u|edh?u)la (?:edh?uvum|endha naal+um) \w+",
    "इन ?में से (?:कोई|एक)(?: भी)?(?: दिन)? नहीं|(?:कोई|किसी) (?:भी )?दिन नहीं|इन दिनों(?: (?:में|तो|घर|पर|ठीक|संभव))* नहीं|எந்த நாளும் (?:முடியாது|வேண்டாம்|சரி ?(?:இல்ல|வரா)[\u0B80-\u0BFF]*)|இந்த நாட்கள[\u0B80-\u0BFF]* (?:முடியாது|வேண்டாம்|சரி ?(?:இல்ல|வரா)[\u0B80-\u0BFF]*)|"
    "(?:இதுல|இதில்|இவற்றில்) (?:எதுவும்|எந்த நாளும்) (?:முடியாது|வேண்டாம்|சரி ?(?:இல்ல|வரா)[\u0B80-\u0BFF]*|இல்ல[\u0B80-\u0BFF]*)")


# -- the day and the part of the day that they name ------------------------------

def _still_today(text: str) -> bool:
    """"Saturday evening" on a Saturday morning is this evening. If that evening is over, they mean the next one."""
    slot = find_slot(text)
    return dates.today() in dates.bookable_days() and (not slot or slot in dates.open_slots(dates.today()))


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
    take(re.compile(rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)?\s*(?:of\s+)?({MONTH})(?![a-z])"), lambda m: on(int(m[1]), month(m[2])))
    take(re.compile(rf"(?<![a-z])({MONTH})\s+(\d{{1,2}})(?!\d)"), lambda m: on(int(m[2]), month(m[1])))
    take(re.compile(r"(?<![\d/])(\d{1,2})/(\d{1,2})(?:/\d{2,4})?(?![\d/])"), lambda m: on(int(m[1]), int(m[2])))
    take(re.compile(r"(?<!\d)(\d{1,2})\s*(?:tarikh|tareekh|तारीख|तारीख़|ஆம் தேதி|தேதி|(?:st|nd|rd|th)(?![a-z]))"), day_of_month)
    take(re.compile(r"(?<!\d)(\d{1,2})\s*(?:days?|din|naal(?![a-z])|दिन|நாள்|நாட்கள்)"), lambda m: today + timedelta(days=int(m[1])))
    for number, words in ((2, r"(?<![a-z])(?:two|do|rendu)|दो|ரெண்டு|இரண்டு"), (3, r"(?<![a-z])(?:three|teen|moonu)|तीन|மூணு|மூன்று")):
        take(re.compile(rf"(?:{words})\s+(?:days?(?![a-z])|din(?![a-z])|naal(?![a-z])|दिन|நாள்|நாட்கள்)"), today + timedelta(days=number))
    dated = bool(found)
    take(LATER, today + timedelta(days=7))
    for offset, pattern in RELATIVE:
        take(pattern, today + timedelta(days=offset))
    for weekday, pattern in enumerate(WEEKDAYS):
        if dated:
            break  # "Monday 21 Dec" is that Monday; the weekday alone could mean another one
        if weekday != today.weekday():
            take(pattern, today + timedelta(days=(weekday - today.weekday()) % 7))
        elif pattern.search(rest):
            still = _still_today(text)  # asked once: a long message may name the day a hundred times
            take(pattern, lambda m, still=still: today + timedelta(days=0 if still and not NEXT_ONE.search(text[max(0, m.start() - 14):m.start()]) else 7))
    # "kal ghar pe nahi tha" is about yesterday: Hindi uses one word for both.
    found = [f for f in found if not re.match(
        r"\s*(?:[^\s.,;!?।]+\s+){0,4}?(?:nah?i?n?|नहीं|busy|out|band|बाहर|बंद|bahar)\s*(?:tha|thi|the|था|थी|थे|aaya|आया)(?![a-z])", text[f[1]:])
             and not NOT_THERE.search(text[:f[0]]) and not (KAL.fullmatch(text[f[0]:f[1]]) and (THEN_IT_WAS.match(text, f[1]) or IT_WAS_THEN.search(text[:f[0]]) and THE_END.match(text, f[1])))]
    return _pick(found, text, refused, narrower=tuple(SLOT_WORDS.values()))


# "After 2 days", "by 3 people", "before 24 Dec": a number, but no hour.
NOT_AN_HOUR = (r"(?! ?(?:(?:st|nd|rd|th|days?|din|hours?|hrs?|ghante?|min\w*|weeks?|haft\w*|months?|mahin\w*|times?|baar|attempts?|tries|calls?|people|persons?|log|bande?|aadmi|orders?|parcels?|packets?|items?|pieces?|pcs|rs|rupees?|rupaye|paise|"
                rf"{MONTH})(?![a-z])|दिन|घंट|मिनट|हफ|महीन|बार|लोग|पार्सल|ऑर्डर|पैकेट|रुप|நாள்|பேர்|தடவை|பார்சல்|ஆர்டர்|ரூபா|நாட்|நிமிஷ|நிமிட|வார|மாச|மாத|மணி நேர|mani ner))")


def find_slot(text: str, refused: set[str] | None = None) -> str | None:
    text = DAY_IN_A_NAME.sub(lambda m: " " * len(m.group()), GREETING.sub(lambda m: " " * len(m.group()), text))
    found = [(m.start(), m.end(), slot) for slot, rx in SLOT_WORDS.items() for m in rx.finditer(text)]
    if found:
        return _pick(found, text, refused)
    m = re.search(r"(?<!\d)(\d{1,2})(?:[:.]\d\d)?\s*(?:(?:to|-|and|se|till|until)\s*(\d{1,2})(?:[:.]\d\d)?\s*)?(am|pm|a\.m|p\.m|baje?y?|bje|o'?clock|mani(?=k*u?(?![a-z]))(?! ?ner)|बजे|மணி(?! ?நேர))", text) \
        or re.search(rf"(?<![a-z])(?:after|before|by|around|at|between|from)\s+(\d{{1,2}})(?![\d/]){NOT_AN_HOUR}()()", text) or re.search(r"(?<![\d/-])(\d{1,2}) (?:to|se) (\d{1,2})(?![\d/-])()", text) \
        or re.search(r"(?<![\d/:.,-])(\d{1,2})(?::[0-5]\d|\.(?:00|15|30|45))(?![\d:])()()", text) or re.search(r"(?<![\d/-])(\d{1,2}) ?- ?(\d{1,2})(?= (?:ke bee?ch|के बीच))()", text)
    if not m or not 1 <= int(m[1]) <= 23:
        return None
    hour, until, half = int(m[1]), int(m[2] or 0), m[3]
    if until == 12 or hour > until > 0:
        half = ""  # "10 to 12 pm", "11 to 2 pm": the time they are there from counts, and that is before noon
    return _part_of_day(_hour(hour, half, bool(re.search(r"after\s+$", text[:m.start(1)]) or re.match(r"\s*(?:ke baad|के बाद|க்கு மேல|க்கு அப்புறம்)", text[m.end():]))))


def _hour(hour: int, half: str, after: bool) -> int:
    """"5 baje" for a delivery is 5 pm, not 5 am, and "after 8" is when they are home from work."""
    is_pm = half.startswith("p") and hour < 12 or not half.startswith("a") and (1 <= hour <= 7 or (after and hour == 8))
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
                 r"(?:(?:endh?a|entha) )?(?:pira?ch+an[ae]i?|prach+an[ae]i?|problem|kashtam)(?:yum|um)? (?:onnum |edh?uvum )?illai?|parava+[iy]*l+ai?",
                 "(?:कोई बात|(?:कोई )?(?:दिक्कत|परेशानी|समस्या|मुश्किल|टेंशन)) नहीं(?: (?:है|होगी|होगा))?|பரவாயில்ல(?:ை)?|(?:எந்த(?:வித)? )?(?:பிரச்சனை|பிரச்சினை|ப்ராப்ளம்|பிராப்ளம்|கஷ்டம்)(?:யும்|மும்)? ?(?:எதுவும் |ஒன்னும் )?இல்ல(?:ை)?")
NOT_BUSY = rx(r"(?:not|won'?t be|will not be|isn'?t|aren'?t|ain'?t) (?:busy|away|out|unavailable|travell?ing|going (?:anywhere|out))(?! (?:for|of))|no (?:work|plans?|meetings?|office|exams?|class(?:es)?|college)|nothing (?:on|planned|else|to do)|"
               r"(?:koi )?(?:kaam|office|exam|meeting|class|velai?) (?:nah?i?n?(?: hai)?|illai?)|kah(?:i|in|een) nah?i?n? ja\w*(?: (?:raha|rahi|rahe))?(?: (?:hu|hun|hoon|hoo|hai|hain))?|(?:busy|bahar|baahar) nah?i?n?(?: (?:hu|hun|hoon|hoo|hai|hain|rahunga|rahungi|rahenge|jana|jaana))?|busy illai?",
               "(?:कोई )?(?:काम|ऑफिस|मीटिंग|परीक्षा) नहीं(?: है)?|कहीं नहीं जा\\S*(?: (?:रहा|रही|रहे))?(?: (?:हूँ|हूं|हैं))?|(?:எந்த )?வேலை(?:யும்)? ?இல்ல(?:ை)?|(?:व्यस्त|बिज़ी|बिजी|बाहर) नहीं(?: (?:हूँ|हूं|हैं|रहूँगा|रहूंगा|रहूँगी|रहूंगी|रहेंगे|जाना))?|(?:பிஸி|பிசி) ?இல்ல(?:ை)?")
DONT_FORGET = rx(r"(?:do not|don'?t|never) forget(?: to)?|bh(?:oo?|u)l(?:na|iyega|iye|o)? (?:mat|nahi)|(?:mat|na) bh(?:oo?|u)l\w*|maraka+(?:dh|th)ee?nga|marakka+(?:dh|th)ee?nga", "भूल(?:ना|िएगा|िए|ो)? (?:मत|नहीं)|मत भूल(?:ना|िएगा|िए|ो)|மறக்காதீங்க|மறக்காதீர்கள்|மறக்காம(?:ல்)?")
# "Don't come late tomorrow", "aur der mat karo": they want it, and in time.
_LATE = r"(?:late|lat|leat|delay|der|deri|early|jaldi)"
NOT_LATE = rx(
    r"(?:(?:please|pls|plz|just) )?(?:do not|don'?t|never|should not|shouldn'?t)(?: (?:you|him|them|be|come|coming|get|make|made|it|bring|send|deliver|arrive|reach|show|turn|up|the \w+|so|too|very|that|again))* (?:late|early)(?! (?:in|at|evening|night|morning|afternoon|than)(?![a-z]))(?: (?:this time|again|please))*|"
    r"(?:do not|don'?t|no|without|avoid)(?: (?:any|more|further|please|the|a))* delay(?:s|ing)?(?: (?:it|this|any ?more|any|again|further|longer|please|the (?:parcel|order|delivery)|my (?:parcel|order|delivery)))*|(?:do not|don'?t) (?:make|keep) (?:me|us) wait(?:ing)?(?: (?:again|any ?more|any longer|longer|like last time))*|"
    rf"(?:(?:bahut|bohot|bahot|zyada|jyada|jada|itna|itni|phir se|fir se|dobara|aur|ab|please|pls) )*{_LATE}(?: (?:se|me|mein))? (?:mat|nah?i?n?|nhi|na) (?:a+na|a+o|aa?iye(?:ga)?|aa?iyega|karna|karo|kariye(?:ga)?|kariyega|kijiye(?:ga)?|kijiyega|kar dena|kare+n?|ho ?jana|hona(?: chahiye)?|bhejna|bhejo|bhejiye|la+na|la+o|laga+na|laga+o)|"
    rf"(?:mat|na) {_LATE}(?: se)? (?:a+na|a+o|karna|karo|kariye(?:ga)?|kijiye(?:ga)?|hona)|(?:intez+a+r|intz+a+r|intaz+a+r|wait) (?:mat|na) (?:kar(?:w?a|v?a)\w*)|"
    r"(?:(?:romba|innum|ini|inime+l?|please|pls) )*(?:late|leat|tha+ma+dh?am|thamatham|seekira+m|sikira+m)[ -]?(?:aa?h?|aaga|agi)? ?(?:pan+a+(?:dh?|th)(?:ee?|ii?)nga|pan+a ve+n[dn]?am|vara+(?:dh?|th)(?:ee?|ii?)nga|vara ve+n[dn]?am|ve+n[dn]?am|aa?ga+(?:dh?|th)(?:ee?|ii?)nga|a+k+a+(?:dh?|th)(?:ee?|ii?)nga|pan+a+ma+l?|aa?ga+ma+l?)",
    "(?:(?:बहुत|ज\u093c?्यादा|इतना|इतनी|फिर से|दोबारा|और|अब|प्लीज\u093c?) )*(?<![\u0900-\u0963])(?:लेट|देर|देरी|डिले|जल्दी)(?: (?:से|में))? (?:मत|नहीं|न|ना) (?:आना|आओ|आइए|आइएगा|करना|करो|कीजिए|कीजिएगा|करें|करिए|करिएगा|होना|हो जाना|भेजना|भेजो|लाना|लगाना|लगाओ)(?![\u0900-\u0963])|(?:इंतज\u093c?ार|वेट) मत कर(?:वाना|वाओ|वाइए|ाना|ाओ)|"
    "(?:(?:ரொம்ப|இன்னும்|இனி|இனிமே|இனிமேல்|ப்ளீஸ்) )*(?:லேட்|லேட்டா|லேட்டாக|தாமதம்|தாமதமா|தாமதமாக|சீக்கிரம்|சீக்கிரமா) ?(?:பண்ணாதீங்க|பண்ண ?வேண்டாம்|பண்ண ?வேணாம்|பண்ணாம(?:ல்)?|வராதீங்க|வர ?வேண்டாம்|வர ?வேணாம்|வேண்டாம்|வேணாம்|ஆக்காதீங்க|ஆகாம(?:ல்)?|செய்யாதீங்க|செய்யாதீர்கள்)")
# "Will it be late?", "time pe aa jayega na?": we can only say that we book a part of the day. "Time pe aana" asks nothing.
_ABOUT_IT = r"(?:it|he|she|they|you|u|this|that|there|(?:(?:the|my|your|this|that|ur) )?(?:\w+ )?(?:delivery|parcel|order|package|courier|boy|guy|man|agent|partner|person|shipment))"
_LATE_OR_NOT = (r"(?:late|delayed|any delays?|a delay|(?:right |exactly |always )?(?:on|in) ?time|punctual|on schedule|as (?:promised|scheduled)|at the (?:right|correct|given|same|promised|exact|said) time|within the time|"
                r"(?:take|taking) (?:(?:too|so|very|that|much|a) )*(?:long|(?:lot of )?time|more time|ages|forever))")
ASKS_IF_LATE = rx(
    rf"(?:will|would|is|are|does|do|can|could|might|may|gonna|going to|won'?t|isn'?t|aren'?t|shall)(?> (?:not|n't)(?![a-z]))? {_ABOUT_IT}(?> (?:be|get|come|coming|reach|reaching|arriv(?:e|ing)|deliver(?:ed|ing)?|going to|gonna|again|also|too|still|surely|really|"
    rf"actually|able to|definitely|usually|always|even|it|here|home|the parcel|my parcel|my order|today|tomorrow|this time|not)(?![a-z]))* {_LATE_OR_NOT}(?! (?:morning|afternoon|evening|night|if|because|than|so|at night)(?![a-z]))|"
    rf"how (?:late|long|much (?:late|delay|time))(?: (?:more|will|would|is|are|can|does|do|did|should|must|it|he|they|you|be|the|my|parcel|order|delivery|boy|come|get|take|i|we|wait|to|going|for|this|have))*(?=\s*(?:\?|$))|"
    rf"(?:{_ABOUT_IT} )?(?:will|would|'ll) (?:be|come|reach|arrive|deliver)(?: (?:it|again|here|home))* (?:late|delayed|on ?time|in time)(?: (?:right|na|no|correct|or not|again|today|tomorrow))* ?\?|"
    r"(?:late|der|deri|delay)(?: (?:se|to|toh|phir|fir|bhi|aur|kitn[ai]|nah?i?n?|nhi|mat))* (?:hoga|hogi|ho ?ja+(?:ye|e)?g[ai]|karoge|karenge|karega|lagega|lagegi|lagao ?ge|aaoge|aaog[ei]|aayega|aaega|aayenge|aaenge|hone wal[ai]|aane wal[ai]|ho (?:raha|rahi)|hai)"
    r"(?: (?:hai|h|dobara|phir se|fir se|aaj|kal))*(?: (?:kya|na|naa|kahin)(?![a-z])(?: ?\?)?| ?\?)|(?:kya|kahin|kitn[ai]|aur kitn[ai])(?: (?:phir se|fir se|phir|fir|aaj|kal|delivery|parcel|order|aap|log|ye|yeh|bhi|to|toh|aur|itn[ai]))* (?:late|der|deri|delay)(?: (?:se|to|toh|bhi|aur))*"
    r" (?:hoga|hogi|ho ?ja+(?:ye|e)?g[ai]|karoge|karenge|karega|lagega|lagegi|aaoge|aayega|aaega|aayenge|aaenge|hone wal[ai]|hai)|"
    r"(?:(?:sahi|theek|exact|diye (?:hue|gaye)|bataye) )?(?:on ?time|time|waqt|samay)(?: (?:pe|par|se|me|mein))?(?: (?:hi|to|toh))* (?:aa ?ja+(?:ye|e|o|yen|en)?g[aei]|aaoge|aayega|aaega|aayegi|aayenge|aaenge|mil ?ja+(?:ye|e)?g[ai]|milega|milegi|pahu?n?ch\w*|deliver (?:hoga|karoge|karenge)|"
    r"ho ?ja+(?:ye|e)?g[ai]|hoga|hogi|doge|denge|laoge|laayenge)(?: (?:hai))?(?: (?:kya|na|naa)(?![a-z])(?: ?\?)?| ?\?)|kya(?: (?:aap|delivery|parcel|order|log|ye|yeh|courier|boy|wala|is baar|kal|aaj))* (?:on ?time|(?:time|waqt|samay) (?:pe|par|se))(?: (?:hi))? (?:aa\w*|mil\w*|pahu?n?ch\w*|deliver\w*|ho\w*|de\w*)|"
    r"(?:late|leat|delay|thamadham|thaamadham|tha+ma+dh?am)(?: ?(?:aa?h?|aaga|agi|a))? ?(?:aaguma?|aguma?a?|aagudha?|aa?yi(?:du|ru)m?a+|aa?gi(?:du|ru)m?a+|varuma+|varuv(?:ee?|i)nga(?:la+)|varuvaa?nga(?:la+)|varuvaa?ra+|pannuv(?:ee?|i)nga(?:la+)|irukkuma+|aagadhu ?la|aagadha+|aagathu ?la)(?: ?\?)?|"
    r"(?:(?:sariyana|correct|crt|right|sonna|exact) ?(?:ah|aana|ana)? )?(?:time|neram|nerath)(?: ?(?:ku+|k+u|la|ukku|thuku|thukku|dhukku|ukk?u|kulla))? (?:varuv(?:ee?|i)nga(?:la+)|varuvaa?nga(?:la+)|varuma+|varuvaa?ra+|van[dt]h?[iu]?(?:du|ru)(?:v(?:ee?|i)nga(?:la+)|ma+|m)|kidaikk?uma+|deliver(?:y)? (?:aaguma+|pannuv(?:ee?|i)nga(?:la+)))(?: ?\?)?",
    "(?:लेट|देर|देरी|डिले)(?: (?:से|तो|फिर|भी|और|कितनी|नहीं))* (?:होगा|होगी|हो जाएगा|हो जाएगी|हो जायेगा|हो जायेगी|लगेगी|लगेगा|करोगे|करेंगे|आओगे|आएगा|आएगी|आएँगे|आएंगे|होने वाला|होने वाली|हो रहा|हो रही)(?: (?:है|आज|कल))*(?: (?:क्या|ना|न)(?![\u0900-\u0963])(?: ?\\?)?| ?\\?)|"
    "(?:क्या|कहीं|कितनी|कितना)(?: (?:फिर से|फिर|आज|कल|डिलीवरी|पार्सल|ऑर्डर|आप|लोग|यह|ये|भी|तो|और|इतनी))* (?:लेट|देर|देरी)(?: (?:से|तो|भी|और))* (?:होगा|होगी|हो जाएगा|हो जाएगी|लगेगी|करोगे|करेंगे|आओगे|आएगा|आएगी|आएँगे|आएंगे|होने वाला|होने वाली|है)|"
    "(?:(?:सही|ठीक|बताए|दिए) )?(?:समय|टाइम|वक़्त|वक्त|ऑन टाइम)(?: (?:पर|पे|से))?(?: (?:ही|तो))* (?:आ जाओगे|आ जाएगा|आ जाएगी|आ जाएँगे|आ जाएंगे|आओगे|आएगा|आएगी|आएँगे|आएंगे|मिल जाएगा|मिलेगा|मिलेगी|पहुँच\\S*|पहुंच\\S*|होगा|होगी|हो जाएगी|दोगे|देंगे|लाओगे)(?: (?:क्या|ना|न)(?![\u0900-\u0963])(?: ?\\?)?| ?\\?)|"
    "क्या(?: (?:आप|डिलीवरी|पार्सल|ऑर्डर|लोग|यह|ये|इस बार|कल|आज))* (?:ऑन टाइम|(?:समय|टाइम|वक़्त|वक्त) (?:पर|पे|से))(?: ही)? (?:आ|मिल|पहुँच|पहुंच|डिलीवर|हो|दे)\\S*|"
    "(?:லேட்|தாமதம்|டிலே)(?:டா|ஆ|ா|மா|டாக|மாக)? ?(?:ஆகுமா|ஆகாதா|ஆகிடுமா|ஆயிடுமா|ஆயிருமா|வருமா|வருவீங்களா|வருவாங்களா|வருவாரா|பண்ணுவீங்களா|இருக்குமா|ஆகுதா)|தாமதமாகுமா|"
    "(?:(?:சரியான|கரெக்ட்|கரெக்டான|சொன்ன) )?(?:நேரத்துக்கு|நேரத்திற்கு|நேரத்துல|நேரத்தில்|டைமுக்கு|டைம்க்கு|டைம்ல|டைமுல|டைம்|கரெக்டா) (?:வருவீங்களா|வருவாங்களா|வருமா|வருவாரா|வந்துடுவீங்களா|வந்துடுமா|வந்துருமா|வந்துவிடுமா|கிடைக்குமா|டெலிவரி (?:ஆகுமா|பண்ணுவீங்களா))")
# "Come late", "thoda der se aana": in the last part of the day, unless they name another.
_TO_COME = r"(?:come|deliver|bring|send|drop|arrive)(?: (?:it|this|that|(?:the|my) \w+|over|here|home|today|tomorrow|please|pls))*"
COME_LATE = rx(
    rf"(?P<verb>{_TO_COME})(?: (?:a|bit|little|lil|slightly|some ?what|very|quite|really|as|by))* late(?: (?:in the day|as (?:possible|you can)))?(?! (?:morning|afternoon|evening|night|again|every|always|than|or|because|like|last)(?![a-z]))|late in the day|"
    r"(?:(?:thod[ai]|jara|zara|thodi si|thoda sa) )?(?:late|der|deri)(?: (?:se|me|mein|hi))* (?:a+na|a+o|aa?iye(?:ga)?|a+ ?ja+(?:na|o|iye)|a+ sakt[aei] (?:ho|hai|hain)|bhej(?:na|o|iye| dena| do| dijiye)|la+(?:na|o|iye)|deliver(?:y)? kar(?:na|o|iye|iyega| do| dena)|de(?:na| dena|liver kare+n))(?! (?:nah?i?n?|mat|band|chhod)(?![a-z]))|"
    r"(?:konjam |koncham )?(?:late|leat)(?: ?(?:aa?h?|aaga|agi|a))? ?(?:va+nga|va+(?![a-z])|varavum|varalaam|anup+unga|kondu ?va+nga|deliver(?:y)? pan+unga)",
    "(?:(?:थोड़ा|थोड़ी|ज़रा|जरा) )?(?:लेट|देर)(?: (?:से|में|ही))* (?:आना|आओ|आइए|आइये|आइएगा|आ जाना|आ सकते (?:हो|हैं)|भेजना|भेजो|भेजिए|लाना|लाओ|डिलीवर करना|डिलीवरी करना)(?![\u0900-\u0963])(?! (?:मत|नहीं|बंद))|"
    "(?:கொஞ்சம் )?(?:லேட்|தாமத)(?:டா|டாக|மா|மாக|ஆ|ா)? ?(?:வாங்க|வாருங்கள்|வரவும்|வரலாம்|அனுப்புங்க|கொண்டு ?வாங்க|டெலிவரி பண்ணுங்க)")
_NO_WISH_FOR_LATE = re.compile(  # "why do you come late", "you always come late", "it will come late"
    r"(?<![a-z])(?:why|always|every ?time|again|did|does|do|if|when|will|would|won'?t|not|never|no|sorry|because|(?:he|she|it|they|boys?|guys?|courier|parcel|order|people|agents?)(?! (?:can|could|may))|(?<!can )(?<!could )(?<!may )(?:you|u)(?! (?:can|could|may))|i|we|to|kyu+n?|kyo+n?|hamesha|har ?baar|roz|itn[aei]|"
    r"phir se|fir se|agar|yen)(?![a-z])|क्यों|हमेशा|हर बार|इतनी|इतना|फिर से|अगर|ஏன்|எப்பவும்|எப்பவுமே|தினமும்")



def _late_is_evening(text: str) -> str:
    """The message with "evening" for "come late". It is that part of the day when nobody would call it early."""
    if any(slot.search(text) for slot in SLOT_WORDS.values()):
        return text
    for m in COME_LATE.finditer(text):
        if not _NO_WISH_FOR_LATE.search(re.split(r"[.,;:!?।\n]", text[:m.start()])[-1]):
            return f"{text[:m.start()]}{' '.join(re.findall('today|tomorrow', m['verb'] or ''))} evening {text[m.end():]}"
    return text


RATHER_NOT = re.compile(r"(?<![a-z])((?:rather|(?:better|prefer|like|nice|great|good|best|appreciate)(?: it)? if) you) (?:did not|didn'?t)(?![a-z])")  # it is about the time to come
CANT_YOU = re.compile(r"(?<![a-z])(?:(?:are|is|will|do|does)(?:n'?t| not)|won'?t) (?:you|u|he|they|it|anyone|anybody|someone|somebody|(?:the|your|my) \w+)(?= (?:be |also |even )*(?:com|deliver|bring|send|arriv|reach)\w*[^.!?]*\?)|"
                      r"(?<![a-z])(?:(?:are|is|will) (?:you|u|he|they|it|(?:the|your|my) \w+)|(?:you|u|he|they|it|(?:the|your|my) (?:courier|delivery|parcel|order|boy))(?: ?(?:'re|'s|are|is|will|'ll))?) not(?= (?:be |also |even )*(?:com|deliver|bring|send|arriv|reach)\w*[^.!?]*\?)|"
                      r"(?<![a-z])not(?= (?:be )?(?:possible|ok|okay|fine|available|feasible|doable|good|work\w*|suit\w*)[^.!?]*\?)|(?<![a-z])why (?:not|can'?t|don'?t)(?: (?:you|it|we|he))?(?![a-z])|(?<![a-z])nah?i?n?(?= (?:\w+ )?(?:sakt[aei]|sakoge|sakenge|hoga|aaoge|aaenge|milega)(?: \w+){0,2} ?(?:kya(?![a-z])|\?))|"
                      r"नहीं(?= (?:\S+ )?(?:सकते|सकता|सकती|सकोगे|सकेंगे|होगा|आओगे|आएँगे|आएंगे|मिलेगा)(?: \S+){0,2} ?(?:क्या|\?))")
# "I won't be home tomorrow, but my wife will": then tomorrow is fine. "Come tomorrow, or else don't come" is no refusal of tomorrow either.
SOMEBODY_IS = rx(r"(?:but|though|par|pr|lekin|magar)(?: (?:my|our|the|a|meri|mera|mere|hamari|hamara|some|ghar (?:pe|par)))* (?:wife|husband|mother|mom|mummy|mum|father|dad|papa|brother|sister|son|daughter|parents|family|roommate|flatmate|"
                  r"neighbou?rs?|guard|watchman|maid|someone|somebody|everyone|others|biwi|pati|bhai|behe?n|didi|maa|koi (?:aur|na koi))(?! (?:\w+ )?(?:nah?i?n?|not|won'?t|isn'?t|can'?t|leaves?|goes))",
                  "(?:लेकिन|मगर|पर)(?: (?:मेरी|मेरा|मेरे|हमारी|घर|पर|में))* (?:पत्नी|पति|माँ|मां|मम्मी|पापा|भाई|बहन|बेटा|बेटी|परिवार|पड़ोसी|गार्ड|कोई)(?! (?:\\S+ )?नहीं)|(?:ஆனா|ஆனால்)(?: (?:என்|எங்க|வீட்ல|வீட்டில்))* (?:மனைவி|கணவர்|அம்மா|அப்பா|அண்ணன்|தம்பி|அக்கா|தங்கச்சி|பையன்|பொண்ணு)")
OR_ELSE = rx(r"(?:warna|varna|otherwise|or else)(?: \w+){0,4}", "(?:वरना|नहीं तो)(?! (?:परसों|कल))(?: \\S+){0,4}")


def plainly(text: str) -> str:
    """The message without what sounds like a "no" and is none, and with "before 5" as the part of the day that it means."""
    text = RATHER_NOT.sub(r"\1 do not", NOT_LATE.sub(" ", DONT_FORGET.sub(" please ", NO_PROBLEM.sub(" yes ", text))))
    if re.search("[@#]", _mark(text)):
        text = OR_ELSE.sub(" ", text)
        if other := SOMEBODY_IS.search(text):
            text = NEGATION.sub(" ", text[:other.start()]) + text[other.start():]
        text = CANT_YOU.sub(" can ", NOT_BUSY.sub(" free ", text))
    return _plain_hours(_late_is_evening(text))


# -- days and times that do not suit ---------------------------------------------

# "I can't make it tomorrow", "don't come on Monday", "Wednesday doesn't suit": the day they name is the one that does NOT suit.
# In these patterns "@" is a day and "#" a part of the day: _mark() writes them so.
_TIMES = r"(?:(?:on|for|in|the|this|by|at|early|late|coming|next) )*[@#]~*(?:ம்|யும்)?(?: (?:or |and |nor |aur |ya |और |या |ko |in the |the |on )*[@#]~*(?:ம்|யும்)?){0,3}"
_TAMIL = r"[\u0B80-\u0BFF]*"  # the endings that Tamil adds to a word


def _mark(text: str) -> str:
    """The text with "@~~~" for each day and "#~~~" for each part of the day. No other character moves."""
    text = DAY_IN_A_NAME.sub(lambda m: "." * len(m.group()), GREETING.sub(lambda m: " " * len(m.group()), re.sub("[@#~]", " ", text)))
    text = re.sub(rf"(?<!\d)\d{{1,2}}(?:(?:st|nd|rd|th)(?: (?:of )?{MONTH})?| {MONTH})(?![a-z])", lambda m: "@" + "~" * (len(m.group()) - 1), text)
    for sign, patterns in (("@", (*(pattern for _, pattern in RELATIVE), *WEEKDAYS)), ("#", SLOT_WORDS.values())):
        for pattern in patterns:
            text = pattern.sub(lambda m, sign=sign: sign + "~" * (len(m.group()) - 1), text)
    return text


_THE_PARCEL = r"(?:it|this|that|you|him|them|anyone|anybody|someone|(?:the |my |a |any )?(?:parcel|delivery|order|package|time))"
# "aaj parcel nahi chahiye", "not needed today": another day, and no return.
_THE_THING = r"(?:delivery|parcel|order|packet|saa?ma+n|ye|yeh|wo|woh|it|the (?:parcel|delivery|order))"
_THEY_SAY_NO_MORE = r"(?=(?: (?:ko|to|toh|hi|please|pls|plz|bhai|bhaiya|ji|sir|yaar|thanks|को|तो|ही|जी|भाई|सर))*\s*(?:[.,;:!?।\n]|$))"
_NOT_WANTED_THEN = (
    rf"{_TIMES}(?> (?:ko|to|toh|hi|bhi|mujhe|mujhko|hume|hame|humein|hamein|ghar pe|ghar par|{_THE_THING})(?![a-z])){{0,5}} (?:nah?i?n?|nhi) cha+h?iye(?![a-z])|"
    rf"(?<![a-z])(?:{_THE_THING} )?(?:nah?i?n?|nhi) cha+h?iye(?: (?:mujhe|hume|hame|ye|yeh))? {_TIMES}{_THEY_SAY_NO_MORE}|"
    rf"{_TIMES}(?> (?:को|तो|ही|भी|मुझे|हमें|घर पर|डिल[ीि]वरी|पार्सल|ऑर्डर|आर्डर|सामान|ये|यह|वो)(?![\u0900-\u0963])){{0,5}} नहीं चाहिए(?![\u0900-\u0963])|"
    rf"(?:(?:डिल[ीि]वरी|पार्सल|ऑर्डर|आर्डर|सामान|ये|यह) )?नहीं चाहिए(?: (?:मुझे|हमें))? {_TIMES}{_THEY_SAY_NO_MORE}|"
    rf"(?<![a-z])(?:{_THE_THING} )?(?:is )?(?:not|isn'?t) (?:needed|required|wanted|necessary) {_TIMES}{_THEY_SAY_NO_MORE}|"
    rf"{_TIMES}(?: {_THE_THING})?(?: is)? (?:not|isn'?t) (?:needed|required|wanted|necessary)(?![a-z])")
REFUSES = re.compile(
    rf"{_NOT_WANTED_THEN}|"
    rf"(?<!why )(?<!is it )(?<!can you )(?<!could you )(?<![a-z])(?:can'?t|cannot|can not|won'?t|will not|do not|don'?t|couldn'?t|not)(?: (?:really|even|going to|gonna))?"
    rf"(?: (?:be able to|able to|want(?: {_THE_PARCEL})? to|possible|convenient))?(?: (?:be(?! late)|make|do|manage|take|get|receive|accept|collect|meet|come|deliver|send|bring|visit|attempt|try|want|need|have)(?: {_THE_PARCEL})?"
    rf"(?: (?:here|over|by|again|around|to (?:my|the) (?:house|home|place)))*)? {_TIMES}(?!\s*\?)|"
    rf"{_TIMES}(?: (?:i|we|it|that|this|also|too|for me|for us|unfortunately))?(?: (?:am|are|is))?(?: (?:isn'?t|not|doesn'?t|does not|don'?t|won'?t|will not|wouldn'?t|would not|can'?t|cannot))(?: (?:be|really|going to|gonna|even|quite|so|very|a|able to))*"
    r" (?:possible|work(?:ing)?|suit(?:able)?|good|ok|okay|convenient|fine|happen|great|feasible|make it|do it|manage|take it|receive it|have time)(?![a-z])(?: (?:day|time))?(?: (?:for|with) (?:me|us))?(?!\s*\?)|"
    rf"(?<![a-z])no (?:deliver(?:y|ies)|attempts?|visits?) {_TIMES}(?!\s*\?)|"
    rf"(?<![a-z])(?:skip|avoid|leave out|rule out|forget(?: about)?|no (?:point|use)(?: in)? (?:coming|sending|trying|delivering)|(?:do not|don'?t) bother(?: (?:to|coming|come|sending|send|trying|try|delivering|deliver|him|it|anyone))*) {_TIMES}|(?<![a-z])leave {_TIMES} out(?![a-z])|"
    rf"{_TIMES}(?: (?:is|are|will be|would be|looks|seems))+(?: (?:a|a bit|a little|really|very|quite|too|so|just|completely|totally|both|all))* (?:out(?= (?:for|of the)(?! delivery)|\W*$|[,.])|no(?: go)?(?= for (?:me|us)|\W*$)|bad|terrible|awful|difficult|tough|hard|tricky|impossible|problem|hectic|packed|no good|inconvenient|out of the question)(?![a-z])"
    rf"(?: (?:for|with) (?:me|us))?(?:,? (?:and )?(?:so (?:is|are)|same (?:for|with)) {_TIMES})?|"
    rf"{_TIMES}\? ?(?:no way|no chance|never|impossible|nope|no|nah?i?n?|नहीं|முடியாது|வேண்டாம்)(?![a-z])|"
    rf"{_TIMES}(?> (?:ka din|ka|ko|ke liye|toh|to|thoda|thodi|bahut|me|mein|dono|din|wala)(?![a-z]))* (?:re?hne d\w+|(?<=din )ch+od d\w+|(?:mushkil|dikkat|problem|impossible)(?: (?:hai|h|hoga|hogi|rahega|rahegi))*)(?![a-z])|"
    rf"{_TIMES}(?> (?:को|का दिन|का|तो|थोड़ा|बहुत|में|दोनों|दिन)(?![\u0900-\u0963]))* (?:रहने (?:दो|दीजिए|दें)|(?:मुश्किल|दिक्कत|परेशानी|असंभव)(?: (?:है|होगा|होगी|रहेगा|रहेगी))*)(?![\u0900-\u0963])|"
    # "kal mat aana", "shaam ko nahi", but not "kal nahi aaye the" (they did not come yesterday)
    rf"{_TIMES}(?: (?:ko|me|mein|mai|tak|bhi|to|toh|hi|main|hum|mujhe|dono|din|bilkul|ghar (?:pe|par|me|mein)))* (?:mat|nah?i?n?|nhi)(?![a-z])(?! (?:\w+ )?(?:aaya|aaye|aayi|mila|mili|tha|thi|the|hua|hui|kiya|gaya|diya|bola|kaha)(?![a-z]))"
    r"(?> (?:aana|aao|aaiye|aaiyega|bhej\w*|lana|laana|lao|chahiye|ho ?pa\w+|ho ?sak\w+|hoga|ho|chaleg\w*|milung\w|milenge|rahung\w|rahenge|paung\w|payenge|theek|thik|sahi|possible|karna|karo|hai|h|hu|hoon)(?![a-z]))*|"
    rf"{_TIMES}(?: (?:को|में|तक|भी|तो|ही|मैं|हम|मुझे|दोनों|दिन|बिल्कुल|घर पर|घर में))* (?:मत|नहीं|न|ना)(?![\u0900-\u0963])(?! (?:\S+ )?(?:आया|आए|आई|मिला|मिली|था|थी|थे|हुआ|हुई|किया|गया|दिया|कहा)(?![\u0900-\u0963]))"
    r"(?: (?:आना|आओ|आइए|आइएगा|आएँ|आएं|भेज[\u0900-\u0963]*|लाना|लाओ|लाइए|चाहिए|हो|पाएगा|पाएगी|सकता|सकेगा|होगा|चलेगा|मिलूँगा|मिलूंगा|मिलूँगी|मिलूंगी|मिलेंगे|रहूँगा|रहूंगा|रहूँगी|रहूंगी|रहेंगे|पाऊँगा|पाऊंगा|ठीक|सही|हूँ|हूं|है|हैं|करना|करो)(?![\u0900-\u0963]))*|"
    rf"{_TIMES}[\u0B80-\u0BFF]*(?: (?:எனக்கு|எங்களுக்கு|நான்|நாங்க|நாங்கள்|வீட்ல|வீட்டில்|வீட்டுல|வந்தா|வந்தால்|யாரும்|மட்டும்|நேரம்|ஊர்ல|ஊரில்|ரெண்டு நாளும்|இரண்டு நாளும்)){{0,3}}(?: (?:வர|கொண்டு வர|அனுப்ப|எடுக்க|வாங்க|இருக்க))? ?"
    r"(?:வேண்டாம்|வேணாம்|முடியாது|வராதீங்க|வராதீர்கள்|கொண்டு வராதீங்க|அனுப்பாதீங்க|அனுப்பாதீர்கள்|மாட்டேன்|மாட்டோம்|மாட்டாங்க|மாட்டார்கள்|இல்ல|இல்லை|வசதிப்படாது|சரிப்படாது|சரி ?வராது|சரிவராது|ஒத்து ?வராது|கஷ்டம்)(?![\u0B80-\u0BFF])|"
    rf"{_TIMES}(?: (?:enakku|enaku|engalukku|naan|naanga|veetla|veetula|oorla|oorula|vandh?a|vantha|neram|yaarum|yarum|mattum)){{0,3}}(?: (?:vara|anuppa|kondu vara|edukka|vaanga|iruk+a))? (?:vendam|venda|venam|mudiya(?:th|dh)u|vara+(?:dh?|th)(?:ee?|ii?)nga|varathinga|anuppa+(?:dh?|th)(?:ee?|ii?)nga|illai?|(?:iruk+a ?)?maa?t+(?:en|om|a+nga)|kashtam|sari ?vara(?:th|dh)u|set aa?ga(?:th|dh)u)(?![a-z])")
# "I'm out tomorrow": not tomorrow, unless they add when they are back.
_BE = r"(?:'ll be| will be|'m| am|'re| are|'s| is)"
_FAMILY_IS = r"(?:my|our)(?: whole| entire)? (?:family|wife|husband|mother|father|mom|dad|brother|sister|son|daughter|parents|roommate|flatmate|maid)"
_US = rf"(?:i|we|he|she|they|everyone|everybody|{_FAMILY_IS}|(?:both|all) of us)"
_ELSEWHERE = (r"(?:working(?! from home)|travell?ing|flying|leaving|driving|shifting|attending|visiting|going(?! to (?:be|stay|need|want|have))|off to|heading|on (?:duty|a (?:trip|flight|train))|stuck|busy|away|out(?! for delivery)|"
              r"(?:at|in)(?= \w)(?! (?:home|the house|(?:my|our)(?: (?:new|own|old|other))? (?:house|home|place|flat|room|address)|town|the (?:morning|afternoon|evening))))")
# "church me rahenge", "दुकान पर रहूँगा", "சர்ச்ல இருப்போம்". Whoever is "chhutti pe" (on leave) is at home.
_SOMEWHERE = (r"(?<![a-z'-])(?:(?!(?:ghar|yaha|yahan|yahin|idhar|building|society|colony|shehar|shahar|city|town|time|chh?utt?i|leave|holiday|wfh)(?![a-z]))[a-z'-]+|\w+ ke ghar) (?:me|mein|mai|pe|par)(?: hi)? "
              r"(?:(?:(?:ho|re?h)t[aei] )?(?:hu|hun|hoon|hain)|rahunga|rahungi|rahenge|hunga|hungi|honge)(?![a-z])|"
              r"(?<![\u0900-\u0963])(?:(?!(?:घर|यहाँ|यहां|इधर|बिल्डिंग|सोसाइटी|सोसायटी|कॉलोनी|शहर|छुट्टी|टाइम|समय) )[\u0900-\u0963]+|\S+ के घर) (?:में|पर|पे)(?: ही)? (?:(?:(?:हो|रह)(?:ता|ती|ते) )?(?:हूँ|हूं|हैं)|रहूँगा|रहूंगा|रहूँगी|रहूंगी|रहेंगे|होंगे)(?![\u0900-\u0963])|"
              r"(?<![\u0B80-\u0BFF])(?!வீட்|இங்க|ஊர்|லீவ்)[\u0B80-\u0BFF]+(?:ல|ல்)(?: தான்)? (?:இருப்பேன்|இருப்போம்|இருக்கேன்|இருக்கோம்|இருக்கிறேன்)")
_THERE = rx("there|wah[ai]+n?|vah[ai]+n?|udhar", "वहाँ|वहां|वहीं|उधर|அங்க")
_NOT_THERE = rf"(?!.*(?:{_THERE.pattern}))"
# "I won't get home today", "not coming back tomorrow". "You are not coming today?" is about us.
_NOT_COMING = (rf"(?:(?<![a-z]){_US}(?:'ll| will|'m| am|'re| are|'s| is)?(?: (?:also|probably|actually|unfortunately|still|all|both|just))*|(?:^|(?<=[.,;:!?\n])) ?(?:(?:sorry|no|actually|but|and|so|because|as|ok|yes) )*)"
               r" ?(?:will not|won'?t|wont|can ?not|can'?t|cant|could not|couldn'?t|am not|are not|aren'?t|is not|isn'?t|not|may not|might not|unable to)(?: (?:be|going to|gonna|able to|even|to))*"
               r" (?:(?:com(?:e|ing)|get(?:ting)?|return(?:ing)?|reach(?:ing)?|travel(?:ling)?|go(?:ing)?)(?: (?:back|home|to (?:my |the |our )?(?:home|house|place|flat|city|town|address)|there))+|return(?:ing)?|reach(?:ing)?)")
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
                  rf"{_NOT_COMING} {_TIMES}|{_TIMES},? {_NOT_COMING}(?![a-z])|"
                  rf"(?<!was )(?<!were )(?<![a-z])(?:busy|away|unavailable|out(?: of (?:town|station|city))?|(?:not|won'?t be|can'?t be) (?:at )?(?:home|available|free|there|here|in|around|in town))(?: (?:all|the whole))? {_TIMES}")

# -- "mat aana kal", "ghar pe nahi hu kal shaam ko": many name the day last ---------

DONT_COME = rx(
    r"(?:do not|don'?t|no need (?:to|for)|need(?: not|n'?t)|(?:do|does)(?: not|n'?t) (?:have|need) to|not to|(?:should|must)(?: not|n'?t)|(?:nobody|no ?one) (?:should|has to|needs to)|avoid|bother) (?:come|coming|send|sending|deliver|delivering|bring|bringing|visit|attempt|try)|"
    r"(?:mat|na) (?:aayei?n?|la+ye|bhejei?n?)|(?:mat|nah?i?n?|nhi|na) (?:(?:le ?)?(?:a+na|a+o|aa?iye(?:ga)?|aa?iyega|la+na|la+o|la+iye(?:ga)?)|bhej(?:na|o|iye|iyega| dena| do| dijiye)|bhi?je?wana|rakh(?:na|o|iye|iyega)|deliver kar(?:na|o|iye))|(?:a+na|bhejna|la+na|deliver karna) (?:mat|nah?i?n?|nhi)|bhej (?:mat|na) (?:dena|do|dijiye)|deliver(?:y)? (?:mat|nah?i?n?|nhi|na) (?:kar(?:na|o|iyega|iye|ei?n|een|wana|wao)|ki+jiye(?:ga)?|kar (?:dena|do|dijiye))|"
    r"(?:vara|anuppa|(?:deliver(?:y)? )?pan+a) ?(?:ve+ndam|ve+nda|ve+nam)|deliver(?:y)? pan+a+(?:dh?ee?|thi|dhi|thee)nga|(?:vara+|anuppa+)(?:dh?ee?|thi|dhi)nga",
    r"(?<![\u0900-\u0963])(?:(?:मत|न|ना) (?:आएं|आएँ|आए|भेजें|भेजे|लाएं|लाए)|(?:मत|न|ना|नहीं) (?:(?:ले )?(?:आना|आओ|आइएगा|आइए|आइयेगा|आइये)|भेजना|भेजो|भेजिएगा|भेजिए|भेज (?:देना|दो|दीजिए)|भिजवाना|लाना|लाओ|लाइएगा|लाइए|रखना|रखो|रखिएगा|रखिए)|(?:आना|भेजना|लाना) (?:मत|नहीं)|डिल[ीि]वर(?:ी)? (?:मत|न|ना|नहीं) (?:करना|करो|करिए|करें|करवाना|कीजिएगा|कीजिए|कीजिये|कर (?:देना|दो|दीजिए)))(?![\u0900-\u0963])|"
    "(?:வர|அனுப்ப|டெலிவரி பண்ண|டெலிவரி செய்ய) ?(?:வேண்டாம்|வேணாம்)|(?:வரா|அனுப்பா|டெலிவரி பண்ணா|டெலிவரி செய்யா)(?:தீங்க|தீர்கள்)")
_WORK = r"(?:office|duty|kaam|college|school|hospital|gaon|meeting|shaa?di|exams?|paper|function|class|interview|pariksha|flight|train|poo?ja)"
_WORK_HI = "(?:ऑफ\u093c?िस|दफ\u093c?्तर|ड्यूटी|काम|कॉलेज|स्कूल|अस्पताल|गाँव|गांव|मीटिंग|शादी|परीक्षा|पेपर|क्लास|इंटरव्यू|फ्लाइट|ट्रेन|पूजा)"
NOBODY_THERE = rx(
    r"(?:no ?one|nobody)(?: (?:there|home|here|who))?(?: (?:to|can|will|would|could))+ (?:receive|take|open|collect|accept|get|pick)|"
    r"(?:ghar|yaha|yahan|koi|main|mai|mein|hum)(?: (?!nah?i|nhi)\w+){0,2} (?:nah?i?n?|nhi) (?:hu|hun|hoon|hoo|hai|hain|hoga|honge|rahega|rahenge|milega|milenge)|"
    r"(?:nah?i?n?|nhi) (?:milung[ai]|milenge|rahung[ai]|rahenge|(?:ho|aa|le|mil) ?pa(?:yega|yegi|ega|egi|unga|ungi|yenge|enge|ta|ti)|ho ?sak(?:ta|ti|ega|egi)|chalega|chalegi|jamega|hoga|hogi)|"
    rf"(?:busy|bahar|baahar|safar|travel|{_WORK})(?: (?:me|mein|mai|pe|par|jaa?na)){{0,2}} (?:hu|hun|hoon|hoo|hai|hain|hoga|rahega|rahung[ai]|rahenge|jaung[ai]|jayenge)|"
    r"(?:ghar|gate|dukaa?n|office)(?: (?:pe|par))? (?:band|bandh|lock(?:ed)?|taa?la)(?: laga)? (?:hai|hoga|rahega|rahegi|rahenge)|"
    r"vee?t+uk+u (?:naa?n |naanga )?varala|(?:iruk+a|vaanga|edukka|vara) ?(?:maa?t+(?:en|om|a+nga)|mudiya(?:th|dh)u)|(?:veetla|veetu?la|yaa?rum|oorla|oorula)(?: \w+)? illai?|(?:busy|veliya|veliyoor\w*|velai\w*|office ?la)(?: \w+)? (?:iruk+(?:en|ken|om|kom|iren|irom)|irup+(?:en|om)|poren|porom)|(?:velai|kalyanam|office|meeting|exam|duty|function) iruk+u\w*",
    r"(?<![\u0900-\u0963])(?:(?:घर|यहाँ|यहां|कोई|मैं|हम)(?: (?!नहीं)[^\s.,;:!?।]+){0,2} नहीं (?:हूँ|हूं|हु|हैं|है|होगा|होंगे|रहेगा|रहेंगे|रह(?:ूँ|ूं)ग[ाी]|मिलेगा|मिलेंगे)|नहीं (?:मिल(?:ूँ|ूं)ग[ाी]|मिलेंगे|रह(?:ूँ|ूं)ग[ाी]|रहेंगे|(?:हो|आ|ले|मिल) पा(?:एगा|येगा|एगी|ऊँग[ाी]|ऊंग[ाी]|एंगे|एँगे)|हो सक(?:ता|ती|ेगा)|चलेग[ाी]|होग[ाी])|"
    rf"(?:व्यस्त|बिज\u093c?ी|बाहर|{_WORK_HI})(?: (?:में|पर|पे|जाना)){{0,2}} (?:हूँ|हूं|हैं|है|होग[ाी]|रहेग[ाी]|रह(?:ूँ|ूं)ग[ाी]|रहेंगे|जा(?:ऊँ|ऊं)ग[ाी]|जाएंगे|जाएँगे)|(?:घर|गेट|दुकान|ऑफ\u093c?िस) (?:बंद|ताला|लॉक) (?:है|होगा|रहेग[ाी]))(?![\u0900-\u0963])|"
    r"(?:இருக்க|வாங்க|எடுக்க|வர) ?(?:மாட்டேன்|மாட்டோம்|மாட்டாங்க|மாட்டார்கள்|முடியாது)|(?:வீட்ல|வீட்டுல|வீட்டில்|யாரும்|ஊர்ல|ஊரில்)(?: (?:யாரும்|நான்|நாங்க))? ?(?:இல்லை|இல்ல)|(?:பிஸி|வெளிய|வேலை|ஆபீஸ்|ஆபிஸ்)[\u0B80-\u0BFF]*(?: [^\s.,;:!?]+)? (?:இருக்கேன்|இருக்கோம்|இருப்பேன்|இருப்போம்|போறேன்|போறோம்)|(?:வேலை|ஆபீஸ்|ஆபிஸ்|மீட்டிங்|கல்யாணம்|எக்ஸாம்|டியூட்டி) ?(?:இருக்குது|இருக்கு)")
_THE_TIME_BESIDE = re.compile(rf"{_TIMES}(?: (?:ko|ke din|ke liye|ke time|ke samay|tak|to|toh|bhi|hi|को|के दिन|के लिए|के समय|के टाइम|तक|तो|भी|ही))*")
_ENDS = re.compile(r" ?(?:$|[.,;:!?।\n]|(?:please|plz|pls|ji|bhai|bhaiya|sir|madam|yaar|ok|okay|sorry|thanks|main|mai|hum|ghar|koi|kyu?n?ki|because|as|since|i|we|pura|poora|din|all|whole|naan|naanga|veetla|yaarum)(?![a-z])|(?:प्लीज|जी|भाई|मैं|हम|घर|कोई|क्योंकि|पूरा|दिन)(?![\u0900-\u0963])|ப்ளீஸ்|நான்|நாங்க|வீட்ல|யாரும்)")
# Between the two may stand "koi", "ladke ko" or "the parcel", but nothing that is a wish, or about something else: "wapas mat bhejna", "don't come late tomorrow".
_NOT_BETWEEN = rx(r"a+na|a+o|aa?iye\w*|aa? ?ja\w*|bhej\w*|la+na|la+o|la+iye\w*|le|de|do|dena|dijiye|kar\w*|deliver\w*|send|come|bring|give|chahiye|free|theek|thik|ok|okay|fine|sahi|chal\w*|hai|hu|hun|hoon|hain|rah\w+|mil\w+|par|pr|lekin|magar|but|and|or|phir|fir|to|toh|aur|"
                  r"so|then|only|late|early|without|before|after|back|with|if|va+nga|va+|anup+\w+|kudu\w*|iru\w*|aana\w*|wapas|vapas|return|cancel|thiru\w+|paas|phone|call|messages?|msg|sms|bahar|home|there|[@#]~*",
                  "आ[\u0900-\u0963]*|भेज|ला[\u0900-\u0963]*|(?<![\u0900-\u0963])(?:ले|दे|दो|कर|पर|तो|पास)(?![\u0900-\u0963])|चाहिए|ठीक|हूँ|हूं|है|रह|मिल|लेकिन|मगर|और|फिर|वापस|रिटर्न|कैंस|வாங்க|அனுப்பு|குடு|கொடு|இரு|ஆனா|திருப்பி|திரும்ப|[@#]")
_ABOUT_ELSE = rx("wapas|vapas|return|cancel|refund|thiru\\w+|paas|phone|call|messages?|msg|sms|[@#]~*", "वापस|रिटर्न|कैंस|पास|மெசேஜ்|மெஸேஜ்|திருப்பி|திரும்ப|[@#]")


def _beside(no: re.Pattern, marked: str, taken: list[tuple[int, int]]) -> list[re.Match]:
    """
    Each "don't come" or "not there" together with the day beside it, in front of it or behind. Behind it, the day has to end what they say:
    in "aaj mat bhejna kal", and in "wapas mat bhejna kal aana", it is the one they want.
    """
    found, times = [], [*_THE_TIME_BESIDE.finditer(marked)]
    for m in no.finditer(marked) if times else ():
        start, end = m.span()
        clause = max(marked.rfind(sign, 0, start) for sign in ".,;:!?।\n") + 1
        before = next((t for t in reversed(times) if clause <= t.start() and t.end() <= start), None)
        behind = next((t for t in times if t.start() >= end), None)
        if before:
            start, between = before.start(), marked[before.end():start]
        elif behind and _ENDS.match(marked, behind.end()):
            if _ABOUT_ELSE.search(" ".join(marked[clause:start].split()[-2:])):
                continue
            end, between = behind.end(), marked[end:behind.start()]
        else:
            continue
        between = re.sub(r"(?<![a-z])(?:(?:ghar|office) (?:pe|par|me|mein)|to (?:my|our|the|this) \w+)(?![a-z])|घर (?:पर|में|पे)", " ", between)
        if no is NOBODY_THERE and _THERE.search(marked, end):
            continue  # "I'm at the office tomorrow, send it there"
        if len(between.split()) < 6 and not re.search(r"[.,;:!?।\n]", between) and not _NOT_BETWEEN.search(between) and not any(a < end and start < b for a, b in taken):
            found.append(re.compile(r"(?s).+").match(marked, start, end))
    return found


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
# "I leave for my shift after lunch", "shaam ko duty pe jata hu", "my exam is in the morning": they are away then. This is only for a part of the
# day: "I leave tomorrow at 10, so before that" is a wish for tomorrow. Who leaves the office or goes home in the evening is at home then.
_NOT_AWAY = r"(?:home|house|flat|place|room|bed|sleep|gate|guard|security|reception|lobby|door|downstairs|neighbou?r\w*)"
_LEAVING = (
    rf"(?:(?:(?:i|we|they|{_FAMILY_IS})(?:'ll|'ve|'d)?(?: (?:will|would|have|has|need|needs|must|should|got|gotta|to|usually|normally|mostly|always|then|also|both|all)){{0,4}}"
    r" (?:leaves?(?: (?:(?:the|my|our) )?(?:home|house|flat|building))?|go(?:es)?(?: (?:out|away|off))?|heads?(?: (?:out|off))?|sets? off|steps? out)|"
    r"(?:he|she)(?: (?:usually|always|also|then)){0,2} (?:leaves(?: (?:home|the house))?|goes(?: out)?|(?:has|needs) to (?:leave|go)))"
    rf"(?: (?:for|to|on)(?: (?:the|my|our|a|an|his|her|some))?(?: (?!(?:{_NOT_AWAY}|the|a|an|this|that|your|any|and|but|so|or|then|come|coming|back|return\w*|get|reach|i|we|he|she|they|till?|until|before|after)(?![a-z]))[a-z'-]+){{1,4}}?)?|"
    rf"(?:my|our|his|her)(?: [a-z'-]+){{0,2}}? {_BUSY_WITH}(?: (?:also|usually|normally|always|only|will)){{0,2}} (?:starts?|begins?|is|are|be))")
_AN_HOUR = r"(?:%+|\d{1,2}(?:[:.]\d\d)?(?: ?(?:am|pm|baje|bje|बजे|manikku|மணிக்கு))?)"
_JUST = rf"(?: (?:right|just|soon|at|in|on|by|from|the|around|only|daily|every ?day|every|each|@~*|{_AN_HOUR})){{0,5}}"
_WORK_ETC_HI = rf"(?:{_WORK_HI}|शिफ\u093c?्ट|जिम|बाज\u093c?ार|मार्केट)"
_WORK_ETC_TA = "(?:ஷிப்ட்|ஷிஃப்ட்|வேலை|டியூட்டி|ஆபீஸ்|ஆபிஸ்|காலேஜ்|ஸ்கூல்|கிளாஸ்|மீட்டிங்|எக்ஸாம்|பரீட்சை)"
LEAVES_THEN = re.compile(
    rf"(?<!can )(?<!could )(?<!should )(?<!shall )(?<!may )(?<![a-z]){_LEAVING}{_JUST} #~*(?: @~*)?|"
    rf"#~*(?: @~*)? {_LEAVING}(?= ?(?:$|[.,;:!?\n]|(?:so|but|and|then|please|because)(?![a-z])))|"
    # "dopahar ko main nikal jata hu", and not "office se shaam ko nikalta hu", "shaam ko ghar chala jaunga"
    r"(?:(?<! se )|(?<=ghar se ))#~*(?: (?:ko|me|mein|mai|main|hum|to|toh|hi|roz|daily|bhi|tak|se|mujhe|hume|hame|humein|hamein|mummy|papa|wife|biwi|@~*|%+|\d{1,2}(?:[:.]\d\d)?(?: baje)?)){0,5}(?: ghar se)?"
    r"(?: (?!(?:ghar|gate|neeche|niche|lene|nah?i?n?|mat|le|mil|aa|se|ho|parcel|order|courier|delivery)(?![a-z]))[a-z]+){0,3}?"
    r" (?:(?:(?:nikal|chal[aei]|office|duty|kaam|college|school|bahar|gym|class|shift|pe|par|ke liye) ja+|nikal)(?:t[aei]|ung[ai]|yenge|enge|n[aei] (?:h|hai|hota|hoti|hoga|padta|padega))(?![a-z])|ja+na (?:hai|h|hoga) (?:bahar|office|duty|kaam|college|school|hospital|bank|gaon))"
    r"(?: (?:h|hu|hun|hoon|hai|hain|mujhe|hume)){0,2}(?![a-z])(?! (?:office|kaam|duty|college|school|shop|dukaa?n) se(?![a-z]))|"
    rf"#~*(?: (?:se|ko|me|mein|mai|to|toh|hi|@~*)){{0,3}} (?:meri|mera|mere|hamari|hamara)(?: [a-z]+)?? {_BUSY_WITH}(?: (?:shuru|start))?(?: (?:hai|h|hoti|hota|hogi|hoga|hain)){{1,2}}(?![a-z])|"
    rf"(?<![a-z])(?:meri|mera|mere|hamari|hamara)(?: [a-z]+)?? {_BUSY_WITH} #~*(?: (?:se|ko|me|mein|ki|ka)){{0,2}}(?: (?:shuru|start))?(?: (?:hai|h|hoti|hota|hogi|hoga|hain)){{1,2}}(?![a-z])|"
    r"(?:(?<! से )|(?<=घर से ))#~*(?: (?:को|में|मैं|हम|तो|ही|से|रोज\u093c?|भी|तक|मुझे|हमें|@~*|%+|\d{1,2}(?:[:.]\d\d)?(?: बजे)?)){0,5}(?: घर से)?"
    r"(?: (?!(?:घर|गेट|नीचे|लेने|नहीं|मत|ले|मिल|आ|से|हो|पार्सल|ऑर्डर)(?![\u0900-\u0963]))[\u0900-\u0963]+){0,3}?"
    rf" (?:(?:निकल|चला|चली|चले|{_WORK_ETC_HI}|बाहर|पर|पे|के लिए) जा(?:ता|ती|ते|ऊँग[ाी]|ऊंग[ाी]|एँगे|एंगे|येंगे|ना (?:है|होता|होगा|पड\u093c?ता))|जाना (?:है|होगा) (?:बाहर|{_WORK_ETC_HI})|निकल(?:ता|ती|ते|ूँग[ाी]|ूंग[ाी]|ेंगे|ना (?:है|होता|होगा|पड\u093c?ता)))"
    rf"(?: (?:हूँ|हूं|है|हैं|मुझे)){{0,2}}(?![\u0900-\u0963])(?! (?:{_WORK_HI}|दुकान) से(?![\u0900-\u0963]))|"
    rf"#~*(?: (?:को|में|से|तो|ही|@~*)){{0,3}} (?:मेरी|मेरा|मेरे|हमारी|हमारा)(?: [\u0900-\u0963]+)?? {_WORK_ETC_HI}(?: (?:शुरू|स्टार्ट))?(?: (?:है|हैं|होती|होता|होगी|होगा)){{1,2}}(?![\u0900-\u0963])|"
    rf"(?:मेरी|मेरा|मेरे|हमारी|हमारा)(?: [\u0900-\u0963]+)?? {_WORK_ETC_HI} #~*(?: (?:को|में|से|की|का)){{0,2}}(?: (?:शुरू|स्टार्ट))?(?: (?:है|हैं|होती|होता|होगी|होगा)){{1,2}}(?![\u0900-\u0963])|"
    rf"#~*{_TAMIL}(?: {_AN_HOUR})?(?: (?!வீட்டுக்|வீட்டிற்|வரு|வந்|{_TAMIL}(?:ருந்து|லேந்து|லந்து)(?![\u0B80-\u0BFF]))[\u0B80-\u0BFF]+){{0,3}}? "
    r"(?:(?:கிளம்பு|போ|(?:கிளம்பி|போய்|போயி)(?:டு|ரு|விடு))(?:வேன்|வோம்|வாங்க)|கிளம்ப(?:ணும்|றேன்|றோம்)|கிளம்புற(?:ேன்|ோம்)|போகணும்)(?![\u0B80-\u0BFF])|"
    rf"#~*{_TAMIL}(?: (?:எனக்கு|என்|எங்களுக்கு))? {_WORK_ETC_TA} (?:இருக்கு|இருக்குது|ஆரம்பிக்கும்|ஆரம்பம்)(?![\u0B80-\u0BFF])|"
    rf"#~*[a-z]*(?: {_AN_HOUR})?(?: (?!(?:vee?t+u?k+u|gate\w*|va\w*|illa\w*|\w*(?:irundh?u|le?r?ndhu|landhu))(?![a-z]))[a-z]+){{0,3}}? "
    r"(?:(?:k[ie]la?mbu?|po|(?:k[ie]la?mbi|poi|poyi?)(?:du|dh?u|ru|vidu))v(?:en|om|aa?nga)|k[ie]la?mb(?:anum|uren|urom|ren|rom)|poganum|poren|porom)(?![a-z])|"
    r"#~*[a-z]*(?: (?:enakku|enaku|en|engalukku))? (?:shift|velai|duty|office|college|school|class|meeting|exam) (?:iruk+u\w*|start aagum|aarambik+um)(?![a-z])")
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
# "Aaj nahi mangal chhod ke kabhi bhi": that no is about today, and not about "any day but Tuesday".
_ANOTHER_DAYS_NO = re.compile(r"[@#]~*[^\s@#]*(?: (?:ko|to|toh|ku|को|तो|भी|also))? ?(?:(?:nah?i?n?|nhi|mat|vendam|venam|venda|mudiya\w*)(?![a-z])|नहीं|मत|வேண்டாம்|வேணாம்|முடியாது)")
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
            if _NOT_INSIDE.search(_ANOTHER_DAYS_NO.sub(" ", re.split(_SO_FAR, marked[:start])[-1]) + " / " + re.split(_SO_FAR, marked[end:])[0]):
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
    refused = [*REFUSES.finditer(marked), *(away := [*AWAY.finditer(marked), *LEAVES_THEN.finditer(marked), *_away_that_day(marked)])]
    for pattern in (DONT_COME, NOBODY_THERE):
        found = _beside(pattern, marked, [m.span() for m in refused])
        refused, away = refused + found, away + (found if pattern is NOBODY_THERE else [])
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


# -- "not tomorrow, the day after that" ------------------------------------------

# "The day after Wednesday": _mark() has written the day as "@~~~", but not "day after" (it is short for "day after tomorrow").
_DAY_AFTER = re.compile(r"(?<![a-z])(?:on )?(?:the |a |one |1 )?day_(?:(?P<back>before)|after) (?=@~*)")
_A_DATE = re.compile(rf"\d{{1,2}} ?(?:(?:st|nd|rd|th|of|tarikh|tareekh|{MONTH})(?![a-z])|/ ?\d|तारीख|ஆம் தேதி|தேதி)")
# One day after the day they have just named, or before it.
_THAT = r"(?: (?:that|it|this)(?![a-z]))"
_NEXT_DAY = re.compile(
    rf"(?<![a-z])(?:on )?(?:(?:the )?(?:very )?(?:next|following) day(?: after)?{_THAT}?|the day after{_THAT}?(?! (?:i|we|he|she|they|you|my|our|your|his|her|the)(?![a-z]))|day after{_THAT}|(?:a|one|1) day (?:later|after){_THAT}?)(?![a-z])|"
    r"(?<![a-z])(?:(?:us|uss|is|iss|usk|isk)[ei]?(?: ?(?:ke|se|k))? )?(?:(?:agl[aei]|next)(?: (?:hi|wal[aei]))? (?:din|day|dn)|(?:baa?d (?:wal[aei]|k[aei])) (?:din|day))(?![a-z])|"
    r"(?:(?:उस|इस) ?(?:के|से) )?(?:अगले (?:ही )?दिन|बाद (?:वाले|के) दिन)(?![\u0900-\u0963])|"
    r"(?:அதுக்கு |அதற்கு |அதுக்கும் |இதுக்கு )?(?:அடுத்த (?:நாள|தின)|மறு ?(?:நாள|தின))[\u0B80-\u0BFF]*|(?<![a-z])(?:adh?u?k+u |athuk+u |atharku )?(?:adu?t+h?h?a|maru) ?na+l[a-z]*|"
    rf"(?P<earlier>(?<![a-z])(?:on )?(?:the )?(?:previous day|day before{_THAT}?)(?! (?:i|we|he|she|they|you|my|our|your|the|yesterday)(?![a-z]))(?![a-z])|(?<![a-z])(?:(?:us|is)[ei]?(?: ?(?:ke|se|k))? )?ek din p[aeh]+le(?![a-z])|"
    r"(?:(?:उस|इस) ?(?:के|से) )?एक दिन पहले|(?:அதுக்கு |அதற்கு )?(?:முந்தின|முந்தைய|முதல்) நாள[\u0B80-\u0BFF]*|(?:அதுக்கு |அதற்கு )?ஒரு நாள் முன்[\u0B80-\u0BFF]*)")


def _last_named(text: str, marked: str) -> date | None:
    """The day they named last, if it is not one in the past ("kal nahi aaye the")."""
    for m in reversed([*re.finditer("@~*", marked)]):
        word = text[m.start():m.end()]
        if (day := find_day(word)) and not (KAL.fullmatch(word) and THEN_IT_WAS.match(text, m.end())):
            return dates.today() if day == dates.today() + timedelta(days=7) else day  # "not on Monday", said on a Monday
    return None


def the_day_after(text: str, known: date | None = None) -> str:
    """
    The message with the date for "the day after that" and "uske agle din". `known` is the day that we have proposed or
    booked: "make it the next day" means the one after it. If no day is known, "the next day" is tomorrow, as find_day() has it.
    """
    low = text.lower()
    if len(low) != len(text):
        return text
    while m := _DAY_AFTER.search(marked := _mark(re.sub(r"(?<![a-z])day (?=(?:after|before) )", "day_", low))):
        end = re.compile("@~*").match(marked, m.end()).end()
        day = _last_named(low[m.end():end], marked[m.end():end])
        if not day:
            break
        text = text[:m.start()] + _by_name(day + timedelta(days=-1 if m["back"] else 1), low) + text[end:]
        low = text.lower()
    if _NEXT_DAY.search(low):  # "22 ko nahi, uske agle din"
        soon = {str((dates.today() + timedelta(days=n)).day) for n in range(8)}
        text = re.sub(r"(?<![\w/.,-])(\d{1,2})(?= (?:ko|को) )", lambda m: f"{m[1]}th" if m[1] in soon else m[1], text)
        low = text.lower()
    start = 0
    while m := _NEXT_DAY.search(low, start):
        start = m.end()
        if day := _last_named(low[:m.start()], _mark(low[:m.start()])) or known:
            name = _by_name(day + timedelta(days=-1 if m["earlier"] else 1), low)
            text = text[:m.start()] + name + text[m.end():]
            low, start = text.lower(), m.start() + len(name)
    return text


def _by_name(day: date, beside: str) -> str:
    """"wednesday", or "23 dec" if they name another date too: beside a date, a weekday only says which one it is."""
    ahead = (day - dates.today()).days
    if 0 < ahead < 8 and not _A_DATE.search(beside):
        return "monday tuesday wednesday thursday friday saturday sunday".split()[day.weekday()]
    return "today" if ahead == 0 else f"{day.day} {MONTHS.split('|')[day.month - 1]}"


_OUR_VISIT = re.compile(
    r"(?<![a-z])(?:(?:do not|don'?t)(?: \w+){0,2}? (?:come|deliver|send|bring|visit|attempt|try|want|need)|no (?:deliver|attempt|visit)\w*|skip|avoid|forget|leave out|rule out|"
    r"mat|ve+n(?:da|a)m|va?ra+dh?ee?nga|anuppa+dh?ee?nga)(?![a-z])|"
    rf"^not {_TIMES}$|{_TIMES}(?: (?:ko|को))? (?:nah?i?n?|nhi|नहीं)$|मत(?![\u0900-\u0963])|வேண்டாம்|வேணாம்|தீங்க|தீர்கள்")


def forbids_the_visit(text: str) -> bool:
    """"Don't come tomorrow", and not "I won't be home tomorrow": who says that may still have a guard who takes the parcel then."""
    marked = _mark(text)
    return bool(_beside(DONT_COME, marked, [])) or any(_OUR_VISIT.search(m.group()) for m in REFUSES.finditer(marked))


def _away_that_day(marked: str) -> list[re.Match]:
    """
    "Tomorrow is Christmas, we'll be at church": the day in one part of the message, and that they are away in the next.
    What only says that the day suits, or speaks of the delivery or its address, makes it a wish.
    """
    return [m for m in DAY_THEN_AWAY.finditer(marked)
            if set(WORDS.findall(m["said"].replace("'", ""))) - PLAIN - HELLO and not any(wish.search(m["said"]) for wish in (ABOUT_DELIVERY, FINE, _ADDRESS))]


# -- hours: "before 5", "5 baje ke baad mat aana", "at work till 5" --------------

# The hour they name is where their time starts or ends, and not when they want us.
HOUR = re.compile(rf"(?<![\w/:.,-])(\d{{1,2}})(?:[:.][0-5]\d)?(?![\d/]){NOT_AN_HOUR}(?: ?(am|pm|a\.m\.?|p\.m\.?|o'?clock|noon|baje|bje|बजे|mani|மணி))?|(?<![a-z])noon(?![a-z])")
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


_DAY_BETWEEN = re.compile(r"(?<![a-z])(?P<edge>by|before|after|till?|until) (?P<day>@~*) (?:at )?(?=%)")  # "by tomorrow noon"
_IS_THERE_BY = re.compile(r"(?<![a-z])(?:home|back|free|available|there|here|done|over|(?:reach|return|finish)\w*) (?:@~* )?$")  # "home by 6"
_GET_IT_BY = re.compile(r"(?<![a-z])(?:(?:get|bring|deliver|send|drop|want|need|have) (?:it|this|that|(?:the|my) \w+)(?: \w+)? (?:home|back|there|here|done|over|delivered)|(?:it'?s|it is|be) (?:done|over|delivered)) (?:@~* )?$")


# "Dopahar 1 baje", "1 in the afternoon", "tomorrow afternoon before 1": the part of the day beside the hour says which "1" it is.
_PART_BESIDE = (re.compile(rf"(?P<part>#~*){_TAMIL}(?: (?:ke|के))?(?P<loose>(?: (?:ko|me|mein|mai|को|में))?(?:,? (?:but|only|lekin|magar|par|sirf))?[ ,]*)$"),
                re.compile(r" ?(?:(?:in the|this|ko|को|@~*(?: in the)?) )?(?P<part>#~*)(?P<loose>)"))


def _mostly_over(slot: str, hour: int, loose: bool) -> bool:
    """
    Whether that part of the day hardly helps somebody who is there until this hour: the afternoon until 1, the evening until 5.
    "Dopahar 2 baje" is only a way to say 2 pm, so half of the part is too little. Who wants "the afternoon, but before 2" has named it.
    """
    begins = max((end for end in dates.SLOT_ENDS.values() if end < dates.SLOT_ENDS[slot]), default=24)
    return begins <= hour <= begins + (dates.SLOT_ENDS[slot] - begins) / (4 if loose else 2)


def _plain_hours(text: str) -> str:
    """The message with "before 5", "5 baje ke baad mat aana" and "at work till 5" written as the part of the day that suits them."""
    if not _EDGE_WORD.search(text):
        return text
    that = _BEFORE_THAT.search(text)
    if that and (hours := [*HOUR.finditer(text, 0, that.start())]):
        slot, marks = _over_by(hours[-1], text, "before"), "%" * len(hours[-1].group())
        marked = text[:hours[-1].start()] + marks + text[hours[-1].end():that.start()]
        whole = next((m for m in EDGE_OF_DAY.finditer(marked) if marks in m.group()), hours[-1])
        text = f"{text[:whole.start()]} {text[whole.end():that.start()]} {slot} {text[that.end():]}"
    elif that and (leaving := [*LEAVES_THEN.finditer(marked := _mark(text[:that.start()]))]):  # "I leave in the evening, so before that"
        part = [*re.finditer("#~*", marked[:leaving[-1].end()])][-1]
        text = f"{text[:that.start()]} {_next_to(find_slot(text[part.start():part.end()]), 'before')} {text[that.end():]}"
    marked = _mark(HOUR.sub(lambda m: "%" * len(m.group()), text))
    if m := _DAY_BETWEEN.search(marked):
        text, marked = (f"{t[:m.start()]}{t[m.start('day'):m.end('day')]} {m['edge']} {t[m.end():]}" for t in (text, marked))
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
        elif marked.startswith("by", start) and _IS_THERE_BY.search(marked[near[0]:start]) and not _GET_IT_BY.search(marked[near[0]:start]):
            edge = "after"  # "home by 6"
        at = re.search(_AT, m.group())
        hour = HOUR.fullmatch(text[start + at.start():start + at.end()])
        for beside in (_PART_BESIDE[0].search(marked, *near), _PART_BESIDE[1].match(marked, end)) if hour and edge == "before" else ():
            loose = beside and (beside["loose"].strip() or (beside.end() == start and marked[start] != "%"))
            if beside and _mostly_over(find_slot(text[beside.start("part"):beside.end("part")]), _hour(int(hour[1] or 12), hour[2] or "", False), bool(loose)):
                text, marked = (t[:beside.start("part")] + " " * len(beside["part"]) + t[beside.end("part"):] for t in (text, marked))
        slot = _over_by(hour, text, edge) if hour else _next_to(find_slot(text[start + at.start():start + at.end()]), edge)
        if lead:
            start = lead.start()
        if then:
            end = then.end()
        others = f"{marked[:start]} / {marked[end:]}"
        away = [part for pattern in (AWAY, LEAVES_THEN) for gone in pattern.finditer(marked) for part in _named(text, marked, *gone.span())]
        named = "#" in _NOT_THAT_PART.sub(" ", LEAVES_THEN.sub(" ", AWAY.sub(" ", others))) or any(part.endswith(slot) for part in away)
        if not (lead or then) and (named or (edge == "after" and "%" in others)):
            continue  # "tomorrow evening, before 8", "at work in the morning, so before 1", "home by 6, so 7 is fine"
        if named or (EDGE_OF_DAY.search(others) if m.lastgroup == edge == "before" else "%" in others):
            slot = ""  # "tomorrow evening, but not after 8", "after 12 and before 5", "home by 2, and there till 3"
        day = lead["day"] or "" if lead else ""
        kept = text[lead.start("day"):lead.end("day")] if day else ""
        text = f"{text[:start]}{kept} {slot} {text[end:]}"
        marked = f"{marked[:start]}{day} {'#' + '~' * (len(slot) - 1) if slot else ''} {marked[end:]}"
    return text


_NIGHT = rx("night|raat", "रात|இரவு|ராத்திரி")
_LEAD = re.compile(r"(?<![a-z])(?P<edge>after|post|past|before|by|at|around|about|between|from|till?|until) $")
_THEN = re.compile(r" ?(?:(?P<after>(?:ke )?baa?dh?(?![a-z])|के बाद|onwards|க்கு மேல|க்கு அப்புறம்|mela?(?![a-z])|kku mela?(?![a-z]))|se p[aeh]+le|से पहले|tak(?![a-z])|तक|(?:to|se|-|से) ?\d)")


def named_hour(text: str) -> str:
    """"named" if they name an hour, "odd" if it is one that no part of the day covers: "after 8", "10 pm", "raat 9 baje", "6 am"."""
    found = ""
    for m in HOUR.finditer(text):
        lead, then = _LEAD.search(text[:m.start()]), _THEN.match(text, m.end())
        if not (m[2] or lead or then):
            continue
        after = bool(lead and lead["edge"] in ("after", "post", "past") or then and then["after"])
        hour = _hour(int(m[1] or 12), m[2] or "", after)
        if 7 <= hour <= 12 and _NIGHT.search(text):
            hour += 12
        starts = after or not (lead and lead["edge"] in ("before", "by", "till", "til", "until") or then and not then["after"])
        found = "odd" if starts and (hour < 8 or hour >= dates.SLOT_ENDS["evening"] - after) else found or "named"
    return found


def _over_by(m: re.Match, text: str, edge: str) -> str:
    """The part of the day that is over by that hour, or for "after" the one it is in."""
    hour = _hour(int(m[1] or 12), m[2] or "", edge == "after")
    if edge == "after":
        return _part_of_day(hour)
    return next((slot for slot in reversed(dates.SLOTS) if dates.SLOT_ENDS[slot] <= hour), dates.SLOTS[0])


def _next_to(slot: str, edge: str) -> str:
    """"Before the evening" is the afternoon, "not before the evening" the evening itself."""
    return dates.SLOTS[max(0, dates.SLOTS.index(slot) - 1)] if edge == "before" else slot
