"""
What did the customer say? Rules for English, Hinglish, Hindi and Tamil.

`understand()` turns one message into an `Understanding`. It never decides what
to do about it: that is agent.py. It has no AI and no network, so the same
message always gives the same answer and every rule can be tested. A message
that is still `puzzling` afterwards may be read by an AI model: reader.py.
"""
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from difflib import SequenceMatcher

from .when import (
    ANY_TIME,
    DAY_IN_A_NAME,
    GREETING,
    MONTHS,
    MONTHS_INDIC,
    NEGATION,
    NO_HURRY,
    NO_PROBLEM,
    NONE_OF_THEM,
    RELATIVE,
    SAME_TIME,
    SLOT_WORDS,
    WEEKDAYS,
    find_day,
    find_slot,
    plainly,
    without_refused,
)
from .words import ABOUT_DELIVERY, FINE, HELLO, NOT_WORDS, PLAIN, SAYS_LATER, WORDS, rx


@dataclass
class Understanding:
    language: str | None = None          # en, hinglish, hi, ta; None if it could be any
    stop: bool = False
    asks_to_stop: bool = False           # "leave me alone": not the word STOP, so we ask for it
    abuse: bool = False
    wants_human: bool = False
    wrong_number: bool = False
    already_paid: bool = False
    already_has: bool = False            # "I already got this parcel"
    asks_which_order: bool = False       # what it is, who we are, how much, when it comes
    asks_discount: bool = False
    rto: bool = False
    prepaid: bool = False
    pays_cash: bool = False              # "not online", "I will pay cash"
    new_address: bool = False            # "my address is wrong", without the right one
    new_time: bool = False               # "reschedule it", without saying when
    new_slot: bool = False               # "not in the evening", without saying when then
    wants_change: bool = False           # "change it", without saying what
    no_other_address: bool = False       # "this is the only address I have"
    address_is_right: bool = False
    off_topic: bool = False              # a question about something else
    yes: bool = False
    no: bool = False
    besides_yes: set[str] = field(default_factory=set)  # words that are neither a yes, nor polite, nor a day or time
    keeps_order: bool = False            # "don't cancel", or the AI read that they still want it
    wants_it: bool = False               # "I still want the parcel"
    day: date | None = None
    slot: str | None = None
    maybe_day: date | None = None        # a day in a question that may be about something else: "will it rain tomorrow?"
    several_times: bool = False          # "not today, tomorrow": two days or times, and we took the one that fits
    asks_what: bool = False              # "how much do I have to pay?", with or without a wish in the same message
    refused: set[str] = field(default_factory=set)  # what does not suit them: "2026-12-25", "evening" or "2026-12-25 evening"
    none_of_them: bool = False           # "none of these days"
    same_time: bool = False              # "Thursday, same time"
    any_time: bool = False               # "any time", "as soon as possible"
    address: dict[str, str] = field(default_factory=dict)  # line1, landmark, pincode
    unknown: set[str] = field(default_factory=set)         # words that mean nothing to these rules
    about: str = ""                      # a question on the side, one of knowledge.ABOUT. Only a reader finds it

    @property
    def is_request(self) -> bool:
        """Something about the delivery that we can act on."""
        return bool(self.day or self.slot or self.any_time or self.rto or self.prepaid
                    or self.address or self.address_is_right or self.new_address or self.new_time or self.new_slot)

    @property
    def asks_something(self) -> bool:
        """A question that we answer before we repeat our own."""
        return self.asks_which_order or bool(self.about)

    @property
    def puzzling(self) -> bool:
        """There are words we do not know, and at most a yes or a no besides them."""
        understood = (self.is_request or self.keeps_order or self.wants_change or self.stop or self.asks_to_stop or self.abuse
                      or self.wants_human or self.wrong_number or self.already_paid or self.already_has or self.asks_which_order or self.asks_discount
                      or self.none_of_them)
        return bool(self.unknown) and not understood


# -- language -----------------------------------------------------------------

HINGLISH = rx("hai|hain|nahi|nahin|nhi|kal|parso|parson|subah|shaam|sham|dopahar|haan|kya|karo|kar|kiya|"
               "bhej|bhejo|bhej do|mein|mai|ghar|chahiye|mat|aaj|theek|thik|bhaiya|bhai|abhi|wapas|galat|"
               "paas|toh|raha|rahe|mera|mujhe|tum|aap|kaun|ek|accha|acha|sahi|lunga|lungi|baje|tha|thi|"
               "wala|karna|aana|aao|jao|dena|nahi tha|ji|hoon|hu|aur|lekin|somvar|shaniwar|ravivar|"
               "kab|kahan|kidhar|kis|kisi|koi|kyu|kyun|kaise|kitna|kitne|meri|aapka|aapko|pata|badal|badlo|batao|"
               "aayega|ayega|aayegi|ayegi|aaoge|aayenge|milega|milegi|hoga|hogi|rakho|chalega|dijiye|kijiye")
TAMIL_ROMAN = rx(r"naalai\w*|nalai\w*|kaalai\w*|maalai\w*|kaasu|illa|ippo|appo|apo|pan+uren|panren|panlaam?a?|anup+u\w*|vaangi\w*|konjam|kammi|ennaku|thappu|maathanum|maathunga|"
                  r"pakkathula|pesanum|nandri|romba|podhum|kidaikka\w*|kodunga|sonna\w*|idhu|adhu|venumnga|pannalaam|anna(?:i)?ku|vendam|venum|vendum|seri|aama|aamam|illai|"
                  "innaiku|indru|vaanga|anuppunga|enaku|enakku|mathiyam|marunaal|"
                  "epo|eppo|eppodhu|varum|varuma|varuvinga|varuveenga|enga|neenga|yaaru|venda|irukku|iruku|"
                  "kudunga|pannunga|mudiyathu|mudiyadhu|sollunga")
ENGLISH = rx("the|is|are|i|you|my|it|please|can|will|not|this|tomorrow|today|want|come|deliver|yes|"
              "address|what|send|give|and|near|landmark|cancel|order|never|return|online")


ANY_LANGUAGE = set("yes no ok okay please thanks stop online return cancel".split())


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
    if set(WORDS.findall(low)) <= ANY_LANGUAGE:
        return None  # we ask for a "YES" in Hinglish too
    return "en" if ENGLISH.search(low) else None


# -- intents ------------------------------------------------------------------

STOP_ALONE = re.compile(r"(?:please |pls |just |ok |yaar |bhai )*(?:stop(?: stop)*|unsubscribe(?: me)?|opt out|स्टॉप|ஸ்டாப்)(?: (?:it|now|please|pls|all|sir|madam|bhai|bro|yaar|ji|karo|kar do|करो|கரோ))*")
# An opt-out cannot be undone. So one of these must be a clause of its own, with only the words in AROUND_STOP beside it.
STOP_PHRASE = rx(
    r"stop (?:sending|messaging|texting|contacting|spamming|writing|these|this chat|(?:the |all |your )?(?:messages?|msgs?|texts?))|"
    r"(?<!you )(?<!they )(?<!courier )(?<!boy )(?<!guys )(?<!he )(?<!i )(?:do not|don'?t|never) (?:message|text|msg|contact|whatsapp|send (?:me |us )?(?:any |more |these |such )*(?:messages?|msgs?|texts?))|"
    r"(?:do not|don'?t) want (?:to (?:get|receive) )?(?:any |more |these |your |such )*(?:messages?|msgs?|texts?)|no more (?:messages?|msgs?|texts?)|"
    r"(?:remove|take|delete) (?:me|my number) (?:from|off)|unsubscribe|opt(?: me)? out|"
    r"(?:messages?|msgs?) (?:mat|na|band|bandh|nahi) (?:karo|kar do|kro|karna|karein|karen|kariye|kijiye|bhejo|bhejna|bhejein|bhejiye)|(?:messages?|msgs?) nah?i?n? chahiye|(?:mat|na) bhej\w* (?:messages?|msgs?)|"
    r"(?:bhejna|karna) (?:band|bandh) (?:karo|kar do|kijiye)|(?:band|bandh) (?:karo|kar do|kijiye|kro) (?:ye |yeh |ab |apne )?(?:messages?|msgs?|sms)",
    r"(?:मैसेज|संदेश|मेसेज)\s*(?:(?:मत|न|ना)\s*(?:भेज|कर)\S*|(?:बंद|बन्द)(?:\s*(?:कर|कीजिए)\S*)?)|(?:भेजना|करना)\s*(?:बंद|बन्द)\s*(?:कर|कीजिए)\S*|"
    r"(?:செய்தி|மெசேஜ்)\S*\s*(?:அனுப்பாதீர்கள்|அனுப்ப வேண்டாம்|அனுப்பாதே|அனுப்பாதீங்க|பண்ணாதீங்க|பண்ண வேண்டாம்|நிறுத்து\S*)|அனுப்புவதை நிறுத்து\S*")
AROUND_STOP = set("""
    me us my number this that these those any more again anymore ever now on from off here list whatsapp chat message messages msg msgs text texts sending
    just so but you your i said told already asked want not interested no stop at
    mujhe mujhko mere mera pe par se hame humko aur ab abhi aage se dobara phir fir kabhi koi bhi ye yeh sab aap log kripya na plz bhejna karna
    मुझे हमें अब आगे से दोबारा फिर कभी और कोई भी ये सब आप लोग मैसेज भेजना करना எனக்கு இனி இனிமே இனிமேல் இனிமேலும் இந்த எந்த மெசேஜ் செய்தி ப்ளீஸ்""".split())
# "Don't message me at night" and "leave me alone" may mean less than that. They lead to "Reply STOP to stop these messages".
SOFT_STOP = rx(r"leave me alone|(?<!\w )(?:band|bandh) (?:karo|kar do|kijiye)|(?:do not|don'?t|stop) (?:bother|disturb|trouble)(?:ing)? me", "^\\s*(?:बंद|बन्द) (?:करो|कर दो|कीजिए)|எனக்கு தொந்தரவு (?:செய்ய|பண்ண)|मुझे (?:परेशान|तंग) (?:मत|न) कर")
CLAUSE = re.compile(r"[.,;:!?\n।]+|(?<![a-z])(?:and|aur|or|ya)(?![a-z])|और|மற்றும்")

ABUSE = rx(
    r"idiots?|useless|stupid|fools?|bloody|f+u+c+k\w*|f\*+\w*|shit\w*|bastards?|assholes?|bitch|morons?|go to hell|"
    r"worst|pathetic|rubbish|nonsense|wast(?:e|ing) (?:of )?(?:my )?time|shut up|get lost|clowns?|jokers?|disgusting|horrible|shame on|shameless|ghatiya|bha+d me(?:in)?|sharam|"
    r"pagal|bekaa?r|bakwaa?s|chutiy\w*|madarchod|bh?enchod|gaa?ndu?|harami|kutt[ae]|kamin[ae]|nikamm[ae]|"
    r"dimaag mat|dimag mat|time ?pass mat|pareshan mat|tang mat|baar baar message|bar bar message|saale?|chor(?: ho| hai|i)?|loot(?: rahe)?",
    r"बेकार|पागल|बकवास|परेशान मत|हरामी|कुत्त|कमीन|घटिया|शर्म|चोर|चूतिय|निकम्म|भाड़ में|दिमाग मत|லூசு|அறிவு? ?(?:கெட்ட|இல்ல)|அறிவே இல்ல|மடைய|பயனற்ற|தொல்லை|முட்டாள்|நாயே|திருடர்|திருட்டு|கேவல|எரிச்சல்")
# "bewakoof" is an insult, and also the name of a brand (Bewakoof) in this pilot.
BEWAKOOF = rx("bewakoof|bevkoof|bewkoof", "बेवकूफ|बेवक़ूफ़")

HUMAN = rx(r"(?:human|real person|customer care|help|supervisor|manager)|(?:connect|transfer) me|call me|call kar(?:o|na|iye|ein)|(?:talk|speak) (?:to|with) (?:an? )?(?:agent|someone|person|human)|"
            r"(?:kisi|insaan|aadmi|banda|bande) se baat.*|kisi \w+ se baat.*|(?:kisi|insaan|aadmi|banda|bande) (?:\w+ )?se (?:phone|call) \w+|(?:phone|call) kar(?:wa|a)\w*|baat kar(?:ni|na|wa|ao)(?: .*)?|(?:actual|live) (?:person|agent)|representative|"
            r"(?:manushan|aal|officer|yaaravadhu|yaravathu)\w* (?:\w+ )?(?:kitta )?pesa\w*",
            r"किसी (?:\S+ )?से बात|आदमी से बात|इंसान|मैनेजर|अधिकारी|कस्टमर केयर|मदद चाहिए|மனிதரிடம்|மனுஷ|மேனேஜர்|ஆபீஸர்|ஆபிசர்|கஸ்டமர் கேர்|யாரிடமாவது பேச|யார்கிட்டயாவது பேச|உதவி வேண்டும்|உதவி வேணும்")
WRONG_NUMBER = rx("wrong number|wrong person|galat number|not my number", "गलत नंबर|ग़लत नंबर|தவறான எண்|ராங் நம்பர்")
ALREADY_PAID = rx(r"already paid|paid already|i (?:have )?paid|payment (?:ho gaya|kar diya|done|is done)|pay kar diya|paise de diye",
                   "पैसे दे दिए|भुगतान कर दिया|पेमेंट कर दिया|பணம் செலுத்திவிட்டேன்|பணம் கட்டிவிட்டேன்")
# "I already got this parcel". The TMS says that it never came, so a person has to look at it.
# Not "got your message", nor "got it" (an "ok"), nor "the parcel came but I was out".
_THING = r"(?:parcel|order|package|packet|courier|product|item)(?!'|s? (?:details?|number|no|id|confirm\w*|cancel\w*|message|sms|msg|call|link|status|update|otp|e?mail|info\w*))"
_COURIER = r"from (?:the |your |my )?(?:courier|delivery|boy|guy|man|office|hub|guard|security|reception|neighbou?r|watchman)"
HAS_IT = rx(
    rf"(?:got|received|recieved|collected|picked up|took|accepted)(?: already)? (?:the|my|this|that|your|our) (?:\w+ )?{_THING}|"
    r"already (?:got|received|recieved|have|has|collected|took|taken|accepted) (?:it|this|that)(?! from)|(?:got|received|recieved|have|has) (?:it|this|that) already|"
    rf"(?:got|received|recieved|collected|took) (?:it|this|that) (?:yesterday|last \w+|on \w+day|this morning|(?:a few|two|three|\d) (?:days?|weeks?) (?:ago|back)|{_COURIER})|already (?:got|received|collected|took) (?:it|this) {_COURIER}|"
    rf"(?:it|this|{_THING}|delivery)(?: (?:has|was|is|had|already)|'s)+(?: been| already)* (?:delivered|received|collected|arrived|reached|come|came|done|completed)(?! (?:by|before) (?:\d|noon|lunch|then|\w+day|tomorrow|(?:the )?(?:morning|afternoon|evening)))|"
    r"(?:already delivered|delivered already)(?! (?:\w+ )?(?:other|another|one)(?![a-z]))|you (?:guys |people )?(?:have |had )?delivered (?:it|this|(?:the|my) (?:parcel|order))|"
    r"(?:gave|handed|delivered) (?:it|this|(?:the|my) (?:parcel|order))(?: over)? (?:to )?(?:me|us|my \w+)|(?:says|shows?|showing|marked(?: as)?|status(?: is)?) (?:it (?:is|was) )?delivered|"
    rf"(?:it|this|{_THING})(?:'s| is| was)(?: already)? with (?:me|us)|have (?:it|(?:the|my|this) (?:parcel|order)) (?:already|with me|at home)|"
    rf"(?:parcel|saa?m+aa?n|packet|courier|product|item|{_THING})(?: \w+){{0,4}}? (?:mil|pah?u?n?ch|(?:deliver|receive) (?:ho|kar)) (?:ga?y[aie]|gy[aie]|chuk[aie]|liya)|"
    r"(?:parcel|saa?m+aa?n|packet|order|delivery)(?: \w+){0,4}? (?:aa (?:ga?y[aie]|gy[aie]|chuk[aie])|(?:le|de) (?:liya|li|chuk[aie]))|parcel(?: \w+){0,3}? de (?:ga?y[aie]|gy[aie]|diya)|delivery(?: \w+){0,2}? (?:mil|ho) (?:ga?y[aie]|gy[aie]|chuk[aie])|"
    r"(?:already|(?:pehle|pahle|kal|parso) (?:hi|to)|mujhe(?: toh?)?) mil (?:ga?y[aie]|gy[aie]|chuk[aie])|mil (?:ga?y[aie]|gy[aie]|chuk[aie])(?: \w+){0,3} (?:kal|parso|pehle|pahle|already)|"
    r"(?:parcel|order|delivery|porul|already|munnadiye|yerkanave|nethu|nethe)(?: \w+){0,3}? (?:v[ae]a?n(?:dh?|th)[aiu]*(?:duchu|dhuchu|ruchu|chu|ttadhu)|k[ie]da?ich[aiu]*(?:duchu|dhuchu|ruchu|chu)|vaangi?(?:t+en|t+om|yachu))",
    r"(?:पार्सल|सामान|पैकेट|डिलीवरी|डिलिवरी|ऑर्डर|आर्डर|कूरियर)(?: \S+){0,4}? (?:मिल|आ|पहुँच|पहुंच|डिलीवर हो|रिसीव (?:हो|कर)|ले) (?:गय|गई|चुक|लिय)|(?:डिलीवरी|डिलिवरी)(?: \S+){0,2}? हो (?:गई|गयी|चुक)|"
    r"(?:कल ही|परसों ही|पहले ही|मुझे(?: तो)?) मिल (?:गय|गई|चुक)|(?:பார்சல்|ஆர்டர்|பொருள்|டெலிவரி|ஏற்கனவே|முன்னாடியே|நேத்தே|நேத்து|நேற்று)\S*(?: \S+){0,3}? "
    r"(?:கிடை(?:ச்சி|ச்சு|ச்சா|த்து ?விட்ட|த்தாச்சு|ச்சது|த்தது)|வந்(?:துடு|திடு|துரு|திரு|தாச்சு|து ?விட்ட)|வாங்கி(?:ட்டேன்|ட்டோம்|யாச்சு))")
_CAME = re.compile(r"(?<![a-z])(?:came|come|arrived|reached|aa g)|आ गय|வந்")
_OUT = rx(r"but|when|while|nobody|no one|lekin|magar|jab|not (?:home|there|in)|out|missed|nah?i?n? th[aie]", "लेकिन|मगर|जब|नहीं थ|ஆனா|இல்ல")
_NOT_YET = rx(r"not|never|nobody|no one|nothing|hardly|when|once|if|after|until|till|unless|soon as|will|would|nah?i?n?|agar|agr|jab|jaise|message|msg|sms|link|otp|call|phone|"
               r"(?:have|has|did|is|was) (?:i|we|you|he|she|they|it|(?:the|my|this) \w+)", "n't|नहीं|अगर|जब|मैसेज|लिंक|कॉल|மெசேஜ்|லிங்க்|கால்")
_HAS_IT_COME = re.compile(r"\s*(?:hai |h |है )?(?:(?:kya|क्या)(?![a-z\u0900-\u0963])|(?:na|naa|ना|न)?\s*\?)")  # "delivery ho gayi kya?", "parcel aa gaya?"
ASKS_IF_IT_CAME = rx(r"(?:has|have|is|was|did) (?:(?:my|the|this) )?(?:it|parcel|order|package|delivery)(?: already)? (?:been )?(?:come|came|arrived?|delivered|reach(?:ed)?)(?: (?:yet|already|or not|yesterday|today))*(?= *(?:\?|$))|"
                      r"(?:parcel|order|delivery|saa?ma+n)(?: \w+)? (?:aaya|aayi|hui|hua|mila) (?:kya|ya nah?i?n?)")
WHICH_ORDER = rx(r"who (?:is|are) (?:this|you)|(?:do not|don'?t|can'?t) (?:remember|recall) (?:ordering|placing|buying)|(?:which|what) (?:order|parcel|product|item)|what (?:did|have) i order(?:ed)?|what(?:'?s| is) (?:this|it|(?:in|inside) (?:it|this|that|(?:the|my|this) (?:parcel|order|package|packet|box)))|"
                  r"(?:is|us|iss|parcel|packet|order) ?(?:me|mein|main) kya (?:hai|h)|kaun ho.*|"
                  r"kaun ?sa (?:order|parcel)|konsa (?:order|parcel)|kis cheez ka|how much (?:is it|do i|to pay|should).*|kitne paise|kitna",
                  "कौन ?सा (?:ऑर्डर|पार्सल|सामान)|क्या सामान|என்ன (?:ஆர்டர்|பார்சல்|பொருள்)|आप कौन|कितने पैसे|कितना देना|எந்த ஆர்டர்|நீங்கள் யார்|எவ்வளவு")
WHEN_WHERE = rx(
    r"when (?:will|is|are|can|does|do) (?:\w+ ){1,4}?(?:come|coming|arriv\w*|deliver\w*|reach\w*|get|here)|when (?:is|will) (?:the |my )?(?:delivery|parcel|order)|"
    r"where(?:'?s| is| are) (?:it|you|my|the)(?: \w+)?|(?:is|are) (?:it|you|he|they) (?:coming|arriving|delivering)|(?:which|what|kaun ?si|konsi|kis) company|"
    r"kab (?:tak |tk )?(?:a+y?en?g[aie]\w*|a+o ?ge|mileg[aie]\w*|pah?unche?g[aie]|hog[ai]|deliver\w*)|(?:order|parcel|delivery) kab|(?:kahan|kaha|kidhar)(?: \w+)? (?:hai|he|h)|"
    r"epp?o(?:dhu|thu)? (?:varu\w*|kedaikkum|kidaikkum|delivery)|enga (?:irukku|iruku)|yaa?ru? (?:neenga|nee)|neenga yaa?ru?",
    r"कब (?:तक )?(?:आ[एओय]|मिलेग|पहुँचेग|पहुंचेग|होग|डिलीवर)|कह(?:ाँ|ां) (?:है|हैं|तक|पहुँच|पहुंच)|எப்(?:போது|போ|ப) (?:வரு|கிடைக்கு|டெலிவரி)|எங்கே? (?:இருக்|உள்ள)")
DISCOUNT = rx(r"discounts?|refunds?|cash ?back|coupons?|(?:reduce|lower|decrease) (?:the |my )?(?:price|amount|rate|bill)|(?:reduce|cut) (?:by |rs\.? ?|₹ ?)*\d+|money back|\d+ (?:rs |rupees |rupaye )?(?:me|mein) (?:de do|dedo|doge|dena|milega)|"
               r"(?:rate|price|vilai) (?:\w+ )?(?:kammi|korai|kurai)\w*|kammi pannu\w*|(?:less|kam) price|price kam|charges? (?:maaf|hata\w*|mat lo)|waive|\d+ ?% off|(?:rs|rupees|rupaye|rupay|money|₹) off|\d+ off|free delivery|(?:for )free (?:of cost|me|mein)|free (?:me|mein)|muft|any offers?|offers? (?:hai|milega|do|chahiye)|compensation|kam kar(?:o| do)|sasta|paise? (?:wapas|kam)",
               r"छूट(?! ?(?:गय|गई|जा|रह))|सस्ता|(?:दाम|रेट|पैसे) (?:\S+ )?कम|कम कर(?: दो|ो|ें| दीजिए)|मुफ्त|मुफ़्त|डिस्काउंट|रिफंड|रिफ़ंड|पैसे वापस|पैसा वापस|मुआवज|தள்ளுபடி|(?:விலை|ரேட்)\S* (?:\S+ )?(?:குறை|கம்மி)|கம்மி பண்ண|ரீஃபண்ட்|பணத்தை திருப்பி|இலவச")

RTO_STRONG = rx(
    r"never ordered|(?:did ?n'?t|did not|have ?n'?t|have not|never) (?:placed?|made|booked?) (?:\w+ ){0,2}order|(?:nobody|no one|none of us)(?: \w+){0,3} ordered|"
    r"(?:take|collect|pick)(?: up)? (?:it|this|that|(?:the|your|my|this|that)(?: \w+)? (?:parcel|order|package|packet|courier|stuff|thing|item|product))(?: \w+){0,3} back|reject (?:it|this|(?:the|your|my) (?:parcel|order))|(?:have|keep) your (?:\w+ )?(?:parcel|order|package|packet|stuff|thing|item|product)|"
    r"send (?:this|that|(?:the|your|my|this)(?: \w+)? (?:parcel|order|package|packet|item|product)) back|(?:mangwaya|mangaya|mangvaya) (?:hi |to |bhi )?nah?i?n?|(?:did ?n'?t|did not|never) placed? (?:this|the|any|an|that)? ?order|(?:not|no longer) (?:needed|required)|"
    r"(?:already )?(?:bought|purchased) (?:it )?(?:elsewhere|somewhere else|from)|(?:did ?n[o']?t|did not|have ?n'?t|not) order(?:ed)?|(?:is ?n'?t|not) (?:my (?:order|parcel)|mine)|mera (?:order |parcel )?nah?i?n? hai|cancel\w*|refuse\w*|"
    r"return (?:it|this|the|my|order|parcel|kar\w*)|(?:take|send) it back|"
    r"order (?:hi )?nah?i?n? (?:kiya|diya|kia)|order (?:\w+ ){0,2}(?:kiya|kia|diya) (?:hi |to |bhi )?nah?i?n?|nah?i?n? (?:mangwaya|mangaya|mangvaya)|maine nah?i?n? (?:kiya|mangaya)|"
    r"(?:idhu |ithu |adhu )?en(?:noda|nudaiya)? (?:order|parcel) illa\w*|en+(?:oda|udaiya)dh?u illa\w*|(?:edhuvum|ethuvum|onnum|order) (?:\w+ )?(?:podala|pannala|podave ?illa|pannave ?illa|vaangala)|thiru?p+i (?:anup+[iu]\w*|edu\w*)",
    r"मेरा (?:ऑर्डर |पार्सल )?नहीं है|என் (?:ஆர்டர்|பார்சல்) இல்ல|(?:என்னுடையது|என்னோடது|என்னுது|எங்களுடையது|எங்களோடது|எங்களுது) இல்ல|म[ंँ]ग(?:व)?ा(?:या|ई|यी) (?:ही |तो |भी )?नहीं|ऑर्डर (?:ही )?नहीं|आर्डर (?:ही )?नहीं|(?:ऑर्डर|आर्डर) किया (?:ही |तो )?नहीं|नहीं मंगवाया|नहीं मंगाया|नहीं मँगवाया|रद्द|कैंसिल|कैंसल|लौटा|"
    r"ஆர்டர் செய்யவில்லை|ஆர்டர் பண்ணல|ஆர்டர் பண்ணவில்லை|ஆர்டர் (?:பண்ணவே|செய்யவே|போடவே) ?இல்ல(?!ன)|ஆர்டர் போடல|(?<![\u0B80-\u0BFF])ரத்து|கேன்சல்|ரிட்டர்ன்|திருப்பி அனுப்ப|திரும்ப எடுத்து|(?:எதுவும்|எதுவுமே|எதையும்|ஒண்ணும்) (?:\S+ )?வாங்க(?:ல|வில்ல|வே இல்ல)")
# These also appear next to a day: "nahi chahiye kal", "kal wapas bhejo" (= send it again).
RTO_WEAK = rx(
    r"(?:do not|don'?t|no longer|not) (?:want|need)(?! to)(?: it| this| the| them| anymore)*|(?:not|no longer) interested|(?:will not|won'?t|not going to) (?:accept|take|receive) (?:it|this|(?:the|your) (?:parcel|order))(?! (?:if|unless|until|till|without|before))|"
    r"nah?i?n? (?:chahiye|chaiye|chahie|lena|lunga|lungi|leni)|mat bhej\w*|wapas (?:le|lo|kar|bhej)\w*",
    r"नहीं चाहिए|नहीं लेना|नहीं लूँग|नहीं लूंग|मत भेज|वापस|வேண்டாம்")
NOT_RTO = rx(r"(?:do not|don'?t|not|never|no need to) (?:cancel|return|refuse)\w*|(?:do not|don'?t) want to (?:cancel|return)|(?:cancel|return|wapas) (?:mat|nahi|na) ?\w*|"
              r"(?:thiru?p+i anup+a|cancel panna|return panna) ?(?:vendam|venda|dh?ee?nga)",
              r"(?:रद्द|कैंसिल|कैंसल|वापस) (?:मत|न(?![\u0900-\u097F])|नहीं)|ரத்து வேண்டாம்|திருப்பி அனுப்ப வேண்டாம்|திருப்பி அனுப்பாதீர்கள்|मत (?:रद्द|कैंसिल)|ரத்து செய்ய வேண்டாம்|ரத்து செய்யாதீர்கள்|கேன்சல் செய்ய வேண்டாம்")

# "Parcel chahiye mujhe": they want it, but do not say when.
WANTS_IT = rx(r"(?:i|we) (?:still |do |really |just |also |would |will )*(?:want|need|take) (?:it|this|that|(?:the|my|this|that) (?:order|parcel|package|delivery|item|product))(?! (?:back|gone|to go|removed|cheaper))|"
               r"(?:parcel|order|saa?maa?n|product) (?:to |toh |abhi |mujhe )?(?:chahiye|venum|vendum)|mujhe (?:to |toh |ye |yeh |wo )?chahiye|"
               r"(?:enak+u|ennaku) (?:kandippa |adhu |athu |parcel |order )?(?:venum|vendum)",
               r"(?:पार्सल|ऑर्डर|सामान) (?:तो |अभी |मुझे )?चाहिए|मुझे (?:तो |यह |ये )?चाहिए|(?:பார்சல்|ஆர்டர்|பொருள்|எனக்கு)\S* (?:கண்டிப்பா |இன்னும் |அது |பார்சல் |ஆர்டர் )?(?:வேணும்|வேண்டும்|வேணுங்க)")
# "My father refused it, I do want it" is about someone else's no.
OTHERS_NO = rx(r"(?:father|mother|wife|husband|brother|sister|son|daughter|mom|dad|papa|mummy|bhai|maid|guard|watchman|roommate|neighbou?r|someone|family|he|she|they) (?:has |have |had |wrongly )?(?:refused|cancell?ed|returned|rejected)(?: it)?|"
                r"cash (?:\w+ ){0,3}nah?i?n? chahiye")  # "I do not want the trouble with cash"

# "Why was my order cancelled?" asks about a return; it does not ask for one.
ASKS_ABOUT_RTO = re.compile(r"(?<![a-z])(?:why|did|was|were|has|have|is|agar|if)(?![a-z])[^.!]*(?:cancel|return|refus)[^.!]*\?|agar (?:return|cancel)|"
                            r"(?:boy|courier|driver|guy|agent) (?:has |have )?refused|अगर (?:वापस|रद्द)")

PREPAID = rx(r"upi|u p i|you (?:pee|pi) (?:eye|aa?i)|scan|qr|pay kar (?:du|dunga|dungi|deta|deti|sak\w*)|g ?pay|google pay|phonepe|paytm|bhim|(?:pay(?:ment)?|upi) link|send (?:me )?(?:the |a )?link|link (?:bhej\w*|send)|bhej\w* (?:do |dijiye )?link|(?:credit|debit) card|net ?banking|prepaid|"
              r"online (?:hi |la |le |mein |me |se )*(?:pay\w*|paise|kar\w*|de\w*|le (?:lo|lena|lijiye)|lelo)|(?:mobile|phone) (?:se|la) (?:pay\w*|paise)|link (?:de\w*|do|anup\w*)|pay\w* (?:\w+ )?online|(?:by|with|se) card|card se",
              r"ऑनलाइन|यूपीआई|यू पी आई|யு பி ஐ|पेटीएम|गूगल पे|फोनपे|लिंक|(?:मोबाइल|फोन|फ़ोन|कार्ड) से (?:\S+ )?(?:पेमेंट|भुगतान|पे |पैसे)|லிங்க்|ஆன்லைன|யுபிஐ|யூபிஐ|ஜிபே|கூகுள் பே")
NOT_PREPAID = rx(r"cash (?:mein |me |hi )?(?:pay|de|du|dunga|dungi|denge|hi)(?! nah)(?: (?!nah)\w+)?|(?<!not )(?<!n't )(?<!cant )(?<!wont )(?<!dont )pay (?:in |by |with )?cash|cash only|"
                  r"cash\w* (?:kudu\w*|tharen|tharom)|(?:can'?t|cannot|can not|won'?t|don'?t|do not|no|not) (?:want to )?(?:pay |do |have )?(?:online|upi|prepaid)(?: pay\w*)?|"
                  r"online (?:pay\w* )?nah?i?n?.*|upi nah?i?n?.*",
                  r"(?:कैश|नकद) (?:में |ही )?(?:दूँगा|दूंगा|दूँगी|दूंगी|देंगे|दे दूँ|दे दूं)|(?:கேஷ்|கேஷா|பணமா) (?:கொடு|தர|குடு)|ऑनलाइन (?:\S+ )?(?:नहीं|मत)|ஆன்லைன\S* (?:\S+ )?(?:முடியாது|வேண்டாம்|இல்லை)")

ADDRESS_RIGHT = rx(r"address (?:is|hi|to|bilkul)? ?(?:(?!not |nah)\w+ )?(?:correct|right|sahi|same|fine|theek)(?! nah| nhi)(?: \w+)?|same address|(?:pata|address) (?:sahi|theek|wahi)(?! nah| nhi)",
                    "पता (?:सही|ठीक|वही)(?! नहीं)|முகவரி (?:சரி(?!யில்லை|யான)|அதே)")

# "The address is wrong", "I want to change my address": they have not sent the right one yet, so we ask for it.
_FAMILY = r"(?:parents?|sister|brother|friend|uncle|aunt\w*|mother|father|mom|dad|son|daughter|cousin|in-?laws?)"
NEW_ADDRESS = rx(rf"(?:i|we)(?:'ve| have| had)? (?:\w+ )?(?:moved|shifted|relocated)(?! (?:it|the|my|this|your))|(?:moved|shifted|relocated) (?:(?:to|from)(?! (?:the |next |this )?(?:\w+day|tomorrow|tmrw|morning|afternoon|evening|night|kal|parso|\d))|house|home|flat)|(?:ghar|makan|flat|room) (?:\w+ )?(?:badal|shift) (?:li|di|ga|gy|ho|kar|ch)\w*|shift ho ga?y\w*|"
                  rf"(?:send|deliver|bring|drop|ship)(?: (?:it|this|that|(?:the|my) (?:parcel|order)|parcel|order))?(?: off)? (?:to|at) (?:my |our |the )?(?:(?:office|shop|store|workplace|clinic|hostel|college|factory)|{_FAMILY}'?s?'? (?:place|house|home|flat|address|office|shop))|"
                  r"(?:change|update|correct|edit|give|send|share|add) (?:you |my |the |an? )?(?:(?:new|different|another|other|correct|right|delivery) )*address|"
                  r"(?:new|different|another|other|wrong|incorrect|old) address|address (?:is |was |has )?(?:been )?(?:changed?|different|wrong|incorrect|old|not (?:right|correct))|"
                  r"(?:address|pata) (?:\w+ )?(?:change|badal\w*|galat|alag|naya|purana|missing|incomplete|adhura|tha?ppu|maa?tha?\w*|(?:sahi|theek) nah?i?n?)|(?:naya|dusra|doosra|alag|galat|purana) (?:address|pata)|"
                  r"(?:house|flat|door|plot|makan|ghar)(?: ka)? (?:number|no\.?|num) (?:\w+ )?(?:missing|wrong|incomplete|galat|tha?ppu|not there|left out|(?:reh|chh?ut) ga?y\w*|nah?i?n?)|(?:forgot|missed) (?:the |my )?(?:house|flat|door) (?:number|no)",
                  r"(?:घर|मकान|फ्लैट) (?:\S+ )?बदल|शिफ्ट हो ग|வீடு (?:\S+ )?(?:மாறி|மாத்தி|மாற்றி)|"
                  r"(?:मकान|घर|फ्लैट) (?:का )?न(?:ंब|म्ब)र (?:\S+ )?(?:छूट|गलत|ग़लत|रह गय|नहीं)|வீட்டு (?:நம்பர்|எண்)\S* (?:\S+ )?(?:விட்டு|தப்பு|தப்பா|தவறு|இல்ல)|"
                  r"அட்ர[ஸெ]\S* (?:\S+ )?(?:மாற்ற|மாத்த|மாறி|தப்பு|தப்பா|தவறு)|पता (?:\S+ )?(?:अधूरा|बदल|गलत|ग़लत|अलग|नया|पुराना|(?:सही|ठीक) नहीं)|(?:नया|दूसरा|अलग|गलत|ग़लत|पुराना) पता|"
                  r"முகவரி\S* (?:\S+ )?(?:மாற்ற|மாறி|தவறு|தப்பு|பழைய)|(?:புதிய|வேறு|வேற|தவறான|பழைய) முகவரி")

NO_OTHER_ADDRESS = rx(r"only (?:\w+ )?(?:address|one|place)|no (?:other|another|different) (?:address|place)|(?:do not|don'?t|dont) have (?:any |an )?(?:other|another)|"
                       r"(?:aur|dusra|doosra|dusri) (?:\w+ )?(?:\w+ )?nah?i?n?|yahi (?:ek |ek hi )?(?:address|pata)|vera (?:address )?illa",
                       r"(?:दूसरा|और|अन्य) (?:\S+ ){0,2}नहीं|यही (?:एक )?पता|வே(?:று|ற) (?:\S+ )?இல்ல|இது(?: மட்டும்|தான்| ஒண்ணு)")

# "Reschedule it", "some other day": they have not said when, so we ask.
NEW_TIME = rx(r"re-?schedul\w*|postpone\w*|prepone\w*|(?:change|shift|move|edit|update) (?:the |my |this )?(?:delivery |booking )?(?:"
               r"time|timings?|date|day|slot|schedule|booking|delivery(?! (?:boy|guy|man|person|partner|address|charges?|fee)))|"
               r"(?:another|different|some other|any other|new) (?:day|time|date|slot|timing)|"
               r"(?:time|timing|date|din|day|slot|delivery|booking) (?:\w+ )?(?:change|badal\w*|badl\w*|shift)|"
               r"(?:kisi|koi) (?:aur|dusr[ae]|doosr[ae]) (?:din|time|tareekh)|(?:aur kisi|dusr[ae]|doosr[ae]) (?:din|time)|(?:phir|fir) kabhi|kabhi aur",
               r"(?:समय|टाइम|तारीख|डेट|दिन|डिलीवरी) (?:\S+ )?(?:बदल|चेंज)|रीशेड्यूल|(?:किसी|कोई) और (?:दिन|समय|टाइम|तारीख)|(?:और किसी|दूसर[ेा]) (?:दिन|समय|टाइम)|(?:फिर कभी|कभी और)|"
               r"(?:நேர|தேதி)\S* (?:\S+ )?(?:மாற்ற|மாத்த)|வே(?:று|ற) (?:ஒரு )?(?:நாள்|நேரம்|தேதி)|(?:இன்னொரு|மற்றொரு) நாள்")
NOT_CHANGE = rx(r"(?:do not|don'?t|not|no need to|never) (?:(?:want|need|have) to )?(?:re-?schedule|postpone|change|shift|move)|"
                 r"(?:change|badal\w*|badl\w*|re-?schedule) (?:mat|nah?i?n?)|nah?i?n? (?:change|badal\w*)",
                 r"(?:बदल\S*|चेंज) (?:मत|नहीं)|(?:मत|नहीं) (?:बदल|चेंज)|மா(?:ற்ற|த்த) வேண்டாம்")
NO_COMMA = re.compile(r"^\s*(?:no|nope|nah?i?n?|नहीं|இல்லை)\s*,")  # "नहीं, बदलना है" is "no, change it"; without the comma, "do not change it"
CHANGE_IT = re.compile(r"(?:(?:please|pls|i|want|need|to|can|you|we|mujhe|kuch|something|मुझे|कुछ) )*"
                       r"(?:change|badal(?:na|o|do|ni)?|badlo|बदलना|बदलनी|बदलो|बदल दो|चेंज|மா(?:ற்ற|த்த)(?:ணும்|னும்|வும்| வேண்டும்))"
                       r"(?: (?:it|this|something|kuch|karna|karo|kar|do|hai|please|pls|है|करना|करो))*")

NO = rx(r"no|nope|nah?i?n?|naa|wrong|galat|incorrect|not (?:right|correct|ok|okay|good)|vendam|illai", "👎|❌|नहीं|गलत|ग़लत|இல்ல(?!ையா|யா)|தவறு|வேண்டாம்")
YES = rx(r"y|yes+|yeah|yep|yup|ya|ok|okay|okey|k|correct|right|sure|confirm(?:ed)?|haa?n?|hanji|haanji|ji|sahi|theek|thik|"
          r"done|fine|absolutely|definitely|of course|great|go ahead|go for it|spot on|lock it in|100 ?percent|perfect|aama|aamam|seri|sari|please do",
          r"(?<![\u0900-\u097F])(?:हाँ|हां|जी(?![\u0900-\u097F]))|सही|ठीक|ओके|बिल्कुल|बेशक|இதுதான்|(?:இது|அதே) தான்|அதேதான்|பண்ணிடுங்க|ஆம்|ஆமா|சரி|கரெக்ட்|ஓகே|👍|👌|✅")  # "कहाँ" (where) is not a yes

# After "Reply STOP to stop these messages": one of these words stops them, if the rest is only polite or about messages.
SAYS_STOP = set("stop band bandh बंद बन्द நிறுத்துங்க நிறுத்துங்கள்".split())
PLAIN_STOP = SAYS_STOP | set("message messages मैसेज மெசேஜ்".split())
# Also fine when the question was about sending the order back.
PLAIN_RETURN = set("cancel return back order parcel wapas रद्द कैंसिल कैंसल वापस ऑर्डर ரத்து கேன்சல் ஆர்டர்".split())
RETURN_IT = rx(
    r"(?:send|take) (?:it|this|(?:the |my )?(?:order|parcel)) back|return (?:it|this|kar\w*|kr\w*)|"
    r"(?:wapas|waapas|wapis|vapas|vapis) (?:kar|kr|bhej|le|lo)\w*(?: (?:do|dena|dijiye|jao|jaiye|jana|lo))?|lauta (?:do|dena|dijiye)|"
    r"(?:i )?(?:do not|don'?t) (?:want|need)(?: it| this| the order| anymore)*|nah?i?n? chahiye",
    r"(?:वापस )?लौटा (?:दो|दें|देना|दीजिए)|वापस (?:भेज|कर|ले)\S*(?: (?:दो|दें|देना|दीजिए|जाओ|जाइए|जाना|लो))?|नहीं चाहिए|"
    r"(?:திருப்பி|திரும்ப|வாபஸ்)\s*(?:அனுப்பு|அனுப்பி|எடுத்து)\S*|(?:ரிட்டர்ன்|கேன்சல்|ரத்து)\s*(?:பண்ணு|பண்ணி|செய்யு)\S*|வேண்டாம்")
# "I told you I did not order this": insisting is a yes to the return, because the client's rule is not to argue.
# But "wait, let me ask my wife, I did not order it" is not settled, so beside it only the words in INSISTS may stand.
NEVER_ORDERED = rx(r"never ordered|(?:did ?n'?t|did not|never|have ?n'?t|have not) (?:order|place)(?:e?d)?|(?:is ?n'?t|not) (?:my (?:order|parcel)|mine)|maine (?:ye |yeh )?(?:order )?(?:hi )?nah?i?n? (?:kiya|mangaya|mangwaya)|"
                    r"mera (?:order |parcel )?nah?i?n? hai|en+(?:oda|udaiya)dh?u illa\w*|order (?:\w+ ){0,2}(?:kiya|kia) (?:hi |to |bhi )?nah?i?n?|order (?:hi )?nah?i?n? kiya|nah?i?n? (?:mangaya|mangwaya|mangvaya)|(?:idhu |ithu |adhu )?en(?:noda|nudaiya)? (?:order|parcel) illa\w*|(?:edhuvum|ethuvum|onnum|order) (?:\w+ )?(?:podala|pannala|podave ?illa|pannave ?illa|vaangala)", "मेरा (?:ऑर्डर |पार्सल )?नहीं है|என் (?:ஆர்டர்|பார்சல்) இல்ல|(?:என்னுடையது|என்னோடது|என்னுது|எங்களுடையது|எங்களோடது|எங்களுது) இல்ல|म[ंँ]ग(?:व)?ा(?:या|ई|यी) (?:ही |तो |भी )?नहीं|ऑर्डर (?:ही )?नहीं किया|(?:ऑर्डर|आर्डर) किया (?:ही |तो )?नहीं|नहीं मं?गवाया|नहीं मँगवाया|नहीं मंगाया|ஆர்டர் (?:செய்யவில்லை|பண்ணவில்லை|பண்ணல|போடல|(?:பண்ணவே|செய்யவே|போடவே) ?இல்ல(?!ன))")
INSISTS = set("""
    told tell telling said saying already again really never ever any anything order orders ordered item product parcel not mine by from here you
    maine mene bola bol kaha raha rahi na toh to tha thi ye yeh hi bhi kabhi kuch koi sach mein me yaar
    मैंने मैने कहा बोला रहा रही ना तो था थी ही भी कभी कुछ कोई सच में ऑर्डर நான் நாங்க இதை எதுவும் சொன்னேன் ஆர்டர்""".split())
SEND_LINK = rx(r"(?:send|share|give) (?:me |us )?(?:the |a )?(?:payment |upi )?link|(?:bhej|de) (?:do|dijiye|dena) link|bhejo link|(?:payment |upi )?link (?:to |hi )?(?:bhej\w*|send|share|de|do|dedo|anup\w*)(?: (?:do|dena|dijiye|kar do|karo|pannunga|me))?",
                r"(?:पेमेंट )?लिंक (?:भेज|दे|दो)\S*(?: (?:दो|दीजिए|देना))?|(?:பேமெண்ட் )?லிங்க்\S* (?:அனுப்பு|கொடு|குடு)\S*")
PAY_ONLINE = set("online pay payment upi link gpay phonepe paytm ऑनलाइन यूपीआई पेमेंट भुगतान ஆன்லைனில் யூபிஐ ஜிபே".split())
PLAIN_ADDRESS = set("address pata पता एड्रेस முகவரி அட்ரஸ்".split())  # "yes, this is the address"
# Fine next to a yes to a delivery, but not next to a yes to sending the order back.
PLAIN_DELIVERY = set("""
    home available free then book booked send deliver delivery come on time fast soon de dena
    ghar bhej bhejo bhejna aao aana aa jao jaana main rahunga rahungi घर भेज भेजो भेजिए आओ आइए आ जाओ जाइए रहूँगा रहूंगा रहूँगी रहूंगी
    வாங்க வாருங்கள் அனுப்புங்க அனுப்புங்கள் நேரத்துக்கு நேரத்திற்கு கொண்டு""".split())
AT_HOME = re.compile(r"(?<![a-z])(?:ghar p(?:ar|e)|at home|(?:i )?(?:will|ill) be (?:at )?(?:there|here|home|available|free)|"
                     r"(?:please )?call (?:me )?before (?:coming|you come|delivery|reaching))(?![a-z])|घर पर")
ALSO_YES = re.compile(r"(?:(?:that ?i?s |sounds |looks |all )?(?:good|alright|cool|nice)|bilkul|pakka|ya+|yahi|यही|chaleg[ai]|got it|fine with me|चलेगा)(?: (?:hai|h|है|sir|bro|bhai|thanks|thank you|ji))*")

# -- questions, and why nobody opened --------------------------------------------

# "Kal aaoge na?": after a verb at the end, "na" is "right?" and not "no".
TAG = re.compile(r"(?<![a-z])([a-z]*(?:[^k]o|oge|enge|ega|egi|unga|ungi|hai|hain|h|ana|ena|arna|ejna|aye|iye|kte|kta|theek|thik|sahi)) na+(?=\s*(?:[?!.,;]|$|(?:please|pls|plz|bhai|yaar|sir|ji)(?![a-z])))")
# A question that speaks to us, proposes something or asks whether it is fine is about the delivery too, whatever else is in it:
# "my exam ends on Wednesday, shall we say then?", "parso salary aayegi, us din aaoge?"
TO_US = rx(r"(?:can|could|would|will|shall|may|should) (?:you|u|we|i|someone|somebody)|(?:for|suits?) (?:you|u|your)|you (?:guys|people)|a+o ?ge|a+y?enge|la+o ?ge|la+y?enge|do ?ge|de (?:sakte|sakoge|paoge)|kar ?(?:o ?ge|sakte)|"
            r"(?:vara|kudukka|thara) mudi\w*|varuv?[ie]+nga\w*|(?:will|would|does) (?:\w+ )?(?:do|suit|work)",
            r"आओगे|आ[एये]\S*गे|लाओगे|ला[एये]\S*गे|दोगे|(?:दे|कर|ला) (?:सकते|पाओगे|पाएँगे|पाएंगे)|வரீங்க|வருவீ|வர முடி|கொடுப்பீ|கொடுக்க முடி|தருவீ")
QUESTION = re.compile(r"\?|(?<![a-z])(?:who|what|which|kaun|kya|kisne)(?![a-z])|कौन|क्या|யார்|என்ன")
# "Is Wednesday possible?", "कल हो पाएगा?": what people write around a day when they ask whether it suits us. A question with
# these words only is about the delivery, "aaj match kaun jeeta?" is not. No word that says no, and none that points to a place.
ASKING = set("""
    a able about an any anybody anyone are arrange arrive as at attempt be been being best better boy by came can chance chances come coming could courier day deliver delivered deliverable delivering delivery
    do does doing done drop dropped either else feasible for free from get getting give go going got guy guys have having hello how i if in instead is it its itself just kindly
    like made make maybe me might more my need of off on one once only open opening or order our over package parcel perhaps person possible possibly possibility problem rather receive redeliver reschedule
    rider round say schedule scheduled send sending shall should slot slots so some somebody someone something sometime still such suit suitable suits convenient sure swing
    team that thats the them then they think this time timing to too try trying u ur us visit want way we well were what whats when whether which will willing window with within would ya you your youll yours id ill
    aa aana aane aaoge aaenge aaega aaegi aayega aayegi aayenge aap aapka aapke aapki aapko aapse ab aur ayega ayegi ayenge bande banda bhej bhejoge bhejenge bhejwa chal chalega chalegi
    de dega degi denge dene do dobara dobaara doge din fir phir gaadi hi ho hoga hogi hoge honge hone hota hu hum humein hume humko hamein hamare is isko ja jaa jaega jaegi jaayega jaayegi jayega jayegi jayenge jaye
    ka kab kaisa kaise kar kara karke karo karoge karenge karna karne karwa karva ke ki kisi ko koi kr kya la laa laana laoge laenge layenge le ladka log main me mein mera mere meri mil mile milega milegi milna milne milta milti
    mujhe mujhko na ne ok pa paa paega paayega paoge paaoge payega payegi paaye paye par pe plan pohoch pahunch pahuch raha rahe rahega rahegi rakh rakho rakhe sakega sakegi sakenge sakta sakte sakti sambhav se tak to toh wala wale waise woh wo ya yeh ye
    आ आए आएगा आएगी आएँगे आएंगे आओगे आना आने आप आपका आपकी आपके आपको आयेगा आयेंगे आइएगा अगर अब और एक इसे इसको ऑर्डर का कर करके करवा करना करेंगे करोगे की के को कोई किसी कैसा कैसे क्या चल चलेगा चलेगी जा जाएगा जाएगी जाएँगे जाएंगे
    जायेगा जायेगी जायेंगे डिलीवर डिलीवरी तक तो दिन दे देंगे दोगे देना दो दोबारा दुबारा पर पा पाएगा पाएगी पाएँगे पाएंगे पाओगे पायेगा पायेंगे पहुँच पहुंच पहुँचा पार्सल फिर बार भाई भी भेज भेजना भेजें भेजेंगे भेजोगे दीजिएगा मिल मिले मिलेगा मिलेगी मुझे मुमकिन में मेरा मेरी मेरे या ये यह रह रहा रही रहे रहेगा रहेगी
    ला लाओगे लोग वाला वाले संभव सम्भव सकता सकती सकते सकेगा सकेंगे समय से हम हमें हमारा हो होगा होगी होगे होंगे ना न
    அந்த அன்னிக்கு அன்று ஆகுமா ஆகும் ஆர்டர் இருக்குமா இருக்கா இருக்கும் உங்க உங்கள் உங்களால உங்களால் எனக்கு எப்படி ஏதாவது ஒரு ஓகே ஓகேவா ஓகேயா கிடைக்குமா கிடைக்கும் கொடுக்க கொடுக்கலாமா கொடுப்பீங்களா கொண்டு சரியா சரிவருமா செய்ய செய்யலாமா
    டெலிவரி தர தருவீங்களா தரமுடியுமா திரும்பவும் நான் நாங்க நீங்க நீங்கள் பண்ண பண்ணலாமா பண்ணுவீங்களா பண்ணமுடியுமா பார்சல் மறுபடியும் முடியும் முடியுமா முடியுங்களா யாராவது வர வரலாமா வருமா வருவீங்களா வருவீர்களா வருவாங்களா வர்றீங்களா வரீங்களா வருகிறீர்களா வர்றாங்களா வரமுடியுமா வந்து வந்தா வசதி வசதியா என்ன
    aaguma aagum enaku enakku eppadi irukka irukkuma irukkum kidaikkuma kidaikkum kidaikuma kidaikum kodukka kudukka kuduka kudupeengala kondu mudiyuma mudiyum mudiyungala naan naanga neenga okva okay okaya okayva ungala ungalala
    mudiyaatha mudiyatha mudiyaadha mudiyadha முடியாதா panna pannalama pannuveengala pannuvingala pannuvinga sariya seiya tharuveengala thara vaa vandhu vara varalama varamudiyuma varuma varuveengala varuvingala varuveenga varuvinga vareengala varingala varreengala varringala yaaravadhu yaravadhu marubadiyum""".split())
NOT_YOU = re.compile(r"(?<![a-z])(?:can'?t|won'?t|couldn'?t|wouldn'?t|isn'?t|don'?t)(?= (?:you|u|it|we|i|there|he|they|someone|somebody)(?![a-z])[^?]*\?)")  # "can't it be tomorrow?"
# "There" in these does not point to another place.
THERE_IS = re.compile(r"(?<![a-z])(?:(?:is|are|will) there|there (?:is|are|be)|(?:will|ill|would|ll) be (?:there|around|in))(?![a-z])")
# "Would Wednesday work?", but not "I have work on Wednesday".
SUITS = re.compile(r"(?<!at )(?<!have )(?<!got )(?<!to )(?<!my )(?<!i )(?<!we )(?<!am )(?<!'m )(?<!from )(?<!for )(?<!of )(?<!off )(?<!with )(?<![a-z])work(?:s|ing)?(?![a-z])")
ASKS_FIRST = re.compile(r"\s*(?:(?:hi|hello|hey|so|ok|okay|and|please|sorry|then)[\s,]+)*(?:can|could|would|will(?! be)|shall|should|is|are|do|does|may|any|possible|how about)(?![a-z])")

# Where they were, or are now: "I was at my shop, come tomorrow evening". It explains why nobody opened, and is neither a new address nor a wish.
_HERE = r"(?:at|in|on|out|away|outside|abroad|busy|asleep|sleeping|sick|ill|unwell|stuck|with|off|home|there|inside|upstairs|not (?:at |in )?(?:home|there|around|available|in)|travell?ing|driving|\w+ing)"
_WHO = (r"(?:i|we|he|she|they|nobody|no one|everyone|everybody|(?:all|none|some) of us|(?:my|our|the) (?:wife|husband|mother|father|mom|dad|brother|sister|son|daughter|family|parents|roommate|flatmate|maid|guard|phone|mobile|bell|door|gate))")
_UNTIL_A_WISH = (r"[^.,;:!?\n]*?(?=[.,;:!?\n]|$|(?<![a-z])(?:so|but|and|then|please|pls|plz|kindly|can|could|come|deliver|send|bring|drop|try|today|tonight|tomorrow|day after|"
                 r"(?:mon|tues|wednes|thurs|fri|satur|sun)day)(?![a-z]))")
_CLAUSE = r"(?:^|(?<=[.,;:!?।\n]))"  # from its start only: a long message must not keep the server busy
EXPLAINS = re.compile(
    rf"(?<![a-z'])(?:(?:(?:{_WHO} )?(?:was|were|wasn'?t|weren'?t)|(?:i am|i'?m|we are|we'?re|he is|she is|they are)(?: still| now| currently| just)*) {_HERE}|(?:{_WHO} )?(?:had gone|had been|had to|went)|"
    rf"(?:i|we) (?:didn'?t|did not|couldn'?t|could not) (?:hear|see|get|pick|answer|take|know|notice|open|attend|reach))(?![a-z]){_UNTIL_A_WISH}|"
    r"^\s*(?:at|in|out) [^.,;:!?\n]*?(?<![a-z])(?:today|now|at the moment|currently|(?:till|until) \w+)(?![a-z])|"
    r"(?:(?:i|we)(?:'ll| will|'m| am|'re| are)? )?(?:be )?(?<![a-z])(?:back|returning|return)(?: home| in town| only)*(?= (?:by |on |from |after )?(?:today|tomorrow|(?:mon|tues|wednes|thurs|fri|satur|sun)day))|"
    rf"{_CLAUSE}[^.,;:!?\n]*(?<![a-z])(?:mein|me|mai|main|pe|par|ghar|bahar|busy|ga?ya|ga?yi|hua|hui|raha|rahi|nah?i?n?|andar|taa?la|lock|band|kharab|meeting|shaa?di|duty) (?:tha|thi|hu|hun|hoon|hoo)(?![a-z])(?: (?:bhai|yaar|ji|sir|abhi|toh?|isliye|na|hum log|hum|us (?:time|waqt)|tab))*|"
    rf"{_CLAUSE}[^.,;:!?\n]*(?<![a-z])(?:ga?ye|hue|rahe|log|nah?i?n?) the(?![a-z])(?: (?:bhai|yaar|ji|sir|toh?|isliye|hum log|hum|sab|us (?:time|waqt)|tab))*|"
    rf"{_CLAUSE}[^.,;:!?\n]*(?<![a-z])(?:p[oa]+y?i?y?irun(?:dh?|th)\w*|irun(?:dh?|th)(?:en|om|aanga)|iruk+(?:e|a?r?e)n|iruk+om|yaarum illa\w*)(?![a-z])(?: (?:appo|apo|adhanala|athanala|sir|anna))*|"
    rf"{_CLAUSE}[^.,;:!?।\n]*(?:में|पर|घर|बाहर|व्यस्त|बिज़ी|गया|गई|गयी|गए|गये|हुआ|हुई|हुए|रहा|रही|रहे|नहीं|ताला|बंद|मीटिंग|शादी) (?:था|थी|थे|हूँ|हूं)(?![\u0900-\u0963])(?: (?:भाई|जी|अभी|तो|इसलिए|ना|न|हम|उस (?:समय|वक़्त|वक्त)|तब))*|"
    rf"{_CLAUSE}[^.,;:!?\n]*(?:இருந்தேன்|இருந்தோம்|இருந்தாங்க|போயிருந்தேன்|போயிருந்தோம்|போயிட்டேன்|இருக்கேன்|இருக்கோம்|இருக்கிறேன்|யாரும் இல்ல[\u0B80-\u0BFF]*)(?: (?:அப்போ|அப்ப|அதனால|அதனால்|சார்))*")
NOT_ABOUT_THEM = rx(r"pais[ae]|rup\w+|money|cash|pa(?:y|id)\w*|kat ga?y\w*|order\w*|mang\w*|dabb?a|box|packet|parcel|address|number|pata", "पैस|रुप|कट गय|ऑर्डर|आर्डर|मंग|मँग|डिब्ब|पैकेट|पार्सल|पता|பணம்|காசு|ஆர்டர்|பார்சல்")


# -- address ------------------------------------------------------------------

# Where a word starts and ends, in all four languages. To Python a Hindi or Tamil vowel sign is no letter, so with \b
# alone "ला" (bring) would be cut off "पटियाला", and "हम" (we) off "हमीरपुर".
_STARTS, _ENDS = r"(?<![^\W\d_])(?<![\u0900-\u0963\u0B80-\u0BFF])", r"(?![^\W\d_]|[\u0900-\u0963\u0B80-\u0BFF])"

ADDRESS_WORD = rx(r"address|pata|flat|house|plot|door|shop|h\.? ?no|nagar|road|street|colony|apartments?|sector|lane|society|"
                   r"cross|layout|block|tower|building|gali|mohalla|village|enclave|residency|extension|floor|landmark|pin ?code|pin|"
                   r"wing|c/o|care of|phase|chowk|peth|heights|villa|marg|vihar|bha[vw]an|ni[vw]as|complex|plaza|chawl|hostel|estate|bungalow|quarters",
                   r"पता|मकान|फ्लैट|नगर|रोड|गली|कॉलोनी|पिन|लैंडमार्क|முகவரி|வீட்டு எண்|தெரு|நகர்|பின்\s?கோடு|சாலை")
PIN_LABEL = r"(?:pin ?code|pin|पिन ?कोड|पिन|பின் ?கோடு|பின்)"
PIN = re.compile(rf"{PIN_LABEL}\s*(?:is|hai|no\.?|number|है|:|-|=)*\s*(\d[\d ]{{1,8}}\d)|(?<![\d-])(\d{{3}} \d{{3}}|\d{{4,8}})(?![\d-])", re.I)
SENTENCE = re.compile(r"(?<=[^\W\d_]{3})[.!?]+\s+|(?<=\b(?:do|ho|me|hu|lo|go|it|is|us|ok|wo|vo|he))[.!?]+\s+|(?<=\bh)[!?]+\s+|(?<=[\u0900-\u0D7F])[.!?]+\s*|[।\n]+")
COMPLAINT = rx(r"wrong|galat|incorrect|missing|not (?:right|correct)|(?:sahi|theek) nah?i?n?|nah?i?n? mil\w*|incomplete|adhura|went|chala gaya|poi?yittaa?r?\w*",
                "गलत|ग़लत|अधूरा|सही नहीं|चला गया|தவறு|தவறான|சரியில்லை|போயிட்ட|போய்ட்ட|போய்விட்ட")
COURTESY = re.compile(r"(?:thanks?|thank you|please|ok|okay|hai|hi|hello|dhanyavad|shukriya|है|धन्यवाद|நன்றி)?")
# "Rose Villa, MG Road" has no number but is an address; "the address is wrong" is not.
STREET = rx(r"road|rd|street|st|nagar|colony|apartments?|sector|lane|society|cross|layout|enclave|residency|villa|marg|vihar|gali|mohalla|salai|theru",
             "रोड|मार्ग|गली|कॉलोनी|नगर|मोहल्ला|अपार्टमेंट|தெரு|நகர்|சாலை")
UNIT = re.compile(r"(?:(?:flat|house|h|door|d|plot|shop|room|makan|ghar|फ्लैट|मकान|வீட்டு|கதவு)\.? ?)?(?:(?:no|number|num|नंबर|நம்பர்|எண்)\.? ?)?[a-z]?[ -]?\d+[ -]?[a-z]?(?:/\d+)?", re.I)
# "Sorry, I typed 5 digits" and "I called 3 times" have a number in them, but no address.
NOT_ADDRESS = rx(r"digits?|typ(?:o|ed|ing)|miss(?:ed|ing)|mistake\w*|extra|zyada|jyada|ch+h?u?t\w* ga?y\w*|(?:lag|reh|rah) ga?y\w*|call(?:s|ed|ing)?|phone[ds]?|times|"
                  r"hours?|minutes?|mins?|ghant[ea]|baa?r|wait\w*|paid|rupees|rs\.? ?\d+|percent|order(?:s|ed)?|nobody|no one",
                  "अंक|ज़्यादा|ज्यादा|छूट गय|रह गय|गलती|कॉल|फ़ोन|फोन|घंटे|मिनट|बार |இலக்க|தப்பா|விட்டு போச்|கால் |போன் |தடவை|மணி நேர")
LEAD_IN = re.compile(
    r"^\s*(?:(?:(?:my|the|new|old|main|our)(?! (?:road|rd|street|colony|nagar|residency|enclave|apartments?|society|towers?|heights|villa|market|bazaa?r|chowk|layout|lane|cross|park|town|city|plaza|complex|gardens?|estate|area)(?![a-z]))|"
    r"yes|ok|sorry|no(?!\.? ?\d)|haan|nahi|please|pls|plz|kindly|note|sir|and|mera|hamara|full|correct|complete|sahi|naya|poora|pura|(?:address|pata|ye|yeh|naya) h(?= ?[-:,])|likho|likhiye|likhna|note kar\w*|"
    r"address|pata|house no|it|is|its|hai|ye|yeh|should be|wrong|galat|update|change|karn[ai](?: (?:h|hai|tha))?\.?|to|deliver|send|at|i|live|stay|we|am|hum|hi|hello|use|this|bhai|bhaiya|गलत|தவறு|मेरा|नया|सही|पूरा|पता|है|लिखिए|लिखिये|लिखो|लिखें|लिख लीजिए|नोट|यह|என்|புதிய|சரியான|முகவரி|"
    r"one(?='s| is| hai| ?[:,-])|that|there|here|you|go|are|have|has|been|just|recently|actually|now|shifted|moved|relocated|living|lives|staying|stays|residing|reside|located|so|then|in|for|as|right|current|currently|present|permanent|updated|corrected|parcel|order|bring|drop|come|make|"
    r"wal[ai]|ghar(?= (?:hai|h|ka (?:address|pata))(?![a-z]))|ka|ko|ab|abhi|mai|reht[aie]|hu|hoon|hain|kal|en|enga|enoda|naan|naanga|idhu|idhuth?aan|idhudhaan|ithu|pudhu|मैं|हम|हमारा|मेरे|मेरी|घर(?= (?:है|का पता))|का|को|अब|ये|हैं|वाला|रहता|रहती|रहते|हूँ|हूं|எங்க|எங்கள்|நான்|நாங்க|வீடு|இது|இதுதான்|இதுதாங்க|புது|அட்ரஸ்)"
    r"(?:'(?:s|m|re|ve|ll|d))?(?!')" + _ENDS + r"[\s:,\-]*)+", re.I)
# The end of an address that somebody wrote into a sentence: "... Wakad is my address", "... me rehta hu", "... pe bhej do".
TAIL = re.compile(
    r"[\s,.;:-]*" + _STARTS + r"(?:(?:(?:this|that|it|ye|yeh|yahi|यह|ये|यही|இது|இதுதான்|idhu|is|hai|mera|my|our|the|hamara|naya|new|sahi|correct|right|full|complete|poora|en|enga|मेरा|हमारा|नया|सही|पूरा|என்|எங்க) ?)*" + _STARTS + r"(?:address|pata|पता|एड्रेस|முகவரி|அட்ரஸ்)(?: (?:hai|h|है))?|"
    r"(?:(?:mein|me|pe|par|में|पर) )?(?:reh?t[aie]|raht[aie]|रहता|रहती|रहते) (?:hu|hun|hoon|hai|hain|h|हूँ|हूं|हैं|है)|(?:la|le|லே?) (?:iruk+\w*|இருக்[\u0B80-\u0BFF]*)|"
    r"(?:(?:mein|me|pe|par|ko|yahan|yahin|yaha|idhar|isi|is|hi|पर|में|पे|यहाँ|यहां|यहीं) )*(?:(?:bhej|dena|de|la|aa|deliver)(?:o|na|iye|ein|en|na|ana|ao|do)?|भेज[\u0900-\u0963]*|दे|ला|आ|डिलीवर)(?: (?:do|dijiye|dena|jao|jana|jaiye|karo|kar|karna|kariye|दो|दें|दीजिए|दीजिये|देना|जाओ|जाइए|कर|करो|करना))*|"
    r"(?:ku |க்கு )?(?:anup+u\w*|அனுப்பு[\u0B80-\u0BFF]*|கொண்டு வாங்க|vaanga|வாங்க)|only|itself|please|pls|plz|thanks|thank you|sir|ji|bhai|madam|and|aur|और)[\s,.!]*$", re.I)
_UNIT_NO = r"(?:[a-z]{1,2}[ -]?)?\d{1,5}[a-z]{0,2}(?:[/-][a-z0-9]{1,5}){0,3}"
# "17/3 not 71/3", and in Hindi the other way round: "71/3 nahi, 17/3".
NOT_THIS = re.compile(rf"[\s,.]*(?<![a-z])(?:and )?(?:not|instead of|rather than) {_UNIT_NO}(?![\w/-])[\s,.]*|(?<![\w/-]){_UNIT_NO} (?:nahi+n?|nahin|nhi|नहीं|இல்ல|இல்லை|illa|is wrong|galat|wrong)(?: (?:hai|है))?(?![\w])[\s,.]*", re.I)
TWICE = re.compile(rf"^((?:(?:flat|house|door|plot|shop|ghar|makan) )?(?:ka )?(?:(?:number|no\.?) )?({_UNIT_NO})(?: (?:hai|h|है))?)[\s,.]+(?=(?:flat |house |door |plot |shop )?\2(?![\w/-]))", re.I)
NUMBER_IS = re.compile(r"(?<![a-z])(flat|house|door|plot|shop|room|makan)(?: ka)? (?:number|no\.?|num) (?:is|hai|h|=)\s*", re.I)
# Whoever says "I", "please" or "call" in a part without a number is talking, and not writing an address.
TALKING = rx(r"i|you|me|he|she|they|we|will|please|pls|plz|call|ring|come|send|deliver|bring|can|could|thanks?|mujhe|aap|bhej\w*|dena|aana|aao|kar(?:o|na|iye)|yahan|yahin|here",
              "मुझे|मैं|आप|भेज|दीजिए|यहाँ|यहां|यहीं|நான்|என்ன|அனுப்ப|வாங்க|இங்க")
HERE = set("yahan yahin yaha idhar isi here itself hi soon fast jaldi asap kripya यहाँ यहां यहीं इसी इस இங்க inga".split())
LANDMARK = [
    re.compile(r"(?:landmark|लैंडमार्क|லேண்ட்மார்க்)\s*(?:is|hai|है|:|-)*\s*(?:near\s+)?([^,.;।\n]+)", re.I),
    re.compile(r"(?<![a-z])near(?: to| by)?\s+([^,.;।\n]+)", re.I),
    re.compile(r"(?<![a-z])((?:opposite|opp\.?|behind|beside|next to|in front of)\s+[^,.;।\n]+)", re.I),
    re.compile(r"([^,.;।\n]+?)\s+ke\s+(?:paas|pass|pas|samne|saamne|samney|peeche|piche|peechhe|bagal|nazdeek|najdeek|nazdik|najdik|kareeb|karib)(?: mein| me)?(?![a-z])", re.I),
    re.compile(r"([^,.;।\n]+?)(?:\s+k?ku|kku)?\s+(?:pakkathu?la|pakkathil\w*|pakkam|arugil\w*|kitta(?!\s+(?:pes|sol|kel|ket|kek))|[ei]dh?irla|[ei]thiril\w*|[ei]thirla|pinnadi|munnadi)(?![a-z])", re.I),
    re.compile(r"([^,.;।\n]+?)\s*के\s*(?:पास|सामने|पीछे|बगल|नज़दीक|नजदीक|करीब|क़रीब)(?: में)?"),
    re.compile(r"([^,.;।\n]+?)(?:\s+க்கு)?\s*(?:அருகில\S*|அருகே|பக்கத்தில\S*|பக்கத்துல\S*|எதிரில\S*|எதிர்ல\S*|எதிரே|பின்னால்|பின்னாடி|முன்னாடி|கிட்ட(?!\s*(?:பேச|சொல்|கேள்|கேட்|கேக்)))"),
]


_TO = r"(?:[:.]\d\d)?(?: ?(?:to|-|and|se|till|until) ?\d{1,2}(?:[:.]\d\d)?)?"  # "from 9 to 11"
CLOCK = re.compile(rf"(?<![a-z])(?:after|before|by|around|at|between|from|till|until) \d{{1,2}}{_TO}(?![\d/])|(?<!\d)\d{{1,2}}{_TO} ?(?:am|pm|a\.m|p\.m|baje|bje|o'?clock|बजे|மணி)")


def _best_pincode(text: str) -> re.Match | None:
    """
    The pincode the customer means. "400012 nahi 400021 hai" is the second.
    Prefers six digits, then one that was called a pincode, then the last.
    Four digits alone are a flat number, unless they were called a pincode.
    """
    options = []
    for m in PIN.finditer(text):
        digits = re.sub(r"\D", "", m[1] or m[2])
        refused = re.match(r"\s*(?:is wrong|nah?i?n?(?![a-z])|नहीं|இல்லை|அல்ல|galat)", text[m.end():], re.I)
        if len(digits) <= 8 and (m[1] or len(digits) >= 5) and not refused:
            options.append((len(digits) == 6, bool(m[1]), m.start(), m))
    return max(options, key=lambda o: o[:3])[3] if options else None


def find_address(text: str, city: str = "", expected: bool = False) -> tuple[dict[str, str], str]:
    """Return (what was found of line1 / landmark / pincode, the text that was not address)."""
    found: dict[str, str] = {}
    text = re.sub(r"(?<!\d)(?:\+?91[ -]?)?[6-9]\d{4}[ -]?\d{5}(?!\d)", " ", text)  # a phone number is not an address
    if m := _best_pincode(text):
        found["pincode"] = re.sub(r"\D", "", m[1] or m[2])
        text = re.sub(r"(\d)(\s*[.!?])(?=\s+[^\W\d_])", "\\1\n", text)  # "..., 500082. Please come on Friday": the address ends there
        text = PIN.sub(lambda other: "" if re.sub(r"\D", "", other[1] or other[2]) and (other[1] or len(re.sub(r"\D", "", other[2])) >= 5) else other.group(), text)
    for pattern in LANDMARK:
        if m := pattern.search(text):
            landmark = _tidy(m[1])
            if landmark:
                found["landmark"] = landmark
                text = text[:m.start()] + text[m.end():]
                break

    pieces: list[tuple[str, str, str]] = []  # (as they wrote it, what of it may be the address, the talk around that)
    chosen: set[int] = set()                 # the ones that belong to the address
    for sentence in SENTENCE.split(text):
        first = len(pieces)
        for piece in (sentence.split(",") if sentence else []):
            before, colon, after = piece.partition(":")
            if colon and not re.search(r"\d", before):
                piece = after  # "Please update: 21 Hill Road"
            street, talk = _part_talk(piece)
            pieces.append((piece, street, talk))
            if COURTESY.fullmatch(piece.lower().strip(" .!-")) or not WORDS.search(street):
                continue  # this "ok" may be the yes we are waiting for
            low = street.lower()
            digits, named, has_day = re.search(r"\d", low), ADDRESS_WORD.search(low), _has_time(low)
            if COMPLAINT.search(low) and not digits or NOT_ADDRESS.search(low) and not named:
                continue
            if has_day:
                digits = re.search(r"\d", CLOCK.sub(" ", low))  # "on Friday after 5" has no house number
            # Once an address has started, later parts belong to it: "Flat 302, Shanti Nivas, Andheri".
            if digits or not has_day and (named or (chosen and not TALKING.search(low))):
                chosen.add(len(pieces) - 1)
        if chosen and not any(re.search(r"\d", pieces[n][1]) for n in chosen):
            low = LEAD_IN.sub("", sentence).lower()
            if expected and STREET.search(low) and len(WORDS.findall(low)) > 1 and not (
                    COMPLAINT.search(low) or NOT_ADDRESS.search(low) or QUESTION.search(low) or NEW_ADDRESS.search(low)):
                chosen = {n for n in range(first, len(pieces)) if WORDS.search(pieces[n][1]) and not _has_time(pieces[n][1].lower())}
            else:
                chosen = set()  # "The address is wrong." mentions an address but is not one
    other = [talk if n in chosen else piece for n, (piece, _, talk) in enumerate(pieces)]
    line1 = NUMBER_IS.sub(r"\1 ", ", ".join(pieces[n][1].strip() for n in sorted(chosen)))
    line1, corrected = NOT_THIS.subn(", ", LEAD_IN.sub("", line1))
    if corrected:
        line1 = re.sub(r"\s+(?:hai|है)(?=\s*,)", "", TWICE.sub("", LEAD_IN.sub("", line1.strip(" ,."))))
    line1 = _tidy(line1)
    if city:
        line1 = _tidy(re.sub(rf",\s*{re.escape(city)}\s*$", "", line1, flags=re.I))
    if (re.search(r"\d", line1) or chosen) and re.search(r"[^\W\d_]", line1):
        found["line1"] = line1
    return found, ", ".join(piece.strip() for piece in other if piece.strip())


def _has_time(text: str) -> bool:
    text = fix_typos(text)
    return bool(find_day(text) or find_slot(text))


def _part_talk(piece: str) -> tuple[str, str]:
    """("Baner Road", "tomorrow evening please"): when to come, or what to do, at either end is not part of the address."""
    piece, talk = " ".join(piece.split()), ""
    low = DAY_IN_A_NAME.sub(lambda m: "." * len(m.group()), piece.lower())
    times = sorted((m.start(), m.end()) for rx in (*WEEKDAYS, *(p for _, p in RELATIVE), *SLOT_WORDS.values(), CLOCK) for m in rx.finditer(low))
    if (start := next((start for start, _ in times if _is_talk(low[start:])), None)) is not None:
        piece, talk = piece[:start], piece[start:]
    elif (end := next((end for _, end in reversed(times) if _is_talk(low[:end])), None)) is not None:
        piece, talk = piece[end:], piece[:end]
    while (shorter := TAIL.sub("", piece)) != piece:
        piece, talk = shorter, f"{talk} {piece[len(shorter):]}"
    if not re.search(r"\d", piece) and _is_talk(piece.lower()):
        piece, talk = "", f"{talk} {piece}"
    return piece, talk.strip()


def _is_talk(text: str) -> bool:
    """Only words that people write around a day or a wish, and so nothing that belongs to an address."""
    return not _besides_yes(CLOCK.sub(" ", text)) - HELLO - ASKING - PLAIN_DELIVERY - HERE - {"?"}


def may_hold_address(text: str) -> bool:
    """
    Could this hold an address, or any number? True when in doubt: a street or a
    house name cannot be masked the way a phone number can.
    """
    low = normalise(text).lower()
    return bool(re.search(r"\d", low) or ADDRESS_WORD.search(low) or any(pattern.search(low) for pattern in LANDMARK))


def _tidy(part: str) -> str:
    part = re.sub(r"\s*,(?:\s*,)*\s*", ", ", re.sub(r"\s+", " ", part))
    part = re.sub(r"(?:\s+(?:hai|please|pls|है|and|aur|और))+[\s,.]*$", "", part.strip(" ,.;:-"), flags=re.I)
    return part.strip(" ,.;:-")


# -- a change of mind, and words that were split -------------------------------

# "Cancel it. Oh wait, my wife wants it": a part that starts like this takes back what came before it.
TURNS = re.compile(r"\s*(?:(?:oh|hmm+|um+|are+y?|arr?e|ayyo|aiyo|ok|but|lekin|अरे|ओह|लेकिन|ஐயோ|ஆனா)[\s,]+)*"
                   r"(?:(?:no|nah?i?n?|wait|actually|sorry|ruko|rukiye|on second thoughts?|i mean|ach+h?a|illa|irunga)(?![a-z])|"
                   r"नहीं|रुको|रुकिए|सॉरी|अच्छा|असल में|இல்ல|இருங்க|சாரி)")
PART = re.compile(r"[,.;!?।\n]+")
CASH = rx("cash|cod", "कैश|नकद|கேஷ்|பணமா")
WANTED = re.compile(r"(?<![a-z])(?:wants?|needs?|chahiye|venum|vendum)(?![a-z])|चाहिए|வேணும்|வேண்டும்")
SPLIT = rx("online", "ऑनलाइन|ஆன்லைன்")


def _after_turn(text: str) -> str:
    """What they said after they last changed their mind, or nothing."""
    starts = [m.end() for m in PART.finditer(text) if TURNS.match(text, m.end())]
    return text[starts[-1]:] if starts else ""


def _change_of_mind(u: Understanding, low: str) -> None:
    """
    The last word counts, for paying and for sending back as it does for days (when._pick).
    Whatever comes out is still only a question to the customer: nothing is written without their yes.
    """
    later = _after_turn(low)
    if not later:
        return
    online = bool(PREPAID.search(later)) and not NOT_PREPAID.search(later)
    if online:
        u.prepaid, u.pays_cash = not u.already_paid, False
    elif u.prepaid and CASH.search(later):
        u.prepaid, u.pays_cash = False, True
    back = bool(RTO_STRONG.search(later) or RTO_WEAK.search(later)) and not NOT_RTO.search(later)
    timed = bool(find_day(later) or find_slot(later))
    if back and not timed and u.rto:
        u.day = u.slot = None
    elif u.rto and not back and (timed or WANTED.search(later)):
        u.rto, u.wants_it = False, True


def _clean(text: str) -> str:
    """In small letters, with the words repaired that matter most."""
    return TAG.sub(r"\1", _join(fix_typos(text.lower())))


def _join(text: str) -> str:
    """
    Voice typing splits words: "to morrow", "दो पहर". Two neighbours are joined when only
    together they are a day, a part of the day or "online".
    """
    def is_known(word: str) -> bool:
        # Tamil adds endings. Hindi does not, and "आ जाओ" (come) must not become "आज" (today).
        return any(m and re.fullmatch(r"[\u0B80-\u0BFF]*", word[m.end():]) for m in (p.match(word) for p in known))
    known = (*WEEKDAYS, *(p for _, p in RELATIVE), *SLOT_WORDS.values(), SPLIT)
    words, n = re.split(r"( )", text), 0
    while n + 2 < len(words):
        one, two = words[n], words[n + 2]
        if len(one + two) >= (5 if one.isascii() else 4) and WORDS.fullmatch(one) and WORDS.match(two) and is_known(one + two) and not (is_known(one) or is_known(two)):
            words[n:n + 3] = [one + two]
        else:
            n += 2
    return "".join(words)


# -- everything together ------------------------------------------------------

def offers_money(text: str) -> bool:
    """Does this text mention a discount, refund or free delivery? Used to warn the desk."""
    return bool(DISCOUNT.search(normalise(text).lower()))


COMMON = ("tomorrow", "morning", "evening", "afternoon", "address", "pincode", "landmark", "cancel", "discount", "refund",
          "monday", "tuesday", "wednesday", "thursday", "friday", "saturday")
SHORT = {"mrng": "morning", "mng": "morning", "eve": "evening", "evng": "evening", "aftn": "afternoon", "addr": "address",
         "msg": "message", "msgs": "messages", "pls": "please", "plz": "please", "ordr": "order", "tmrw": "tomorrow", "tmr": "tomorrow",
         "kl": "kal", "prso": "parso", "subh": "subah", "sbh": "subah", "suba": "subah", "shm": "shaam", "dophr": "dopahar", "dopehr": "dopahar", "dopahr": "dopahar", "dophar": "dopahar",
         "hn": "haan", "hnn": "haan", "hnji": "haanji", "skte": "sakte", "skta": "sakta", "skti": "sakti", "ghr": "ghar", "thk": "theek", "bhjo": "bhejo", "bhjdo": "bhej do", "krdo": "kar do"}


def fix_typos(text: str) -> str:
    """Repair the words that matter most: "tomorow evning" -> "tomorrow evening"."""
    def fix(m: re.Match) -> str:
        word = m.group()
        if word in SHORT:
            return SHORT[word]
        if len(word) >= 5 and word not in COMMON:
            for right in COMMON:
                if word[0] == right[0] and abs(len(word) - len(right)) <= 2 and SequenceMatcher(None, word, right).ratio() >= 0.86:
                    return right
        return word
    return re.sub(r"[a-z]+", fix, text)


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFC", text).replace("’", "'").replace("\u200b", "").replace("\ufeff", "")
    # Some rules look back over spaces, so a thousand of them in a row would keep the server busy for seconds.
    text = re.sub(r"\s*\n\s*", "\n", re.sub(r"[^\S\n]+", " ", text))
    # Hindi and Tamil digits to 0-9.
    return "".join(str(unicodedata.digit(c)) if c.isdigit() and not c.isascii() and unicodedata.digit(c, -1) >= 0 else c
                   for c in text).strip()


def _besides_yes(text: str) -> set[str]:
    if NEVER_ORDERED.search(text) and "?" not in text:
        return {"return"} | set(WORDS.findall(RETURN_IT.sub(" ", NEVER_ORDERED.sub(" ", text)).replace("'", ""))) - PLAIN - PLAIN_RETURN - INSISTS
    text = SEND_LINK.sub(" link ", RETURN_IT.sub(" return ", text))
    text = ADDRESS_RIGHT.sub(lambda m: m.group() if re.search("same|wahi|वही|அதே", m.group()) else " ", text).replace("'", "")
    text = re.sub(r"(?<![a-z])(?:go for it|spot on|lock it in)(?![a-z])|அதே ?தான்", " ", text)
    text = AT_HOME.sub(" home ", re.sub(r"(?<![a-z])with me(?![a-z])|^\s*ya+\W*$", " ", text))
    by_then = {"by"} if "க்குள்" in text else set()  # "by evening" is not "in the evening"
    for name, words in MONTHS_INDIC.items():
        text = re.sub(words, name, text)
    text = re.sub(rf"(?<!\d)\d{{1,2}}(?:st|nd|rd|th)?\s*(?:{MONTHS})[a-z]*", " ", text)
    for pattern in (*WEEKDAYS, *(p for _, p in RELATIVE), *SLOT_WORDS.values()):
        text = re.sub(rf"(?:{pattern.pattern})[\u0B80-\u0BFF]*", " ", text)  # Tamil adds endings: "மாலையில்"
    left = set(WORDS.findall(text)) - PLAIN
    return left | by_then | ({"?"} if "?" in text else set())


def _stop(low: str) -> tuple[bool, bool]:
    """(they tell us to stop writing, they may mean that)"""
    maybe = bool(SOFT_STOP.search(low))
    for clause in CLAUSE.split(low):
        if m := STOP_PHRASE.search(clause):
            rest = BEWAKOOF.sub(" ", ABUSE.sub(" ", clause[:m.start()] + " " + clause[m.end():]))  # an insult beside it does not make it less clear
            if not set(WORDS.findall(rest.replace("'", ""))) - PLAIN - AROUND_STOP:
                return True, False
            maybe = True
    return False, maybe


def without_explanation(text: str) -> str:
    """The message without where they were when we came."""
    return EXPLAINS.sub(" ", plainly(normalise(text).lower()))


def only_a_time(text: str) -> bool:
    """Is a day or time all that this is about, as far as we know its words? Whoever says "no" or "not" in it means more than that."""
    text = GREETING.sub(" ", NOT_YOU.sub(" can ", plainly(_clean(normalise(text)))))
    if SAYS_LATER.search(text) or NEGATION.search(text) or NO.search(text):
        return False
    return not _besides_yes(SUITS.sub(" ", THERE_IS.sub(" ", text))) - HELLO - ASKING - PLAIN_DELIVERY - {"?"}


def _already_has(low: str) -> bool | None:
    """
    They have the parcel, and it is not "I got your message", "once I have got it" or "it came but I was out".
    None if they ask whether it has come.
    """
    has = False
    for m in HAS_IT.finditer(low):
        end = re.compile(r"[\u0900-\u0963\u0B80-\u0BFF]*").match(low, m.end()).end()  # the end of that word. Tamil asks with the last letter: "வந்துடுச்சா?"
        said, before = low[m.start():end], re.split(r"[.,;!?।\n]", low[:m.start()])[-1]
        if said.endswith("ா") or (_HAS_IT_COME.match(low, end) and not re.search("show|says|mark|status", said)):
            has = None
        elif not (_NOT_YET.search(before + re.sub("^ha(?:ve|s) ", "", said)) or (_CAME.search(said) and _OUT.search(low[end:]))):
            return True
    return has


def understand(raw: str, *, brand: str = "", city: str = "", expects_address: bool = False) -> Understanding:
    text = normalise(raw)
    low = _clean(text)
    u = Understanding(language=detect_language(text) or detect_language(low))
    bare = NOT_WORDS.sub("", low).strip()

    u.stop, u.asks_to_stop = _stop(low)
    if STOP_ALONE.fullmatch(bare) or re.match(r"\s*STOP(?:\s+(?i:please|pls|plz|now))?\s*[.!,]", text):
        u.stop, u.asks_to_stop = True, False
    u.abuse = bool(ABUSE.search(low) or (brand.lower() != "bewakoof" and BEWAKOOF.search(low)))
    u.wants_human = bool(HUMAN.search(low))
    u.wrong_number = bool(WRONG_NUMBER.search(low))
    u.already_paid = bool(ALREADY_PAID.search(low))
    u.already_has = bool(has := _already_has(low))
    asks_if_it_came = has is None or bool(ASKS_IF_IT_CAME.search(low))
    u.asks_what = bool(WHICH_ORDER.search(low))
    u.asks_which_order = asks_if_it_came or u.asks_what or bool(WHEN_WHERE.search(low))
    u.asks_discount = bool(DISCOUNT.search(low))
    u.address_is_right = bool(ADDRESS_RIGHT.search(low))
    no_hurry = bool(NO_HURRY.search(low))
    u.none_of_them = bool(NONE_OF_THEM.search(low))
    u.any_time = bool(ANY_TIME.search(low)) and not (no_hurry or u.none_of_them)
    u.same_time = bool(SAME_TIME.search(low))

    rest = low
    if (not u.address_is_right or re.search(r"(?<!\d)\d{6}(?!\d)", low)) and (expects_address or ADDRESS_WORD.search(low) or re.search(r"(?<!\d)\d{6}(?!\d)", low)):
        u.address, rest = find_address(text, city, expects_address)
        rest = _clean(rest)
    u.no_other_address = bool(NO_OTHER_ADDRESS.search(low))
    u.new_address = bool(NEW_ADDRESS.search(low)) and not (u.address or u.address_is_right or u.no_other_address)

    u.wants_change = bool(CHANGE_IT.fullmatch(NOT_WORDS.sub("", NO_COMMA.sub("", low)).strip()))
    u.several_times = sum(bool(pattern.search(rest)) for pattern in (*WEEKDAYS, *(p for _, p in RELATIVE), *SLOT_WORDS.values())) > 1
    rest, not_then, u.refused = without_refused(plainly(rest))
    negated: set[str] = set()
    u.day, u.slot = find_day(rest, negated), find_slot(rest, negated)
    if not QUESTION.search(rest):  # "kal nahi aa sakte kya?" asks for tomorrow
        u.refused |= {f"{u.day} {what}" if u.day and what in SLOT_WORDS else what for what in negated}
    asks_for_time = bool(u.day or u.slot) and bool(QUESTION.search(rest) or ASKS_FIRST.match(rest)) and only_a_time(rest)
    if u.day and not (u.slot or asks_for_time) and (QUESTION.search(rest) or re.search(r"kaun ?sa|kitne baje", rest)) and not (
            ABOUT_DELIVERY.search(rest) or ((FINE.search(rest) or TO_US.search(rest)) and not SAYS_LATER.search(rest))):
        u.day, u.maybe_day = None, u.day  # "Aaj match kaun jeeta?" names a day but not for a delivery
    u.off_topic = bool(QUESTION.search(low)) and not (u.day or ABOUT_DELIVERY.search(low))

    u.keeps_order = bool(NOT_RTO.search(rest))
    without = OTHERS_NO.sub(" ", ASKS_ABOUT_RTO.sub(" ", NOT_RTO.sub(" ", STOP_PHRASE.sub(" ", rest))))  # "message mat bhejo" is not about the parcel
    u.rto = not u.stop and bool(RTO_STRONG.search(without) or (RTO_WEAK.search(without) and not (u.day or u.slot or u.address)))
    u.wants_it = bool(WANTS_IT.search(without)) and not (u.rto or u.stop)
    u.prepaid = bool(PREPAID.search(low)) and not NOT_PREPAID.search(low) and not u.already_paid
    u.pays_cash = bool(NOT_PREPAID.search(low))
    _change_of_mind(u, low)
    if not (u.day or u.slot or u.any_time or u.rto or u.address or u.new_address or NOT_CHANGE.search(rest)):
        u.new_time = not_then == "day" or no_hurry or bool(NEW_TIME.search(rest))
        u.new_slot = not_then == "slot" and not u.new_time

    answer = NO_PROBLEM.sub(" yes ", SAME_TIME.sub(" ", GREETING.sub(" ", rest)))
    u.no = bool(NO.search(answer)) and not u.rto
    u.yes = (bool(YES.search(answer)) or u.keeps_order) and not u.no
    u.yes = u.yes or bool(ALSO_YES.fullmatch(bare))
    u.keeps_order = u.keeps_order or u.wants_it
    u.besides_yes = _besides_yes(answer)
    besides_no = _besides_yes(re.sub(rf"(?:{NO.pattern})[\u0B80-\u0BFF]*", " ", answer))
    u.unknown = set() if asks_for_time or asks_if_it_came else {word for word in besides_no - HELLO if re.search(r"[^\W\d_]", word)}
    if u.puzzling and not NOT_ABOUT_THEM.search(low) and (left := without_explanation(low)) != low and not _besides_yes(left) - HELLO:
        u.no, u.keeps_order = False, True  # "nobody was home", and nothing else: we ask for a day
    return u
