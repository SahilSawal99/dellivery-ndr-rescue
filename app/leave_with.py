"""
What the courier should do: "leave it with the guard", "padosi ko de dena", "கேட்ல வெச்சுடுங்க", or "call me before you come".

We can write that into the booking as a note for the courier, and cannot promise it. `leave_with()` and `about_a_call()` take the
wish out of the message, so that the day and the time in it are read as always. `leave_with()` tells three things apart that use
the same words: the wish, "don't give it to the guard", and "you gave it to the guard", which a person has to look at.
"""
import re

from .words import rx

NOBODY_ELSE, IS_THERE = "nobody else", "already there"
_T, _T_END, _H_END = r"[\u0B80-\u0BFF]*", r"(?![\u0B80-\u0BFF])", r"(?![\u0900-\u0963])"
DOOR = "at the door"

# Where it should go, as the note says it: in Latin letters (English, Hinglish, Tamil), in Hindi, in Tamil.
_SPOTS = {
    "with the guard": (
        r"(?:security|guard|watch ?m[ae]n|gate ?keeper|door ?man|concierge|care ?taker|ch[ao]u?kida+r)(?:'s)?"
        r"(?: (?:guards?|man|men|guy|person|people|staff|uncle|bhaiya|bhai|ji|sahab|anna|wale?|wala|wali|desk|cabin|room|office|post|gate))*",
        r"(?:सिक[्]?[यो]*[ोू]?रिटी|सुरक्षा ?कर्मी|सुरक्षा गार्ड|गार्ड|गॉर्ड|वॉचमैन|वाचमैन|वॉचमेन|वाचमेन|चौकीदार)(?: (?:वाले|वाली|भैया|जी|साहब|अंकल|गार्ड|रूम|ऑफिस|केबिन))*",
        rf"செக்[யி]?ூ?ரி(?:ட்டி|டி){_T}|வாட்ச் ?ம[ேெ]?ன்{_T}|காவலாளி{_T}|காவலர்{_T}|கார்டு?(?= ?கிட்ட)"),
    "with a neighbour": (
        r"neighbou?rs?(?:'?s)?(?: (?:house|place|flat|home|door|aunty|uncle))?|next ?door(?: (?:neighbou?rs?|aunty|uncle|people|flat|house|shop))?|"
        r"(?:opposite|adjacent) (?:flat|house|door|neighbou?r)|(?:flat|house|shop|people|family) (?:opposite|next door|downstairs|upstairs|below)|"
        r"pad?dosi\w*|padosan|pados|(?:bagal|baju|saa?mne|side)(?: ke)? (?:wale?|wali|wala|ghar|flat)(?: (?:ghar|flat|uncle|aunty|bhaiya|ji))?|"
        r"pak+a(?:th|tt)h?u? ?v[ie]+[td](?:la|ula|ukku|uku|u)?|edh?ir ?v[ie]+[td](?:la|ula|ukku|uku|u)?",
        r"पड़ोस[िीन]?(?:यों|यो)?|पडोस[िीन]?(?:यों|यो)?|पड़ौसी|(?:बगल|सामने|बाजू)(?: के)? ?(?:वाल[ेी]|घर|फ्लैट)(?: (?:घर|फ्लैट|अंकल|आंटी|भैया))?",
        rf"(?:பக்கத்து|எதிர்|அடுத்த) ?வீ[டட்]{_T}"),
    "at the reception": (
        r"reception(?:ist)?(?: (?:desk|counter|area|wale?))?|front desk|lobby|(?:society|building|maintenance)(?: k[ea])? office|mail ?room|parcel (?:room|counter)|office boy",
        r"रिसेप्शन(?:िस्ट)?|सोसा[इय]टी(?: के)? ऑफिस", rf"ரிச[ெ]?ப்ஷன்{_T}"),
    "at the gate": (r"(?:(?:main|front|back|building|society) )?gate", "(?:मेन |मुख्य )?गेट", rf"(?:மெயின் )?கேட்(?:டுல|டில|ல|டுக்கு)?{_T_END}"),
    DOOR: (r"(?:(?:main|front|back) )?door(?: ?step| ?mat)?|porch|entrance|balcony|shoe ?rack|letter ?box|mail ?box|locker|darwaa?[zj][ae]|vaa?sal",
           "दरवाज़े|दरवाजे|बालकनी", f"வாசல்{_T}|வாசலில்|கதவு{_T}"),
}
_LATIN, _HINDI, _TAMIL = (f"(?:{'|'.join(words[n] for words in _SPOTS.values())})" for n in range(3))
_PERSON, _PERSON_HI, _PERSON_TA = (f"(?:{'|'.join(words[n] for name, words in _SPOTS.items() if name not in ('at the gate', DOOR))})" for n in range(3))
_WHERE = {name: rx(latin + r"(?:kit+[ae]|la|ku)?", f"{hindi}|{tamil}") for name, (latin, hindi, tamil) in _SPOTS.items()}
SOMEBODY = rx(f"{_PERSON}(?:kit+[ae]|la|ku)?", f"{_PERSON_HI}|{_PERSON_TA}")  # a person too, but not the one from our desk

_THING = r"(?:parcel|order|package|packet|courier|product|item|box|delivery|stuff|saa?ma+n)"
_IT = rf"(?: (?:it|this|that|them|(?:the|my|this|our) (?:\w+ )?{_THING}))"
_CASH = r"(?: (?:the |my )?(?:cash|money|amount|payment))"
_THE = r"(?: (?:the|my|our|a|any|some|one of (?:the|my)|your|their))?(?: (?:main|building|society|apartment|colony|other|nearest|next))?"
_GIVE = r"(?:leav(?:e|ing)|drop(?:ping)?|keep(?:ing)?|put(?:ting)?|plac(?:e|ing)|giv(?:e|ing)|hand(?:ing)?|deliver(?:ing)?|submit|deposit|pass(?:ing)?|hand ?over)"
_GAVE = r"(?:left|gave|given|handed|dropped|kept|delivered|submitted|put|placed)"
_MAY = r"(?:should|could|would|might|can|may|must|to|will|please|pls|plz|kindly|just|get|if)(?:n'?t)?(?:'ve| have)?(?: (?:you|he|they|it|the \w+))?(?:'ve| have)?(?: be| been| get)?"
_BESIDE = r"((?: (?!(?:me|call|ring|buzz|bell|message|missed|phone|number|address|name|and|or|but|if|when|while|from|not)(?![a-z]))\w+){0,5}?)"
_FLAT = r"(?: (?:in|of|from|at)(?: the)? (?:(?:flat|house|door|room|unit|no\.?|number) ?(?:no\.? ?)?\d{1,4}[a-z]?|\d{3,4}[a-z]?)(?![\w:]))?(?: (?:downstairs|upstairs|below|instead|for me|in my absence))*"
_AT = r" (?:with|to|at|by|near|in|inside|outside|on)"
_TAKE = r"(?:take|collect|receive|accept|keep|hold|pick|get|sign)(?: (?:it|up|them|that|(?:the|my) \w+|for (?:it|me|us)|on my behalf))*"

_HO = r"(?: (?:ko(?: hi| bhi)?|ke?(?: hi)? (?:paa?s|pass|ghar|flat|yaha+n?|ha+th)(?: (?:pe|par|me|mein|hi|ko))?|pe|par|me|mein|mai)(?![a-z]))"
_NAHI = r"(?:mat|nah?i?n?|nhi|na)"
_KEEPS = rf"((?: (?!(?:{_NAHI}|bol|bata|keh|kah|bola|phone|call|ring|bula|puch|pooch|aur|ya|lekin|magar|kyu?n?ki|gaa?li\w*|dhamki|dhakka)(?![a-z]))\w+){{0,5}}?)"
_DENA = (r"(?:de|dedo|dede|dena|dedena|dijiye|dijiyega|dijiega|dedijiye|do|dein|den|rakh|rakhna|rakho|rakhiye|rakhwa|rakhwana|chh?o[dr]h?|chh?o[dr]h?na|chh?o[dr]h?o|chh?o[dr]iye|"
         r"thama|pakda|saup|saunp|submit|drop|deliver|hand ?over|jama)(?: (?:kar|ke|kr|do|de|dena|dijiye|dijiyega|dijiega|dein|den|jaana|jana|jao|jaiye|sakte|sakta|denge|dunga|dungi|"
         r"karo|karna|karke|karwa|diya (?:karo|jaye|jaaye|kariye)|hai|hain|ho|kya|na))*(?![a-z]| rah[aei](?![a-z]))")
_HO_HI = r" ?(?:को(?: ही| भी)?|के (?:पास|घर|यहाँ|यहां|हाथ)(?: (?:पर|में|ही))?|पर|पे|में)" + _H_END
_NAHI_HI = "(?:मत|नहीं|न|ना)"
_KEEPS_HI = rf"((?: (?!(?:{_NAHI_HI}|बोल|बता|कह|फोन|फ़ोन|कॉल|बुला|पूछ|और|या|लेकिन|मगर|क्योंकि|गाली|गालियाँ|गालियां|धमकी|धक्का){_H_END})[^\s.,;:!?।]+){{0,5}}?)"
_DENA_HI = ("(?:दे|रख|रखवा|छोड़|थमा|पकड़ा|सौंप|जमा|डिलीवर|ड्रॉप|दो|दें|दीजिए|दीजिये|देना|रखना|रखो|रखें|रखिए|छोड़ना|छोड़ो|छोड़ें|छोड़िए)"
            "(?> ?(?:दीजियेगा|दीजिएगा|दीजिये|दीजिए|देंगे|दूँगा|दूंगा|दूँगी|दूंगी|करके|देना|जाना|जाएँ|जाएं|जाइए|सकते|सकता|करना|क्या|दें|जाओ|करो|हैं|कर|के|दो|दे|है|हो|ना))*" + _H_END + "(?! रह[ाेी])")
_KITTA = r"(?: ?(?:kit+a\w*|kit+e|kita|ta|la|ku|kku|idam))"
_KUDU = (r"(?:k[ou]du(?!k+a)\w*|vai+\w*|vechu\w*|vachu\w*|vachi\w*|vittu\w*|vidu\w*|pottu\w*|thandhu\w*|thaa?nga|(?:drop|hand ?over|deliver) pan+\w*)"
         r"(?: (?:pan+[ui]\w*|vidu\w*|ponga|poidunga|mudiyuma|sollunga))?(?![a-z])")
_KUDU_TA = rf"(?:குடு(?!க்கா|க்க )|கொடு(?!க்கா|க்க )|வை(?!க்க)|வச்சு|வெச்சு|வைத்து|விட்டு|போட்டு|தந்து|தாங்க){_T}(?: (?:விடு|போங்க|போயிடுங்க|முடியுமா|சொல்லுங்க){_T})?"


def _patterns(*each: str) -> list[re.Pattern]:
    return [re.compile(one, re.I) for one in each]


# The parcel is with them already, they say.
_THERE = _patterns(
    rf"(?<![a-z])(?:{_MAY} )?{_GAVE}(?:{_IT}|{_CASH})?(?: (?:over|off|down))?(?: \w+){{0,2}}?{_AT}{_THE} {_PERSON}(?![a-z])",
    rf"(?<![a-z])(?<!is )(?<!if )(?:it|this|that|{_THING})(?:'s| is| was| has been| must be)(?: (?:already|now|lying|kept|there|still|currently|left|sitting))* (?:with|at){_THE} {_PERSON}(?![a-z]| ?\?)",
    rf"(?<![a-z]){_PERSON}{_HO}(?: (?!{_NAHI}(?![a-z])|bol|bata|pais|cash)\w+){{0,3}}? (?:(?:de|rakh|chh?o[dr]h?) (?:diya|di|diye|ga?ya|ga?ye|ke ga?y[ae])|rakha|chh?o[dr]a|pad[ai]|hai|h|mila)(?! (?:karo|jaye|jaaye|kariye|kya))(?: (?:hai|h|tha|thi))?(?![a-z])",
    rf"{_PERSON_HI}{_HO_HI}(?: (?!{_NAHI_HI}{_H_END}|बोल|बता|कह|पैस|कैश)[^\s.,;:!?।]+){{0,3}}? (?:(?:दे|रख|छोड़) ?(?:दिया|दी|दिए|गया|गए|कर गय[ाे])|रखा|छोड़ा|पड़ा|है|मिला){_H_END}(?! (?:करो|जाए|कीजिए|क्या))",
    rf"{_PERSON_TA}(?: ?கிட்ட{_T})?(?: [^\s.,;:!?]+){{0,2}}? (?:(?:குடு|கொடு)(?:த்துட்டா|த்துவிட்டா|த்துட்டு ?போ[யன]|த்தா|த்திருக்கா){_T}|இருக்கு{_T}|இருக்கிறது)",
    rf"(?<![a-z]){_PERSON}{_KITTA}(?: \w+){{0,2}}? (?:k[ou]duthu?(?:vi)?t+a+\w*|k[ou]dutha+nga|k[ou]duthut+u po[yin]\w+|iruk+u\w*)(?![a-z])")
_PAYS_THERE = rx("cash|money|amount|payment|paisa|paise|kaasu|panam", "पैस|कैश|நகद|பணம்|காசு")
# "Don't give it to the guard", "the guard won't take it".
_NOT_THERE = _patterns(
    rf"(?<![a-z])(?:do not|don'?t|never|not|no need to|rather than|instead of|without)(?: (?:just|ever|please|have to|need to|want (?:you |him |it )?to(?: be)?))* (?:{_GIVE}|{_GAVE})(?:{_IT})?(?: (?:over|off|down))?{_BESIDE}{_AT}{_THE} {_LATIN}(?![a-z]){_FLAT}",
    rf"(?<![a-z])(?:the |my |our )?{_PERSON} (?:wo ?n'?t|will not|ca ?n'?t|cannot|does ?n'?t|does not|do ?n'?t|do not|is not allowed to|refuses to|never)(?: \w+)?? {_TAKE}(?![a-z])",
    rf"(?<![a-z]){_LATIN}{_HO}{_KEEPS} (?:{_NAHI} {_DENA}|{_DENA} (?:mat|nah?i?n?)(?![a-z]))", rf"(?<![a-z])(?:mat|na) {_DENA}(?: \w+){{0,2}}? {_LATIN}{_HO}",
    rf"(?<![a-z]){_PERSON}(?: \w+){{0,2}}? (?:nah?i?n?|nhi) (?:le|rakh|receive)\w*(?: (?:kar|le)\w*)?(?: (?:hai|hain))?(?![a-z])",
    rf"{_HINDI}{_HO_HI}{_KEEPS_HI} (?:{_NAHI_HI} {_DENA_HI}|{_DENA_HI} (?:मत|नहीं){_H_END})", rf"{_PERSON_HI}(?: [^\s.,;:!?।]+){{0,2}}? नहीं (?:ले|रख|रिसीव)[\u0900-\u0963]*(?: (?:है|हैं|कर[\u0900-\u0963]*))*",
    rf"{_TAMIL}(?: ?கிட்ட{_T})?(?: [^\s.,;:!?]+){{0,3}}? (?:குடுக்க|கொடுக்க|வைக்க|விட)(?:ாதீ|ாதி| ?வேண்டாம்| ?வேணாம்|க் ?கூடாது| ?கூடாது){_T}",
    rf"(?<![a-z]){_LATIN}{_KITTA}(?: \w+){{0,3}}? (?:k[ou]duk+a|v[ae]i?k+a|vida)(?:a?[dt]h?[ei]+\w*| ?(?:vendam|venam|koodadhu|kudadhu))(?![a-z])")
_WISHES = _patterns(
    rf"(?<![a-z])(?:{_GIVE}|{_MAY} {_GAVE})(?:{_IT}|{_CASH})?(?: (?:over|off|down|there))?{_BESIDE}{_AT}{_THE} {_LATIN}(?![a-z]){_FLAT}(?: of(?![a-z]))?",
    rf"(?<![a-z]){_GAVE}{_CASH}{_BESIDE}{_AT}{_THE} {_PERSON}(?![a-z])",
    rf"(?<![a-z])(?:give|hand|pass){_THE} {_PERSON}(?:{_IT}| (?:the )?{_THING})(?![a-z])",
    rf"(?<![a-z])(?:leave|drop|keep|put|place|deliver|give)(?:{_IT})?{_BESIDE} (?:next ?door|outside(?: (?:the |my |our )?(?:door|gate|flat|house|home|apartment|room))?)(?![a-z])",
    rf"(?<![a-z])(?:the |my |our |a )?{_PERSON}(?:'ll| (?:will|can|could|would|shall|should|may|is (?:there|going|available) to|always|usually))(?: (?:also|always|surely|definitely|easily|be able to|be there to))*"
    rf" (?:{_TAKE}|be (?:there|available|around|at home|home))(?![a-z])",
    rf"(?<![a-z])(?:can|could|will|would|may|shall){_THE} {_PERSON}(?: (?:please|also|just))* {_TAKE}(?![a-z])",
    rf"(?<![a-z])(?:let|ask|asked|tell|told|have|get|request|requested){_THE} {_PERSON}(?: (?:to|will|can|please))* {_TAKE}(?![a-z])",
    rf"(?<![a-z])(?:with|at|to){_THE} {_PERSON} (?:is|would be|will be|works|also)(?: (?:also|totally|absolutely))?(?: (?:fine|ok|okay|good|enough|possible))?(?![a-z])",
    rf"(?:'ll|(?<![a-z])(?:will|can|could|shall|going to|gonna|let me))(?: (?:just|then|come and|later|have to))* (?:collect|pick|take|get|receive|grab|fetch)(?: (?:it|up|this|that|later|then|(?:the|my) \w+))* from{_THE} {_PERSON}(?![a-z]){_FLAT}",
    rf"(?<![a-z]){_PERSON}([^.!?\n]{{0,60}}?)(?<![a-z])(?:give|leave|hand|drop)(?:{_IT})?(?: over| off)?(?: (?:to|with))? (?:him|her|them)(?![a-z])",
    rf"(?<![a-z])(?:(?:neeche|niche|building|society) (?:ke |wale |ka |me |mein )?)?{_LATIN}{_HO}{_KEEPS} {_DENA}", rf"(?<![a-z]){_DENA}(?: (?:please|pls|bhai|bhaiya|ji|aap|parcel|usko|ise|isko|order|saamaa?n))* {_LATIN}{_HO}",
    rf"(?<![a-z]){_PERSON}((?: \w+){{0,4}}?) (?:(?:le|rakh|receive kar|collect kar|pick kar|sign kar|utha) ?(?:lega|lenge|legi|sakt[aei]|let[aei])|lega|lenge|legi|rakhega|rakhenge|rahega|rahenge|honge|hoga|hogi)(?![a-z])",
    rf"(?<![a-z]){_PERSON}(?: ke? paa?s)? se((?: \w+){{0,3}}?) (?:le|collect kar|utha|pick kar|receive kar) ?(?:lu?ngai?|lungi|lenge|loong[ai]|lu|loo|sakt[aei]|unga|ungi)(?![a-z])",
    rf"(?<![a-z]){_PERSON}([^.!?\n]{{0,60}}?)(?<![a-z])(?:us|un|is|in)(?:ko|he|hi ko| ?ke paa?s) {_DENA}",
    r"(?<![a-z])(?:(?:ghar|gate|flat|darwaa?[zj][ae]) ke )?baa?har(?: hi)?((?: \w+){0,3}?) (?:rakh|chh?o[dr]h?)(?:na|o|iye|wa)?(?: (?:kar|do|dena|dijiye|dein|jaana|jana|jao|jaiye|sakte|hai|ho|kya|na))*(?![a-z])",
    rf"(?:(?:घर|गेट|फ्लैट|दरवाज़े|दरवाजे) के )?बाहर(?: ही)?((?: [^\s.,;:!?।]+){{0,3}}?) (?:रख|छोड़)(?:ना|ो|ें|िए)?(?: (?:दो|दें|देना|दीजिए|कर|जाना|जाओ|जाइए|सकते|हैं|हो|क्या))*{_H_END}",
    r"(?<![a-z])ve+li?y[ae](?:ye|la)?((?: \w+){0,3}?) (?:v[ae]i?ch\w*|vai+\w*|vit+u\w*|pot+u\w*)(?: (?:ponga|poidunga|vidu\w*))?(?![a-z])",
    rf"வெளி(?:யே|ய|யில|யிலேயே){_T_END}((?: [^\s.,;:!?]+){{0,3}}?) (?:வச்சு|வெச்சு|வச்சி|வெச்சி|வை|விட்டு|போட்டு){_T}(?: (?:போங்க|போயிடுங்க){_T})?",
    rf"(?:(?:नीचे|बिल्डिंग|सोसाइटी|सोसायटी) (?:के |वाले |का |में )?)?{_HINDI}{_HO_HI}{_KEEPS_HI} {_DENA_HI}", rf"{_DENA_HI}(?: (?:प्लीज़|प्लीज|भाई|भैया|जी|आप|पार्सल|उसे|इसे|ऑर्डर))* {_HINDI}{_HO_HI}",
    rf"{_PERSON_HI}((?: [^\s.,;:!?।]+){{0,4}}?) (?:(?:ले|रख|रिसीव कर|कलेक्ट कर) ?(?:लेगा|लेंगे|लेगी|सकता|सकते|सकती|लेता|लेते)|लेगा|लेंगे|लेगी|रखेगा|रखेंगे|रहेगा|रहेंगे|होगा|होंगे){_H_END}",
    rf"{_PERSON_HI}(?: के पास)? से((?: [^\s.,;:!?।]+){{0,3}}?) (?:ले|कलेक्ट कर|उठा) ?(?:लूँगा|लूंगा|लूँगी|लूंगी|लेंगे|लूँ|लूं){_H_END}", rf"{_PERSON_HI}([^.!?।\n]{{0,60}}?) (?:उस|उन|इस)(?:को|े| ?के पास) {_DENA_HI}",
    rf"பக்கத்துல(?: யார்கிட்டயாவது)? {_KUDU_TA}", rf"(?<![a-z])pakkathula(?: yaar\w*)? {_KUDU}",  # "nearby" alone is where a landmark is
    rf"{_TAMIL}(?: ?கிட்ட{_T})?((?: [^\s.,;:!?]+){{0,4}}?) {_KUDU_TA}", rf"{_KUDU_TA} {_TAMIL}(?: ?கிட்ட{_T})?",
    rf"{_PERSON_TA}((?: [^\s.,;:!?]+){{0,3}}?) (?:வாங்கி(?:ப்பா|க்குவா|க்கிடுவா|டுவா|ருவா|க்கொள்வா)|வாங்குவா|எடுத்து(?:ப்பா|க்குவா|க்கொள்வா)|வ[ெ]?ச்சு(?:ப்பா|க்குவா|ருப்பா)|இருப்பா){_T}",
    rf"{_PERSON_TA}(?: ?கிட்ட{_T})?((?: [^\s.,;:!?]+){{0,2}}?) (?:வாங்கி|எடுத்து)(?:க்கிறேன்|க்குறேன்|க்கறேன்|க்கிறோம்|ப்பேன்|க்குவேன்|க்கொள்கிறேன்)",
    rf"(?<![a-z]){_LATIN}{_KITTA}((?: \w+){{0,4}}?) {_KUDU}", rf"(?<![a-z]){_KUDU} {_LATIN}{_KITTA}(?![a-z])",
    rf"(?<![a-z]){_PERSON}(?:{_KITTA})?((?: \w+){{0,3}}?) (?:vaangi(?:pa+nga|kuva\w*|duva\w*|kiren|kuren|kiraen)|vaanguva\w*|eduthu(?:pa\w*|kuva\w*|kiren|kuren)|v[ae]chu(?:pa\w*|kuva\w*|irupa\w*)|irup+a+nga)(?![a-z])")
_LEFT_ALONE = re.compile(r"leav|left|drop|ke?pt?|keep|put|plac|rakh|chh?o[dr]|v[ae]i?ch|vai|vit+u|pot+u|रख|छोड़|வ[ெ]?ச்சு|வ[ெ]?ச்சி|வை|விட்டு|போட்டு", re.I)
_OUTSIDE = re.compile(r"(?<![a-z])(?:outside|baa?har|ve+li?y|pakkathula)|बाहर|வெளி|பக்கத்துல", re.I)


def _where(text: str) -> str:
    return next((name for name, words in _WHERE.items() if words.search(text.lower())), "")


def leave_with(text: str) -> tuple[str, str]:
    """
    The message without that wish, and where the parcel should go: "with the guard", "at the gate" ... `NOBODY_ELSE` if they do
    not want that, or say that it is not possible. `IS_THERE`, and the message as it was, if they say that the parcel is there.
    """
    if not (any(words.search(text.lower()) for words in _WHERE.values()) or _OUTSIDE.search(text)):
        return text, ""
    found = ""
    for pattern in _NOT_THERE:
        text, n = pattern.subn(_beside, text)
        found = NOBODY_ELSE if n else found
    if any(not (re.match(_MAY, m.group(), re.I) or _PAYS_THERE.search(m.group().lower())) for pattern in _THERE for m in pattern.finditer(text)):
        return text, IS_THERE
    for pattern in _WISHES:
        for m in reversed([*pattern.finditer(text)]):
            where = _where(m.group()) or ("with a neighbour" if re.match("pak|பக்", m.group(), re.I) else DOOR)
            if where == DOOR and not _LEFT_ALONE.search(m.group()):
                continue  # "deliver it to my door" is what every delivery does
            found = where if found in ("", NOBODY_ELSE) else found
            text = text[:m.start()] + _beside(m) + text[m.end():]
    return text, found


def _beside(m: re.Match) -> str:
    """What they wrote in the middle of it: "guard ko KAL SHAAM de dena"."""
    return f" {' '.join(filter(None, m.groups()))} "


# -- a call before they come ---------------------------------------------------------

CALL_FIRST, NO_CALL = "call before coming", "no call needed"


def _any_case(latin: str, indic: str) -> re.Pattern:
    return re.compile(rx(latin, indic).pattern, re.I)


_CALL = r"(?:calls?|rings?|(?<!my )(?<!the )(?<!your )(?<!a )phones?|buzz|messages?|msg|texts?|informs?|let (?:me|us) know|give (?:me |us )?a (?:call|ring|missed call|buzz))"
# "Aane se pehle call nahi kiya" is what happened, and "karna mat bhoolna" is a wish.
_FON = r"(?:call|phone|fon|ring|msg|message|inform)(?!(?: \w+)?? (?:nah?i?n?|nhi|mat(?! bh?ool))(?![a-z]))"
_FON_HI, _FON_TA = r"(?:फ़ोन|फोन|कॉल|मैसेज|सूचित|बता)(?!(?: [^\s.,;:!?।]+)?? (?:नहीं|नही|मत(?! भूल)))", "(?:போன்|ஃபோன்|கால்|மெசேஜ்|தகவல்)"
_KARNA = r"(?: (?:kar|karke|kr|krke|do|dena|lena|lijiye|lijiyega|dijiye|dijiyega|karna|karo|kijiye|kijiyega|kariye|kariyega|de|bata|ek baar|mujhe|hame|please|pls|zaroor|bas))*(?: na)?"
_KARNA_HI = "(?: (?:करके|करना|करें|करो|कर|कीजिएगा|कीजिए|लेना|लीजिएगा|लीजिए|देना|दें|दीजिएगा|दीजिए|दो|ज़रूर|जरूर|एक बार|मुझे|हमें))*"
_PANNU = r"(?: ?(?:pan+u?[dn]?(?:un|i)?(?:dun)?ga|sollunga|adinga|pan+avum))"
_COMES = r"(?:com(?:e|es|ing)|reach\w*|arriv\w*|near(?:by)?|close|here|there|at the gate|on (?:the|your|his) way|leav\w*|start\w*|deliver\w*|get(?:s|ting)?)(?> (?:by|here|there|home|close|near ?by|near|out|to deliver)(?![a-z]))*"
_AANE = "(?:aane|ane|pahu?n?chne|nikalne|delivery)(?: (?:se|ke|k))? (?:\\d+ min(?:ute)? )?(?:pehle|pehele|phle|pahle|time|waqt|samay)"
_JAB_AAO = r"jab (?:bhi )?(?:aap |tum )?(?:aa?o|aaye|aaye[ni]|aayein|aaoge|aaye?nge|niklo|nikle|nikloge|pahu?n?cho|pahu?n?che|paas ho|aa jao|aa rahe ho?)(?: (?:to|toh|tab))?"
_AAKE = r"(?:(?:gate|neeche|niche|ghar|building|society|darwaz\w*) (?:(?:pe|par|ke paa?s|ke neeche) )?)?(?:aake|aakar|aa ke|aa kar|pahu?n?ch ?(?:ke|kar))"
_JAB_AAO_HI = "जब (?:भी )?(?:आप |तुम )?(?:आओ|आएँ|आएं|आओगे|आएँगे|आएंगे|निकलो|निकलें|पहुँचो|पहुंचो|पहुँचें|पहुंचें)(?: (?:तो|तब))?"
_AAKE_HI = "(?:(?:गेट|नीचे|घर|बिल्डिंग|सोसाइटी) (?:(?:पर|पे|के पास) )?)?(?:आकर|आके|पहुँचकर|पहुंचकर|पहुँच कर|पहुंच कर)"
_AANE_HI = r"(?:आने|पहुँचने|पहुंचने|डिलीवरी|निकलने) (?:से|के) (?:\d+ (?:मिनट|मिनिट) )?(?:पहले|समय|टाइम|वक़्त|वक्त)"
_VARUM_TA = "(?:வ(?:ரும்|ர்ற|ர்றதுக்கு|ருவதற்கு|ர)|டெலிவரி(?:க்கு)?) ?(?:போது|முன்னாடி|முன்னால|முன்பு|முன்|அப்போ)?"
_VARUM = "(?:varum|vara|varra|varrathuku|varradhuku|varadhuku|varathuku|varuvadhuku|delivery(?: ?k?ku)?)(?: ?(?:podhu|pothu|bodhu|bothu|munnadi|munadi|munnala|mun|apo|appo))?"
_SOON = r"(?:some|a few|few|five|ten|fifteen|twenty|thirty|half an|an|1|2|5|10|15|20|30)(?: (?:min(?:ute)?s?|hours?|time))?"
# "And please make sure the delivery boy can": what leads up to the wish, and says nothing without it.
_LEADS_TO_IT = re.compile(r"(?<![a-z])(?:(?:please|pls|kindly|just|and|but|also|only|or|you|can|could|will|would|should|must|make|sure|that|the|your|courier|delivery|boy|guy|man|person|"
                          r"he|they|him|them|to|tell|ask|have|bas|par|lekin|aur|bhai|ji) )+$|(?:(?:और|बस|पर|लेकिन|कृपया) )+$", re.I)
_NAMES_A_CALL = re.compile("call|phone|fon|ring|msg|message|inform|buzz|text|let (?:me|us) know|sollu|bata|फ़ोन|फोन|कॉल|मैसेज|सूचित|बता|போன்|ஃபோன்|கால்|மெசேஜ்|தகவல்|சொல்லு|கூப்பிடு|அழை", re.I)
_CALLS_FIRST = _any_case(
    rf"{_CALL}(?: (?:me|us|on (?:this|my|the same) (?:number|phone)|on \+?\d[\d -]{{6,13}}\d|once|first|up))*"
    rf"(?: (?:{_SOON} )?(?:before|when|once|while|as soon as) (?:(?:you|he|they|the \w+)(?:'?re| are| have|'?ve| is|'?s)? )?(?:the |your |my )?{_COMES}| {_SOON} ?(?:before|earlier|ahead|prior|in advance)(?: (?:you come|coming|that|reaching|delivery))?)|"
    r"(?:first (?:call|phone|ring)(?: me| us)?|(?:call|phone|ring)(?: me| us)? first) (?:and )?(?:then|before) (?:come|coming|you come|deliver\w*)|"
    rf"(?:(?:{_AANE}|{_JAB_AAO}|{_AAKE}){_KARNA} (?:{_FON}|bata(?:na|iye|o)?(?![a-z])){_KARNA}|{_FON}{_KARNA} {_AANE}|{_FON} kar ?ke (?:hi )?(?:aana|aaiye|aaiyega|aao)|pehle (?:ek baar |mujhe )?{_FON} (?:kar|karke|karna|kr)(?: (?:lena|dena|do|lo|lijiye|dijiye|lijiyega|dijiyega))*(?: (?:phir|fir|tab) (?:aana|aao|aaiye))?)|"
    rf"(?:das|dus|paanch|panch|pandrah|bees|aadha|\d+)(?: (?:min(?:ute)?s?|ghant[ae]))? (?:pehle|pehele|pahle)(?: (?:se|ek baar|mujhe|hame))* (?:{_FON}|bata){_KARNA}|"
    rf"{_VARUM}(?: (?:oru|enaku|enakku|konjam|please|oru vaati|oru thadava))* (?:call|phone|msg|message){_PANNU}|(?:call|phone) pan+i+t+u? ?(?:vaanga|vanga|varavum)|"
    rf"(?:pathu|patthu|anju|\d+) nimi(?:sham|dam|shathuku|dathuku) (?:munnadi|munadi|mun) (?:call|phone|sollu\w*){_PANNU}?",
    rf"(?:(?:{_AANE_HI}|{_JAB_AAO_HI}|{_AAKE_HI}){_KARNA_HI} {_FON_HI}{_KARNA_HI}|{_FON_HI}{_KARNA_HI} {_AANE_HI}|(?:फ़ोन|फोन|कॉल) कर ?के (?:ही )?(?:आना|आइए|आइएगा)|पहले (?:एक बार |मुझे )?(?:फ़ोन|फोन|कॉल) (?:कर|करना|करें)(?: (?:लेना|देना|दें|दीजिए|लीजिए|लीजिएगा|दीजिएगा))*)|"
    rf"(?:दस|पाँच|पांच|पंद्रह|बीस|आधा|\d+)(?: (?:मिनट|मिनिट|घंटा|घंटे))? पहले(?: (?:से|एक बार|मुझे|हमें))* {_FON_HI}{_KARNA_HI}|"
    rf"{_VARUM_TA}(?: (?:ஒரு|எனக்கு|ஒருமுறை|தயவுசெய்து|கொஞ்சம்))* {_FON_TA}(?: (?:பண்ணுங்க|பண்ணுங்கள்|பண்ணவும்|பண்ணிடுங்க|செய்யுங்கள்|அடிங்க|சொல்லுங்க|பண்ணிட்டு வாங்க))+|{_VARUM_TA}(?: (?:ஒரு தடவை|எனக்கு|என்னை))* (?:கூப்பிடு|அழை)(?:ங்க|ங்கள்|யுங்கள்)|{_FON_TA} பண்ணிட்டு வாங்க|"
    rf"(?:பத்து|அஞ்சு|ஐந்து|பதினைந்து|\d+) ?(?:நிமிஷம்|நிமிடம்|நிமிஷத்துக்கு|நிமிடத்துக்கு|நிமிடங்கள்) ?(?:முன்னாடி|முன்னால|முன்பு|முன்)(?: (?:போன்|கால்|பண்ணுங்க|பண்ணுங்கள்|சொல்லுங்க))+")
_NEEDS_NO_CALL = _any_case(
    r"(?:and |but |also |there is |theres |there's )*(?:no need|not necessary) (?:to|of|for)(?: an?| any)? (?:call(?:ing)?|ring(?:ing)?|phon(?:e|ing))(?: me| us)?(?: (?:before|when|while) (?:you )?(?:com\w*|deliver\w*|arriv\w*|reach\w*))?|"
    r"(?:and |but |you )*(?:need not|need ?n'?t|(?:do ?n'?t|do not) (?:need|have) to) (?:call|ring|phone)(?: me| us)?(?: (?:before|when|while) (?:you )?(?:com\w*|deliver\w*|arriv\w*|reach\w*))?|"
    r"(?:please )?(?:do ?n'?t|do not) (?:call|ring|phone)(?: me| us)?(?=[ ,.]+(?:and |but |you can )*(?:just|directly|simply|straight) (?:come|deliver|bring))|"
    r"(?:call|phone|fon)(?: (?:karne|krne|karna))?(?: ki)?(?: koi)? (?:zaroorat|zarurat|jarurat|jaroorat) (?:nah?i?n?|nhi)(?: (?:hai|h))?|bina (?:call|phone) (?:kiye|kare)(?= (?:hi |see?dh[ae] |direct )?(?:aana|aao|aa ?ja(?:na|o|iye|iyega)|aaiye|aaiyega|de dena|deliver))|"
    r"(?:call|phone|fon) mat kar(?:na|o|iye|iyega)?(?=[ ,.]+(?:see?dh[ae]|sidh[ae]|direct|bas))|(?:call|phone)(?: pan+a+)? ?th?ev+ai? ?(?:y?ill?a[i]?)",
    "(?:कॉल|फ़ोन|फोन)(?: करने)?(?: की)?(?: कोई)? (?:ज़रूरत|जरूरत) नहीं(?: है)?|बिना (?:कॉल|फ़ोन|फोन) (?:किए|किये)(?= (?:ही |सीधे |सीधा )?(?:आना|आओ|आ ?जा(?:ना|ओ|इए|इएगा)|आइए|दे देना|डिलीवर))|(?:कॉल|फ़ोन|फोन) मत (?:करना|कीजिए|करो|कीजिएगा)(?=[ ,.]+(?:सीधे|सीधा|बस|डायरेक्ट))|"
    f"(?:கால்|போன்|ஃபோன்)(?: ?பண்ண| ?செய்ய)?(?:வே)? ?தேவை ?(?:யில்லை|யில்ல|இல்லை|இல்ல){_T}")
_DO_NOT_FORGET = re.compile(r"(?:do not|do ?n'?t|never) forget", re.I)
_DID_NOT = _any_case(r"(?:i|we)(?:'ll| will| can)(?= $)|not|never|nobody|no one|none|without|why|even|nah?i?n?|nhi|bina|koi|kyu?n?|kis+i|\w+n'?t|ill?a|yaarum|yarum", "नहीं|बिना|कोई|किसी|क्यों|இல்ல|யாரும்")


def about_a_call(text: str) -> tuple[str, str]:
    """The message without "call me before you come" (`CALL_FIRST`) or "no need to call" (`NO_CALL`). "Nobody called before coming" is neither."""
    if not _NAMES_A_CALL.search(text):
        return text, ""
    for wish, pattern in ((NO_CALL, _NEEDS_NO_CALL), (CALL_FIRST, _CALLS_FIRST)):
        for m in pattern.finditer(text):
            before = text[:m.start()]
            if wish == NO_CALL or not _DID_NOT.search(_DO_NOT_FORGET.sub(" ", re.split(r"[.,;!?।\n]", before)[-1])):
                return f"{before[:-80]}{_LEADS_TO_IT.sub('', before[-80:])} {text[m.end():]}", wish
    return text, ""
