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
from datetime import date, timedelta
from difflib import SequenceMatcher

from . import dates


@dataclass
class Understanding:
    language: str | None = None          # en, hinglish, hi, ta; None if it could be any
    stop: bool = False
    asks_to_stop: bool = False           # "leave me alone": not the word STOP, so we ask for it
    abuse: bool = False
    wants_human: bool = False
    wrong_number: bool = False
    already_paid: bool = False
    asks_which_order: bool = False       # what it is, who we are, how much, when it comes
    asks_discount: bool = False
    rto: bool = False
    prepaid: bool = False
    pays_cash: bool = False              # "not online", "I will pay cash"
    new_address: bool = False            # "my address is wrong", without the right one
    new_time: bool = False               # "reschedule it", without saying when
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
    several_times: bool = False          # "not today, tomorrow": two days or times, and we took the one that fits
    any_time: bool = False               # "any time", "as soon as possible"
    address: dict[str, str] = field(default_factory=dict)  # line1, landmark, pincode
    unknown: set[str] = field(default_factory=set)         # words that mean nothing to these rules
    about: str = ""                      # a question on the side, one of knowledge.ABOUT. Only a reader finds it

    @property
    def is_request(self) -> bool:
        """Something about the delivery that we can act on."""
        return bool(self.day or self.slot or self.any_time or self.rto or self.prepaid
                    or self.address or self.address_is_right or self.new_address or self.new_time)

    @property
    def asks_something(self) -> bool:
        """A question that we answer before we repeat our own."""
        return self.asks_which_order or bool(self.about)

    @property
    def puzzling(self) -> bool:
        """There are words we do not know, and at most a yes or a no besides them."""
        understood = (self.is_request or self.keeps_order or self.wants_change or self.stop or self.asks_to_stop or self.abuse
                      or self.wants_human or self.wrong_number or self.already_paid or self.asks_which_order or self.asks_discount)
        return bool(self.unknown) and not understood


# \b does not work for Hindi and Tamil (vowel signs are not "word" characters),
# so Latin words get explicit boundaries and Indic words match as substrings.
def _rx(latin: str = "", indic: str = "") -> re.Pattern:
    parts = [rf"(?<![a-z])(?:{latin})(?![a-z])"] if latin else []
    return re.compile("|".join(parts + ([indic] if indic else [])))


# -- language -----------------------------------------------------------------

HINGLISH = _rx("hai|hain|nahi|nahin|nhi|kal|parso|parson|subah|shaam|sham|dopahar|haan|kya|karo|kar|kiya|"
               "bhej|bhejo|bhej do|mein|mai|ghar|chahiye|mat|aaj|theek|thik|bhaiya|bhai|abhi|wapas|galat|"
               "paas|toh|raha|rahe|mera|mujhe|tum|aap|kaun|ek|accha|acha|sahi|lunga|lungi|baje|tha|thi|"
               "wala|karna|aana|aao|jao|dena|nahi tha|ji|hoon|hu|aur|lekin|somvar|shaniwar|ravivar|"
               "kab|kahan|kidhar|kis|kisi|koi|kyu|kyun|kaise|kitna|kitne|meri|aapka|aapko|pata|badal|badlo|batao|"
               "aayega|ayega|aayegi|ayegi|aaoge|aayenge|milega|milegi|hoga|hogi|rakho|chalega|dijiye|kijiye")
TAMIL_ROMAN = _rx(r"naalai\w*|nalai\w*|kaalai\w*|maalai\w*|kaasu|illa|ippo|appo|apo|pan+uren|panren|panlaam?a?|anup+u\w*|vaangi\w*|konjam|kammi|ennaku|thappu|maathanum|maathunga|"
                  r"pakkathula|pesanum|nandri|romba|podhum|kidaikka\w*|kodunga|sonna\w*|idhu|adhu|venumnga|pannalaam|anna(?:i)?ku|vendam|venum|vendum|seri|aama|aamam|illai|"
                  "innaiku|indru|vaanga|anuppunga|enaku|enakku|mathiyam|marunaal|"
                  "epo|eppo|eppodhu|varum|varuma|varuvinga|varuveenga|enga|neenga|yaaru|venda|irukku|iruku|"
                  "kudunga|pannunga|mudiyathu|mudiyadhu|sollunga")
ENGLISH = _rx("the|is|are|i|you|my|it|please|can|will|not|this|tomorrow|today|want|come|deliver|yes|"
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
STOP_PHRASE = _rx(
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
SOFT_STOP = _rx(r"leave me alone|(?<!\w )(?:band|bandh) (?:karo|kar do|kijiye)|(?:do not|don'?t|stop) (?:bother|disturb|trouble)(?:ing)? me", "^\\s*(?:बंद|बन्द) (?:करो|कर दो|कीजिए)|எனக்கு தொந்தரவு (?:செய்ய|பண்ண)|मुझे (?:परेशान|तंग) (?:मत|न) कर")
CLAUSE = re.compile(r"[.,;:!?\n।]+|(?<![a-z])(?:and|aur|or|ya)(?![a-z])|और|மற்றும்")
INDIC = r"\u0900-\u0963\u0966-\u0D7F"  # letters and vowel signs, without the Hindi full stop (।)
WORDS = re.compile(rf"[\w{INDIC}]+")
NOT_WORDS = re.compile(rf"[^\w\s{INDIC}]")

ABUSE = _rx(
    r"idiots?|useless|stupid|fools?|bloody|f+u+c+k\w*|f\*+\w*|shit\w*|bastards?|assholes?|bitch|morons?|go to hell|"
    r"worst|pathetic|rubbish|nonsense|wast(?:e|ing) (?:of )?(?:my )?time|shut up|get lost|clowns?|jokers?|disgusting|horrible|shame on|shameless|ghatiya|bha+d me(?:in)?|sharam|"
    r"pagal|bekaa?r|bakwaa?s|chutiy\w*|madarchod|bh?enchod|gaa?ndu?|harami|kutt[ae]|kamin[ae]|nikamm[ae]|"
    r"dimaag mat|dimag mat|time ?pass mat|pareshan mat|tang mat|baar baar message|bar bar message|saale?|chor(?: ho| hai|i)?|loot(?: rahe)?",
    r"बेकार|पागल|बकवास|परेशान मत|हरामी|कुत्त|कमीन|घटिया|शर्म|चोर|चूतिय|निकम्म|भाड़ में|दिमाग मत|லூசு|அறிவு? ?(?:கெட்ட|இல்ல)|அறிவே இல்ல|மடைய|பயனற்ற|தொல்லை|முட்டாள்|நாயே|திருடர்|திருட்டு|கேவல|எரிச்சல்")
# "bewakoof" is an insult, and also the name of a brand (Bewakoof) in this pilot.
BEWAKOOF = _rx("bewakoof|bevkoof|bewkoof", "बेवकूफ|बेवक़ूफ़")

HUMAN = _rx(r"(?:human|real person|customer care|help|supervisor|manager)|(?:connect|transfer) me|call me|call kar(?:o|na|iye|ein)|(?:talk|speak) (?:to|with) (?:an? )?(?:agent|someone|person|human)|"
            r"(?:kisi|insaan|aadmi|banda|bande) se baat.*|kisi \w+ se baat.*|(?:kisi|insaan|aadmi|banda|bande) (?:\w+ )?se (?:phone|call) \w+|(?:phone|call) kar(?:wa|a)\w*|baat kar(?:ni|na|wa|ao)(?: .*)?|(?:actual|live) (?:person|agent)|representative|"
            r"(?:manushan|aal|officer|yaaravadhu|yaravathu)\w* (?:\w+ )?(?:kitta )?pesa\w*",
            r"किसी (?:\S+ )?से बात|आदमी से बात|इंसान|मैनेजर|अधिकारी|कस्टमर केयर|मदद चाहिए|மனிதரிடம்|மனுஷ|மேனேஜர்|ஆபீஸர்|ஆபிசர்|கஸ்டமர் கேர்|யாரிடமாவது பேச|யார்கிட்டயாவது பேச|உதவி வேண்டும்|உதவி வேணும்")
WRONG_NUMBER = _rx("wrong number|wrong person|galat number|not my number", "गलत नंबर|ग़लत नंबर|தவறான எண்|ராங் நம்பர்")
ALREADY_PAID = _rx(r"already paid|paid already|i (?:have )?paid|payment (?:ho gaya|kar diya|done|is done)|pay kar diya|paise de diye",
                   "पैसे दे दिए|भुगतान कर दिया|पेमेंट कर दिया|பணம் செலுத்திவிட்டேன்|பணம் கட்டிவிட்டேன்")
WHICH_ORDER = _rx(r"who (?:is|are) (?:this|you)|(?:which|what) (?:order|parcel|product|item)|what (?:did|have) i order(?:ed)?|what is (?:this|it|in it)|kaun ho.*|"
                  r"kaun ?sa (?:order|parcel)|konsa (?:order|parcel)|kis cheez ka|how much (?:is it|do i|to pay|should).*|kitne paise|kitna",
                  "कौन ?सा (?:ऑर्डर|पार्सल|सामान)|क्या सामान|என்ன (?:ஆர்டர்|பார்சல்|பொருள்)|आप कौन|कितने पैसे|कितना देना|எந்த ஆர்டர்|நீங்கள் யார்|எவ்வளவு")
WHEN_WHERE = _rx(
    r"when (?:will|is|are|can|does|do) (?:\w+ ){1,4}?(?:come|coming|arriv\w*|deliver\w*|reach\w*|get|here)|when (?:is|will) (?:the |my )?(?:delivery|parcel|order)|"
    r"where(?:'?s| is| are) (?:it|you|my|the)(?: \w+)?|(?:is|are) (?:it|you|he|they) (?:coming|arriving|delivering)|(?:which|what|kaun ?si|konsi|kis) company|"
    r"kab (?:tak |tk )?(?:a+y?en?g[aie]\w*|a+o ?ge|mileg[aie]\w*|pah?unche?g[aie]|hog[ai]|deliver\w*)|(?:order|parcel|delivery) kab|(?:kahan|kaha|kidhar)(?: \w+)? (?:hai|he|h)|"
    r"epp?o(?:dhu|thu)? (?:varu\w*|kedaikkum|kidaikkum|delivery)|enga (?:irukku|iruku)|yaa?ru? (?:neenga|nee)|neenga yaa?ru?",
    r"कब (?:तक )?(?:आ[एओय]|मिलेग|पहुँचेग|पहुंचेग|होग|डिलीवर)|कह(?:ाँ|ां) (?:है|हैं|तक|पहुँच|पहुंच)|எப்(?:போது|போ|ப) (?:வரு|கிடைக்கு|டெலிவரி)|எங்கே? (?:இருக்|உள்ள)")
DISCOUNT = _rx(r"discounts?|refunds?|cash ?back|coupons?|(?:reduce|lower|decrease) (?:the |my )?(?:price|amount|rate|bill)|(?:reduce|cut) (?:by |rs\.? ?|₹ ?)*\d+|money back|\d+ (?:rs |rupees |rupaye )?(?:me|mein) (?:de do|dedo|doge|dena|milega)|"
               r"(?:rate|price|vilai) (?:\w+ )?(?:kammi|korai|kurai)\w*|kammi pannu\w*|(?:less|kam) price|price kam|charges? (?:maaf|hata\w*|mat lo)|waive|\d+ ?% off|(?:rs|rupees|rupaye|rupay|money|₹) off|\d+ off|free delivery|(?:for )free (?:of cost|me|mein)|free (?:me|mein)|muft|any offers?|offers? (?:hai|milega|do|chahiye)|compensation|kam kar(?:o| do)|sasta|paise? (?:wapas|kam)",
               r"छूट(?! ?(?:गय|गई|जा|रह))|सस्ता|(?:दाम|रेट|पैसे) (?:\S+ )?कम|कम कर(?: दो|ो|ें| दीजिए)|मुफ्त|मुफ़्त|डिस्काउंट|रिफंड|रिफ़ंड|पैसे वापस|पैसा वापस|मुआवज|தள்ளுபடி|(?:விலை|ரேட்)\S* (?:\S+ )?(?:குறை|கம்மி)|கம்மி பண்ண|ரீஃபண்ட்|பணத்தை திருப்பி|இலவச")

RTO_STRONG = _rx(
    r"never ordered|(?:mangwaya|mangaya|mangvaya) (?:hi |to |bhi )?nah?i?n?|(?:did ?n'?t|did not|never) placed? (?:this|the|any|an|that)? ?order|(?:not|no longer) (?:needed|required)|"
    r"(?:already )?(?:bought|purchased) (?:it )?(?:elsewhere|somewhere else|from)|(?:did ?n[o']?t|did not|have ?n'?t|not) order(?:ed)?|(?:is ?n'?t|not) (?:my (?:order|parcel)|mine)|mera (?:order |parcel )?nah?i?n? hai|cancel\w*|refuse\w*|"
    r"return (?:it|this|the|my|order|parcel|kar\w*)|(?:take|send) it back|"
    r"order (?:hi )?nah?i?n? (?:kiya|diya|kia)|order (?:kiya|kia|diya) (?:hi )?nah?i?n?|nah?i?n? (?:mangwaya|mangaya|mangvaya)|maine nah?i?n? (?:kiya|mangaya)|"
    r"(?:idhu |ithu |adhu )?en(?:noda|nudaiya)? (?:order|parcel) illa\w*|(?:edhuvum|ethuvum|onnum|order) (?:\w+ )?(?:podala|pannala|podave ?illa|pannave ?illa|vaangala)|thiru?p+i (?:anup+[iu]\w*|edu\w*)",
    r"मेरा (?:ऑर्डर |पार्सल )?नहीं है|என் (?:ஆர்டர்|பார்சல்) இல்ல|என்னுடையது இல்ல|ऑर्डर (?:ही )?नहीं|आर्डर (?:ही )?नहीं|(?:ऑर्डर|आर्डर) किया (?:ही |तो )?नहीं|नहीं मंगवाया|नहीं मंगाया|नहीं मँगवाया|रद्द|कैंसिल|कैंसल|लौटा|"
    r"ஆர்டர் செய்யவில்லை|ஆர்டர் பண்ணல|ஆர்டர் பண்ணவில்லை|ஆர்டர் (?:பண்ணவே|செய்யவே|போடவே) ?இல்ல(?!ன)|ஆர்டர் போடல|(?<![\u0B80-\u0BFF])ரத்து|கேன்சல்|ரிட்டர்ன்|திருப்பி அனுப்ப|திரும்ப எடுத்து|(?:எதுவும்|எதுவுமே|எதையும்|ஒண்ணும்) (?:\S+ )?வாங்க(?:ல|வில்ல|வே இல்ல)")
# These also appear next to a day: "nahi chahiye kal", "kal wapas bhejo" (= send it again).
RTO_WEAK = _rx(
    r"(?:do not|don'?t|no longer|not) (?:want|need)(?! to)(?: it| this| the| them| anymore)*|not interested|"
    r"nah?i?n? (?:chahiye|chaiye|chahie|lena|lunga|lungi|leni)|mat bhej\w*|wapas (?:le|lo|kar|bhej)\w*",
    r"नहीं चाहिए|नहीं लेना|नहीं लूँग|नहीं लूंग|मत भेज|वापस|வேண்டாம்")
NOT_RTO = _rx(r"(?:do not|don'?t|not|never|no need to) (?:cancel|return|refuse)\w*|(?:do not|don'?t) want to (?:cancel|return)|(?:cancel|return|wapas) (?:mat|nahi|na) ?\w*|"
              r"(?:thiru?p+i anup+a|cancel panna|return panna) ?(?:vendam|venda|dh?ee?nga)",
              r"(?:रद्द|कैंसिल|कैंसल|वापस) (?:मत|न(?![\u0900-\u097F])|नहीं)|ரத்து வேண்டாம்|திருப்பி அனுப்ப வேண்டாம்|திருப்பி அனுப்பாதீர்கள்|मत (?:रद्द|कैंसिल)|ரத்து செய்ய வேண்டாம்|ரத்து செய்யாதீர்கள்|கேன்சல் செய்ய வேண்டாம்")

# "Parcel chahiye mujhe": they want it, but do not say when.
WANTS_IT = _rx(r"(?:i|we) (?:still |do |really |just |also |would |will )*(?:want|need|take) (?:it|this|that|(?:the|my|this|that) (?:order|parcel|package|delivery|item|product))(?! (?:back|gone|to go|removed|cheaper))|"
               r"(?:parcel|order|saa?maa?n|product) (?:to |toh |abhi |mujhe )?(?:chahiye|venum|vendum)|mujhe (?:to |toh |ye |yeh |wo )?chahiye|"
               r"(?:enak+u|ennaku) (?:kandippa |adhu |athu |parcel |order )?(?:venum|vendum)",
               r"(?:पार्सल|ऑर्डर|सामान) (?:तो |अभी |मुझे )?चाहिए|मुझे (?:तो |यह |ये )?चाहिए|(?:பார்சல்|ஆர்டர்|பொருள்|எனக்கு)\S* (?:கண்டிப்பா |இன்னும் |அது |பார்சல் |ஆர்டர் )?(?:வேணும்|வேண்டும்|வேணுங்க)")
# "My father refused it, I do want it" is about someone else's no.
OTHERS_NO = _rx(r"(?:father|mother|wife|husband|brother|sister|son|daughter|mom|dad|papa|mummy|bhai|maid|guard|watchman|roommate|neighbou?r|someone|family|he|she|they) (?:has |have |had |wrongly )?(?:refused|cancell?ed|returned|rejected)(?: it)?|"
                r"cash (?:\w+ ){0,3}nah?i?n? chahiye")  # "I do not want the trouble with cash"

# "Why was my order cancelled?" asks about a return; it does not ask for one.
ASKS_ABOUT_RTO = re.compile(r"(?<![a-z])(?:why|did|was|were|has|have|is|agar|if)(?![a-z])[^.!]*(?:cancel|return|refus)[^.!]*\?|agar (?:return|cancel)|"
                            r"(?:boy|courier|driver|guy|agent) (?:has |have )?refused|अगर (?:वापस|रद्द)")

PREPAID = _rx(r"upi|u p i|you (?:pee|pi) (?:eye|aa?i)|scan|qr|pay kar (?:du|dunga|dungi|deta|deti|sak\w*)|g ?pay|google pay|phonepe|paytm|bhim|(?:pay(?:ment)?|upi) link|send (?:me )?(?:the |a )?link|link (?:bhej\w*|send)|bhej\w* (?:do |dijiye )?link|(?:credit|debit) card|net ?banking|prepaid|"
              r"online (?:hi |la |le |mein |me |se )*(?:pay\w*|paise|kar\w*|de\w*|le (?:lo|lena|lijiye)|lelo)|(?:mobile|phone) (?:se|la) (?:pay\w*|paise)|link (?:de\w*|do|anup\w*)|pay\w* (?:\w+ )?online|(?:by|with|se) card|card se",
              r"ऑनलाइन|यूपीआई|यू पी आई|யு பி ஐ|पेटीएम|गूगल पे|फोनपे|लिंक|(?:मोबाइल|फोन|फ़ोन|कार्ड) से (?:\S+ )?(?:पेमेंट|भुगतान|पे |पैसे)|லிங்க்|ஆன்லைன|யுபிஐ|யூபிஐ|ஜிபே|கூகுள் பே")
NOT_PREPAID = _rx(r"cash (?:mein |me |hi )?(?:pay|de|du|dunga|dungi|denge|hi)(?! nah)(?: (?!nah)\w+)?|(?<!not )(?<!n't )(?<!cant )(?<!wont )(?<!dont )pay (?:in |by |with )?cash|cash only|"
                  r"cash\w* (?:kudu\w*|tharen|tharom)|(?:can'?t|cannot|can not|won'?t|don'?t|do not|no|not) (?:want to )?(?:pay |do |have )?(?:online|upi|prepaid)(?: pay\w*)?|"
                  r"online (?:pay\w* )?nah?i?n?.*|upi nah?i?n?.*",
                  r"(?:कैश|नकद) (?:में |ही )?(?:दूँगा|दूंगा|दूँगी|दूंगी|देंगे|दे दूँ|दे दूं)|(?:கேஷ்|கேஷா|பணமா) (?:கொடு|தர|குடு)|ऑनलाइन (?:\S+ )?(?:नहीं|मत)|ஆன்லைன\S* (?:\S+ )?(?:முடியாது|வேண்டாம்|இல்லை)")

ADDRESS_RIGHT = _rx(r"address (?:is|hi|to|bilkul)? ?(?:(?!not |nah)\w+ )?(?:correct|right|sahi|same|fine|theek)(?! nah| nhi)(?: \w+)?|same address|(?:pata|address) (?:sahi|theek|wahi)(?! nah| nhi)",
                    "पता (?:सही|ठीक|वही)(?! नहीं)|முகவரி (?:சரி(?!யில்லை|யான)|அதே)")

# "The address is wrong", "I want to change my address": they have not sent the right one yet, so we ask for it.
NEW_ADDRESS = _rx(r"(?:change|update|correct|edit|give|send|share|add) (?:you |my |the |an? )?(?:(?:new|different|another|other|correct|right|delivery) )*address|"
                  r"(?:new|different|another|other|wrong|incorrect|old) address|address (?:is |was |has )?(?:been )?(?:changed?|different|wrong|incorrect|old|not (?:right|correct))|"
                  r"(?:address|pata) (?:\w+ )?(?:change|badal\w*|galat|alag|naya|purana|missing|incomplete|adhura|tha?ppu|maa?tha?\w*|(?:sahi|theek) nah?i?n?)|(?:naya|dusra|doosra|alag|galat|purana) (?:address|pata)|"
                  r"(?:house|flat|door|plot|makan|ghar)(?: ka)? (?:number|no\.?|num) (?:\w+ )?(?:missing|wrong|incomplete|galat|tha?ppu|not there|left out|(?:reh|chh?ut) ga?y\w*|nah?i?n?)|(?:forgot|missed) (?:the |my )?(?:house|flat|door) (?:number|no)",
                  r"(?:मकान|घर|फ्लैट) (?:का )?न(?:ंब|म्ब)र (?:\S+ )?(?:छूट|गलत|ग़लत|रह गय|नहीं)|வீட்டு (?:நம்பர்|எண்)\S* (?:\S+ )?(?:விட்டு|தப்பு|தப்பா|தவறு|இல்ல)|"
                  r"அட்ர[ஸெ]\S* (?:\S+ )?(?:மாற்ற|மாத்த|மாறி|தப்பு|தப்பா|தவறு)|पता (?:\S+ )?(?:अधूरा|बदल|गलत|ग़लत|अलग|नया|पुराना|(?:सही|ठीक) नहीं)|(?:नया|दूसरा|अलग|गलत|ग़लत|पुराना) पता|"
                  r"முகவரி\S* (?:\S+ )?(?:மாற்ற|மாறி|தவறு|தப்பு|பழைய)|(?:புதிய|வேறு|வேற|தவறான|பழைய) முகவரி")

NO_OTHER_ADDRESS = _rx(r"only (?:\w+ )?(?:address|one|place)|no (?:other|another|different) (?:address|place)|(?:do not|don'?t|dont) have (?:any |an )?(?:other|another)|"
                       r"(?:aur|dusra|doosra|dusri) (?:\w+ )?(?:\w+ )?nah?i?n?|yahi (?:ek |ek hi )?(?:address|pata)|vera (?:address )?illa",
                       r"(?:दूसरा|और|अन्य) (?:\S+ ){0,2}नहीं|यही (?:एक )?पता|வே(?:று|ற) (?:\S+ )?இல்ல|இது(?: மட்டும்|தான்| ஒண்ணு)")

# "Reschedule it", "some other day": they have not said when, so we ask.
NEW_TIME = _rx(r"re-?schedul\w*|postpone\w*|prepone\w*|(?:change|shift|move|edit|update) (?:the |my |this )?(?:delivery |booking )?(?:"
               r"time|timings?|date|day|slot|schedule|booking|delivery(?! (?:boy|guy|man|person|partner|address|charges?|fee)))|"
               r"(?:another|different|some other|any other|new) (?:day|time|date|slot|timing)|"
               r"(?:time|timing|date|din|day|slot|delivery|booking) (?:\w+ )?(?:change|badal\w*|badl\w*|shift)|"
               r"(?:kisi|koi) (?:aur|dusre|doosre) din|(?:aur kisi|dusre|doosre) din|(?:phir|fir) kabhi|kabhi aur",
               r"(?:समय|टाइम|तारीख|डेट|दिन|डिलीवरी) (?:\S+ )?(?:बदल|चेंज)|रीशेड्यूल|(?:किसी|कोई) और दिन|(?:और किसी|दूसरे) दिन|(?:फिर कभी|कभी और)|"
               r"(?:நேர|தேதி)\S* (?:\S+ )?(?:மாற்ற|மாத்த)|வே(?:று|ற) (?:ஒரு )?(?:நாள்|நேரம்|தேதி)|(?:இன்னொரு|மற்றொரு) நாள்")
NOT_CHANGE = _rx(r"(?:do not|don'?t|not|no need to|never) (?:(?:want|need|have) to )?(?:re-?schedule|postpone|change|shift|move)|"
                 r"(?:change|badal\w*|badl\w*|re-?schedule) (?:mat|nah?i?n?)|nah?i?n? (?:change|badal\w*)",
                 r"(?:बदल\S*|चेंज) (?:मत|नहीं)|(?:मत|नहीं) (?:बदल|चेंज)|மா(?:ற்ற|த்த) வேண்டாம்")
NO_COMMA = re.compile(r"^\s*(?:no|nope|nah?i?n?|नहीं|இல்லை)\s*,")  # "नहीं, बदलना है" is "no, change it"; without the comma, "do not change it"
CHANGE_IT = re.compile(r"(?:(?:please|pls|i|want|need|to|can|you|we|mujhe|kuch|something|मुझे|कुछ) )*"
                       r"(?:change|badal(?:na|o|do|ni)?|badlo|बदलना|बदलनी|बदलो|बदल दो|चेंज|மா(?:ற்ற|த்த)(?:ணும்|னும்|வும்| வேண்டும்))"
                       r"(?: (?:it|this|something|kuch|karna|karo|kar|do|hai|please|pls|है|करना|करो))*")

NO_PROBLEM = _rx("no (?:problem|issues?|worries)|not (?:a|any) problem|koi (?:baat|dikkat|problem|issue) nah?i?n?(?: hai)?", "कोई (?:बात|दिक्कत) नहीं|பரவாயில்லை")
NO = _rx(r"no|nope|nah?i?n?|naa|wrong|galat|incorrect|not (?:right|correct|ok|okay|good)|vendam|illai", "👎|❌|नहीं|गलत|ग़लत|இல்ல(?!ையா|யா)|தவறு|வேண்டாம்")
YES = _rx(r"y|yes+|yeah|yep|yup|ya|ok|okay|okey|k|correct|right|sure|confirm(?:ed)?|haa?n?|hanji|haanji|ji|sahi|theek|thik|"
          r"done|fine|absolutely|definitely|of course|great|go ahead|go for it|spot on|lock it in|100 ?percent|perfect|aama|aamam|seri|sari|please do",
          r"(?<![\u0900-\u097F])(?:हाँ|हां|जी(?![\u0900-\u097F]))|सही|ठीक|ओके|बिल्कुल|बेशक|இதுதான்|(?:இது|அதே) தான்|அதேதான்|பண்ணிடுங்க|ஆம்|ஆமா|சரி|கரெக்ட்|ஓகே|👍|👌|✅")  # "कहाँ" (where) is not a yes

# At the confirm step only a clear yes counts: every word must be on this list, or repeat the day and time.
# Anything else ("yes, I won't be home", "haan ruko") may change the decision, so the agent asks again.
PLAIN = set("""
    y h yes yess yesss yeah yep yup ok okay okey k kk correct right sure confirm confirmed confirming done fine absolutely definitely of course
    great go ahead perfect please pls plz kindly do good alright cool nice works work for me suits got that thats this is it its i im am we all set looks sounds
    the and thanks thank you thx ty so much very bro brother bhai bhaiya bhaiyya sir madam mam maam dear anna
    one everything percent 100 hundred exactly super
    haan haa han ha hanji haanji yahi yehi ye yeh sab ji sahi ekdum ekdam bilkool theek thik bilkul pakka accha acha hai hain hu hun hoon kar karo kardo kariye kijiye dijiye ko chalega chalegi rahega
    dhanyavaad dhanyawad shukriya aama aamam aamaam seri sari nandri dhaan
    pannunga pannidunga panniduga idhu idhuthaan idhudhaan ellam ellaam
    हाँ हां हा यही सब एकदम सोलह आने बेशक जी सही ठीक ओके बिल्कुल बिलकुल पक्का अच्छा है हैं हूँ हूं धन्यवाद शुक्रिया कृपया कर दो दें दीजिए करो कीजिए कन्फर्म भाई भैया सर मैडम यह ये मैं को चलेगा रहेगा
    ஆம் ஆமா ஆமாம் ஆமாங்க சரி சரிங்க சரிதான் கரெக்ட் கரெக்டு ஓகே ஓகேங்க நன்றி நல்லது சரியானது கண்டிப்பாக உறுதி தயவுசெய்து அண்ணா சார் மேடம் இது தான் இதுதான் எல்லாம் எல்லாமே பண்ணிடுங்க பண்ணுங்க பண்ணிடலாம் செய்யுங்க""".split())
HELLO = set("bye hmm hi hello hey helo hii namaste namaskar vanakkam good morning afternoon evening नमस्ते नमस्कार हेलो हैलो வணக்கம் ஹலோ".split())
# After "Reply STOP to stop these messages": one of these words stops them, if the rest is only polite or about messages.
SAYS_STOP = set("stop band bandh बंद बन्द நிறுத்துங்க நிறுத்துங்கள்".split())
PLAIN_STOP = SAYS_STOP | set("message messages मैसेज மெசேஜ்".split())
# Also fine when the question was about sending the order back.
PLAIN_RETURN = set("cancel return back order parcel wapas रद्द कैंसिल कैंसल वापस ऑर्डर ரத்து கேன்சல் ஆர்டர்".split())
RETURN_IT = _rx(
    r"(?:send|take) (?:it|this|(?:the |my )?(?:order|parcel)) back|return (?:it|this|kar\w*|kr\w*)|"
    r"(?:wapas|waapas|wapis|vapas|vapis) (?:kar|kr|bhej|le|lo)\w*(?: (?:do|dena|dijiye|jao|jaiye|jana|lo))?|lauta (?:do|dena|dijiye)|"
    r"(?:i )?(?:do not|don'?t) (?:want|need)(?: it| this| the order| anymore)*|nah?i?n? chahiye",
    r"(?:वापस )?लौटा (?:दो|दें|देना|दीजिए)|वापस (?:भेज|कर|ले)\S*(?: (?:दो|दें|देना|दीजिए|जाओ|जाइए|जाना|लो))?|नहीं चाहिए|"
    r"(?:திருப்பி|திரும்ப|வாபஸ்)\s*(?:அனுப்பு|அனுப்பி|எடுத்து)\S*|(?:ரிட்டர்ன்|கேன்சல்|ரத்து)\s*(?:பண்ணு|பண்ணி|செய்யு)\S*|வேண்டாம்")
# "I told you I did not order this": insisting is a yes to the return, because the client's rule is not to argue.
# But "wait, let me ask my wife, I did not order it" is not settled, so beside it only the words in INSISTS may stand.
NEVER_ORDERED = _rx(r"never ordered|(?:did ?n'?t|did not) (?:order|place)(?:ed)?|not my (?:order|parcel)|maine (?:ye |yeh )?(?:order )?(?:hi )?nah?i?n? (?:kiya|mangaya|mangwaya)|"
                    r"order (?:hi )?nah?i?n? kiya|nah?i?n? (?:mangaya|mangwaya|mangvaya)|(?:idhu |ithu |adhu )?en(?:noda|nudaiya)? (?:order|parcel) illa\w*|(?:edhuvum|ethuvum|onnum|order) (?:\w+ )?(?:podala|pannala|podave ?illa|pannave ?illa|vaangala)", "ऑर्डर (?:ही )?नहीं किया|(?:ऑर्डर|आर्डर) किया (?:ही |तो )?नहीं|नहीं मं?गवाया|नहीं मँगवाया|नहीं मंगाया|ஆர்டர் (?:செய்யவில்லை|பண்ணவில்லை|பண்ணல|போடல|(?:பண்ணவே|செய்யவே|போடவே) ?இல்ல(?!ன))")
INSISTS = set("""
    told tell telling said saying already again really never ever any anything order orders ordered item product parcel not mine by from here you
    maine mene bola bol kaha raha rahi na toh to tha thi ye yeh hi bhi kabhi kuch koi sach mein me yaar
    मैंने मैने कहा बोला रहा रही ना तो था थी ही भी कभी कुछ कोई सच में ऑर्डर நான் நாங்க இதை எதுவும் சொன்னேன் ஆர்டர்""".split())
SEND_LINK = _rx(r"(?:send|share|give) (?:me |us )?(?:the |a )?(?:payment |upi )?link|(?:bhej|de) (?:do|dijiye|dena) link|bhejo link|(?:payment |upi )?link (?:to |hi )?(?:bhej\w*|send|share|de|do|dedo|anup\w*)(?: (?:do|dena|dijiye|kar do|karo|pannunga|me))?",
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

# -- days and slots -----------------------------------------------------------

KIZHAMAI = r"(?: ?k+i[zl]h?a+mai\w*)?"  # Tamil adds "day", as in "vellikizhamai"
WEEKDAYS = [
    _rx("mondays?|mon|som(?:vaa?r|waa?r)|thingal" + KIZHAMAI, "सोमवार|திங்கள்|திங்கட்"),
    _rx("tuesdays?|tues?|mangal(?:vaa?r|waa?r)?|sevvaa?i" + KIZHAMAI, "मंगलवार|செவ்வாய்"),
    _rx("wednesdays?|wed|budh(?:vaa?r|waa?r)?|(?:budh|puth|pudh)an" + KIZHAMAI, "बुधवार|புதன்"),
    _rx("thursdays?|thu(?:rs?)?|thrs|guru(?:vaa?r|waa?r)|(?:veer|vir|bir)(?:vaa?r|waa?r)|brihaspati(?:vaa?r)?|v[iy]+[ay]*(?:zh|l)a(?:n|k+i[a-z]*)", "गुरुवार|गुरूवार|वीरवार|बृहस्पतिवार|வியாழ"),
    _rx("fridays?|fri|shukra(?:vaa?r|waa?r)|velli" + KIZHAMAI, "शुक्रवार|வெள்ளி"),
    _rx("saturdays?|sat|shani(?:vaa?r|waa?r)|sani" + KIZHAMAI, "शनिवार|சனி"),
    _rx("sundays?|ravi(?:vaa?r|waa?r)|itwaa?r", "रविवार|इतवार|ஞாயிறு|ஞாயிற்று"),
]
MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec"
MONTHS_INDIC = {
    "jan": "जनवरी|ஜனவரி", "feb": "फ़रवरी|फरवरी|பிப்ரவரி", "mar": "मार्च|மார்ச்", "apr": "अप्रैल|ஏப்ரல்", "may": "मई|மே(?![\u0B80-\u0BFF])",
    "jun": "जून|ஜூன்", "jul": "जुलाई|ஜூலை", "aug": "अगस्त|ஆகஸ்ட்", "sep": "सितंबर|सितम्बर|செப்டம்பர்", "oct": "अक्टूबर|அக்டோபர்",
    "nov": "नवंबर|नवम्बर|நவம்பர்", "dec": "दिसंबर|दिसम्बर|டிசம்பர்"}
RELATIVE = [  # longest first: "day after tomorrow" contains "tomorrow"
    (2, _rx(r"day after (?:tomorrow|tmrw|tmr)|day after|overmorrow|parso+n?|na+lai ?marunaal|na+lan?n[ai]+k*u", "परसों|परसो|நாளை\\s*மறுநாள்|நாளை\\s*மறுதினம்|மறுநாள்|நாளன்ன?[ிை]க்கு|நாளான்னைக்கு")),
    (1, _rx("next day|agle din|tomm?orr?ow|tmrw|tmr|tom|2moro|kal|na+la[iy]?k*[ue]|naalaikke|na+lai", "अगले दिन|कल|அடுத்த நாள்|நாளைக்கு|நாளை")),
    (0, _rx("today|tonight|aaj|inn[ai]+k*[ui]|indru", "आज|இன்று|இன்னைக்கு|இன்றைக்கு")),
]
SLOT_WORDS = {
    "morning": _rx("morning|subah|subha|savere|kaalai\\w*|kalai(?:la|yil)", "सुबह|सवेरे|मॉर्निंग|காலை|மார்னிங்"),
    "afternoon": _rx("afternoon|noon|dopahar|dopeher|dupahar|ma(?:th|dh|t|d)iya\\w*|mathiyaana\\w*",
                     "दोपहर|आफ्टरनून|மதிய|பிற்பகல்|மத்தியான|ஆஃப்டர்நூன்"),
    "evening": _rx("evening|eve|shaam|sham|shyam|night|tonight|raat|maalai\\w*|malaila|saayang?a+la\\w*|sayang?a+la\\w*|saayandh?[ai]ra\\w*|sayandh?[ai]ra\\w*",
                   "शाम|रात|इवनिंग|ईवनिंग|மாலை|இரவு|சாயங்கால|சாயந்தி?ர|ஈவ்னிங்|ராத்திரி"),
}
GREETING = _rx("(?:good|gud|gd|shubh) ?(?:morning|afternoon|evening|night|prabhat|sandhya)(?: (?:ji|sirji))?",  # "ji" alone is a yes
               "(?:शुभ (?:प्रभात|संध्या)|सुप्रभात|गुड ?(?:मॉर्निंग|मार्निंग|मोर्निंग|इवनिंग|ईवनिंग|आफ्टरनून|नाइट))(?: जी)?|(?:காலை|மாலை|மதிய) வணக்கம்|குட் ?(?:மார்னிங்|ஈவினிங்|நைட்)")
ANY_TIME = _rx(r"any ?time|any ?day|whenever|asap|as soon as possible|immediately|right away|jaldi|kabhi bhi|turant",
               "कभी भी|जल्दी|तुरंत|எப்போது வேண்டுமானாலும்|எப்ப வேணாலும்|சீக்கிரம்|உடனே")
LATER = _rx(r"next (?:week|month)|after (?:a|one|1) week|agle (?:hafte|mahine)|(?:ek|1) hafte.*",
            "अगले (?:हफ्ते|हफ़्ते|सप्ताह|महीने)|அடுத்த (?:வாரம்|மாதம்)")
NEGATION = _rx(r"not|can'?t|cannot|won'?t|will not|unavailable|nah?i?n?|mat|vendam", "नहीं|मत|வேண்டாம்|முடியாது|இல்லை|மாட்டேன்")
OR = _rx("or|ya", "या|அல்லது")
ABOUT_DELIVERY = _rx(r"deliver\w*|come|send|bring|bhej\w*|aa+o?|aana|lao|laana|parcel|order|package|available|free|home|ghar|"
                     r"chahiye|rakh\w*|vaanga|anuppunga|re-?attempt|try|keep|hold|back|travell?ing", "भेज|आ जा|आइए|आना|डिलीवर|पार्सल|ऑर्डर|घर|வா|அனுப்ப|டெலிவரி|பார்சல்|வீட்ட")
NOT_THERE = re.compile(r"(?:busy|away|unavailable|out|not (?:at )?(?:home|available|free|there|in))\s+(?:on |all )?$")  # "I am busy on" Wednesday
QUESTION = re.compile(r"\?|(?<![a-z])(?:who|what|which|kaun|kya|kisne)(?![a-z])|कौन|क्या|யார்|என்ன")


def _pick(found: list[tuple[int, int, object]], text: str, narrower: tuple[re.Pattern, ...] = ()) -> object | None:
    """
    The one the customer means, when a message names several.

    Drops any that are negated ("kal nahi, parso"; "not tomorrow"), then takes
    the last, because people correct themselves at the end. With "or" between
    them the first is offered, and the confirmation step settles it.

    `narrower` are words a "no" may be about instead: in "tomorrow morning
    won't work, evening is fine" it is the morning that is refused, not tomorrow.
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
        elif before and not (len(found) == 1 and any(
                rx.search(text[found[before[-1]][1]:neg.start()]) for rx in narrower)):
            dropped.add(before[-1])
    kept = [f for i, f in enumerate(found) if i not in dropped]
    if not kept:
        return None
    if len(kept) > 1 and OR.search(text[kept[-2][1]:kept[-1][0]]):
        return kept[-2][2]
    return kept[-1][2]


def _find_day(text: str) -> date | None:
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
        r"\s*(?:\S+\s+){0,4}?(?:nah?i?n?|नहीं|busy|out|band|बाहर|बंद|bahar)\s*(?:tha|thi|the|था|थी|थे|aaya|आया)(?![a-z])", text[f[1]:])
             and not NOT_THERE.search(text[:f[0]])]
    return _pick(found, text, narrower=tuple(SLOT_WORDS.values()))


def _find_slot(text: str) -> str | None:
    text = GREETING.sub(lambda m: " " * len(m.group()), text).replace("before noon", "morning")
    found = [(m.start(), m.end(), slot) for slot, rx in SLOT_WORDS.items() for m in rx.finditer(text)]
    if found:
        return _pick(found, text)
    m = re.search(r"(?<!\d)(\d{1,2})(?:[:.]\d\d)?\s*(am|pm|a\.m|p\.m|baje|bje|o'?clock|बजे|மணி)", text) \
        or re.search(r"(?<![a-z])(?:after|before|by|around|at|between|from)\s+(\d{1,2})(?![\d/])()", text)
    if not m or not 1 <= int(m[1]) <= 23:
        return None
    hour = int(m[1])
    if 7 <= hour <= 8 and re.search(r"after\s+$", text[:m.start(1)]) or 7 <= hour <= 8 and re.match(r"\s*(?:ke baad|के बाद|க்கு மேல|க்கு அப்புறம்)", text[m.end():]):
        hour += 12  # "after 7" is when they are home from work
    if m[2].startswith("p") and hour < 12 or not m[2].startswith("a") and 1 <= hour <= 6:
        hour += 12  # "5 baje" for a delivery is 5 pm, not 5 am
    return "morning" if hour < 12 else "afternoon" if hour < 16 else "evening"


# -- address ------------------------------------------------------------------

ADDRESS_WORD = _rx(r"address|pata|flat|house|plot|door|shop|h\.? ?no|nagar|road|street|colony|apartments?|sector|lane|society|"
                   r"cross|layout|block|tower|building|gali|mohalla|village|enclave|residency|extension|floor|landmark|pin ?code|pin",
                   r"पता|मकान|फ्लैट|नगर|रोड|गली|कॉलोनी|पिन|लैंडमार्क|முகவரி|வீட்டு எண்|தெரு|நகர்|பின்\s?கோடு|சாலை")
PIN_LABEL = r"(?:pin ?code|pin|पिन ?कोड|पिन|பின் ?கோடு|பின்)"
PIN = re.compile(rf"{PIN_LABEL}\s*(?:is|hai|no\.?|number|है|:|-|=)*\s*(\d[\d ]{{1,8}}\d)|(?<![\d-])(\d{{3}} \d{{3}}|\d{{4,8}})(?![\d-])", re.I)
SENTENCE = re.compile(r"(?<=[^\W\d_]{3})[.!?]+\s+|(?<=\b(?:do|ho|me|hu|lo|go|it|is|us|ok|wo|vo|he))[.!?]+\s+|(?<=\bh)[!?]+\s+|(?<=[\u0900-\u0D7F])[.!?]+\s*|[।\n]+")
COMPLAINT = _rx(r"wrong|galat|incorrect|missing|not (?:right|correct)|(?:sahi|theek) nah?i?n?|nah?i?n? mil\w*|incomplete|adhura|went|chala gaya|poi?yittaa?r?\w*",
                "गलत|ग़लत|अधूरा|सही नहीं|चला गया|தவறு|தவறான|சரியில்லை|போயிட்ட|போய்ட்ட|போய்விட்ட")
COURTESY = re.compile(r"(?:thanks?|thank you|please|ok|okay|hai|hi|hello|dhanyavad|shukriya|है|धन्यवाद|நன்றி)?")
# "Rose Villa, MG Road" has no number but is an address; "the address is wrong" is not.
STREET = _rx(r"road|rd|street|st|nagar|colony|apartments?|sector|lane|society|cross|layout|enclave|residency|villa|marg|vihar|gali|mohalla|salai|theru",
             "रोड|मार्ग|गली|कॉलोनी|नगर|मोहल्ला|अपार्टमेंट|தெரு|நகர்|சாலை")
UNIT = re.compile(r"(?:(?:flat|house|h|door|d|plot|shop|room|makan|ghar|फ्लैट|मकान|வீட்டு|கதவு)\.? ?)?(?:(?:no|number|num|नंबर|நம்பர்|எண்)\.? ?)?[a-z]?[ -]?\d+[ -]?[a-z]?(?:/\d+)?", re.I)
# "Sorry, I typed 5 digits" and "I called 3 times" have a number in them, but no address.
NOT_ADDRESS = _rx(r"digits?|typ(?:o|ed|ing)|miss(?:ed|ing)|mistake\w*|extra|zyada|jyada|ch+h?u?t\w* ga?y\w*|(?:lag|reh|rah) ga?y\w*|call(?:s|ed|ing)?|phone[ds]?|times|"
                  r"hours?|minutes?|mins?|ghant[ea]|baa?r|wait\w*|paid|rupees|rs\.? ?\d+|percent|order(?:s|ed)?|nobody|no one",
                  "अंक|ज़्यादा|ज्यादा|छूट गय|रह गय|गलती|कॉल|फ़ोन|फोन|घंटे|मिनट|बार |இலக்க|தப்பா|விட்டு போச்|கால் |போன் |தடவை|மணி நேர")
LEAD_IN = re.compile(
    r"^\s*(?:(?:yes|ok|sorry|no(?!\.? ?\d)|haan|nahi|please|pls|plz|kindly|note|sir|and|my|mera|hamara|the|new|full|correct|complete|sahi|naya|poora|pura|(?:address|pata|ye|yeh|naya) h(?= ?[-:,])|likho|likhiye|likhna|note kar\w*|"
    r"address|pata|house no|it|is|its|it's|hai|ye|yeh|should be|one|wrong|galat|update|change|karn[ai](?: (?:h|hai|tha))?\.?|to|deliver|send|at|i|live|stay|we|am|hum|main|hi|hello|use|this|bhai|bhaiya|गलत|தவறு|मेरा|नया|सही|पूरा|पता|है|लिखिए|लिखिये|लिखो|लिखें|लिख लीजिए|नोट|यह|என்|புதிய|சரியான|முகவரி)(?![^\W\d_])[\s:,\-]*)+", re.I)
LANDMARK = [
    re.compile(r"(?:landmark|लैंडमार्क|லேண்ட்மார்க்)\s*(?:is|hai|है|:|-)*\s*(?:near\s+)?([^,.;।\n]+)", re.I),
    re.compile(r"(?<![a-z])near(?: to| by)?\s+([^,.;।\n]+)", re.I),
    re.compile(r"(?<![a-z])((?:opposite|opp\.?|behind|beside|next to|in front of)\s+[^,.;।\n]+)", re.I),
    re.compile(r"([^,.;।\n]+?)\s+ke\s+(?:paas|pass|pas|samne|saamne|samney|peeche|piche|peechhe|bagal|nazdeek|najdeek|nazdik|najdik|kareeb|karib)(?: mein| me)?(?![a-z])", re.I),
    re.compile(r"([^,.;।\n]+?)(?:\s+k?ku|kku)?\s+(?:pakkathu?la|pakkathil\w*|pakkam|arugil\w*|kitta(?!\s+(?:pes|sol|kel|ket|kek))|[ei]dh?irla|[ei]thiril\w*|[ei]thirla|pinnadi|munnadi)(?![a-z])", re.I),
    re.compile(r"([^,.;।\n]+?)\s*के\s*(?:पास|सामने|पीछे|बगल|नज़दीक|नजदीक|करीब|क़रीब)(?: में)?"),
    re.compile(r"([^,.;।\n]+?)(?:\s+க்கு)?\s*(?:அருகில\S*|அருகே|பக்கத்தில\S*|பக்கத்துல\S*|எதிரில\S*|எதிர்ல\S*|எதிரே|பின்னால்|பின்னாடி|முன்னாடி|கிட்ட(?!\s*(?:பேச|சொல்|கேள்|கேட்|கேக்)))"),
]


CLOCK = re.compile(r"(?<![a-z])(?:after|before|by|around|at|between|from|till|until) \d{1,2}(?![\d/])|\d{1,2}(?:[:.]\d\d)? ?(?:am|pm|a\.m|p\.m|baje|bje|o'?clock|बजे|மணி)")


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

    address_parts, other = [], []
    for sentence in SENTENCE.split(text):
        for piece in (sentence.split(",") if sentence else []):
            before, colon, after = piece.partition(":")
            if colon and not re.search(r"\d", before):
                piece = after  # "Please update: 21 Hill Road"
            if COURTESY.fullmatch(piece.lower().strip(" .!-")):
                other.append(piece)  # this "ok" may be the yes we are waiting for
                continue
            digits, named = re.search(r"\d", piece), ADDRESS_WORD.search(piece.lower())
            if COMPLAINT.search(piece.lower()) and not digits or NOT_ADDRESS.search(piece.lower()) and not named:
                other.append(piece)
                continue
            has_day = bool(_find_day(fix_typos(piece.lower())) or _find_slot(fix_typos(piece.lower())))
            if has_day:
                digits = re.search(r"\d", CLOCK.sub(" ", piece.lower()))  # "on Friday after 5" has no house number
            looks_right = bool(digits or named) and not (has_day and not digits)
            # Once an address has started, later parts belong to it: "Flat 302, Shanti Nivas, Andheri".
            (address_parts if looks_right or (address_parts and not has_day) else other).append(piece)
        if address_parts and not re.search(r"\d", "".join(address_parts)):
            low = sentence.lower()
            if expected and STREET.search(low) and len(WORDS.findall(low)) > 1 and not (
                    COMPLAINT.search(low) or NOT_ADDRESS.search(low) or QUESTION.search(low) or NEW_ADDRESS.search(low)):
                address_parts = [piece for piece in sentence.split(",") if not (_find_day(piece.lower()) or _find_slot(piece.lower()))]
            else:
                other += address_parts  # "The address is wrong." mentions an address but is not one
                address_parts = []
    line1 = _tidy(LEAD_IN.sub("", ", ".join(p.strip() for p in address_parts if p.strip())))
    if city:
        line1 = _tidy(re.sub(rf",\s*{re.escape(city)}\s*$", "", line1, flags=re.I))
    if (re.search(r"\d", line1) or address_parts) and re.search(r"[^\W\d_]", line1):
        found["line1"] = line1
    return found, " ".join(other)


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
CASH = _rx("cash|cod", "कैश|नकद|கேஷ்|பணமா")
WANTED = re.compile(r"(?<![a-z])(?:wants?|needs?|chahiye|venum|vendum)(?![a-z])|चाहिए|வேணும்|வேண்டும்")
SPLIT = _rx("online", "ऑनलाइन|ஆன்லைன்")


def _after_turn(text: str) -> str:
    """What they said after they last changed their mind, or nothing."""
    starts = [m.end() for m in PART.finditer(text) if TURNS.match(text, m.end())]
    return text[starts[-1]:] if starts else ""


def _change_of_mind(u: Understanding, low: str) -> None:
    """
    The last word counts, for paying and for sending back as it does for days (_pick).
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
    timed = bool(_find_day(later) or _find_slot(later))
    if back and not timed and u.rto:
        u.day = u.slot = None
    elif u.rto and not back and (timed or WANTED.search(later)):
        u.rto, u.wants_it = False, True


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
         "msg": "message", "msgs": "messages", "pls": "please", "plz": "please", "ordr": "order", "tmrw": "tomorrow", "tmr": "tomorrow"}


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


def understand(raw: str, *, brand: str = "", city: str = "", expects_address: bool = False) -> Understanding:
    text = normalise(raw)
    low = _join(fix_typos(text.lower()))
    u = Understanding(language=detect_language(text))
    bare = NOT_WORDS.sub("", low).strip()

    u.stop, u.asks_to_stop = _stop(low)
    if STOP_ALONE.fullmatch(bare) or re.match(r"\s*STOP(?:\s+(?i:please|pls|plz|now))?\s*[.!,]", text):
        u.stop, u.asks_to_stop = True, False
    u.abuse = bool(ABUSE.search(low) or (brand.lower() != "bewakoof" and BEWAKOOF.search(low)))
    u.wants_human = bool(HUMAN.search(low))
    u.wrong_number = bool(WRONG_NUMBER.search(low))
    u.already_paid = bool(ALREADY_PAID.search(low))
    u.asks_which_order = bool(WHICH_ORDER.search(low) or WHEN_WHERE.search(low))
    u.asks_discount = bool(DISCOUNT.search(low))
    u.address_is_right = bool(ADDRESS_RIGHT.search(low))
    u.any_time = bool(ANY_TIME.search(low))

    rest = low
    if (not u.address_is_right or re.search(r"(?<!\d)\d{6}(?!\d)", low)) and (expects_address or ADDRESS_WORD.search(low) or re.search(r"(?<!\d)\d{6}(?!\d)", low)):
        u.address, rest = find_address(text, city, expects_address)
        rest = _join(fix_typos(rest.lower()))
    u.no_other_address = bool(NO_OTHER_ADDRESS.search(low))
    u.new_address = bool(NEW_ADDRESS.search(low)) and not (u.address or u.address_is_right or u.no_other_address)
    u.off_topic = bool(QUESTION.search(low)) and not ABOUT_DELIVERY.search(low)

    u.wants_change = bool(CHANGE_IT.fullmatch(NOT_WORDS.sub("", NO_COMMA.sub("", low)).strip()))
    u.day, u.slot = _find_day(rest), _find_slot(rest)
    u.several_times = sum(bool(pattern.search(rest)) for pattern in (*WEEKDAYS, *(p for _, p in RELATIVE), *SLOT_WORDS.values())) > 1
    if u.day and not u.slot and (QUESTION.search(rest) or re.search(r"kaun ?sa|kitne baje", rest)) and not ABOUT_DELIVERY.search(rest):
        u.day = None  # "Aaj match kaun jeeta?" names a day but not for a delivery

    u.keeps_order = bool(NOT_RTO.search(rest))
    without = OTHERS_NO.sub(" ", ASKS_ABOUT_RTO.sub(" ", NOT_RTO.sub(" ", STOP_PHRASE.sub(" ", rest))))  # "message mat bhejo" is not about the parcel
    u.rto = not u.stop and bool(RTO_STRONG.search(without) or (RTO_WEAK.search(without) and not (u.day or u.slot or u.address)))
    u.wants_it = bool(WANTS_IT.search(without)) and not (u.rto or u.stop)
    u.prepaid = bool(PREPAID.search(low)) and not NOT_PREPAID.search(low) and not u.already_paid
    u.pays_cash = bool(NOT_PREPAID.search(low))
    _change_of_mind(u, low)
    u.new_time = bool(NEW_TIME.search(rest)) and not (u.day or u.slot or u.any_time or u.rto or u.address or u.new_address or NOT_CHANGE.search(rest))

    answer = NO_PROBLEM.sub(" yes ", GREETING.sub(" ", rest))
    u.no = bool(NO.search(answer)) and not u.rto
    u.yes = (bool(YES.search(answer)) or u.keeps_order) and not u.no
    u.yes = u.yes or bool(ALSO_YES.fullmatch(bare))
    u.keeps_order = u.keeps_order or u.wants_it
    u.besides_yes = _besides_yes(answer)
    besides_no = _besides_yes(re.sub(rf"(?:{NO.pattern})[\u0B80-\u0BFF]*", " ", answer))
    u.unknown = {word for word in besides_no - HELLO if re.search(r"[^\W\d_]", word)}
    return u
