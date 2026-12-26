"""
What did the customer say? Rules for English, Hinglish, Hindi and Tamil.

`understand()` turns one message into an `Understanding`. It never decides what
to do about it: that is agent.py. It has no AI and no network, so the same
message always gives the same answer and every rule can be tested. A message
that is still `puzzling` afterwards may be read by an AI model: reader.py.
"""
import re
from dataclasses import dataclass, field
from datetime import date

from .address import ADDRESS_WORD, NEW_ADDRESS, NO_OTHER_ADDRESS, find_address, has_time
from .agreed import ADDRESS_RIGHT, PLAIN_DELIVERY, SAYS_NO, besides_yes, more_than_yes
from .bring_it import SOON, asks_to_bring, only_names_it, without_or_else
from .dont_bring import DONT_BRING, NOT_NOW, RETURN, dont_bring
from .explains import AND_SO, COMPLAINS, DAMAGED, DENIES, OTHERS_NO, TURNED_AWAY, without_explanation, without_what_happened
from .kept_money import without_the_money
from .landmark import NONE
from .leave_with import IS_THERE, NOBODY_ELSE, about_a_call, leave_with
from .numerals import plain_numbers
from .optout import FOR_GOOD, STOP_PHRASE, opts_out, without_the_messages
from .refused import ASKED, WANTS_IT, without_a_refusal_not_theirs
from .waited import AGAIN, NOTHING_MORE, SOME_TIME, TIMES, WAITED, WHAT_HAPPENED, WHY, how_often, without_the_wait
from .when import (
    ANY_TIME,
    ASKS_IF_LATE,
    COME_LATE,
    GREETING,
    LATER_THAN_NOW,
    NEGATION,
    NO_HURRY,
    NO_PROBLEM,
    NONE_OF_THEM,
    NOT_LATE,
    RELATIVE,
    SAME_TIME,
    SLOT_WORDS,
    WEEKDAYS,
    find_day,
    find_slot,
    forbids_the_visit,
    named_hour,
    plainly,
    the_day_after,
    wants_it_now,
    without_refused,
)
from .words import ABOUT_DELIVERY, ASKING, FINE, HELLO, NOT_WORDS, QUESTION, SAYS_LATER, WORDS, fix_typos, normalise, rx

RETURNS = "returns"


@dataclass
class Understanding:
    language: str | None = None          # en, hinglish, hi, ta; None if it could be any
    stop: bool = False
    asks_to_stop: bool = False           # "leave me alone": not the word STOP, so we ask for it
    bring_instead: bool = False          # "don't message me, just bring it": then we go on, and say how to stop the messages
    abuse: bool = False
    wants_human: bool = False
    complains: bool = False              # "the courier shouted at my mother"
    damaged: bool = False                # "the box was torn": nobody should bring that one again before a person has looked at it
    denies: bool = False                 # "nobody called me": they say that what the courier reported is not right
    wrong_number: bool = False
    already_paid: bool = False
    kept_money: bool = False             # "he never gave the change back". agent.py looks for it, before all else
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
    no_changes: bool = False             # "no changes needed"
    leaves_it: str = ""                  # "leave it as it was", after they had asked for a change. "all" if they say nothing else
    wrong_parts: set[str] = field(default_factory=set)  # "the landmark is wrong", without the right one. Only looked for after we read it out
    no_other_address: bool = False       # "this is the only address I have"
    address_is_right: bool = False
    off_topic: bool = False              # a question about something else
    yes: bool = False
    no: bool = False
    yes_first: bool = False             # a yes is the first thing they say, and nothing in the message says no or "but"
    besides_yes: set[str] = field(default_factory=set)  # words that are neither a yes, nor polite, nor a day or time
    hour: str = ""                       # "named", or "odd" if no part of the day covers it: "after 8", "raat 10 baje"
    keeps_order: bool = False            # "don't cancel", or the AI read that they still want it
    wants_it: bool = False               # "I still want the parcel"
    not_needed: bool = False             # "not needed", and nothing else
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
    about: str = ""                      # a question on the side, one of knowledge.ABOUT. The rules only find "why" and "exact_time", and RETURNS, which only they find
    leave_with: str = ""                 # "with the guard", "at the gate": who should take the parcel, or NOBODY_ELSE
    about_call: str = ""                 # CALL_FIRST or NO_CALL: "call me before you come"
    about_change: str = ""               # "change for Rs 500", if the courier should bring that. agent.py looks for it, before all else
    waited: bool = False                 # "I've been waiting for 4 days", "nobody came again"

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
        understood = (self.is_request or self.keeps_order or self.wants_change or self.leaves_it or self.stop or self.asks_to_stop or self.abuse
                      or self.wants_human or self.complains or self.damaged or self.wrong_number or self.already_paid or self.kept_money or self.already_has or self.asks_which_order or self.asks_discount
                      or self.none_of_them)
        return bool(self.unknown) and not understood

    @property
    def for_the_brand(self) -> bool:
        """The brand may have its own rule for this: nobody else knows an answer, or it is about who may take the parcel, or about returns."""
        return self.puzzling or bool(self.leave_with) or self.about == RETURNS


# -- language -----------------------------------------------------------------

HINGLISH = rx("chh?utt[ae]|khull[ae]|hai|hain|nahi|nahin|nhi|kal|parso|parson|subah|shaam|sham|dopahar|haan|kya|karo|kar|kiya|"
               "bhej|bhejo|bhej do|mein|mai|ghar|chahiye|mat|aaj|theek|thik|bhaiya|bhai|abhi|wapas|galat|"
               "paas|toh|raha|rahe|mera|mujhe|tum|aap|kaun|ek|accha|acha|sahi|lunga|lungi|baje|tha|thi|"
               "wala|karna|aana|aao|jao|dena|nahi tha|ji|hoon|hu|aur|lekin|somvar|shaniwar|ravivar|"
               "kab|kahan|kidhar|kis|kisi|koi|kyu|kyun|kaise|kitna|kitne|meri|aapka|aapko|pata|badal|badlo|batao|"
               "aayega|ayega|aayegi|ayegi|aaoge|aayenge|agar|jaa?y?eg[aie]|milega|milegi|hoga|hogi|rakho|chalega|dijiye|kijiye|"
               "bahut|bohot|ga?ya|ga?yi|ga?ye|hua|hui|mila|mili|aaya|aayi|aaye|itn[aei]|maine|humne|hamara|hamare|hamari|kuch|phir|dobara|tak|liye|rahi|karke|dein|"
               "maaf|zaroor|bol|bola|bolo|batana|pehle|baad|ko|wal[ei]|walon|unko|usko|isko|chh?od(?:na|o)?|hamesha|har ba+r|aa?t[aei] (?:ho|hai|hain)|kart[aei] (?:ho|hai|hain)")
TAMIL_ROMAN = rx(r"naalai\w*|(?:s|ch)ill?arai\w*|nalai\w*|kaalai\w*|maalai\w*|kaasu|illa|ippo|appo|apo|pan+uren|panren|panlaam?a?|anup+u\w*|vaangi\w*|konjam|kammi|ennaku|thappu|maathanum|maathunga|"
                  r"pakkathula|pesanum|nandri|romba|podhum|kidaikka\w*|kodunga|sonna\w*|idhu|adhu|venumnga|pannalaam|anna(?:i)?ku|vendam|venum|vendum|seri|aama|aamam|illai|"
                  r"\w+a+(?:dh|th)(?:ee?|ii?)nga\w*|v[ae]r[ae]|ya+ruk+\w*|sol+a+ma\w*|pan+a+ma\w*|ev+[ae]?l+[ao]v?u?|neram\w*|aagum\w*|varuv\w+|k[ou]dunga|en ?kit+a|"
                  "innaiku|indru|vaanga|anuppunga|enaku|enakku|mathiyam|marunaal|"
                  "epo|eppo|eppodhu|varum|varuma|varuvinga|varuveenga|enga|neenga|yaaru|venda|irukku|iruku|"
                  "kudunga|pannunga|mudiyathu|mudiyadhu|sollunga|"
                  r"in+um|nethu|nethikku|vara(?:la|lai|vill?ai|ve ?ill?a\w*)|kidaik+ala\w*|kidaikavill?ai|aa?chu|aa?yidu?chu|aa?yiru?chu|aa?gala|aa?gudhu|enna|yaarum|yarum|marupadi\w*|thada?va\w*|rendu|moonu|"
                  r"mani ?neram\w*|pan+(?:en|om|inen|inom)|naan(?!s)|naanga|nanga|veet(?:la|ula|uku|ukku)|theriya(?:la|dhu|thu)|mudiyala|irundh\w*|iruk+(?:en|ein|om|anga|eenga)|pan+a(?:la|num)|sol+(?:u|i)\w*|vand(?:hu|a|haanga)\w*|poidu\w*|epd[ie]|ep+adi|yen (?:in+um|vara\w*|late|ivlo)|eppavum\w*|v[ae]r[ei]+nga|v[ae]ch[ui]\w*")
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

ABUSE = rx(
    r"idiots?|useless|stupid|fools?|bloody|f+u+c+k\w*|f\*+\w*|shit\w*|bastards?|assholes?|bitch|morons?|go to hell|"
    r"worst|pathetic|rubbish|nonsense|wast(?:e|ing) (?:of )?(?:my )?time|shut up|get lost|clowns?|jokers?|disgusting|horrible|shame on|shameless|ghatiya|bha+d me(?:in)?|sharam|"
    r"pagal|bekaa?r|bakwaa?s|chutiy\w*|madarchod|bh?enchod|gaa?ndu?|harami|kutt[ae]|kamin[ae]|nikamm[ae]|"
    r"dimaag mat|dimag mat|time ?pass mat|pareshan mat|tang mat|baar baar message|bar bar message|saale?|chor(?: ho| hai|i)?|loot(?: rahe)?",
    r"बेकार|पागल|बकवास|परेशान मत|हरामी|कुत्त|कमीन|घटिया|शर्म|चोर|चूतिय|निकम्म|भाड़ में|दिमाग मत|லூசு|அறிவு? ?(?:கெட்ட|இல்ல)|அறிவே இல்ல|மடைய|பயனற்ற|தொல்லை|முட்டாள்|நாயே|திருடர்|திருட்டு|கேவல|எரிச்சல்")
# "bewakoof" is an insult, and also the name of a brand (Bewakoof) in this pilot.
BEWAKOOF = rx("bewakoof|bevkoof|bewkoof", "बेवकूफ|बेवक़ूफ़")
INSULTS = re.compile(rf"(?:{ABUSE.pattern}|{BEWAKOOF.pattern})[\u0900-\u0963\u0B80-\u0BFF]*")  # with the end of a Hindi or Tamil word

HUMAN = rx(r"(?:human|real person|customer care|help|supervisor|manager)|(?:connect|transfer) me|(?<!boy )(?<!guy )(?<!man )(?<!person )(?<!he )(?<!they )(?<!courier )(?<!don't )(?<!dont )(?<!not )(?<!never )(?<!stop )call me|call kar(?:o|na|iye|ein)|(?:talk|speak) (?:to|with) (?:an? )?(?:agent|someone|person|human)|"
            r"(?:kisi|insaan|aadmi|banda|bande) se baat.*|kisi \w+ se baat.*|(?:kisi|insaan|aadmi|banda|bande) (?:\w+ )?se (?:phone|call) \w+|(?:phone|call) kar(?:wa|a)\w*|baat kar(?:ni|na|wa|ao)(?: .*)?|(?:actual|live) (?:person|agent)|representative|"
            r"(?:manushan|aal|officer|yaaravadhu|yaravathu)\w* (?:\w+ )?(?:kitta )?pesa\w*",
            r"किसी (?:\S+ )?से बात|आदमी से बात|इंसान|मैनेजर|अधिकारी|कस्टमर केयर|मदद चाहिए|மனிதரிடம்|மனுஷ|மேனேஜர்|ஆபீஸர்|ஆபிசர்|கஸ்டமர் கேர்|யாரிடமாவது பேச|யார்கிட்டயாவது பேச|உதவி வேண்டும்|உதவி வேணும்")
A_PHONE = re.compile(r"(?<!\d)[6-9]\d{4}[ -]?\d{5}(?!\d)")
# "A person, please, not a machine" sends no parcel back.
_MACHINE = r"(?:(?:chat ?)?bots?|machines?|robots?|computers?|automated (?:\w+ )?(?:system|message|reply|replies|chat|response)s?|ai)"
NO_MACHINE = rx(
    rf"(?:do not|don'?t|no|not|stop|hate|tired of|sick of)(?: (?:want|wanna|like|to|talk|talking|speak|speaking|chat|chatting|deal|dealing|with|a|an|any|this|the|your|more|me|be|here|please))* {_MACHINE}|"
    rf"{_MACHINE}(?: (?:se|ke|sath|saath|ko|wala|wali|ka|baat|reply|message|chat|to|toh))* (?:nah?i?n?|nhi|mat)(?: (?:chahiye|karni|karna|karo|karunga|karungi|hai|do))?|{_MACHINE}(?: (?:kitta|kooda|kuda|oda|ku|pesa|pesi))* (?:ve+n[dn]?a+m?|virumbala|mudiyathu|mudiyadhu)",
    r"(?:मशीन|बॉट|रोबोट|कं?प्यूटर)(?: (?:से|के|साथ|को|वाला|बात|जवाब|तो))* (?:नहीं|मत)(?: (?:चाहिए|करनी|करना|करो|है))?|(?:மெஷின்|பாட்|ரோபோ|கம்ப்யூட்டர்|கம்ப்யூட்டர்)[\u0B80-\u0BFF]*(?: (?:கிட்ட|கூட|பேச|பேசி))* ?(?:வேண்டாம்|வேணாம்|விரும்பல|முடியாது)")
_TALKS = rx("talk\\w*|speak\\w*|chat\\w*|deal\\w*|reply|replies|message\\w*|baat|pes\\w*|system|bots?", "बात|जवाब|பேச|கூட|கிட்ட")
THANKS_FOR_HELP = rx(
    r"(?:thanks?|thank you|thx|appreciate|grateful|great|good|nice)(?: (?:so much|a lot|very much|you|for|all|your|the|this|quick|kind|of))* (?:help(?:ing)?|support)|help(?:ful)? (?:ke liye|kiya|karne ke liye) (?:thank\w*|shukriya|dhanyava+d\w*)|"
    r"(?:thanks?|shukriya|dhanyava+d)(?: \w+){0,3} (?:help|madad)|(?:madad|help) ke liye(?: \w+){0,2} (?:thank\w*|shukriya|dhanyava+d\w*)|(?:very|really|so|most) helpful|helped (?:me|a lot|us)|(?:happy|glad) to help|help(?:kku| ku)? nandri",
    "मदद के लिए(?: \\S+){0,2} (?:धन्यवाद|शुक्रिया)|(?:धन्यवाद|शुक्रिया)(?: \\S+){0,3} मदद|உதவிக்கு (?:\\S+ )?நன்றி|உதவியதற்கு நன்றி")
WRONG_NUMBER = rx("wrong number|wrong person|galat number|not my number", "गलत नंबर|ग़लत नंबर|தவறான எண்|ராங் நம்பர்")
# "I never ordered this, maybe somebody typed a wrong number" is a guess about the parcel that they do not want.
A_GUESS = rx("maybe|may be|perhaps|probably|(?:must|might|could) have|someone|somebody|by mistake|shayad|kisi ne|galti se|lagta hai", "शायद|किसी ने|ग़?लती से|गलती से|लगता है|யாரோ|ஒருவேளை|தவறுதலா")
ALREADY_PAID = rx(r"already paid|paid already|i (?:have )?paid|payment (?:ho gaya|kar diya|done|is done)|pay kar diya|paise de diye",
                   "पैसे दे दिए|भुगतान कर दिया|पेमेंट कर दिया|பணம் செலுத்திவிட்டேன்|பணம் கட்டிவிட்டேன்")
# "I already got this parcel". The TMS says that it never came, so a person has to look at it.
# Not "got your message", nor "got it" (an "ok"), nor "the parcel came but I was out".
_THING = r"(?:parcel|order|package|packet|courier(?! (?:boy|guy|man|wal|person|partner|fellow))|product|item)(?!'|s? (?:details?|number|no|id|confirm\w*|cancel\w*|message|sms|msg|call|link|status|update|otp|e?mail|info\w*))"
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
    r"(?:parcel|saa?m+aa?n|packet|order|delivery)(?: \w+){0,4}? (?:aa (?:ga?y[aie]|gy[aie]|chuk[aie])|(?:le|de) (?:liya|li|chuk[aie]))|parcel(?: \w+){0,3}? de (?:ga?y[aie]|gy[aie]|diya)|delivery(?: (?!miss|cancel|late|fail|reject|return)\w+){0,2}? (?:mil|ho) (?:ga?y[aie]|gy[aie]|chuk[aie])|"
    r"(?:already|(?:pehle|pahle|kal|parso) (?:hi|to)|mujhe(?: toh?)?) mil (?:ga?y[aie]|gy[aie]|chuk[aie])|mil (?:ga?y[aie]|gy[aie]|chuk[aie])(?: \w+){0,3} (?:kal|parso|pehle|pahle|already)|"
    r"(?:parcel|order|delivery|porul|already|munnadiye|yerkanave|nethu|nethe)(?: \w+){0,3}? (?:v[ae]a?n(?:dh?|th)[aiu]*(?:duchu|dhuchu|ruchu|chu|ttadhu)|k[ie]da?ich[aiu]*(?:duchu|dhuchu|ruchu|chu)|vaangi?(?:t+en|t+om|yachu))",
    r"(?:पार्सल|सामान|पैकेट|(?:डिलीवरी|डिलिवरी|कूरियर)(?! (?:वाल|बॉय|ब्वॉय|मैन|लड़क|पार्टनर))|ऑर्डर|आर्डर)(?: \S+){0,4}? (?:मिल|आ|पहुँच|पहुंच|डिलीवर हो|रिसीव (?:हो|कर)|ले) (?:गय|गई|चुक|लिय)|(?:डिलीवरी|डिलिवरी)(?: \S+){0,2}? हो (?:गई|गयी|चुक)|"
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
                  r"kaun ?sa (?:order|parcel)|konsa (?:order|parcel)|kis cheez ka|ev+a?l+a?v?[uo] (?:\w+ )?(?:ka+su|panam|rup\w+|amount|ku?du?k+anum|tharanum|kat+anum)|how much (?:is it|do i|to pay|should).*|kitne paise|kitna",
                  "कौन ?सा (?:ऑर्डर|पार्सल|सामान)|क्या सामान|என்ன (?:ஆர்டர்|பார்சல்|பொருள்)|आप कौन|कितने पैसे|कितना देना|எந்த ஆர்டர்|நீங்கள் யார்|எவ்வளவு|எவ்வளோ|எவ்ளோ|எவ்ளவு")
WHEN_WHERE = rx(
    r"when (?:will|is|are|can|does|do) (?:\w+ ){1,4}?(?:come|coming|arriv\w*|deliver\w*|reach\w*|get|here)|when (?:is|will) (?:the |my )?(?:delivery|parcel|order)|"
    r"where(?:'?s| is| are) (?:it|you|my|the)(?: \w+)?|(?:is|are) (?:it|you|he|they) (?:coming|arriving|delivering)|(?:which|what|kaun ?si|konsi|kis) company|"
    r"kab (?:tak |tk )?(?:a+y?en?g[aie]\w*|a+o ?ge|mileg[aie]\w*|pah?unche?g[aie]|hog[ai]|deliver\w*)|(?:order|parcel|delivery) kab|(?:kahan|kaha|kidhar)(?: \w+)? (?:hai|he|h)|"
    r"epp?o(?:dhu|thu)? (?:varu\w*|kedaikkum|kidaikkum|delivery)|enga (?:irukku|iruku)|yaa?ru? (?:neenga|nee)|neenga yaa?ru?",
    r"कब (?:तक )?(?:आ[एओय]|मिलेग|पहुँचेग|पहुंचेग|होग|डिलीवर)|कह(?:ाँ|ां) (?:है|हैं|तक|पहुँच|पहुंच)|எப்(?:போது|போ|ப) (?:வரு|கிடைக்கு|டெலிவரி)|எங்கே? (?:இருக்|உள்ள)")
DISCOUNT = rx(r"discounts?|refunds?|cash ?back|coupons?|(?:reduce|lower|decrease) (?:the |my )?(?:price|amount|rate|bill)|(?:reduce|cut) (?:by |rs\.? ?|₹ ?)*\d+|money back|\d+ (?:rs |rupees |rupaye )?(?:me|mein) (?:de do|dedo|doge|dena|milega)|"
               r"(?:rate|price|vilai) (?:\w+ )?(?:kammi|korai|kurai)\w*|kammi pannu\w*|(?:less|kam) price|price kam|charges? (?:maaf|hata\w*|mat lo)|waive|\d+ ?% off|(?:rs|rupees|rupaye|rupay|money|₹) off|\d+ off|free delivery|for free|free (?:of cost|me|mein)|muft|any offers?|offers? (?:hai|milega|do|chahiye)|compensation|kam kar(?:o| do)|sasta|paise? (?:wapas|kam)",
               r"छूट(?! ?(?:गय|गई|जा|रह))|सस्ता|(?:दाम|रेट|पैसे) (?:\S+ )?कम|कम कर(?: दो|ो|ें| दीजिए)|मुफ्त|मुफ़्त|डिस्काउंट|रिफंड|रिफ़ंड|पैसे वापस|पैसा वापस|मुआवज|தள்ளுபடி|(?:விலை|ரேட்)\S* (?:\S+ )?(?:குறை|கம்மி)|கம்மி பண்ண|ரீஃபண்ட்|பணத்தை திருப்பி|இலவச")

RTO_STRONG = rx(
    r"never ordered|(?:did ?n'?t|did not|have ?n'?t|have not|never) (?:placed?|made|booked?) (?:\w+ ){0,2}order|(?:nobody|no one|none of us)(?: \w+){0,3} ordered|"
    r"(?:take|collect|pick)(?: up)? (?:it|this|that|(?:the|your|my|this|that)(?: \w+)? (?:parcel|order|package|packet|courier|stuff|thing|item|product))(?: \w+){0,3} back|reject (?:it|this|(?:the|your|my) (?:parcel|order))|(?:have|keep) your (?:\w+ )?(?:parcel|order|package|packet|stuff|thing|item|product)|"
    r"send (?:this|that|(?:the|your|my|this)(?: \w+)? (?:parcel|order|package|packet|item|product)) back|(?:mangwaya|mangaya|mangvaya) (?:hi |to |bhi )?nah?i?n?|(?:did ?n'?t|did not|never) placed? (?:this|the|any|an|that)? ?order|(?:not|no longer) (?:needed|required)|"
    r"(?:already )?(?:bought|purchased) (?:it )?(?:elsewhere|somewhere else|from)|(?:did ?n[o']?t|did not|have ?n'?t|not) order(?:ed)?|(?:is ?n'?t|not) (?:my (?:order|parcel)|mine)|mera (?:order |parcel )?nah?i?n? hai|cancel\w*|refuse\w*|"
    r"return (?:it|this|the|my|order|parcel|kar\w*)|(?:take|send) it back|mark (?:(?:it|this|that|the \w+|my \w+) )?(?:as )?(?:returned|return|rto)|"
    r"order (?:hi )?nah?i?n? (?:kiya|diya|kia)|order (?:\w+ ){0,2}(?:kiya|kia|diya) (?:hi |to |bhi )?nah?i?n?|nah?i?n? (?:mangwaya|mangaya|mangvaya)|maine nah?i?n? (?:kiya|mangaya)|order (?:to )?(?:maine|mene|humne) (?:to )?nah?i?n? (?:diya|dia)|"
    r"(?:idhu |ithu |adhu )?en(?:noda|nudaiya)? (?:order|parcel) illa\w*|en+(?:oda|udaiya)dh?u illa\w*|(?:edhuvum|ethuvum|onnum|order) (?:\w+ )?(?:podala|pannala|podave ?illa|pannave ?illa|vaangala)|thiru?p+i (?:anup+[iu]\w*|edu\w*)",
    r"मेरा (?:ऑर्डर |पार्सल )?नहीं है|என் (?:ஆர்டர்|பார்சல்) இல்ல|(?:என்னுடையது|என்னோடது|என்னுது|எங்களுடையது|எங்களோடது|எங்களுது) இல்ல|म[ंँ]ग(?:व)?ा(?:या|ई|यी) (?:ही |तो |भी )?नहीं|ऑर्डर (?:ही )?नहीं|आर्डर (?:ही )?नहीं|(?:ऑर्डर|आर्डर) (?:तो )?(?:मैंने|मैने|हमने) (?:तो )?नहीं (?:किया|दिया|मंगाया|मंगवाया)|(?:ऑर्डर|आर्डर) किया (?:ही |तो )?नहीं|नहीं मंगवाया|नहीं मंगाया|नहीं मँगवाया|रद्द|कैंसिल|कैंसल|लौटा|"
    r"ஆர்டர் செய்யவில்லை|ஆர்டர் பண்ணல|ஆர்டர் பண்ணவில்லை|ஆர்டர் (?:பண்ணவே|செய்யவே|போடவே) ?இல்ல(?!ன)|ஆர்டர் போடல|(?<![\u0B80-\u0BFF])ரத்து|கேன்சல்|ரிட்டர்ன்|திருப்பி அனுப்ப|திரும்ப எடுத்து|(?:எதுவும்|எதுவுமே|எதையும்|ஒண்ணும்) (?:\S+ )?வாங்க(?:ல|வில்ல|வே இல்ல)")
# "I don't need it any more", and nothing else in that part of the message: "call karne ki zaroorat nahi" is about a call.
_SO = (r"(?:(?:no|sorry|ok|okay|yes|haa?n?|ji|nahi|bhai|bhaiya|sir|madam|now|ab|abhi|ippo|ippa|ini|inime+l?|mujhe|muje|mereko|hame|hume|hamko|humko|humein|enak+u|engaluk+u|it|its|it's|this|that|"
       r"isk[iao]|usk[iao]|is|us|ye|yeh|idh?u|ithu|adh?u|athu|indha|intha|order|parcel|product|saa?maa?n|cheez|ki|koi|to|toh) )*")
_SO_INDIC = ("(?:(?:जी|हाँ|हां|नहीं|भाई|भैया|सर|मैडम|अब|अभी|मुझे|मुझको|हमें|हमको|इसकी|इसका|उसकी|यह|ये|इस|उस|ऑर्डर|पार्सल|सामान|चीज़|चीज|की|कोई|तो|"
             "இல்ல|இல்லை|ஆமா|ஆமாம்|ஆம்|சரி|சாரி|இப்ப|இப்போ|இப்போது|இனி|இனிமே|இனிமேல்|எனக்கு|எங்களுக்கு|இது|அது|இந்த|அந்த|ஆர்டர்|பார்சல்|பொருள்),? )*")
_ANY_MORE = r"(?: (?:hai|h|rahi|now|ab|any ?more|any longer|at all|sir|ji|bhai|yaar|thanks|thank you|nga|ippo|pa))*"
_CLAUSE = r"(?:^\s*|(?<=[.,!?;।])\s*)"
NOT_NEEDED = re.compile(
    rf"{_CLAUSE}{_SO}(?:not (?:needed|required|necessary)|no need(?: (?:of|for) (?:it|this|that|the (?:order|parcel)))?|"
    rf"(?:zaroorat|zarurat|jarurat|jaroorat|zaroorath) (?:hi |bhi |to |toh )?(?:nah?i?n?|nhi)|th?ev+a[iy]? ?(?:y?il+a[i]?|pada(?:la|lai|dh?u|adh?u)))(?![a-z]){_ANY_MORE}(?=\s*(?:$|[.,!?;।]))|"
    rf"{_CLAUSE}{_SO_INDIC}(?:(?:ज़रूरत|जरूरत) (?:ही |भी |तो )?(?:नहीं|नही)(?: (?:है|रही|अब))*|தேவை ?(?:யில்லை|யில்ல|இல்லை|இல்ல|ப்படாது|ப்படல|ப்படலை|ப்படவில்லை)(?:ங்க|ப்பா|மா)?)(?=\s*(?:$|[.,!?;।]))")
# These also appear next to a day: "nahi chahiye kal", "kal wapas bhejo" (= send it again).
RTO_WEAK = rx(
    r"(?:do not|don'?t|no longer|not) (?:want|need)(?! to)(?: it| this| the| them| anymore)*|(?:not|no(?: longer)?|no more) interest(?:ed)?(?: in (?:it|this|(?:the|this|your) (?:parcel|order|product)))?(?! in(?![a-z]))|(?<!me )(?<!mein )(?<!la )interest(?:ed)? (?:hi )?(?:nah?i?n?|nhi|illa\w*)|(?<!la )(?:viruppam|virupam|ishtam) ?illa\w*|(?:will not|won'?t|not going to) (?:accept|take|receive) (?:it|this|(?:the|your) (?:parcel|order))(?! (?:if|unless|until|till|without|before))|"
    r"nah?i?n? (?:chahiye|chaiye|chahie|lena|lunga|lungi|leni)|mat bhej\w*|wapas (?:le(?! ?(?:ke |kar )?a)|lo|kar|bhej|man+g(?:w|v)?a|bula)\w*",
    r"(?<!में )(?:इंटरेस्ट|इंट्रेस्ट|दिलचस्पी|रुचि) नहीं|(?<!ல )(?<!ில் )(?:(?:விருப்பம்|இஷ்டம்) ?இல்ல|விருப்பமில்ல)|नहीं चाहिए|नहीं लेना|नहीं लूँग|नहीं लूंग|मत भेज|वापस(?! (?:(?:ले ?(?:कर |के )?)?आ|ला))|வேண்டாம்")
# "Don't send it back", but not "don't come back".
_BACK = r"(?:cancel\w*|return\w*|refus\w*|stop(?:ping)?(?: it|(?: (?:the|my|this|that|your))? (?:delivery|order|parcel|package))|(?:send|sending|take|taking|give|giving|go|going)(?: (?:it|this|that|them|(?:the|my)(?: \w+)?))? back)"
NOT_RTO = rx(
    rf"(?:do not|don'?t|not|never|no need (?:to|for|of)|why|without|stop|instead of|rather than|(?:should|must|can) ?n'?t)(?: (?:you|to|be|get|let|want|need|have|him|them|anyone|are you|it|this|(?:the|my) (?:parcel|order)))* {_BACK}|"
    r"(?:delivery|parcel|order) (?:ko )?(?:mat|na) rok\w*|(?:mat|na) rok\w* (?:delivery|parcel|order)|niruth+a+(?:dh?|th)(?:ee?|ii?)nga|(?:cancel|return|w?v?aa?pas) (?:(?:kar\w*|bhej\w*|le ja\w*|le|la) )?(?:mat|nah?i?n?|na)(?! aa)(?: \w+)?|(?:mat|na) (?:bhej\w*|kar\w*|le ja\w*|lo) (?:cancel|return|w?v?aa?pas)|"
    r"(?:thiru?p+i anup+a|cancel pan+a|return pan+a|reject pan+a) ?(?:vendam|venam|venda|(?:dh?|th)(?:ee?|ii?)nga|koodadhu)",
    r"(?:डिलीवरी|पार्सल|ऑर्डर) (?:को )?(?:मत|न) रोक\S*|நிறுத்தாதீ[\u0B80-\u0BFF]*|(?:रद्द|कैंसिल|कैंसल|वापस|रिटर्न)(?: (?:करना|करने|कर|भेजना|भेजने|भेज|ले जाना))?(?: की ज\u093c?रूरत)? (?:मत|न(?![\u0900-\u097F])|नहीं)(?! आ)|मत (?:रद्द|कैंसिल|कैंसल|(?:भेज|कर)\S* वापस)|"
    r"(?<![\u0B80-\u0BFF])(?:திருப்பி|ரிட்டர்ன்|கேன்சல்|ரத்து|வாபஸ்)[\u0B80-\u0BFF]*(?: (?:அனுப்ப|பண்ண|செய்ய|எடுத்துட்டு போக|எடுக்க))?(?:ாதீ[\u0B80-\u0BFF]*| ?வேண்டாம்| ?வேணாம்| ?கூடாது)")

# "Why don't you bring it?" They want it.
WHY_NOT_BRING = rx(
    r"why (?:(?:do|did|have|has|are|is|can|could|will|would)(?:n'?t| not) (?:you|u|they|he|anyone|the \w+)|(?:do|did|have|has|are|is|can|will) (?:you|u|they|he|the \w+) not)"
    r"(?: (?:just|simply|yet|even|people|guys))* (?:bring|brought|deliver|com(?:e|ing)|came|send|sent|attempt|dispatch|ship|reach|arriv)\w*|"
    r"(?:delivery|parcel|order|saa?maa?n)?(?: ?(?:kyu+n?|kyo+n?)) (?:nah?i?n?|nhi) (?:kar|kr|la|bhej|aa|de|deliver kar) ?(?:rahe|rhe|raha|rahi|te|ta|ti|a rahe)(?: (?:ho|hai|hain))?",
    "क्य(?:ों|ूँ|ूं) नहीं (?:कर|ला|भेज|आ|दे|डिलीवर कर) ?(?:रहे|रहा|रही|ते|ता)(?: (?:हो|हैं|है))?|ஏன் (?:கொண்டு ?வர|அனுப்ப|டெலிவரி பண்ண|வர) ?(?:மாட்டேங்கிறீங்க|மாட்டேங்குறீங்க|மாட்றீங்க|ல|லை)")

# "Why was my order cancelled?" asks about a return; it does not ask for one.
ASKS_ABOUT_RTO = re.compile(r"(?<![a-z])(?:why|did|was|were|has|have|is|agar|if)(?![a-z])[^.!]*(?:cancel|return|refus)[^.!]*\?|agar (?:return|cancel)|"
                            r"(?:boy|courier|driver|rider|guy|agent|man|person|partner|executive|fellow) (?:has |have |had |just )?refused|अगर (?:वापस|रद्द)")

# "Can I return it if the size is wrong?" asks for the rules, and sends nothing back now. They are the brand's, so that is what we say.
_BACK = r"return\w*|exchang\w*|replace\w*|w?v?aa?pa+s\w*|(?:send|give|take|taken|taking|collect|pick) (?:(?:it|this|that|them) )?(?:up )?back|thiru?p+i\w*"
_BACK_INDIC = "वापस|वापिस|वापसी|रिटर्न|एक्सचेंज|लौटा|ரிட்டர்ன்|எக்ஸ்சேஞ்ச்|எக்ஸேஞ்ச்|திருப்பி"
GOES_BACK, IS_SWAPPED = rx(_BACK, _BACK_INDIC), rx(f"{_BACK}|badal\\w*", f"{_BACK_INDIC}|बदल|மாத்த|மாற்ற")
IF_IT_IS_NOT_RIGHT = rx(
    r"(?:if|in ?case|suppose|when|once)(?: [\w']+){0,5}? (?:wrong|small\w*|big\w*|large\w*|tight|loose|fit\w*|like\w*|suit\w*|match\w*|damaged?|defective|faulty|broken|torn|different|bad|good|right|correct|issues?|problems?)|"
    r"(?:pasand|size|fit|fitting|colou?r|quality|kharab|galat|damage\w*)(?: \w+){0,4}? toh?|agar(?: \w+){0,3}? (?:pasand|size|fit|fitting|colou?r|quality|kharab|galat|damage\w*)|"
    r"p[iu]d[iy]k+a\w*na+|size(?: \w+){0,2}? (?:il+a\w*na+|ser\w*na+|pat+h?a\w*na+)",
    r"(?:पसंद|साइज|साइज़|साईज|फिट|रंग|क्वालिटी|खराब|ख़राब|गलत|ग़लत|छोट|बड़)\S*(?: \S+){0,4}? तो(?![\u0900-\u0963])|(?:अगर|यदि)(?: \S+){0,3}? (?:पसंद|साइज|साईज|फिट|रंग|खराब|ख़राब|गलत|ग़लत)|"
    r"பிடிக்க(?:லை?(?:ன்)?னா|ாட்டி|வில்லை என்றால்)|(?:சைஸ்|சரியில்ல|டேமேஜ்)\S*(?: \S+){0,2}?(?:ன்)?னா(?![\u0B80-\u0BFF])")
ONCE_THEY_HAVE_IT = rx(
    r"(?:return|exchange|replacement) (?:policy|period|window|option|rules?|facility|available|allowed)|within \d+ days|(?:after|once|when) (?:(?:i|we) )?(?:(?:get|receiv|open|try|check|see|wear)\w*|(?:the )?delivery)|"
    r"(?:return|exchange|replace)(?: (?:it|this|the \w+))? (?:later|afterwards)|(?:delivery|lene|milne|dekhne|kholne|pehenne|try karne|check karne) ke ba+d|ba+d (?:me|mein|main) (?:return|exchange|w?v?aa?pa+s)|"
    r"(?:delivery ?k?ku|vaangina|patha) ?(?:apr[ao]m|ap+uram|piragu)|(?:apr[ao]m|ap+uram) (?:return|exchange|thiru?p+i)",
    r"(?:डिलीवरी|लेने|मिलने|देखने|खोलने|पहनने) के बाद|बाद में (?:वापस|रिटर्न|एक्सचेंज)|(?:रिटर्न|एक्सचेंज|वापसी) (?:पॉलिसी|का नियम|के नियम)|"
    r"(?:டெலிவரிக்கு|வாங்கின|பாத்த|பார்த்த) (?:அப்புறம்|பிறகு)|(?:அப்புறம்|பிறகு) (?:ரிட்டர்ன்|எக்ஸ்சேஞ்ச்|திருப்பி)|ரிட்டர்ன் பாலிசி")
IS_IT_POSSIBLE = rx(
    r"can (?:i|we|it|this|u|you)|could (?:i|we|it)|may (?:i|we)|will (?:i|we|you|u|it|they)|(?:i|we)(?:'ll| will| would| can)|is (?:it|this|there|return|exchange|that)|are (?:returns?|exchanges?|there)|do (?:you|u|they)|how (?:do|can|to|will)|what (?:if|is|about|happens)|"
    r"possible|allowed|available|eligible|policy|option|sakt?[aei]\w*|skt[aei]|ho ?(?:g[ai]|jaa?y?e?g[ai]|paa?y?e?g[ai])|mileg[ai]|karoge|loge|lenge|(?:kar|de|bhej) ?(?:dunga|dungi|denge|doonga|doongi)|kya|mudiyum\w*|\w+la+ma+|\w+uma+|\w+ngala+|\w+duven",
    r"\?|सकत|सकूँ|सकूं|होग[ाी]|हो ?जा[एय]|मिलेग|क्या|लोगे|लेंगे|(?:कर|दे) ?(?:दूँग|दूंग|देंग)|पॉलिसी|முடியும|முடியுங்க|லாமா|ுமா|ீங்களா|டுவேன்|பண்ணுவேன்")

PREPAID = rx(r"upi|u p i|you (?:pee|pi) (?:eye|aa?i)|scan|qr|pay kar (?:du|dunga|dungi|deta|deti|sak\w*)|g ?pay|google pay|phonepe|paytm|bhim|(?:pay(?:ment)?|upi) link|send (?:me )?(?:the |a )?link|link (?:bhej\w*|send)|bhej\w* (?:do |dijiye )?link|(?:credit|debit) card|net ?banking|prepaid|"
              r"online (?:hi |la |le |mein |me |se )*(?:pay\w*|paise|kar\w*|de\w*|le (?:lo|lena|lijiye)|lelo)|(?:mobile|phone) (?:se|la) (?:pay\w*|paise)|link (?:de\w*|do|anup\w*)|pay\w* (?:\w+ )?online|(?:by|with|se) card|card se",
              r"ऑनलाइन|यूपीआई|यू पी आई|யு பி ஐ|पेटीएम|गूगल पे|फोनपे|लिंक|(?:मोबाइल|फोन|फ़ोन|कार्ड) से (?:\S+ )?(?:पेमेंट|भुगतान|पे |पैसे)|லிங்க்|ஆன்லைன|யுபிஐ|யூபிஐ|ஜிபே|கூகுள் பே")
NOT_PREPAID = rx(r"(?:not|no|never|n'?t) (?:\w+ )?interest(?:ed)? in (?:an? |the |doing |making |paying )*(?:online|upi|prepaid|card|digital)(?: pay\w*)?|"
                  r"(?:online|upi|prepaid)(?: pay\w*)? (?:me|mein|la|ku|ke liye) (?:\w+ )?(?:interest(?:ed)?|viruppam|ishtam) (?:nah?i?n?|nhi|illa\w*)|"
                  r"cash (?:(?:mein|me|hi) ){0,2}(?:pay|payment|de|dena|deni|du|dunga|dungi|denge|hi)(?! nah)(?: (?!nah)\w+)?|(?<!not )(?<!n't )(?<!cant )(?<!wont )(?<!dont )(?:pay|paying|payment)(?: (?:is|will be|would be|only))? (?:in |by |with |through )?cash(?! on)|cash (?:me|mein)$|cash only|"
                  r"cash\w* (?:kudu\w*|tharen|tharom)|(?:can'?t|cannot|can not|won'?t|don'?t|do not|no|not) (?:want to )?(?:pay |do |have )?(?:online|upi|prepaid)(?: pay\w*)?|"
                  r"online (?:pay\w* )?nah?i?n?.*|upi nah?i?n?.*|no need (?:for|of|to send)(?: (?:the|a|any))? (?:link|online|upi)|(?:do not|don'?t) (?:need|want|send)(?: me)?(?: (?:the|a|any))? link|link (?:mat|na) \w+|link ki (?:z|j)aru?rat nah?i",
                  r"(?:कैश|नकद) (?:में |ही )?(?:दूँगा|दूंगा|दूँगी|दूंगी|देंगे|दे दूँ|दे दूं)|(?:கேஷ்|கேஷா|பணமா) (?:கொடு|தர|குடு)|ऑनलाइन (?:\S+ ){0,3}?(?:नहीं|मत)|ஆன்லைன\S* (?:\S+ ){0,3}?(?:முடியாது|வேண்டாம்|இல்ல)")

NO_CASH = rx(r"(?:not|never|no|cannot|(?:do|does|did|ca|wo|would|could|is|are|am)n'?t|without|avoid|instead of|rather than)(?: (?:want|wanna|like|prefer|wish|able|going|planning|willing))?(?: to)?(?: be)? (?:pay|paying|do|doing|have|use|using)(?: (?:in|by|with|the|any))* cash")

# "Actually no, I'll arrange cash": no word against paying online, but that is what it means after "can I pay online?".
_WILL = r"(?: ?(?:'ll|will|can|shall|'ve|have|'d|would|am|'m|now|also|just|already|definitely|surely|rather|prefer to|like to|try to|going to|gonna|go and|managed to))*"
_READY = r"(?:ready|redi|taiya+r|tayya?r|tayar|arrange|inte?za+m|jugaa?d)"
CASH_NOW = rx(
    rf"(?<!if )(?:i|we){_WILL} (?:arranged?|keep|kept|have|got|get|withdr[ae]wn?|brought|bring|collected|borrowed|found|pay|give|hand)(?: (?:the|some|enough|my|exact|full|it|in|him|you|with|by|out|of|over))* (?:cash|money|cod)|"
    r"(?:cash|money|amount)(?:'s| is| will be|'ll be| has been| now)* (?:ready|available|arranged|with me|in hand|kept|sorted|fine|ok|okay|better|good)|"
    r"(?:keep|make|leave|let|have) it (?:(?:as|on|be|stay|to) )*(?:cod|cash)|(?:cod|cash on delivery|cash)(?: (?:itself|hi))? (?:only|please|itself|works|is (?:fine|ok|okay|good|better))|"
    r"(?:stick|go|stay|continue|back|change it) (?:with|to) (?:cod|cash)|(?:prefer|rather (?:do|use)) (?:cod|cash)|"
    rf"cash(?: (?:hi|to|toh|mein|me|ka|ki|ko|bhi|main|hum|mere paas|abhi|ab|sab))* (?:{_READY}|nikaa?l\w*|rakh\w*|laa?(?:unga|ungi|ata|ati|ke|kar)|le aa\w*|rehne|rahega|chalega|theek|sahi)(?!(?: \w+){{0,2}} nah?i)|"
    rf"(?:paise|paisa|rupaye)(?: (?:to|toh|ab|abhi|bhi|sab|hi))* (?:{_READY}|nikaa?l (?!ga?y)\w+|rakh\w*|aa ga?y\w*|mil ga?y\w*)(?!(?: \w+){{0,2}} nah?i)|cod (?:hi|rehne|rakh\w*|kar\w*|theek|chalega)|"
    r"(?:cash|kaasu|panam)\w*(?: (?:ae|aa|a|ah|ippo|ellam))* (?:(?:ready|redi|arrange)(?:a|ah|aa)?(?: (?:pan+\w*|iru\w*))?|edu?th\w*|k[uo]du\w*|thar\w*)(?! illa)",
    "(?:कैश|नकद|नक़द)(?: (?:ही|तो|का|की|में|भी|अब|अभी|मैं|हम|सब))* (?:तैयार|रेडी|इंतज़ाम|इंतजाम|निकाल|रख|अरेंज|जुगाड़|रहने|चलेगा|ठीक|दे|दूँ|दूं)(?!\\S*(?: \\S+){0,2} नहीं)|"
    "(?:पैसे|पैसा|रुपये)(?: (?:तो|का|की|भी|अब|अभी|सब))* (?:तैयार|रेडी|इंतज़ाम|इंतजाम|निकाल|अरेंज|जुगाड़|आ गए|मिल गए)(?!\\S*(?: \\S+){0,2} नहीं)|सीओडी (?:ही|रहने)|"
    "(?:கேஷ்|கேஷா|பணம்|பணமா|காசு|காசா)[\u0B80-\u0BFF]* (?:\\S+ )?(?:ரெடி|தயார்|ஏற்பாடு)[\u0B80-\u0BFF]*(?!(?: \\S+)? இல்ல)|(?:கேஷா|பணமா|காசா)[\u0B80-\u0BFF]* (?:குடு|கொடு|தர|தா)")


# "Reschedule it", "some other day": they have not said when, so we ask.
NEW_TIME = rx(r"re-?schedul\w*|postpone\w*|prepone\w*|(?:change|shift|move|edit|update) (?:the |my |this )?(?:delivery |booking )?(?:"
               r"time|timings?|date|day|slot|schedule|booking|delivery(?! (?:boy|guy|man|person|partner|address|charges?|fee)))|"
               r"(?:another|different|some other|any other|new) (?:day|time|date|slot|timing)|"
               r"(?:time|timing|date|din|day|slot|delivery|booking) (?:\w+ )?(?:change|badal\w*|badl\w*|shift)|"
               r"(?:kisi|koi) (?:aur|dusr[ae]|doosr[ae]) (?:din|time|tareekh)|(?:aur kisi|dusr[ae]|doosr[ae]) (?:din|time)|(?:phir|fir) kabhi|kabhi aur",
               r"(?:समय|टाइम|तारीख|डेट|दिन|डिलीवरी) (?:\S+ )?(?:बदल|चेंज)|रीशेड्यूल|(?:किसी|कोई) और (?:दिन|समय|टाइम|तारीख)|(?:और किसी|दूसर[ेा]) (?:दिन|समय|टाइम)|(?:फिर कभी|कभी और)|"
               r"(?:நேர|தேதி)\S* (?:\S+ )?(?:மாற்ற|மாத்த)|வே(?:று|ற) (?:ஒரு )?(?:நாள்|நேரம்|தேதி)|(?:இன்னொரு|மற்றொரு) நாள்")
NOT_CHANGE = rx(r"(?:do not|don'?t|not|no need to|never) (?:(?:want|need|have) to )?(?:re-?schedule|postpone|change|shift|move)|"
                 r"(?:change|badal\w*|badl\w*|re-?schedule) (?:(?:kar\w*|ki (?:koi )?(?:zar|jar)[ou]+rat) )?(?:mat|nah?i?n?)|(?:nah?i?n?|mat|na) (?:change|badal\w*|badl\w*)|"
                 r"maa?t+h?a+ ?(?:vendam|venam|venda|vendaam|theva ?illa\w*|(?:dh?|th)(?:ee?|ii?)nga)",
                 r"(?:बदल\S*|चेंज)(?: की (?:कोई )?ज\u093c?रूरत)? (?:मत|नहीं)|(?:मत|नहीं) (?:बदल|चेंज)|மா(?:ற்ற|த்த) ?(?:வேண்டாம்|வேணாம்|தேவையில்ல)|மா(?:ற்றா|த்தா)தீ[\u0B80-\u0BFF]*")
_OLD = r"(?:old|earlier|previous|original|existing|booked|current)"
_TIME = r"(?:one|day|time|timings?|slot|date|booking|schedule|plan)"
_IS_FINE = r"(?:ok|okay|okey|fine|good|better|best|perfect|correct|right|works)"
_PEHLE = r"(?:pehle|pahle|pehla|pahla|purana|purani|purane|puraana|pichh?la)"
_RAKHO = r"(?:theek|thik|teek|sahi|rakh\w*|re?a?he?ne|ok|okay|chaleg\w*|fine|acch?h?a|best|better)"
_ALONE_END = r"(?:[ ,.!]+(?:it|yaar|bhai|na|ab|phir|fir|sir|ji|then|please|pls|thanks|thank you|anna|bro))*\W*$"
# "Leave it", "rehne do", "the old time is fine": they drop the change that they had asked for. Only if something is booked.
LEAVES_IT = rx(
    r"leave (?:it|that|this)(?! (?:with|at|to|near|by|in|on|out\w*|inside|there|here|for|if|when|before|after|next|behind|under|down\w*|up\w*|till|until|unattended))|let it be|(?:forget|drop|skip) (?:it|that|about (?:it|that))(?! (?:at|with|off|in|to|near|by|on)(?![a-z]))|"
    r"never ?mind|nvm|(?:cancel|undo|drop|forget|ignore|skip) (?:the|this|that|my)(?: \w+)? (?:changes?|reschedul\w+|messages?)|ignore (?:it|that|this)|(?:scrap|disregard) (?:it|that|(?:the|my) \w+(?: \w+)?)|i take (?:it|that|this) back|leave (?:\w+ ){0,3}as (?:it )?(?:is|was)|keep (?:it |things |everything )?(?:as (?:it )?(?:is|was)|as before|unchanged|the same)|"
    rf"(?:keep|sta?y (?:to|with)|stick (?:to|with)|go (?:back to|with|for)|back to|prefer|want|retain|continue with|leave)(?: (?:the|my|that|it))* (?:{_OLD}|first) {_TIME}|(?:{_OLD}|the first) {_TIME} (?:(?:is|was|will be|would be|itself|still|also|only|much) )*{_IS_FINE}|"
    r"(?:same )?as (?:before|earlier|booked|planned|it was)|"
    r"re?a?he?ne? ?(?:(?:hi|bhi) )?(?:do|dijiye|dijiyega|dein|dena|dedo)|"
    rf"{_PEHLE}(?: (?:wala|wali|wale|vala|ka|time|din|day|slot|booking|date|hi|jo|tha|jaisa|jaise))* {_RAKHO}|(?:jaisa|jaise|jo)(?: (?:tha|thi|hai|pehle|booked|book|already))+(?: (?:waisa|vaisa|waise|vaise|wahi|wohi))?(?: hi)? {_RAKHO}|"
    r"(?:wahi|wohi|vahi)(?: hi)? (?:rakh\w*|rehne|rahne)(?: \w+){0,3} (?:tha|thi)|(?:waisa|vaisa|waise|vaise)(?: (?:hi|ka))* (?:waisa )?(?:rakh\w*|rehne|rahne)|"
    r"ap+adiye(?:y[ae])? (?:iruk+at+um|vidunga|vai\w*|vechu\w*)|(?:pa[zl]h?aya|munnadi|munna|mudh?alla|modh?alla|erkanave)(?: \w+){0,2} (?:podh?um|pothum|ok|okay|sari|seri|iruk+at+um)|(?:munnadi|munna|mudh?alla|modh?alla) (?:sonna|book pan+a) (?:time|neram)\w*",
    r"रहने (?:ही |भी )?(?:दो|दीजि|दें|दे)|(?:पहले|पहला|पुराना|पुरानी|पुराने|पिछला)(?: (?:वाला|वाली|वाले|का|समय|टाइम|दिन|स्लॉट|ही|जो|था|जैसा|जैसे))* (?:ठीक|सही|रख|रहने|चलेगा|ओके|बेहतर)|"
    r"(?:जैसा|जैसे|जो)(?: (?:था|थी|है|पहले|बुक))+(?: (?:वैसा|वैसे|वही))?(?: ही)? (?:रख|रहने|ठीक|सही|चलेगा)|"
    r"वैसा ही (?:रख|रहने)|(?:அப்படியே|பழையபடி\S*|முன்ன மாதிரி\S*) (?:இருக்கட்டும்|விடு|விட்டு|வை|வச்சு|வெச்சு)|(?:பழைய|முன்னாடி|முன்ன|முதல்ல|ஏற்கனவே)(?: \S+){0,2} (?:போதும்|ஓகே|சரி|இருக்கட்டும்|நல்லது)|(?:முன்ன|முன்னாடி|முதல்ல) (?:சொன்ன|புக் பண்ண) (?:நேர|டைம்)[\u0B80-\u0BFF]*")
# "Chhodo", "no need", "my mistake" mean that only if it is all they say.
LEAVES_IT_ALONE = re.compile(
    r"^\W*(?>(?:nah?i?n?|no|okay|ok|oh|acch{0,2}a|arr?e|chalo|seri|sari|sorry|venam|vendam|yaar|bhai|please|pls|its|it is|there is|koi|kuch|mujhe|illa|paravayilla)[ ,.]*)*(?:"
    r"chh?o[dr]h?(?:o|iye|e)?(?: (?:do|dijiye))?|jaa?ne ?(?:do|dijiye)|vidunga|vidu|vit+[ui]dunga|vit+runga|(?:no|not) need(?:ed)?(?: (?:to|of|for) (?:it|that|do \w+))?|not (?:required|necessary)|"
    r"(?:do not|don'?t) (?:bother|do (?:anything|it|that))|ignore|skip|(?:zar|jar)[ou]+rat nah?i?n?(?: hai)?|th?ev[ae]i ?illa\w*|"
    r"(?:it was )?(?:my|a|by) (?:mistake|bad)|wrong chat|th?ap+a (?:anup+i\w*|sollit+\w*)|galti (?:se|ho ga?[iy]i?|thi)(?: (?:\w+ )?(?:bola|bol diya|likha|likh diya|bheja|bhej diya|msg|message|ho gaya))?)"
    rf"{_ALONE_END}|"
    r"^\W*(?:(?:नहीं|अच्छा|अरे|चलो|कोई|इसकी)[ ,]*)*(?:छोड\u093c?(?:ो|िए|िये| दो| दीजिए)|जाने (?:दो|दीजिए)|ज\u093c?रूरत नहीं(?: है)?|गलती (?:से|हो गई)(?: (?:बोल|लिख|भेज)\S*(?: दिया)?)?)\W*$|"
    r"^\W*(?>(?:இல்லை|இல்ல|சரி|பரவாயில்லை|பரவாயில்ல|வேண்டாம்|வேணாம்|(?:தப்பா|தவறா)\S* (?:அனுப்பி|சொல்லி|போட்டு)\S*)[ ,.]*)*(?:விடுங்க|விடுங்கள்|விட்டுடுங்க|விட்ருங்க|விடு|தேவை ?யில்ல\S*|தேவை இல்ல\S*)\W*(?:பரவாயில்ல\S*\W*)?$")
NO_COMMA = re.compile(r"^\s*(?:no|nope|nah?i?n?|नहीं|இல்லை)\s*,")  # "नहीं, बदलना है" is "no, change it"; without the comma, "do not change it"
CHANGE_IT = re.compile(r"(?:(?:please|pls|i|want|need|to|can|you|we|mujhe|kuch|something|मुझे|कुछ) )*"
                       r"(?:change|badal(?:na|o|do|ni)?|badlo|बदलना|बदलनी|बदलो|बदल दो|चेंज|மா(?:ற்ற|த்த)(?:ணும்|னும்|வும்| வேண்டும்))"
                       r"(?: (?:it|this|something|kuch|karna|karo|kar|do|hai|please|pls|है|करना|करो))*")

NO_CHANGES = rx(
    r"(?:there (?:is|are) )?(?:no|without)(?> (?:other|more|further|any|need (?:for|of)(?: any)?))* (?:changes?|corrections?|modifications?)(?: (?:needed|required|necessary|at all|from my side))*|"
    r"nothing (?:else |more )?(?:to|needs to|has to) (?:be )?(?:changed?|corrected|add)|(?:do not|don'?t|no need to) change anything|(?:kuch (?:bhi )?(?:change |badlaa?v )?|koi (?:bhi )?(?:change|badlaa?v) )nah?i?n? (?:badalna|change|karna|chahiye|hai)(?: (?:karna|hai))*|"
    r"(?:edh?uvum|onnum) maa?tha ?vendam", r"कुछ (?:भी )?नहीं बदलना(?: है)?|कोई (?:बदलाव|चेंज) नहीं(?: (?:चाहिए|करना|है))*|(?:எதுவும்|எதையும்|ஒண்ணும்) மா(?:ற்ற|த்த) ?வேண்டா[\u0B80-\u0BFF]*|மாற்றம் (?:எதுவும் )?(?:இல்லை|இல்ல|வேண்டாம்)")
NOTHING = re.compile(r"(?:no |nah?i?n? )?(?:nothing(?: else)?|none|kuch (?:bhi )?nah?i?n?|(?:edh?uvum|onnum|onnume) (?:illai?|vendam))|(?:नहीं )?कुछ (?:भी )?नहीं|(?:எதுவும்|ஒண்ணும்|ஒன்றும்|ஒன்னும்) (?:இல்லை|இல்ல|வேண்டாம்)")
NO = rx(r"no|nope|nah?i?n?|naa|wrong|galat|incorrect|not (?:right|correct|ok|okay|good)|vendam|illai", "👎|❌|नहीं|गलत|ग़लत|இல்ல(?!ையா|யா)|தவறு|வேண்டாம்")
YES = rx(r"y|yes+|yeah|yep|yup|ya|ok|okay|okey|k|correct|right|sure|confirm(?:ed)?|haa?n?|hanji|haanji|ji|sahi|theek|thik|"
          r"done|fine|absolutely|definitely|of course|great|go ahead|go for it|spot on|lock it in|100 ?percent|perfect|a+ma+(?:m|nga|mnga|pa|ma)?|seri(?:nga|pa|ma)?|sari(?:nga|pa|ma)?|kandip+a+(?:ga)?|nicha?yama+|please do",
          r"(?<![\u0900-\u097F])(?:हाँ|हां|जी(?![\u0900-\u097F]))|सही|ठीक|ओके|बिल्कुल|बेशक|இதுதான்|(?:இது|அதே) தான்|அதேதான்|பண்ணிடுங்க|ஆம்|ஆமா|சரி|கரெக்ட்|ஓகே|கண்டிப்பா|நிச்சயமா|👍|👌|✅")  # "कहाँ" (where) is not a yes

ALSO_YES = re.compile(r"(?:(?:that ?i?s |sounds |looks |all )?(?:good|alright|cool|nice)|bilkul|pakka|ya+|yahi|यही|chaleg[ai]|got it|fine with me|चलेगा|"
                      r"(?:book |confirm |bas |haan? )*(?:kar|kr) (?:do|dijiye|dena|dein)|(?:book|confirm) (?:it|karo|kardo)|(?:बुक |कन्फर्म |बस )*कर (?:दो|दीजिए|दीजिये|देना|दें))(?: (?:hai|h|है|sir|bro|bhai|thanks|thank you|ji|na|please|pls|भाई|जी))*")

# -- questions, and why nobody opened --------------------------------------------

# "Kal aaoge na?": after a verb at the end, "na" is "right?" and not "no".
TAG = re.compile(r"(?<![a-z])([a-z]*(?:[^k]o|oge|enge|ega|egi|unga|ungi|hai|hain|h|ana|ena|arna|ejna|aye|iye|kte|kta|theek|thik|sahi)) na+(?=\s*(?:[?!.,;]|$|(?:please|pls|plz|bhai|yaar|sir|ji)(?![a-z])))")
# A question that speaks to us, proposes something or asks whether it is fine is about the delivery too, whatever else is in it:
# "my exam ends on Wednesday, shall we say then?", "parso salary aayegi, us din aaoge?"
TO_US = rx(r"(?:can|could|would|will|shall|may|should) (?:you|u|we|i|someone|somebody)|(?:for|suits?) (?:you|u|your)|you (?:guys|people)|a+o ?ge|a+y?enge|la+o ?ge|la+y?enge|do ?ge|de (?:sakte|sakoge|paoge)|kar ?(?:o ?ge|sakte)|"
            r"(?:vara|kudukka|thara) mudi\w*|varuv?[ie]+nga\w*|(?:will|would|does) (?:\w+ )?(?:do|suit|work)",
            r"आओगे|आ[एये]\S*गे|लाओगे|ला[एये]\S*गे|दोगे|(?:दे|कर|ला) (?:सकते|पाओगे|पाएँगे|पाएंगे)|வரீங்க|வருவீ|வர முடி|கொடுப்பீ|கொடுக்க முடி|தருவீ")
NOT_YOU = re.compile(r"(?<![a-z])(?:can'?t|won'?t|couldn'?t|wouldn'?t|isn'?t|don'?t)(?= (?:you|u|it|we|i|there|he|they|someone|somebody)(?![a-z])[^?]*\?)")  # "can't it be tomorrow?"
# "There" in these does not point to another place.
THERE_IS = re.compile(r"(?<![a-z])(?:(?:is|are|will) there|there (?:is|are|be)|(?:will|ill|would|ll) be (?:there|around|in))(?![a-z])")
# "Would Wednesday work?", but not "I have work on Wednesday".
SUITS = re.compile(r"(?<!at )(?<!have )(?<!got )(?<!to )(?<!my )(?<!i )(?<!we )(?<!am )(?<!'m )(?<!from )(?<!for )(?<!of )(?<!off )(?<!with )(?<![a-z])work(?:s|ing)?(?![a-z])")
ASKS_FIRST = re.compile(r"\s*(?:(?:hi|hello|hey|so|ok|okay|and|please|sorry|then)[\s,]+)*(?:can|could|would|will(?! be)|shall|should|is|are|do|does|may|any|possible|how about)(?![a-z])")


# -- a change of mind, and words that were split -------------------------------

# "Cancel it. Oh wait, my wife wants it": a part that starts like this takes back what came before it.
TURNS = re.compile(r"\s*(?:(?:oh|hmm+|um+|arr?e+y?|ayyo|aiyo|ok|but|lekin|अरे|ओह|लेकिन|ஐயோ|ஆனா)[\s,]+)*"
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
    back = bool(RTO_STRONG.search(later) or RTO_WEAK.search(later) or NOT_NEEDED.search(later) or dont_bring(later) == RETURN) and not NOT_RTO.search(later)
    timed = bool(find_day(later) or find_slot(later))
    if back and not timed and u.rto:
        u.day = u.slot = None
    elif u.rto and not back and (timed or WANTED.search(later)):
        u.rto, u.wants_it = False, True


def _clean(text: str) -> str:
    """In small letters, with the words repaired that matter most."""
    return plain_numbers(TAG.sub(r"\1", _join(fix_typos(text.lower()))))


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


def only_a_time(text: str) -> bool:
    """Is a day or time all that this is about, as far as we know its words? Whoever says "no" or "not" in it means more than that."""
    text = GREETING.sub(" ", NOT_YOU.sub(" can ", plainly(_clean(normalise(text)))))
    if SAYS_LATER.search(text) or NEGATION.search(text) or NO.search(text):
        return False
    text = re.sub(r"(?<!\d)\d{1,2}(?:st|nd|rd|th)(?![a-z])", " ", text) if find_day(text) else text  # "26th delivery"
    return not besides_yes(SUITS.sub(" ", THERE_IS.sub(" ", text))) - HELLO - ASKING - PLAIN_DELIVERY - {"?"}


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


def _wants_the_parcel(text: str, for_sure: bool) -> bool:
    """"Just come tomorrow", "send my parcel": what they say beside "stop messaging me". There, "I am busy" only says why."""
    u = understand(text)
    wish = u.is_request or u.keeps_order
    if for_sure:
        wish = u.day or u.slot or u.any_time or u.address or u.prepaid or (wish and ABOUT_DELIVERY.search(text.lower()))
    return bool(wish) and not (u.rto or u.no or u.refused or QUESTION.search(text.lower()))


# Beside an insult, a wish all the same: "stop wasting my time and bring my parcel".
BRING_IT = rx(r"(?<!not )(?<!n't )(?<!dont )(?<!never )(?:bring|send|deliver|give) (?:me |us )?(?:it|(?:my|the|our) (?:parcel|order|package|delivery|product|item|stuff|things?))(?! back)|"
              r"(?:parcel|order|saa?maa?n|maal) (?:jaldi |abhi |to |toh )?(?:lao|la ?do|le ?(?:kar |ke )?aa?o|bhejo|bhej ?do|de ?do)|(?:parcel|order) ?a?i? (?:anup+u\w*|kondu ?va\w*|k[ou]d+u\w*|tha+nga)",
              r"(?:पार्सल|ऑर्डर|सामान) (?:जल्दी |अभी |तो )?(?:लाओ|ला दो|ले आओ|लेकर आओ|भेजो|भेज दो|दे दो)|(?:பார்சல|ஆர்டர|பொருள)\S* (?:சீக்கிரம் )?(?:அனுப்பு|கொண்டு வா|குடு|கொடு|தாங்க)")


def _asks_about_returns(low: str) -> bool:
    """Could it go back later, if it does not fit? "It does not fit, take it back" is no question, and nor is "return it"."""
    later = IF_IT_IS_NOT_RIGHT.search(low)
    return bool(((later and IS_SWAPPED.search(low)) or (GOES_BACK.search(low) and ONCE_THEY_HAVE_IT.search(low))) and IS_IT_POSSIBLE.search(low))


def understand(raw: str, *, brand: str = "", city: str = "", expects_address: bool = False) -> Understanding:
    text = without_or_else(the_day_after(normalise(raw)))
    low = _clean(text)
    u = Understanding(language=detect_language(text) or detect_language(low))
    low, u.leave_with = leave_with(low, expects_address)
    if u.leave_with:
        text = leave_with(text, expects_address)[0]
    low, u.about_call = about_a_call(low)
    if u.about_call:
        text = about_a_call(text)[0]
    bare = NOT_WORDS.sub("", low).strip()

    told = opts_out(text, low, INSULTS)
    beside = without_the_money(low) if told == "word" else ""
    if NOT_RTO.search(beside) or WANTS_IT.search(beside) or has_time(beside):
        told = "maybe"  # "STOP! Don't send it back": we ask what they mean
    elif told in ("plain", "maybe") and (left := without_the_messages(text)) != text:
        u.bring_instead = _wants_the_parcel(left, for_sure=told == "plain")
        if u.bring_instead and not FOR_GOOD.search(low):
            told = "maybe"  # "don't message, just come tomorrow": after an opt-out, nobody could book that
        if told == "maybe":
            text, low = left, _clean(left)  # "not before 10" is about the messages
    if told == "plain" and A_PHONE.search(low):
        told, u.wants_human = "", True  # "don't contact me on this number, use 98765 43210": a person has to change that
    u.stop, u.asks_to_stop = told in ("word", "plain"), told == "maybe"
    no_machine = NO_MACHINE.search(low)
    if no_machine and (_TALKS.search(no_machine.group()) or HUMAN.search(low)):  # "I don't want the sewing machine" is a return
        low, u.wants_human = NO_MACHINE.sub(" ", low), True
    u.abuse = bool(ABUSE.search(low) or (brand.lower() != "bewakoof" and BEWAKOOF.search(low)))
    u.wants_human = u.wants_human or bool(HUMAN.search(DENIES.sub(" ", THANKS_FOR_HELP.sub(" ", low))))  # "he did not call me"
    u.complains, u.denies = bool(COMPLAINS.search(low)), bool(DENIES.search(low))
    u.damaged = bool(DAMAGED.search(low))
    u.wrong_number = bool(WRONG_NUMBER.search(low))
    u.already_paid = bool(ALREADY_PAID.search(low))
    u.already_has = bool(has := _already_has(without_what_happened(low))) or u.leave_with == IS_THERE
    asks_if_it_came = has is None or bool(ASKS_IF_IT_CAME.search(low))
    names_it = only_names_it(low) and not (YES.search(low) or u.leave_with or u.about_call)
    u.asks_what = bool(WHICH_ORDER.search(low)) or names_it
    u.asks_which_order = asks_if_it_came or u.asks_what or bool(WHEN_WHERE.search(low))
    u.asks_discount = bool(DISCOUNT.search(low))
    u.address_is_right = bool(ADDRESS_RIGHT.search(low))
    no_hurry = bool(NO_HURRY.search(low))
    u.none_of_them = bool(NONE_OF_THEM.search(low))
    u.any_time = (bool(ANY_TIME.search(low)) or wants_it_now(low)) and not (no_hurry or u.none_of_them)
    u.same_time = bool(SAME_TIME.search(low))

    rest, waited = without_the_wait(low)  # "3 din se wait kar raha hu" is no wish for a day in three days
    u.waited, since_then = waited == WAITED, rest
    if waited:
        text = without_the_wait(text)[0]
    if (not u.address_is_right or re.search(r"(?<!\d)\d{6}(?!\d)", low)) and (expects_address or ADDRESS_WORD.search(low) or re.search(r"(?<!\d)\d{6}(?!\d)", low)):
        u.address, rest = find_address(text, city, expects_address)
        rest = _clean(rest)
    elif u.address_is_right and set(found := find_address(text, city, expects_address)[0]) == {"landmark"} and found["landmark"] != NONE:
        u.address = found  # "the address is correct, it's opposite the temple"
    u.no_other_address = bool(NO_OTHER_ADDRESS.search(low))
    u.new_address = bool(NEW_ADDRESS.search(low)) and not (u.address or u.address_is_right or u.no_other_address)

    u.wants_change = bool(CHANGE_IT.fullmatch(NOT_WORDS.sub("", NO_COMMA.sub("", low)).strip()))
    u.several_times = sum(bool(pattern.search(rest)) for pattern in (*WEEKDAYS, *(p for _, p in RELATIVE), *SLOT_WORDS.values())) > 1
    u.hour = named_hour(rest)
    said, not_theirs = without_a_refusal_not_theirs(plainly(rest))  # "I never refused it", "who cancelled my order?"
    everything = without_what_happened(said)
    happened = bool(waited) or everything != said  # "nobody came today" is no wish for today
    not_now = (later := LATER_THAN_NOW.sub(" ", everything)) != everything
    if not_now and (find_day(later) or find_slot(later)):
        everything, u.several_times = later, True
    rest, not_then, u.refused = without_refused(everything)
    negated: set[str] = set()
    u.day, u.slot = find_day(rest, negated), find_slot(rest, negated)
    if not QUESTION.search(rest):  # "kal nahi aa sakte kya?" asks for tomorrow
        u.refused |= {f"{u.day} {what}" if u.day and what in SLOT_WORDS else what for what in negated}
    if u.refused and u.leave_with not in ("", NOBODY_ELSE, IS_THERE) and not forbids_the_visit(everything):
        # "I won't be home tomorrow, leave it with the guard": then tomorrow it is
        rest, not_then = NEGATION.sub(" ", everything), ""
        u.day, u.slot = u.day or find_day(rest), u.slot or find_slot(rest)
        u.refused -= {str(u.day), u.slot, f"{u.day} {u.slot}"}
    asks_for_time = bool(u.day or u.slot) and bool(QUESTION.search(rest) or ASKS_FIRST.match(rest)) and only_a_time(rest)
    if u.day and not (u.slot or asks_for_time) and (QUESTION.search(rest) or re.search(r"kaun ?sa|kitne baje", rest)) and not (
            ABOUT_DELIVERY.search(rest) or ((FINE.search(rest) or TO_US.search(rest)) and not SAYS_LATER.search(rest))):
        u.day, u.maybe_day = None, u.day  # "Aaj match kaun jeeta?" names a day but not for a delivery
    u.off_topic = bool(QUESTION.search(low)) and not (u.day or ABOUT_DELIVERY.search(low))

    u.keeps_order = bool(NOT_RTO.search(rest))
    without = OTHERS_NO.sub(" ", ASKS_ABOUT_RTO.sub(" ", NOT_RTO.sub(" ", STOP_PHRASE.sub(" ", rest))))  # "message mat bhejo" is not about the parcel
    if u.damaged:
        without = TURNED_AWAY.sub(" ", without)  # "it was torn, so I refused it"
    if not_now:
        without = LATER_THAN_NOW.sub(" ", without)  # "don't bring it now"
    kept, without = without, LEAVES_IT.sub(" ", NOT_CHANGE.sub(" ", without))  # nor is "cancel the change"
    says_no = "" if u.refused or not_then or u.leave_with not in ("", IS_THERE) or u.about_call else dont_bring(without)  # "don't deliver it"
    if NOT_NEEDED.fullmatch(without.strip(" .,!")):
        u.not_needed = True  # what? agent.py knows what we had asked
    u.rto = not u.stop and bool(RTO_STRONG.search(without) or (
        (RTO_WEAK.search(without) or NOT_NEEDED.search(without) or says_no == RETURN) and not (u.day or u.slot or u.address or kept != without)))
    u.wrong_number = u.wrong_number and not (u.rto and A_GUESS.search(low))
    u.wants_it = bool(WANTS_IT.search(without) or NOT_LATE.search(low)) and not (u.rto or u.stop)  # "der mat karo": they want it, and soon
    u.keeps_order = u.keeps_order or (bool(not_theirs) and not u.rto)
    u.prepaid = bool(PREPAID.search(low)) and not NOT_PREPAID.search(low) and not u.already_paid
    u.pays_cash = bool(NOT_PREPAID.search(low) or (CASH_NOW.search(low) and not PREPAID.search(low))) and not NO_CASH.search(low)
    _change_of_mind(u, low)
    if not (u.day or u.slot or u.any_time or u.rto or u.address or u.new_address or NOT_CHANGE.search(rest)):
        u.new_time = not_then == "day" or no_hurry or not_now or says_no == NOT_NOW or bool(NEW_TIME.search(rest))
        u.new_slot = not_then == "slot" and not u.new_time

    answer = NO_PROBLEM.sub(" yes ", SAME_TIME.sub(" ", GREETING.sub(" ", rest)))
    without_changes = NO_CHANGES.sub(" ", answer)
    u.no_changes = without_changes != answer or bool(NOTHING.fullmatch(bare))
    if LEAVES_IT_ALONE.search(low):
        u.leaves_it = "all"
    elif LEAVES_IT.search(low) or (NOT_CHANGE.search(low) and not (u.no_changes or QUESTION.search(low))):
        u.leaves_it = "part"
    if YES.search(without_changes):
        answer = without_changes  # "yes, no changes"
    u.no = bool(NO.search(answer)) and not (u.rto or not_theirs)  # "no, I never refused it"
    u.yes = (bool(YES.search(answer)) or (u.keeps_order and not not_theirs)) and not u.no  # "I never refused it" is no yes to a day
    u.yes = u.yes or bool(ALSO_YES.fullmatch(bare))
    u.keeps_order = u.keeps_order or u.wants_it or u.bring_instead or u.leave_with not in ("", IS_THERE) or bool(u.about_call)
    if u.abuse and not (u.no or u.rto or u.refused) and BRING_IT.search(low):
        u.keeps_order = True
    u.besides_yes = more_than_yes(without_changes) if u.yes or without_changes != answer else besides_yes(answer)
    if COME_LATE.search(low) and u.slot == "evening":
        u.besides_yes = u.besides_yes | {"late"}  # "yes, come late": they hear once more that this is the evening
    u.yes_first = u.yes and bool(YES.match(answer.strip(" ,.!-"))) and not (SAYS_NO.search(answer) or QUESTION.search(low))
    besides_no = besides_yes(re.sub(rf"(?:{NO.pattern})[\u0B80-\u0BFF]*", " ", LATER_THAN_NOW.sub(" ", DONT_BRING.sub(" ", answer) if says_no else answer)))
    u.unknown = set() if asks_for_time or asks_if_it_came else {word for word in besides_no - HELLO if re.search(r"[^\W\d_]", word)}
    if not (u.rto or u.stop or u.no or u.asks_something) and asks_to_bring(rest):
        u.keeps_order, u.off_topic, u.unknown = True, False, set()  # "deliver it", "can you send it again?"
        u.any_time = u.any_time or bool(SOON.search(rest))
    elif names_it or (no_machine and u.wants_human):
        u.unknown = set()
    if (u.puzzling or (happened and not u.rto)) and (left := without_explanation(low)) != low and not (
            besides_yes(left) - HELLO - AND_SO - PLAIN_DELIVERY - (NOTHING_MORE if waited or TIMES.search(low) else set())):
        u.no, u.keeps_order, u.unknown = False, True, set()  # "nobody was home", and nothing else: we ask for a day
        only_time = waited == SOME_TIME and not besides_yes(how_often(since_then)) - HELLO - NOTHING_MORE  # "ordered it 10 days ago"
        for_nothing = u.denies and not u.is_request and bool(waited or AGAIN.search(low))  # "I was home all day, nobody came", "nobody came again"
        u.waited = u.waited or only_time or for_nothing or bool(TIMES.search(low))
        asks_why = u.denies or (bool(waited) and bool(WHY.search(low)))
        u.about = "why" if asks_why and not u.is_request else ""  # "nobody called me": we only know what the courier reported
    if not_theirs == ASKED:
        u.besides_yes = u.besides_yes | {"?"}  # "yes who cancelled it": the answer first, and then their yes once more
        u.about = u.about if u.is_request else "why"
    if WHY_NOT_BRING.search(low) and not (u.about or u.is_request):
        u.about, u.keeps_order, u.off_topic = "why", True, False  # "why don't you bring it?"
    if (ASKS_IF_LATE.search(low) or ASKS_IF_LATE.search(text.lower())) and not (u.about or u.rto):  # "time pe aaoge na": _clean() takes the "na" away
        u.about, u.keeps_order, u.off_topic = "exact_time", True, False  # "will it be late again?"
    if WHAT_HAPPENED.fullmatch(low):
        u.about, u.off_topic, u.unknown = "why", False, set()
    if not (u.stop or u.asks_to_stop) and _asks_about_returns(low):
        u.about, u.leaves_it, u.wrong_parts = RETURNS, "", set()
        u.rto = u.no = u.damaged = u.already_has = u.wants_change = u.new_time = u.new_slot = u.new_address = u.off_topic = u.not_needed = False
        u.keeps_order = u.yes or u.is_request
    return u
