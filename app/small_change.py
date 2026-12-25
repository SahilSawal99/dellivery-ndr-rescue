"""
"Bring change for 500": they pay in cash, and have only a large note.

We can write that into the booking as a note for the courier, and cannot promise it. `asks_for_change()` takes it out of the
message before anything else is read, because that 500 is no house number, and this change is no other day. It hears the wish
("chutta le aana"), the question ("will he have change?") and what comes to the same ("I only have a 500 note", "he had no
change"). Not "I'll keep change ready", "change the day", "meri chutti hai" (a day off) or "சில்லறை கடை" (a shop).
"""
import re
from collections import Counter

from .words import normalise, rx

_T, _T_END, _H_END = r"[\u0B80-\u0BFF]*", r"(?![\u0B80-\u0BFF])", r"(?![\u0900-\u0963])"


def _any_case(latin: str = "", indic: str = "") -> re.Pattern:
    return re.compile(rx(latin, indic).pattern, re.I)


# -- how much ------------------------------------------------------------------------

_IN_WORDS = {
    2000: ("(?:two|2|do) ?(?:thousand|hazaa?r)|(?:rend|irand)u? ?a+yira(?:m|thu|thukku)?", f"दो ?हज\u093c?ार|(?:ரெண்டு|இரண்டு) ?ஆயிர{_T}|(?:ரெண்டா|இரண்டா)யிர{_T}"),
    500: ("(?:five|5|paa?n?ch) ?(?:hundred|sau|so)|a[iy]n+o+ru|anju ?no+ru", f"(?:पाँच|पांच|पाच) ?सौ|ஐ(?:ந்)?நூ(?:று|த்து){_T}|அஞ்சு ?நூறு"),
    200: ("(?:two|2|do) ?(?:hundred|sau)|iru ?no+ru", "दो ?सौ|இரு ?நூறு"),
    1000: ("(?:(?:one|1|ek) ?)?(?:thousand|hazaa?r)|a+yiram", "हज\u093c?ार|ஆயிரம்"),
    100: ("(?:(?:one|1|ek) ?)?(?:hundred|sau)|no+ru", "(?<![\u0900-\u0963])सौ|நூறு"),
}
_WORTH = {n: _any_case(*words) for n, words in _IN_WORDS.items()}
_RUPEES = (r"(?: ?(?:(?:rs|rupees?|rup[ae]y[ae]?e?|rupiy[ae]|rupy[ae]|bucks|rubai|ro+bai?|ruba+|ruva+)(?![a-z])\.?|रुपय[ाे]|रुपए|रुपये|रु(?:\.|(?= ))|ரூபாய்|ரூபா|ரூவா|ரூ(?:\.|(?= ))))")
_FIGURES = r"(?<!\d)(?<!\d[.,])(?:\d{1,2},\d{3}|\d{2,5})(?!\d|[.,:]\d| ?(?:am|pm|th|st|nd|rd|baje|%|o'?clock|dec|मिनट|बजे)(?![a-z]))"
_WORDS = "|".join(part for pair in _IN_WORDS.values() for part in pair)
_N = rf"(?:(?:rs|inr|रु|रू|ரூ)\.? ?|₹ ?)?(?:{_FIGURES}|(?:{_WORDS}))(?: ?/-)?{_RUPEES}?"
_A_NOTE = rf"(?:(?:rs|inr)\.? ?|₹ ?)?(?:(?<!\d)(?:[125]00|[12],?000)(?!\d)|(?:{_WORDS}))(?: ?/-)?{_RUPEES}?"  # what a note can be worth
_AN_AMOUNT = rf"(?:{_A_NOTE}|{_FIGURES}{_RUPEES}|(?:rs\.? ?|₹ ?){_FIGURES})"

# -- the word for it ------------------------------------------------------------------

_CASH = r"(?: (?:pais[ae]|pese|rupa?y[ae]|rupees?|money|cash|ka+su|panam|notes?|coins?|change|amount))?"
_CHUTTA = (r"(?:chh?utt[ae]y?|chh?ut[ae](?= (?:pais|la|le|rakh))|khull[ae]y?|khul[ae](?= (?:pais|pese|rupa|cash|note))|chill?ar|rezgari)" + _CASH)
_KHULA = rf"(?:{_CHUTTA}|khul[ae])"  # "khula" is also "open": only after "500 ka" or "unke paas"
_SILLARAI = r"(?:(?:s|ch)h?ill?ar[ae]+i?|(?:s|ch)h?ill?rai)(?:ya|yaa|yum)?(?! ?(?:kada|shop|store|viyabara))" + _CASH
_LOOSE = rf"(?:loose(?= (?:change|cash|money|coins?|notes?|amount))|small(?= (?:change|notes?|cash|money))|coins(?! ?\d)){_CASH}"
_COIN = rf"(?:{_CHUTTA}|{_SILLARAI}|{_LOOSE})"  # these mean nothing else
_CHUTTA_HI = "(?:छुट्ट(?:ा|े|ें)|खुल्ल[ाे]|खुले(?= (?:पैसे|रुप|नोट|कैश))|चिल्लर|रेज\u093c?गारी|चेंज|चेन्ज)(?: (?:पैसे|पैसा|रुपये|रुपए|नोट|कैश))?" + _H_END
_SILLARAI_TA = r"(?:சில்ல[றர]ை?|சில்[றர]ை|சேஞ்ச்|சேஞ்சு|சேன்ஜ்)(?:யாக|யா|யும்|யை|ய)?(?: (?:காசு|பணம்|பைசா|நோட்டு))?"

SUM, COINS, COINS_HI, COINS_TA = _N, _COIN, _CHUTTA_HI, _SILLARAI_TA  # kept_money.py needs them too

# -- English --------------------------------------------------------------------------

_COURIER = r"(?:(?:the |your |ur |that |this |my )?(?:delivery |courier )?(?:boy|guy|man|person|agent|partner|fellow|driver|rider|courier|bhaiya|executive))"
_SOME = r"(?: (?:some|enough|sufficient|the|any|exact|correct|right|proper|required|necessary|extra|also|little|bit of|a)){0,3}"
_FOR = rf"(?: (?:for|of|against|worth)(?: (?:an?|my|the|one|1|his))? {_N}(?: ?(?:rupee )?(?:notes?|bill|cash))?(?: (?:is )?(?:needed|required))?)"
_WITH = (r"(?: (?:with (?:you|u|him|them|me|us|the (?:boy|guy|courier))|on (?:me|him|them)|along|ready|handy|available|also|too|please|pls|plz|in hand|at home|now|back|"
         rf"from (?:him|you|them|{_COURIER}))(?![a-z])){{0,3}}")
# "Change IN the timing", "change OF address", "change TO 500081": that is another change.
_OTHER = (r"(?:in|of|to|on|at|the|my|your|our|his|it|this|that|these|those|anything|something|everything|address|date|day|time|timings?|slot|number|phone|location|place|plans?|delivery|"
          r"order|product|item|size|colou?r|pin ?code|landmark|name|option|mode|payment|request|done|made|is|was|has|you)(?![a-z])")
_AFTER = rf"(?:{_WITH}{_FOR}|(?! {_OTHER})(?! for (?!me|us)){_WITH}){_WITH}"
_AFTER_BRING = rf"(?:{_WITH}{_FOR}|(?! (?:in|of|to) )){_WITH}"
_MONEY = rf"(?:{_COIN}|change)"
_NOT = (r"(?:(?:do|does|did|have|has|had|is|are|was|were|will|would|can|could|might)(?: ?n'?t| not)|ca ?n'?t|cannot|wo ?n'?t|never|not|ai ?n'?t)")
_HAS = r"(?:have|has|had|having|got|get|gets|carry|carries|carried|carrying|keep|keeps|kept|bring|brings|brought|find|arrange)"
_BRING = rf"(?:bring|brings|bringing|carry|carries|carrying)(?: (?:me|us|him|along|back|also|please|your|with (?:you|him|them))){{0,3}}{_SOME}(?: {_N}(?: (?:of|in|worth of|as))?)? {_MONEY}{_AFTER_BRING}|(?<!will )(?<!'ll )(?<!to )(?:bring|carry)(?: (?:me|us|along|also|please|your|the)){{0,2}} balance{_CASH}{_AFTER_BRING}"
_GIVE = (r"(?:(?:can|will|could|shall|may|would) (?:i|we) (?:get|have)|keep|keeps|keeping|give|gives|giving|get|gets|getting|hold|take|arrange|arranges|provide|provides|send)"
         rf"(?: (?:me|us|him|along|back|also|please|with (?:you|him|them))){{0,3}}(?!(?<=keep) the change){_SOME}(?: {_N}(?: (?:of|in|worth of|as))?)? {_MONEY}{_AFTER}")
_HAVE = rf"(?<!never )(?<!not )(?<!n't )(?<!nt )(?:have|has|having|hv|got|rakh?te)(?: (?:with (?:you|him|them)|also)){{0,2}}{_SOME}(?: {_N}(?: (?:of|in|worth of))?)? {_MONEY}{_AFTER}"
_COME_WITH = rf"(?<!fine )(?<!ok )(?<!okay )(?<!happy )(?<!good )(?<!agree )(?<!not )(?<!n't )(?<!never )(?:with|having)(?: (?:some|enough|exact|sufficient|proper|the exact|the right|your))?(?: {_N}(?: (?:of|in))?)? {_MONEY}{_AFTER}"
_NEED = (rf"(?:(?:i|we)(?:'d| would| will|'ll)? )?(?:need|needs|require|requires|want|wants|like|looking for)(?: (?:you|him|them|to have|to get|also)){{0,2}}{_SOME}"
         rf"(?: (?:{_COIN}{_AFTER}|change{_WITH}{_FOR}{_WITH}|{_AN_AMOUNT}(?: (?:of|in))? change{_AFTER}))")
_NONE = (rf"(?:(?:i|we|he|she|they|you|u|there|{_COURIER})(?:'ve|'m)? )?(?:(?:also|still|really|just|currently|even|always|usually|often|says?|said) ){{0,2}}"
         rf"(?:{_NOT}(?: (?:even|any|always|usually|really|ever))?(?:(?: {_HAS}){{1,2}}|(?= (?:the )?(?:enough|sufficient|any|exact|right) )|(?= {_COIN}))|(?:(?:have|has|had|having|with|got|was|is|carr(?:y|ies|ied))(?: got)? no))"
         rf"(?<!i have no)(?<!we have no){_SOME}(?: {_N}(?: (?:of|in))?)?(?: {_MONEY}| exact (?:amount|cash|money)| (?:amount|cash|money) exact){_AFTER}")
_NOT_THERE = (rf"(?:{_MONEY}|exact (?:amount|cash|money)) (?:(?:is|are|was|were|will be) ?(?:not|n'?t)|won'?t be) (?:there|available|with (?:me|him|you|us|them|{_COURIER})|at home)(?! (?:in|of|to) ){_WITH}|"
              rf"(?:(?:i|we|he|they)(?:'m)? )?(?:(?:am|are|is|was|were|ran|run|running) )?out of (?:{_COIN}|change(?! ?[a-z])|change(?= (?:now|today|so|and|please)))")
_WILL_BE = rf"(?:will|would|is|are) (?:{_COIN}|(?:(?:the|exact|any|some|enough) )?change) (?:be )?(?:there|available|with (?:him|you|them|{_COURIER}))(?! (?:in|of|to) ){_WITH}"
_NO = rf"(?:(?:i|we) have )?no (?:{_COIN}{_AFTER}|(?:exact )?change(?:{_WITH}{_FOR}| (?:with|on) (?:me|us|him|them|{_COURIER}))|exact (?:change|amount|cash))|without (?:{_COIN}|(?:some |enough )?change){_AFTER}"
_HALF = r"(?:'ve|'ll|'m|'d| have| got| will| can| could| only| just| am| had| do| would| but| also| still| going to| currently)"
_ONE = r"(?: (?:only|just|got|an?|one|two|three|the|my|1|2|3|some|single|in|few|full|big|large|with|have|having)){0,4}"
_HERE = r"(?: (?:only|with me|with us|at home|now|right now|available|here|left|in hand|at the moment|is all (?:i|we) have)){0,3}"
_NOTE = rf"(?:{_N}(?:'s)?(?: ?(?:rupee|denomination|currency))? ?notes?|notes? of {_N})"
_BIG = (rf"(?:(?:i|we){_HALF}{{0,4}}|all (?:i|we) have is) ?(?<=[a-z]) ?(?:(?:have|had|got|having|hold|carry|only|just)(?![a-z]))?{_ONE} {_NOTE}{_HERE}|"
        rf"(?:only|just){_ONE} {_NOTE}{_HERE}|(?<![a-z] )(?:got|have|having){_ONE} {_NOTE}{_HERE}|(?:(?:i|we) )?(?:only|just) (?:have|got) an? {_A_NOTE}(?![a-z0-9])(?! ?(?:rs|rupees|more|less|short)(?![a-z]))|(?:i|we) have {_A_NOTE} only(?! (?:now|left))|{_NOTE} (?:(?:is |are )?(?:there |available )?with me|only|is all (?:i|we) have)(?: (?:i have|with me|available|at home))?|"
        rf"(?:(?:i|we){_HALF}{{1,3}} |will |'ll )?(?:pay|paying|give|giving|use|using)(?: (?:you|u|him|them|the \w+|with|by|in|using|through|cash)){{0,4}}{_ONE} {_NOTE}{_HERE}")
_TROUBLE = (rf"(?:(?:he|she|they|{_COURIER}) (?:(?:was|is|were|had|has|kept|been) ){{0,2}})?ask(?:ed|ing|s)?(?: (?:me|us))?(?: (?:for|to give|to pay))? (?:the )?exact (?:change|amount|cash|money)(?: (?:which|but|and) (?:i|we) (?:did|do|had)(?: ?n[o']?t)(?: have)?)?|"
            rf"(?:because of|due to|for want of|for lack of) (?:the |no )?(?:{_COIN}|change(?=(?: (?:issue|problem|money))?[ .!]*$|[.,;!]))(?: (?:issue|problem))?|"
            rf"(?:{_COIN}|(?<![a-z] )change) (?:was |is )?(?:(?:an?|the) )?(?:issue|problem)(?![a-z])(?! (?:hai|h|tha|thi|ho|hoti|aati)(?![a-z]))|(?:issue|problem)s? (?:with|of|about|for) (?:the )?{_COIN}")
_BREAK = rf"(?:break|split) (?:(?:an?|my|the|this|one|your) )?{_AN_AMOUNT}(?: ?notes?)?"
_BARE = rf"{_COIN} (?:for|of) {_N}|change{_WITH} (?:for|of) (?:an? |my |one )?{_AN_AMOUNT}(?: ?notes?)?(?: (?:is )?(?:needed|required|available|please))?|{_AN_AMOUNT} change{_AFTER}"
_BALANCE = (rf"(?:(?:can|could|will|would) (?:you|u|he|they|{_COURIER})|(?<!said )(?<!told )(?<!says )(?:you|u|he|they|{_COURIER}) (?:can|could|will|would|should|must)|please|pls) (?:return|give(?: back)?|pay back)(?: (?:me|back))?"
            rf" (?:the |my |me the )?(?:balance|remaining|change)(?: (?:money|amount|cash|back))?(?! (?:in|of|to) )")
_AGAIN = rf"change (?:hai|h|hoga|milega)(?: (?:kya|na))?(?= ?[?.!,]| *$)|(?:(?:i|we) )?(?:need|want|require)s? {_SOME.strip()} ?change(?! {_OTHER})|(?:so |then )?change (?:please|pls|needed|required)|(?:need|want) change(?! {_OTHER})"

# -- Hindi, in Latin letters ------------------------------------------------------------

_PAAS_OURS = r"(?:(?:aap|tumh?a?r|tum|us|un|in|is|delivery ?(?:boy|wal[aei]|guy|man|partner)?|courier(?: (?:boy|wal[aei]|guy))?|ladk[ae]|bhaiya|rider|driver|wal[ae]|boy|bande)(?: ?k[ei]?| ?ke)? ?(?:paa?s|pass))"
_PAAS_MINE = r"(?:(?:mere?|mera|meri|hama+re?|huma+re?|hamre|apne) ?(?:paa?s|pass)|ghar (?:pe|par|me|mein|mai)|yaha+n?(?: pe| par)?)"
_OF_N = rf"(?:{_N}(?: ke)?(?: (?:ek )?notes?)?(?: (?:ka|ke|ki|k|wala|wale))? )"
_FILL = (r"(?: (?:bhi|hi|to|toh|sath|saath|apne saath|saath me|saath mein|please|pls|plz|zaroor|jaroor|zarur|jarur|zaruri|ready|aap|ji|bhai|bhaiya|na|usko|unko|unhe|mujhe|hame|humko|lekin|ghar|jaldi|ab|abhi|kuch|thoda|thode|"
         rf"{_N}(?: (?:ka|ke|ki))?|{_PAAS_OURS}|{_PAAS_MINE})){{0,4}}")
_NOT_ME = r"(?! (?:hai|hain|h|he|hu|hun|hoon|hue|hua|liye|padega|padegi|padta|pada|padh?enge|hoga mujhe|mujhe|hamko|hame|the|tha)(?![a-z]))"
_LAO = (r"(?:(?:le|leke|lekar|lekr|le kar|le ke|leker|lete|lete hue|leta|liye) (?:hi |bhi |hue )?(?:a+na|a+n[ei]|a+o|a+iye|a+iyega|a+ ?ja+(?:na|o|iye|iyega|ye|e)|a+y?en?|a+ein|a+y?ega|a+oge|a+y?enge|a+na hoga|a+wo|ja+(?:na|o|iye|iyega|ye|e|ein|en|y?enge)|bhej(?:na|o|iye|iyega|e|en|ein| dena| do| dijiye))|(?:leke|lekar|le ke|le kar|lete hue)(?= ?[.,;!?]| *$)|"
        r"la+(?:na|ana|o|iye|iyega|ye|yen|e|ein|oge|y?enge|y?ega| do| dena| dijiye| de)|(?:le|la) (?:a+na|a+o|a+iye|a+iyega)|rakh(?:na|o|iye|iyega|e|en|ein|oge|enge|ega|wa dena|wa do)|rakh (?:lena|lo|le|lijiye|lijiyega|ke a+na|kar a+na|dena|do)|"
        rf"bhej(?:na|o|iye|iyega| dena| do| dijiye|wa dena|wa do|wana)|(?:de(?:na|dena|do|ga|nge|dijiye)|de (?:dena|do|dijiye|denge|doge|dega|dein)|do(?:ge)?)(?! {_CASH}))")
_WILL_HE = (r"(?:hoga|honge|hogi|rahega|rahenge|milega|milenge|mil ja+y?ega|mil ja+y?enge|mil sakta(?: hai)?|mil sakte(?: hai| hain)?|mil pa+y?ega|la+y?ega|la+y?enge|la+oge|"
            r"rakhta hai|rakhte (?:hai|hain|ho)|rehta hai|rehte (?:hai|hain)|(?:hon[aei] |rehna |rakhna )?(?:chahiye|chaiye|chahie)|lagega|lagenge)")
_NAHI = r"(?:nah?i+n?|nhi+n?|nai|nehi)(?! (?:diya|diye|di|wapas|vapas|lauta\w*|chah?iy?e|lagega|la+na|kiya|ki)(?![a-z]))"
_HAI = r"(?: (?:hai|h|hain|he|hota|hote|rehta|rehte|milta|milte|mil rah[ae]|mil rh[ae]|mila|mile|tha|the|thi|hoga|honge|rakhta|rakhte|laya|laye|la+ta|la+te|ho|na)){0,2}"
_MONEY_H = rf"(?:{_CHUTTA}|{_LOOSE}|change)"
_LAO_CHUTTA = rf"(?:{_OF_N}khul[ae]|{_OF_N}?(?:(?:thoda|thode|kuch|sahi|pura|poora|exact) )?{_MONEY_H}){_FILL} {_LAO}{_NOT_ME}(?: {_N}(?: note)?(?: (?:ka|ke|ki|k))?)?"
_LAO_FIRST = rf"(?:(?:le|leke|lekar|lete) (?:a+na|a+o|a+iye|a+iyega)|la+(?:na|o|iye|iyega))(?: (?:bhaiya|bhai|please|pls|aap|ji)){{0,2}} (?:{_OF_N}{_MONEY_H}|{_CHUTTA}(?: {_N}(?: (?:ka|ke|ki))?)?)"
_CHUTTA_HOGA = (rf"(?:{_OF_N}{_KHULA}|{_CHUTTA}){_FILL} {_WILL_HE}(?: (?:kya|na|naa|aapke? paas|uske? paas|unke? paas|mujhe|hame|hoga|ji|bhaiya|bhai)){{0,3}}|{_OF_N}change{_FILL} (?:{_WILL_HE}|hai|hain|h)(?: (?:kya|na|aapke? paas|uske? paas|mujhe|hoga)){{0,2}}|"
                rf"{_PAAS_OURS}{_FILL} {_OF_N}?{_MONEY_H}{_FILL} (?:{_WILL_HE}|hai|hain|h|hota hai|rehta hai)(?: (?:kya|na|ji)){{0,2}}|(?:kya )?{_OF_N}{_KHULA}{_FILL} (?:hai|h|hain)(?: (?:kya|na)){{0,2}}|"
                rf"{_CHUTTA} (?:hai|h|hain)(?: kya| na)? {_PAAS_OURS}|(?:kya ){_CHUTTA} (?:hai|h|hain|hoga)|{_CHUTTA} (?:hai|hain) (?:kya|na)(?: {_N} (?:ka|ke))?|change (?:{_WILL_HE}) (?:kya )?{_PAAS_OURS}")
_CHUTTA_NAHI = (rf"(?:(?:{_PAAS_OURS}|{_PAAS_MINE}){_FILL} (?:{_OF_N}?{_KHULA})|(?:{_OF_N}{_KHULA}|{_CHUTTA})){_FILL} {_NAHI}{_HAI}(?: (?:{_PAAS_OURS}|{_PAAS_MINE}))?|(?:{_PAAS_OURS}|{_PAAS_MINE}){_FILL} {_OF_N}?(?:exact )?(?:change|exact (?:cash|amount|money)){_FILL} {_NAHI}{_HAI}|"
                rf"{_OF_N}change{_FILL} {_NAHI}{_HAI}|change{_FILL} {_NAHI}{_HAI} (?:{_PAAS_OURS}|{_PAAS_MINE})|(?<![a-z] )chh?ut[ae] {_NAHI} (?:tha|the|hai|h|hain)(?![a-z])|{_CHUTTA} (?:na|nahi) (?:hone|rehne|milne) (?:ki wajah|ke karan|ke chalte|par|pe|se)(?: (?:se|me))?|bina (?:{_CHUTTA}|change) (?:ke|k) (?:mat|na|nahi) a+(?:na|o|iye|iyega)|"
                rf"(?:{_CHUTTA}|(?<![a-z] )change)(?: (?:ki|ka|ke|wali|wala))? (?:problem|dikkat|issue|pareshani|samasya|lafda|jhanjhat|chakkar|wajah|vajah|karan)(?: (?:se|me|mein|mai))?(?: (?:hai|h|tha|thi|ho rah[ai]|hoti|hota|aati|rehti))?(?: (?:hai|h|{_PAAS_OURS}|{_PAAS_MINE}))?")
_BARE_H = rf"{_OF_N}{_KHULA}{_FILL}(?! ?(?:wapas|vapas|wapis|nah?i|nhi|diy[ae]|di|mil[ae]|liy[ae]|lauta|baki|baaki|de|kar|ho|ka|ke|ki)(?![a-z]))|^{_CHUTTA}[ ?.!]*$"
_NOTE_H = (rf"(?:{_PAAS_MINE} )?(?:(?:to|toh|sirf|sif|bas|only|keval|abhi|ek|1|do|2|pura|poora|bada|hi|yeh|ye|wo|main|mai) ){{0,4}}{_N} ?(?:(?:ka|ke|ki|wala|wale|k) )?(?:(?:hi|ek|1|2|do|bada|bade|sirf|bas) ){{0,2}}notes?"
           rf"(?: (?:hi|bhi|sirf|bas|only|abhi|bacha|bache|pada|pade|rakha|rakhe|{_PAAS_MINE}|usko|unko|aapko)){{0,3}}"
           rf" (?:hai|h|hain|he|tha|the|hoga|honge|(?:de )?d(?:u|oo)n?g[ai]|(?:de )?denge|se (?:pay|payment) kar\w*|(?:chal|le)(?:ega|enge|oge| ja+y?ega|ta hai|te ho| loge| lenge))(?: (?:kya|na|{_PAAS_MINE}))?")

# -- Hindi --------------------------------------------------------------------------------

_KHULA_HI = f"(?:{_CHUTTA_HI}|खुल[ाे]{_H_END})"
_PAAS_HI = "(?:(?:आप|तुम्हार|उस|उन|इन|इस|वाल|लड़क|ब्वॉय|बॉय|भैया|राइडर)[ेा]?(?: ?के)? पास)"
_MERE_HI = "(?:(?:मेरे|हमारे|अपने) पास|घर (?:पर|पे|में)|यहाँ|यहां)"
_OF_N_HI = rf"(?:{_N}(?: के)?(?: (?:एक )?नोट)?(?: (?:का|के|की|वाला|वाले))? )"
_FILL_HI = rf"(?: (?:भी|ही|तो|साथ|साथ में|अपने साथ|प्लीज\u093c?|ज\u093c?रूर|रेडी|तैयार|आप|जी|भैया|भाई|ना|न|उसे|उनको|मुझे|हमें|अब|अभी|कुछ|थोड़ा|थोड़े|{_N}(?: (?:का|के))?|{_PAAS_HI}|{_MERE_HI}){_H_END}){{0,4}}"
_NOT_ME_HI = "(?! (?:है|हैं|हूँ|हूं|हुए|हुआ|लिए|पड़ेगा|पड़ेगी|था|थे))"
_LAO_HI = ("(?:(?:ले|लेकर|लेके|ले कर|ले के|लेते|लेते हुए|लिए) (?:ही |भी )?(?:आना|आओ|आइए|आइये|आइएगा|आइयेगा|आ जाना|आ जाओ|आ जाइए|आ जाइएगा|आएँ|आएं|आए|आये|आएगा|आएंगे|आएँगे|आओगे|आयेगा|आयेंगे|जाना|जाओ|जाइए|जाएँ|जाएं|जाए|जाये)|"
           "ला(?:ना|ओ|इए|इये|इएगा|इयेगा|एँ|एं|ए|एगा|एंगे|एँगे|ओगे| दो| देना| दीजिए)|रख(?:ना|ो|िए|िये|िएगा|ियेगा|ें|े)|रख (?:लेना|लो|लें|लीजिए|लीजिएगा)|भेज(?:ना|ो|िए|िएगा| देना| दो| दीजिए)|"
           f"दे(?:ना|ंगे|ँगे|गा)|दोगे|दीजिए|दीजिएगा|दे (?:देना|दो|दीजिए|देंगे|देगा)){_H_END}")
_WILL_HE_HI = "(?:हो(?:ना|ने) चाहिए|रहना चाहिए|होगा|होंगे|रहेगा|रहेंगे|मिलेगा|मिलेंगे|मिल (?:जाएगा|जायेगा|जाएँगे|जाएंगे|सकता है|पाएगा)|चाहिए|चाहिये|लगेगा|लाओगे|लाएंगे|लाएँगे)" + _H_END
_NAHI_HI = "(?:नहीं|नही|नहि)(?! (?:दिया|दिए|दी|वापस|लौटा|चाहिए|लाना|किया))"
_HAI_HI = "(?: (?:है|हैं|होता|होते|रहता|रहते|मिलता|मिलते|मिल रहा|मिल रहे|मिला|मिले|था|थे|थी|होगा|होंगे|रखता|रखते|लाया|लाए)" + _H_END + "){0,2}"
_LAO_CHUTTA_HI = rf"(?:{_OF_N_HI}{_KHULA_HI}|{_CHUTTA_HI}){_FILL_HI} {_LAO_HI}{_NOT_ME_HI}(?: {_N}(?: (?:का|के))?)?"
_CHUTTA_HOGA_HI = (rf"(?:क्या )?(?:{_PAAS_HI}{_FILL_HI} {_OF_N_HI}?{_KHULA_HI}|{_OF_N_HI}{_KHULA_HI}|{_CHUTTA_HI}){_FILL_HI} {_WILL_HE_HI}(?: (?:क्या|ना|{_PAAS_HI}|मुझे|होगा)){{0,2}}|{_PAAS_HI}{_FILL_HI} {_OF_N_HI}?{_KHULA_HI}{_FILL_HI} (?:है|हैं|होता है|रहता है|होते हैं|रहते हैं)(?: (?:क्या|ना))?|"
                   rf"(?:क्या )?{_OF_N_HI}{_KHULA_HI}{_FILL_HI} (?:है|हैं)(?: (?:क्या|ना))?|क्या {_CHUTTA_HI} (?:है|हैं)|{_CHUTTA_HI} (?:है|हैं) (?:क्या|{_PAAS_HI})(?: {_N}(?: (?:का|के)))?")
_CHUTTA_NAHI_HI = (rf"(?:(?:{_PAAS_HI}|{_MERE_HI}){_FILL_HI} {_OF_N_HI}?{_KHULA_HI}|{_OF_N_HI}{_KHULA_HI}|{_CHUTTA_HI}){_FILL_HI} {_NAHI_HI}{_HAI_HI}(?: (?:{_PAAS_HI}|{_MERE_HI}))?|{_CHUTTA_HI} (?:न|ना|नहीं) (?:होने|रहने|मिलने) (?:की वजह|के कारण|के चलते|पर|से)(?: (?:से|में))?|बिना {_CHUTTA_HI} के (?:मत|न|नहीं) आ(?:ना|ओ|इए|इएगा)|"
                   rf"{_CHUTTA_HI}(?: (?:की|का|के|वाली|वाला))? (?:समस्या|दिक्कत|दिक़्कत|परेशानी|प्रॉब्लम|झंझट|चक्कर|वजह|कारण)(?: (?:से|में))?(?: (?:है|हैं|थी|था|होती है|रहती है|आती है))?")
_BARE_H_HI = rf"{_OF_N_HI}{_KHULA_HI}{_FILL_HI}(?! ?(?:वापस|नहीं|नही|दिया|दिए|दी|मिला|मिले|लिया|लिए|बाकी|दे|कर|हो|का|के|की)(?![ऀ-ॣ]))|^{_CHUTTA_HI}[ ?.!।]*$"
_NOTE_HI = (rf"(?:{_MERE_HI} )?(?:(?:तो|सिर्फ\u093c?|बस|केवल|अभी|एक|दो|पूरा|बड़ा|मैं|हम) ){{0,4}}{_N} ?(?:(?:का|के|की|वाला|वाले) )?(?:(?:ही|एक|दो|बड़ा) ){{0,2}}नोट(?: (?:ही|भी|सिर्फ\u093c?|बस|बचा|पड़ा|रखा|उसे|आपको|{_MERE_HI})){{0,3}}"
            rf" (?:है|हैं|था|थे|होगा|(?:दे )?(?:दूँगा|दूंगा|दूँगी|दूंगी|देंगे)|से (?:पेमेंट|भुगतान) कर[\u0900-\u0963]*|चलेगा|चल जाएगा|लोगे|लेंगे)(?: {_MERE_HI})?")

# -- Tamil, in its own letters and in Latin ones --------------------------------------------

_KITTA_TA = rf"(?:(?:என்|எங்க|அவர்|அவன்|அவங்க|உங்க|உங்கள்|பையன்|ஆள்|கூரியர்)(?: ?கிட்ட{_T}|ிடம்{_T})|(?:என்னிடம்|அவரிடம்|உங்களிடம்|எங்களிடம்|பையனிடம்){_T})"
_OF_N_TA = rf"(?:{_N}(?: ?நோட்டு?)?(?:வு|ு)?(?:க்கு)?(?:ம்)? )"
_FILL_TA = rf"(?: (?:மட்டும்|கொஞ்சம்|கூட|ப்ளீஸ்|தயவுசெய்து|கண்டிப்பா|ரெடியா|சேர்த்து|கையோட|எனக்கு|{_KITTA_TA}|{_N}(?:க்கு)?)){{0,3}}"
_VAANGA_TA = (rf"(?:கொண்டு|கொண்டுட்டு|எடுத்து(?:ட்டு|க்கிட்டு|கிட்டு|க்கொண்டு)?|வ[ெ]?ச்சு(?:க்கிட்டு|கிட்டு)?|குடுத்து|கொடுத்து) ?(?:வா(?:ங்க|ங்கள்|ருங்கள்)?|வர(?:வும்|ணும்|ட்டும்)?(?: ?சொல்லு{_T})?|வந்து{_T}|வருவ(?:ீங்களா|ாரா|ாங்களா|ீர்களா)|அனுப்பு{_T}){_T_END}|"
              rf"வ[ெ]?ச்சு(?:க்கோங்க|க்கங்க|ருங்க|ருக்க சொல்லுங்க|க்க சொல்லுங்க)|(?:குடுங்க|கொடுங்க|தாங்க|கொடுங்கள்)")
_HAS_TA = "(?:இருந்தா(?:ல்)?(?: நல்லா?(?: ?இருக்கும்)?)?|இருக்(?:கா(?!து)|குமா|குங்களா|கும்ல|கும்லா|கிறதா)|உண்டா|கிடைக்கு(?:மா|ங்களா)|தருவ(?:ீங்களா|ாரா|ாங்களா|ீர்களா)|(?:குடு|கொடு)ப்ப(?:ீங்களா|ாரா|ாங்களா|ீர்களா))"
_NEEDS_TA = rf"(?:வேணும்|வேண்டும்|வேனும்|தேவை(?:ப்படும்|ப்படுது)?(?! ?(?:யில்|இல்))){_T_END}"
_ILLA_TA = rf"(?:இல்(?:ல|லை|லைங்க|லீங்க|லயே|லையே|லங்க|லாம|லாமல்)|கிடையாது|இருக்காது)(?: ?(?:ன்னு|னு|ன்றார்|ங்கிறார்|ன்னார்|ன்னாரு|ன்னாங்க|ன்னான்|என்று|என்றார்)(?: (?:சொல்லி|சொன்னார்|சொன்னாரு|சொன்னாங்க|சொல்றார்))?)?{_T_END}"
_THAAN_TA = "(?: ?(?:தான்|மட்டும்தான்|மட்டும்|மட்டுமே|ஒன்னு|ஒண்ணு|ஒன்று)){0,3}"
_SILLARAI_WISH_TA = rf"(?:{_KITTA_TA} )?{_OF_N_TA}?{_SILLARAI_TA}{_FILL_TA} ?(?:{_VAANGA_TA}|{_NEEDS_TA}|{_HAS_TA})(?: {_N} ?(?:க்கு)?)?"
_SILLARAI_NONE_TA = rf"(?:{_KITTA_TA}{_FILL_TA} )?{_OF_N_TA}?{_SILLARAI_TA}{_FILL_TA} ?{_ILLA_TA}"
_NOTE_TA = (rf"(?:{_KITTA_TA} )?(?:(?:வெறும்|ஒரு|ஒரே|ரெண்டு|இரண்டு|நான்) ){{0,2}}{_N} ?நோட்டு?(?:தான்)?{_THAAN_TA} ?(?:இருக்கு|இருக்குது|இருக்கிறது|உள்ளது|இருந்தது|இருந்துச்சு|வ[ெ]?ச்சிருக்கேன்|வைத்திருக்கிறேன்|தருவேன்|தரேன்|தர்றேன்|குடுப்பேன்|கொடுப்பேன்){_T_END}(?: {_KITTA_TA})?|"
            rf"{_N} ?நோட்டு?(?:தான்| (?:தான்|மட்டும் ?தான்|மட்டும்)){_T_END}|{_AN_AMOUNT} ?(?:தான்|மட்டும் ?தான்|மட்டும்) ?(?:இருக்கு|இருக்குது|இருக்கிறது|உள்ளது){_T_END}(?: {_KITTA_TA})?")
_KITTA = r"(?:(?:en|enga|avar|avan|avanga|unga|paiyan|boy|guy|aal|courier|anna|delivery)(?: ?kit+[ae]\w{0,3}| ?idam))"
_OF_N_TL = rf"(?:{_N}(?: ?(?:rubai|roobai|rooba|ruba|rupa+y?|ruva|rupees?|rs))?(?: ?note?)?(?: ?(?:kk?u|ukku|iku|kaga))? )"
_FILL_TL = rf"(?: (?:mattum|matum|konjam|kooda|please|pls|kandippa|ready ?a|enaku|enakku|{_KITTA}|{_N}(?: ?kk?u)?)){{0,3}}"
_VAANGA = (r"(?:(?:kondu|kond|kondutu|eduthu|eduthuttu|eduthutu|eduthukittu|eduthundu|edhuthuttu|v[ae]chu|v[ae]chukittu|k[ou]duthu) ?"
           r"(?:(?:vara|kondu ?vara) ?sol+u\w*|va+|va+nga|vangal?|va+ngal|vara|varavum|varanum|varatum|varattum|vandh?u?dunga|vandh?idunga|varuv(?:eengala|ingala|angala|ara|aara)|anup+\w*)|v[ae]chukonga|v[ae]chukko+nga|v[ae]chirunga|k[ou]dunga|tha+nga)")
_HAS_TL = r"(?:irun(?:dh|th)a+(?:l)?(?: nal+a(?: iruk+um)?)?|iruk+a+|iruk+anga|iruk+u?ma+|iruk+ungala+|irukkiradha|kidaik+u?ma+|unda+|tharuv(?:eengala|ingala|angala|ara|aara)|k[ou]dup+(?:eengala|ingala|angala|ara|aara))"
_ILLA = r"(?:il+a+(?:i|m|ma|mal)?(?:nga|ye|n?nu)?|kidaiya+(?:dhu|thu)|iruk+a+(?:dhu|thu))(?: ?n?nu(?![a-z]))?(?: (?:solli|sollittu|sonnar|sonnaru|sonnanga|solrar))?"
_THAAN = r"(?: ?(?:dhaan|dhan|thaan|than|tha|dha|mat+um|only|onnu)){0,3}"
_SILLARAI_WISH = (rf"(?:{_KITTA} )?{_OF_N_TL}?(?:{_SILLARAI}|change|chenju?){_FILL_TL} (?:{_VAANGA}|{_HAS_TL})(?: {_N}(?: ?kk?u)?)?|(?:{_KITTA} )?{_OF_N_TL}?{_SILLARAI}{_FILL_TL} (?:ve+n[dn]?um|ve+num|venu|thevai(?! il))(?: {_N}(?: ?kk?u)?)?|"
                  rf"{_OF_N_TL}(?:change|chenju?){_FILL_TL} (?:ve+n[dn]?um|ve+num|venu|thevai(?! il))")
_SILLARAI_NONE = rf"(?:{_KITTA}{_FILL_TL} )?{_OF_N_TL}?{_SILLARAI}{_FILL_TL} {_ILLA}|{_KITTA}{_FILL_TL} {_OF_N_TL}?(?:change|chenju?){_FILL_TL} {_ILLA}|{_OF_N_TL}(?:change|chenju?) {_ILLA}"
_NOTE_TL = (rf"(?:{_KITTA} )?(?:(?:verum|oru|ore|rendu|naan) ){{0,2}}{_N} ?not(?:es?|u|eu|tu|te)?{_THAAN} (?:iruk+u?|iruk+udhu|iruk+uthu|irundh?uchu|irunthuchu|irundhadhu|v[ae]chiruk+\w+|tharuv?en|tharen|k[ou]dup+en|k[ou]dukuren)(?: {_KITTA})?|"
            rf"{_N} ?not(?:es?|u|eu)?(?: ?(?:dhaan|dhan|thaan|mat+um)){{1,2}}")

# -- they have it, or want none --------------------------------------------------------------

_ASKS = r"(?<!can )(?<!will )(?<!could )(?<!shall )(?<!should )(?<!do )(?<!would )(?<!may )(?<!if )"
_EXACT = r"(?:exact|correct|right|required|proper)(?: (?:the )?(?:change|cash|amount|money))"
_HAVE_IT = _any_case(
    rf"{_ASKS}(?:i|we)(?:'ve|'ll|'m| have| had| will| am| can| shall| already| now| also| just| got| would){{0,4}} (?:have|got|get|keep|kept|keeping|arrange|arranged|arranging|bring|brought|bringing|find|found)(?: (?:the|some|enough|my|a|it|up|already|now|also)){{0,2}}"
    rf" (?:{_EXACT}|{_LOOSE}|change)(?! (?:in|of|to) )|{_ASKS}(?:i|we) (?:now )?have (?:the |my )?(?:{_EXACT}|{_LOOSE}|change)(?! (?:in|of|to) )|"
    rf"(?:will|have|has been|already|now|kept|keeping) (?:keep |kept |get |arrange |have |the ){{0,2}}(?:{_EXACT}|change)(?: (?:ready|with me|now|in hand|available)){{1,2}}|(?:{_EXACT}|change)(?: (?:is|are|now|already|kept)){{1,3}} (?:ready|kept|with me|in hand|arranged)|"
    r"(?:no need|not necessary)(?: \w+){0,3} change|(?:do ?n'?t|do not|need not|need ?n'?t)(?: (?:have to|need to|need|bring|carry|get|keep|worry about|any|the|some)){1,4} change(?! (?:in|of|to) )(?=(?: (?:with you|along|now|anymore|any more|please|then|for (?:it|me)))?(?:[ .,!]*$|[.,;!]))(?<!have change)|"
    r"change (?:is )?(?:not|isn'?t) (?:needed|required|necessary)|keep the (?:change|balance|rest)|(?:i|we)(?:'ll| will| can| could)? (?:get |have )?(?:break|broke|broken) (?:it|the note)|"
    rf"(?:{_CHUTTA}|{_LOOSE}|change)(?: (?:paise|ready|bhi|main|mai|to|apna)){{0,2}} (?:rakh ?(?:u|oo)n?g[ai]|rakhenge|rakh (?:lu|loo)ng[ai]|rakha (?:hai|h|hua)|rakhe (?:hai|hain|h|hue)|rakh (?:liya|liye|diya|diye)|kar(?:a|wa|va)? ?(?:liya|liye|(?:lu|loo|du|doo)n?g[ai]|lenge|ke rakh\w*)|kar(?:wa|va|a)(?:u|oo)ng[ai]|"
    rf"la(?:u|oo|un)n?g[ai]|le (?:lu|loo|a+u)n?g[ai]|le (?:liya|liye|a+ya)|(?:de )?d(?:u|oo)n?g[ai]|ho (?:gaya|gaye|ja+y?ega)|mil (?:gaya|gaye)|ready(?= (?:hai|h|hain|he|rakha|kar|ho)(?![a-z])))(?![a-z])|^(?:{_CHUTTA}|{_LOOSE}|change) ready|"
    rf"{_PAAS_MINE}(?: (?:to|toh|ab|abhi|bhi|pura|poora|exact)){{0,3}} (?:{_CHUTTA}|change|exact (?:cash|amount))(?: (?:ab|bhi|ready|pura)){{0,2}} (?:hai|h|hain|he|rahega|hoga|aa gaya)(?! (?:kya|nah))|(?:{_CHUTTA}|change)(?: (?:ab|bhi|to)){{0,2}} (?:hai|h|hain) (?:ab |abhi )?{_PAAS_MINE}|"
    rf"ab {_CHUTTA} (?:hai|h|hain)|(?:{_CHUTTA}|change) (?:(?:lane |la+ne )?(?:ki|ke|ka) )?(?:koi )?(?:zaroorat|zarurat|jarurat|jaroorat|tension|chinta) (?:nah?i?n?|nhi|mat)|(?:{_CHUTTA}|change) (?:nah?i?n?|nhi|mat) (?:chahiye|chaiye|la+na|la+o|lagega)|"
    rf"(?:{_SILLARAI}|change)(?: \w+)?? (?:v[ae]chiruk+(?:en|om|iren)|vendam|ve+nam|thevai ?il+a\w*|ma+t+hi\w*|en+i|thare+n|tharuven)|{_SILLARAI} ready|{_SILLARAI}(?: (?:enkitta|en kitta|engakitta|ellam|correct ?ah?)){{0,3}} iruk+u",
    f"{_CHUTTA_HI}(?: (?:पैसे|भी|तैयार|तो)){{0,2}} (?:रखूँगा|रखूंगा|रखूँगी|रखूंगी|रखेंगे|रखा है|रखे हैं|रखे है|रख लि[याए]+|रख लूँगा|रख लूंगा|करा ?(?:लि[याए]+|लूँगा|लूंगा|के)|करवा ?(?:लि[याए]+|लूँगा|लूंगा|के)|लाऊँगा|लाऊंगा|ले लूँगा|ले लूंगा|दे दूँगा|दे दूंगा|दूँगा|दूंगा|मिल गया|हो गया)|"
    f"{_MERE_HI}(?: (?:तो|अब|अभी|भी)){{0,2}} {_CHUTTA_HI}(?: (?:भी|अब)){{0,2}} (?:है|हैं)(?! (?:क्या|नहीं))|{_CHUTTA_HI} (?:है|हैं) (?:अब )?{_MERE_HI}|अब {_CHUTTA_HI} (?:है|हैं)|{_CHUTTA_HI} (?:की )?(?:कोई )?(?:ज\u093c?रूरत|टेंशन) (?:नहीं|मत)|{_CHUTTA_HI} (?:नहीं|मत) (?:चाहिए|लाना)|"
    f"{_SILLARAI_TA}(?: [^ .,;!?]+)?? ?(?:வ[ெ]?ச்சிருக்(?:கேன்|கோம்)|ரெடி|தயார்|மாத்தி|மாற்றி|எண்ணி|வேண்டாம்|வேணாம்|தேவை ?(?:யில்|இல்){_T}|தர்றேன்|தருவேன்|தரேன்)|(?:எண்ணி|மாத்தி|மாற்றி|சரியா) ?வ[ெ]?ச்சிருக்|(?:என்|எங்க)(?:கிட்ட|னிடம்){_T} {_SILLARAI_TA} (?:இருக்கு|உள்ளது){_T_END}|{_SILLARAI_TA} (?:என்கிட்ட |எங்ககிட்ட )?(?:இருக்கு|உள்ளது){_T_END}")
_ONLY_TODAY = _any_case("today|aaj|innaiku|inniku|indru", "आज|இன்னைக்கு|இன்னிக்கு|இன்று")

# -- finding it --------------------------------------------------------------------------------

_NAMES_IT = _any_case(r"\w*(?:chh?ut|khul|chill?a|chill?r|sill?a|sill?r|rezg|chan?ge|chenj|loose|coins|note|not[eu]|exact|balance|break|split)\w*", "छुट्ट|खुल|चिल्लर|रेज|चेंज|चेन्ज|नोट|சில்ல|சில்ற|சில்ர|சேஞ்|சேன்ஜ்|நோட்ட")
# Each with who has to be the one that does it: "bring change" is for the courier, unless it is "I'll bring change".
_WISHES = [(_any_case(_BRING), "not me"), (_any_case(_GIVE), "not me, please"), (_any_case(_HAVE), "you"), (_any_case(_COME_WITH), ""), (_any_case(_NEED), ""), (_any_case(_BARE), "not me"), (_any_case(_BREAK), "you"), (_any_case(_BALANCE), ""), (_any_case(_WILL_BE), ""),
           (_any_case(f"{_LAO_CHUTTA}|{_LAO_FIRST}|{_CHUTTA_HOGA}", f"{_LAO_CHUTTA_HI}|{_CHUTTA_HOGA_HI}"), ""), (_any_case(_SILLARAI_WISH, _SILLARAI_WISH_TA), ""),
           (_any_case(_BARE_H, _BARE_H_HI), "")]
_HAVE_NONE = [(_any_case(_NONE), ""), (_any_case(_TROUBLE), ""), (_any_case(_NOT_THERE), ""), (_any_case(_NO), ""), (_any_case(_BIG), ""), (_any_case(_CHUTTA_NAHI, _CHUTTA_NAHI_HI), ""), (_any_case(_NOTE_H, _NOTE_HI), ""),
              (_any_case(_SILLARAI_NONE, _SILLARAI_NONE_TA), ""), (_any_case(_NOTE_TL, _NOTE_TA), "")]
_ONCE_MORE = _any_case(_AGAIN)  # "I need change": only together with one of the others
_WHO = re.compile(r"(?<![a-z'])(?:(i|we|i'll|we'll|i'm|i've|we've|i'd|my (?!delivery|courier)\w+)|you|u|he|she|they|him|them|boy|guy|man|person|courier|agent|partner|driver|rider|someone|somebody|anyone|who|fellow)(?![a-z])", re.I)
_BY_ME = re.compile(r"(?<![a-z])(?:will|shall|already|have|had|got|now|would)(?: \w+)?\s*$", re.I)
_LAST_TIME = (r"last time|that day|(?:pichh?li|pichle|us|iss?) (?:ba+r|din)|पिछली बार|उस दिन|இந்த தடவை?|(?:போன|கடந்த) (?:தடவை?|முறை)|அன்னைக்கு|அன்று|pona (?:thadava\w*|dhadava\w*|murai)|annaik+u")
_GOES_ON = re.compile(rf"^[\s,.;:]*(?:(?:to|toh|so|and|aur|isliye|is liye|then|hence|तो|और|इसलिए|அதனால்?|{_LAST_TIME}|"
                      r"(?:(?:he|she|they|the (?:boy|guy|man)) )?(?:just )?(?:left|went (?:away|back|off)|walked (?:away|off))(?! (?:it|the|my|at|with|to|side)(?![a-z])))"
                      r"(?![a-z\u0900-\u0963\u0B80-\u0BFF])[\s,]*){1,4}", re.I)
_LEADS_TO_IT = re.compile(
    rf"(?<![a-z'])(?:(?:{_LAST_TIME}|"
    r"please|pls|plz|kindly|just|and|but|also|only|or|so|as|because|coz|cuz|cos|since|then|if|whether|that|you|u|can|could|will|would|should|must|shall|do|does|did|is|are|be|make|sure|ensure|the|your|ur|there|"
    r"courier|delivery|rider|boy|guy|man|person|agent|partner|he|she|they|him|them|to|tell|ask|inform|request|said|says|told me|refused|couldn't|have|need|want|i|we|hope|bas|par|lekin|magar|aur|bhai|bhaiya|ji|ki|ke|ko|se|kya|kyunki|kyuki|kyonki|isliye|toh|unko|usko|"
    r"unhe|use|unse|usse|aap|ladke|wale|wala|bolna|bolo|bol|boliye|kehna|kahna|kah|keh|dena|dijiye|batana|bata|main|mujhe|aana|avar|konjam|aana+l|ana),? )+$|"
    rf"(?:(?:{_LAST_TIME}|"
    r"और|बस|पर|लेकिन|कृपया|कि|क्योंकि|इसलिए|तो|डिलीवरी|कूरियर|वाले|को|से|उसे|उनको|उनसे|उससे|लड़के|बोलना|बोलिए|बोलिएगा|बोल|कहना|कहिए|देना|दीजिए|दो|आप|मैं|मुझे|क्या) )+$|"
    rf"(?:(?:{_LAST_TIME}|"
    r"டெலிவரி|பையன்|பையனை|கூரியர்|அவர்|அவரை|தயவுசெய்து|ப்ளீஸ்|ஆனா|ஆனால்|அதனால|கொஞ்சம்|நீங்க|எனக்கு|வர்றப்போ|வரும்போது) )+$", re.I)


def _said_of(before: str, who: str) -> bool:
    """Is it the courier who should do this, or do they speak of themselves?"""
    clause = re.split(r"[.,;:!?।\n]", before)[-1]
    if who == "not me" or who.endswith("please"):
        clause = re.split(r"(?<![a-z])(?:please|pls|plz|kindly|but|so(?! that)" + ("" if who.endswith("please") else "|and|then") + r")(?![a-z])", clause, flags=re.I)[-1]
    known = [*_WHO.finditer(clause)]
    if known:
        return not known[-1][1]
    return who.startswith("not me") and not _BY_ME.search(clause)


def _worth(said: str) -> int:
    if figures := re.search(r"\d[\d,]+", said):
        return int(figures[0].replace(",", ""))
    return next((n for n, words in _WORTH.items() if words.search(said)), 0)


def _in_our_words(pieces: list[str]) -> str:
    """What the courier reads. A number and nothing else comes from the customer."""
    for said in pieces:
        n = _worth(said)
        if n > 9:
            only_back = n not in _WORTH and re.search(rf"\d{_RUPEES}?(?: (?:of|in|as))? (?:{_COIN}|change|{_CHUTTA_HI}|{_SILLARAI_TA})", said, re.I)
            return f"Rs {n} in change" if only_back or re.search(r"\d ?(?:rs|rupees) (?:of |in )?change", said, re.I) and n < 200 else f"change for Rs {n}"
    return "change"


def asks_for_change(text: str) -> tuple[str, str, str]:
    """The message without that wish, what the courier should know ("change for Rs 500", "Rs 101 in change" or "change"), and their own words for it."""
    rest = normalise(text)
    if not _NAMES_IT.search(rest) or _HAVE_IT.search(rest):
        return text, "", ""
    asked, told = [], []
    for patterns, pieces in ((_WISHES, asked), (_HAVE_NONE, told), ([(_ONCE_MORE, "")], asked)):
        if patterns[0][0] is _ONCE_MORE and not (asked or told):
            break
        for pattern, who in patterns:
            at = 0
            while m := pattern.search(rest, at):
                before, at = rest[:m.start()], m.end()
                if who and not _said_of(before, who):
                    continue
                pieces.append(m.group())
                before = before[:-90] + _LEADS_TO_IT.sub("", before[-90:])
                rest, at = f"{before} {_GOES_ON.sub('', rest[m.end():])}", len(before)
    if not (asked or told) or (not asked and _ONLY_TODAY.search(text) and re.search(r"[^\W\d_]", rest)):
        return text, "", ""  # "no change today, come tomorrow": they will have it then
    rest = re.sub(r"^[\s.,;:!?।-]+|[\s,;:-]+$", "", rest)
    return rest, _in_our_words(asked + told), " ".join((Counter(normalise(text).split()) - Counter(rest.split())).elements())
