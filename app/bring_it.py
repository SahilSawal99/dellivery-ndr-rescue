"""
"Deliver it", "mera parcel bhej do", "டெலிவரி பண்ணுங்க": they want it, and do not say when. So we ask for the day.

"Tomorrow, or cancel it" is a wish too. The return is only what happens if we cannot come, and we can.
"""
import re

from .agreed import ALSO_PLAIN, WITH_DELIVERY, besides_yes
from .when import find_day, find_slot
from .words import HELLO, WORDS, rx

_IT = r"(?:it|this|that|me|us|over|(?:the|my|our|this) (?:\w+ )?(?:parcel|order|package|packet|delivery|item|product|stuff|thing|courier))"
BRING = rx(
    rf"(?:re ?-?)?(?:deliver(?:y|ing)?|send(?:ing)?|attempt(?:ing)?|dispatch|ship)|bring|come|try(?:ing)?|(?:give|hand|get|drop)(?: {_IT})+(?: (?:here|home|delivered|off))?|"
    r"bh(?:ej|ij)(?:o|na|do|dena|iye|iyega|ye|ein|en|dijiye|wa|wao|wana|waiye)?(?: (?:do|dena|dijiye|dijiyega|dein|den))?|"
    r"(?:le ?(?:ke |kar )?)?(?:aao|aaiye|aaiyega|aana|aajao|aajana|aajaiye|aa (?:jao|jana|jaiye|jaiyega|jaye))|la(?:o|ao|ana|aao|iye|iyega|do|a? (?:do|dena|dijiye|dijiyega))|"
    r"de(?: (?:do|dena|dijiye|dijiyega|jao|jana|jaiye|jaye|dein)|do|dena|jao)|p[ao]h[aou]?n?cha+ (?:do|dena|dijiye)|"
    r"(?:kondu ?)?(?:vandh?u ?|vanthu ?)?(?:va+nga|vandhudunga|vandhurunga)|anup+(?:unga|idunga|irunga|uga)|anup+i (?:vidunga|vainga|vaiyunga)|k[uo]d(?:unga|uthudunga|uthurunga|uthidunga)|tha+nga|tharunga",
    r"(?<![\u0900-\u0963])(?:भेज(?:ो|ना|िए|िये|िएगा|ें|वा|वाओ)?(?: (?:दो|देना|दीजिए|दीजिये|दें))?|(?:ले ?(?:कर |के )?)?(?:आ(?:ओ|इए|इये|ना|इएगा)|आ (?:जाओ|जाइए|जाना|जाइये))|ला(?:ओ|ना|इए|इये| दो| दीजिए| देना)|"
    r"दे (?:दो|दीजिए|दीजिये|देना|जाओ|जाइए|जाना|दें)|पहु(?:ँ|ं)?चा (?:दो|दीजिए|देना)|डिल[ीि]व(?:र|री))(?![\u0900-\u0963])|"
    r"(?<![\u0B80-\u0BFF])(?:(?:கொண்டு ?)?(?:வந்து ?)?(?:வாங்க|வாருங்கள்|வந்துடுங்க|வந்திடுங்க|வந்துருங்க)|அனுப்பு(?:ங்க|ங்கள்)|அனுப்பி(?:டுங்க|ருங்க|விடுங்க| ?(?:வைங்க|விடுங்க|விடுங்கள்))|(?:குடு|கொடு)(?:ங்க|ங்கள்|த்துடுங்க|த்திடுங்க|த்துருங்க|த்து விடுங்க)|"
    r"தாங்க|தாருங்கள்|டெலிவ(?:ரி|ர்))(?:ப்பா|ம்மா|ளேன்)?(?![\u0B80-\u0BFF])")
# "Can you send it again?", "phir se bhej sakte ho kya": the same wish, as a question.
CAN_YOU = rx(
    r"(?:(?:can|could|will|would|can't|won't) (?:you|u|he|they|someone|somebody|anyone|it|(?:the|your|my) \w+)|(?:is it |it is |is this )?possible(?: for (?:you|him|them))? to|(?:are|will) you (?:be )?able to)"
    r"(?: (?:please|pls|plz|kindly|just|also|be|get|have|try to|try and|again|still|me|it|to))* (?:re ?-?)?(?:deliver(?:ed)?|send|sent|bring|brought|come|attempt(?:ed)?|try|give|dispatch(?:ed)?)|"
    r"(?:bhej|bhijwa|la|le ?aa|aa|de|p[ao]h[aou]?n?cha|deliver(?:y)?(?: (?:kar|de|ho|karwa))?)(?: (?:kar|ke))? (?:sakt[aei]|sakog[ei]|sakenge|sakeg[ai]|paog[ei]|pa+yenge|payeg[ai]|dog[ei]|denge|deng|jaog[ei]|ja+yenge)(?: (?:ho|hai|hain|h|hu))?|"
    r"(?:bhejo|la+o|a+o|bheje+n|la+ye*n|a+ye*n)g[ei]|"
    r"(?:anup+a|(?:kondu ?)?vara|k[uo]duk+a|thara|delivery (?:pan+a|seiya|thara)) ?mudiyu(?:m|ma|ngala)|(?:anup+u|(?:kondu ?)?varu|tharu|pan+u|seiyu)v(?:ee|i)ngala|k[uo]dup+(?:ee|i)ngala",
    r"(?<![\u0900-\u0963])(?:(?:भेज|भिजवा|ला|ले ?आ|आ|दे|पहु(?:ँ|ं)?चा|डिल[ीि]व(?:र|री)(?: (?:कर|दे|हो|करवा))?)(?: कर)? (?:सकते|सकता|सकती|सकोगे|सकेंगे|सकेगा|सकेगी|पाओगे|पाए(?:ँ|ं)गे|दोगे|देंगे|जाओगे|जाए(?:ँ|ं)गे)(?: (?:हो|हैं|है))?|"
    r"(?:भेजो|लाओ|आओ|भेजें|लाए(?:ँ|ं)|आए(?:ँ|ं))गे)(?![\u0900-\u0963])|"
    r"(?<![\u0B80-\u0BFF])(?:(?:அனுப்ப|(?:கொண்டு ?)?வர|குடுக்க|கொடுக்க|தர|டெலிவரி (?:பண்ண|செய்ய|தர)) ?முடியு(?:மா|ங்களா|ம்)|(?:அனுப்பு|(?:கொண்டு ?)?வரு|தரு|பண்ணு)வீங்களா|(?:குடு|கொடு)ப்பீங்களா)(?![\u0B80-\u0BFF])")
PARCEL = rx("parcels?|orders?|packages?|packets?|courier|delivery|saa?maa?n|shipment|items?|products?", "(?:पार्सल|ऑर्डर|आर्डर|सामान|डिलीवरी|பார்சல|ஆர்டர|பொருள|டெலிவரி)[\u0900-\u0963\u0B80-\u0BFF]*")
SOON = rx("soon|fast|quick(?:ly)?|urgent(?:ly)?|(?:at the )?earliest|as early as possible|early as possible|jald|jld|jldi|fatafat|s[ie]+k+i+ra+ma?|s[ie]+kram|udane(?:ye)?|vegama?|viraiva?",
          "जल्द|फटाफट|शीघ्र|अर्जेंट|சீக்கிரம|உடனடியா|வேகமா|விரைவ")
_BESIDE = ALSO_PLAIN | WITH_DELIVERY | HELLO | set("""
    again once more another over out here for of me us u ur then now still please possible try trying want wants need waiting
    phir fir phirse firse se dobara dubara dobaara ek baar bar aur ab toh to wapas vapas mera mere apna hamara karwa karva karwao do dena na
    marubadiyum marupadiyum marubadi marupadi thirumba thirumbavum innoru thadava thadavai murai en ennoda enoda
    फिर से दोबारा दुबारा एक बार और अब तो वापस मेरा मेरे हमारा करवा करवाओ ना
    மறுபடியும் மறுபடி திரும்ப திரும்பவும் இன்னொரு தடவை முறை என் என்னோட எனக்கு எங்களுக்கு""".split())


# "Come on time" has its own answer: we cannot promise an exact time.
ON_TIME = rx("(?:on|in) time|(?:time|samay|waqt) (?:pe|par|pr|se|ku|kku)", "(?:समय|टाइम|वक़?्त) (?:पर|पे|से)|(?:நேரத்து|டைமு)க்கு")
_MAY_ASK = {"?", "kya", "क्या", "ho", "hai", "hain", "possible", "na", "ना"}
_MINE = set("my our the this that mera meri mere hamara humara ye yeh en ennoda enoda ? kya मेरा मेरी मेरे हमारा यह ये என் என்னோட இது क्या".split())
# "I can come and get it", "we will send it": who comes here is not our courier.
THEMSELVES = rx(r"(?:i|we)(?: ?(?:'ll|'d|can|could|will|would|shall|should|may|might|must|have to|need to|want to|am going to|gonna|also|just|only))+ (?:come|get|bring|send|drop|try|deliver|give|hand)|"
                r"(?:can|could|may|shall|should) (?:i|we) (?:come|get|bring|send|drop|give|hand)|let (?:me|us) (?:come|get|bring|send|try|drop)")


def asks_to_bring(low: str) -> bool:
    """Do they say that we should bring it, and nothing that we do not know? "Send it back" and "don't come" are not that."""
    rest = CAN_YOU.sub(" ", low)
    may_ask = _MAY_ASK if rest != low else set()
    if (rest == low and not BRING.search(low)) or THEMSELVES.search(low) or ON_TIME.search(low) or "return" in besides_yes(low):
        return False
    return not besides_yes(PARCEL.sub(" ", SOON.sub(" ", BRING.sub(" ", rest)))) - _BESIDE - may_ask


def only_names_it(low: str) -> bool:
    """"My order", "mera parcel?": they ask what this is about."""
    return bool(PARCEL.search(low)) and set(WORDS.findall(PARCEL.sub(" ", low))) <= HELLO | _MINE


# -- "tomorrow, or cancel it" ----------------------------------------------------------------------

# The return is only what happens if we cannot do what they ask, and we can: so it is a wish for tomorrow.
_I = (r"(?>(?:i|we|you|u|just|simply|please|pls|plz|kindly|then|i'll|ill|we'll|will|would|shall|can|may|have|having|to|want|going|gonna|be|am|is|it|the|my|this|that|your|better|straight|directly|again|"
      r"mera|mere|mujhe|muje|main|mai|hum|hume|order|parcel|delivery|ko|phir|fir|toh|ise|isko|use|yeh|ye|seedha|aap|ab|bhai|enakk?u|idh?a|ah|a|sir|"
      r"मेरा|मुझे|मैं|हम|हमें|ऑर्डर|आर्डर|पार्सल|डिलीवरी|को|फिर|तो|इसे|इसको|ये|यह|आप|अब|सीधा|எனக்கு|இதை|இத|ஆர்டரை|ஆர்டர|ஆர்டர்|பார்சலை|பார்சல்|டெலிவரிய|டெலிவரியை|டெலிவரி)(?![a-z\u0900-\u0963\u0B80-\u0BFF]) )*")
_CANCEL = (r"(?:canc[ae]?l\w*|cancle\w*|kancel\w*|return\w*|refuse|reject|(?:take|send|give) (?:(?:it|this|that|(?:the|my|your) \w+) )?back|forget|leave it|never ?mind|don'?t (?:even )?(?:bother|bring|come|send|deliver)|"
           r"(?:do not|don'?t|dont|won'?t|wont|will not) (?:want|need|take|accept)|"
           r"wapas|vapas|wapis|re?a?he?ne? (?:do|dena|dijiye|dein)|mat (?:la|a|bhej|dena|do)\w*|(?:nah?i?n?|nhi) (?:cha+h?iye|chahie|lunga|lungi|lena|lenge)|v[ae]n+d?a+m?|thiru?p+i|"
           r"कैंसि?ल|कैन्सल|रद्द|वापस|रिटर्न|रहने (?:दो|दें|दीजिए|देना)|मत (?:ला|आ|भेज)|नहीं (?:चाहिए|लूँग|लूंग|लेना|लेंगे)|கேன்சல்|கான்சல்|ரத்து|ரிட்டர்ன்|திருப்பி|திரும்ப|வே(?:ண்டா|ணா)ம்|விட்டுடு|விட்ரு)[^.,!?;।\n]*")
_ELSE = (r"(?:or(?: else)?|(?<!one )(?<!body )(?<!thing )(?<!where )(?<!what )(?<!who )else|otherwise|(?:and )?if (?:not|you (?:can'?t|cannot|can not)|it(?:'s| is) not possible)|warna|varna|wrna|(?:nah?i?n?|nhi) toh?|ya(?: (?:phir|fir|toh?))?|illa(?:n?na|in+a|a?t+i|at+a)|il+en+a|"
         r"वरना|वर्ना|नहीं तो|नही तो|या(?: (?:फिर|तो))?|இல்ல(?:ன்னா|னா|ாட்டி|ாட்டா|ாவிட்டால்)|இல்லை(?:ன்னா|னா|யென்றால்|யெனில்)|இல்லேன்னா|அல்லது)")
OR_CANCEL = re.compile(rf"[\s,.;:!।-]+{_ELSE},? {_I}{_CANCEL}", re.I)
EITHER = re.compile(r"(?<![a-z])(?:either|ya toh?)(?![a-z])|या तो(?![\u0900-\u0963])", re.I)
_BRING_IT = re.compile(
    r"(?<![a-z])(?:deliver\w*|bring\w*|com(?:e|es|ing)|send|reach\w*|arriv\w*|drop|get (?:it|here|this)|give|here|address|la+(?:o|na|iye|do|dena|ye|yein)|le (?:aa?o|aana|aaiye)|aa+(?:o|na|iye|ye|ya|yi)|bh?ej\w*|de (?:do|dena|dijiye)|dedo|do|dijiye|"
    r"pah?u?n?ch\w*|pata|va+nga|kond\w*|k[uo]du\w*|anup+u\w*)(?![a-z])|ला(?:ओ|ना|इए|इये|कर|एं|एँ| द)|आ(?:ओ|ना|इए|इये|कर)|भेज|दे (?:दो|देना|दीजिए)|(?<![\u0900-\u0963])दो(?![\u0900-\u0963])|पहुँच|पहुंच|डिलीवर|पता|வாங்க|கொண்டு|குடு|கொடு|அனுப்பு|டெலிவரி", re.I)
_MONEY = rx("discount|refund|cash ?back|offer|paise|paisa|price|free|link|bill|invoice", "छूट|डिस्काउंट|पैसे|पैसा|मुफ़?्त|लिंक|தள்ளுபடி|பணம்|இலவச|லிங்க்")  # "give me a discount, or cancel it"
# "If you can't come tomorrow, cancel it", "kal nahi aaye to cancel kar do": what stands in the condition is the wish.
IF_NOT = re.compile(
    rf"(?<![a-z])(?:(?:so|and|but|please|pls) )?if (?:(?:you|u|it|they|he|this|that|(?:the|my|your) [a-z]+)(?: guys| people| all)? )?(?:can ?n[o']?t|do ?n[o']?t|does ?n[o']?t|wo ?n[o']?t|is ?n[o']?t|are ?n[o']?t|can't|don't|doesn't|won't|isn't|aren't|(?:can|do|does|will|is|are|am) not|not|"
    rf"never|fails? to|unable to)(?: (?:be|able|to|get|make))* (?P<wish>[^.,!?;\n]{{1,60}}?),? (?:then )?{_I}{_CANCEL}|"
    rf"(?:(?<![a-z])(?:agar|agr|if) )?(?P<kab>(?:[^\s.,!?;]+ ){{0,5}}?)(?:nah?i?n?|nhi) (?:aa?\w*|la\w*|le aa\w*|de\w*|di\w*|bh?ej\w*|pah?u?n?ch\w*|mil\w*|ho|hota|hoga|hua|hui|deliver\w*)(?: (?:kar|kr|ho|sak\w*|pa\w*|ga?ya|gay[ei]|rahe|raha|h|hai|hain|diya|kiya))* (?:toh?|tab)(?![a-z]),? {_I}{_CANCEL}|"
    rf"(?:(?:अगर|यदि) )?(?P<कब>(?:[^\s.,!?;।]+ ){{0,5}}?)(?:नहीं|नही|न) (?:आ|ला|ले आ|दे|दि|भेज|पहुँच|पहुंच|मिल|हो|हु|डिलीवर)[\u0900-\u0963]*(?: (?:कर|हो|सक|पा|गय|रह|है|दिय|किय)[\u0900-\u0963]*)* तो(?![\u0900-\u0963]),? {_I}{_CANCEL}|"
    rf"(?P<eppo>(?:[^\s.,!?;]+ ){{0,4}}?)(?:kondu ?)?(?:vara|k[uo]duk+a|kidaik+a|anup+a|deliver(?:y)? (?:pan+a|aaga))(?: ?mudiya)?(?:la(?:i|a)?n*a|len+a|a?t+i|dh?un+a|thun+a),? {_I}{_CANCEL}|"
    rf"(?P<எப்போ>(?:[^\s.,!?;]+ ){{0,4}}?)(?:கொண்டு ?)?(?:வர|குடுக்க|கொடுக்க|கிடைக்க|அனுப்ப|டெலிவரி (?:பண்ண|ஆக))(?: ?முடிய)?(?:ல(?:ன்னா|னா)|லை(?:ன்னா|னா|யென்றால்)|லேன்னா|ாட்டி|ாட்டா|ாதுன்னா|ாவிட்டால்|வில்லை ?(?:ன்னா|என்றால்|யென்றால்)|லை ?என்றால்),? {_I}{_CANCEL}", re.I)
_COME = {"wish": "come", "kab": "aana", "कब": "आना", "eppo": "vaanga", "எப்போ": "வாங்க"}


def _is_a_wish(text: str) -> bool:
    low = text.lower()
    return bool(find_day(low) or find_slot(low) or _BRING_IT.search(low)) and not (re.search(_CANCEL, low) or _MONEY.search(low))


def without_or_else(text: str) -> str:
    """"Tomorrow, or cancel it": the wish alone. "Cancel it or send it back" has none, and stays."""
    if m := IF_NOT.search(text):
        name = next(name for name in _COME if m[name] is not None)
        if _is_a_wish(m[name]):
            return f"{text[:m.start()]} {m[name]} {'' if _BRING_IT.search(m[name]) else _COME[name]} {text[m.end():]}"
    if (m := OR_CANCEL.search(text)) and _is_a_wish(re.split(r"[.,;:!?।\n]", text[:m.start()])[-1]):
        return EITHER.sub(" ", text[:m.start()]) + text[m.end():]
    return text
