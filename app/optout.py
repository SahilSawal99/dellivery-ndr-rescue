"""
Does the customer tell us to stop writing to them?

We cannot take an opt-out back: the TMS books nothing after it, and the customer never hears from us again. So there
are three answers: they said it, they may mean it (then we answer "Reply STOP to stop these messages"), or it is about
something else: "stop calling, just deliver it", "don't message, call me".
"""
import re

from .words import ABOUT_DELIVERY, NOT_WORDS, PLAIN, WORDS, rx

# After "Reply STOP to stop these messages": one of these words stops them, if the rest is only polite or about messages.
SAYS_STOP = set("stop band bandh बंद बन्द நிறுத்துங்க நிறுத்துங்கள்".split())
PLAIN_STOP = SAYS_STOP | set("message messages मैसेज மெசேஜ்".split())

STOP_ALONE = re.compile(r"(?:please |pls |just |ok |yaar |bhai )*(?:stop(?: stop)*|unsubscribe(?: me)?|opt out|स्टॉप|ஸ்டாப்)(?: (?:it|this|now|please|pls|all|sir|madam|bhai|bro|yaar|ji|karo|kar do|pan+unga|pan+idunga|da|pa|करो|கரோ|பண்ணுங்க(?:ள்)?|பண்ணிடுங்க))*")
_BAND_KARO = re.compile(r"(?:(?:please|pls|ab|abhi|ye|yeh|sab|bas|कृपया|अब|ये|यह|सब) )*(?:(?:band|bandh) (?:karo|kar do|kijiye|karein|kariye|kro)|(?:बंद|बन्द) (?:करो|करें|कीजिए|कर (?:दो|दीजिए|दें))|நிறுத்துங்க(?:ள்)?)"
                        r"(?: (?:please|pls|ab|abhi|ye|yeh|sab|yaar|bhai|अब|ये|यह|सब))*")
_SHOUTED = re.compile(r"(?:^|[.!?,;:\n।])\s*STOP(?:\s+(?i:please|pls|plz|now|it))?\s*(?=[.!?,;:\n।]|$)")
MESSAGES = rx(r"messag\w*|msgs?|texts?|texting|sms|whatsapp|spam\w*", "मैसेज|मेसेज|संदेश|सन्देश|மெசேஜ்|செய்தி")

# One of these must be a clause of its own, with only the words in AROUND_STOP beside it.
_WRITE = r"(?:ever |please )?(?:message|text|msg|contact|whatsapp|sms|write(?: to)?)"
STOP_PHRASE = rx(
    r"(?:stop|quit|cease) (?:sending|messaging|texting|contacting|spamming|writing|receiving|getting|these|this chat|(?:with )?(?:the |all |your |these )?(?:messages?|msgs?|texts?))|"
    r"stop (?:bothering|disturbing|troubling|annoying) (?:me|us) with (?:the |all |your |these )*(?:messages?|msgs?|texts?)|enough (?:(?:of|with) )?(?:the |all |your |these )*(?:messages?|msgs?|texts?)|"
    r"(?:do not|don'?t) (?:want|wish|like) to be (?:contacted|messaged|texted)|"
    rf"(?<!you )(?<!they )(?<!courier )(?<!boy )(?<!guys )(?<!he )(?<!i )(?:do not|don'?t|never) (?:{_WRITE}|send (?:me |us )?(?:any |more |these |such )*(?:messages?|msgs?|texts?))|"
    r"(?:do not|don'?t) (?:want|wish|need|like) (?:to (?:get|receive) )?(?:any |more |these |your |such )*(?:messages?|msgs?|texts?)|no more (?:messages?|msgs?|texts?)|"
    r"(?:remove|take|delete) (?:me|(?:my|this) (?:mobile |phone |whatsapp )?number)(?: from| off)?|unsubscribe|opt(?: me)? out|"
    r"(?:messages?|msgs?|texts?|sms|contact|whatsapp|sampark) (?:mat|na|band|bandh|nahi) (?:kiya karo|karo|kar do|kro|karna|karein|karen|kariye|kijiye|bhejo|bhejna|bhejein|bhejiye)|(?:messages?|msgs?) (?:mujhe |humko |hame )?nah?i?n? chahiye|(?:mat|na) bhej\w* (?:messages?|msgs?)|"
    r"(?:bhejna|karna) (?:band|bandh) (?:kar(?:o|ein|iye)|kar (?:do|de|dein|dijiye)|kijiye)|(?:band|bandh|stop) (?:karo|kar do|kijiye|kro) (?:(?:ye|yeh|ab|apne|sab|sare|saare|aapke) ){0,3}(?:messages?|msgs?|sms)|"
    r"(?:mera|mere|hamara|humara|ye|yeh|is) (?:\w+ )?number (?:ko )?(?:(?:\w+ ){1,3}se )?(?:hata|nikal|delete|remove|mita)\w*(?: (?:do|dijiye|dena|karo|kar do|kar dijiye|kijiye|de))*|"
    r"(?:messages?|msgs?|sms) (?:\w+ )?(?:(?:anup+|pan+)a+(?:dh?|th)(?:ee?|ii?)ng\w*|(?:anup+a |pan+a )?(?:vendam|venam|venda)|(?:(?:anup+|pan+|pod)\w* )?(?:niru?th?u\w*|stop pan+\w*))|(?:en|enga|indha) number(?: ?ah?)? (?:eduth\w*|neek\w*|(?:delete|remove) pan+\w*)",
    r"(?:मैसेज|संदेश|सन्देश|मेसेज)\S*\s*(?:(?:मत|न|ना)\s*(?:किया (?=कर))?(?:भेज|कर|कीजि)\S*|(?:भेजने|करने) की ज\u093c?रूरत नहीं(?: है)?|(?:बंद|बन्द)(?:\s*(?:कर|कीजिए)\S*)?|(?:मुझे |हमें )?(?:की ज\u093c?रूरत )?नहीं(?: चाहिए| है)?(?! ?(?:आ|मिल|देख|पढ|समझ|पहुँच|पहुंच)))|(?:भेजना|करना)\s*(?:बंद|बन्द)\s*(?:कर|कीजिए)\S*|"
    r"(?:संपर्क|सम्पर्क|कॉन्टैक्ट)\s*(?:मत|न|ना|नहीं)\s*कर\S*|(?:मेरा|मेरे|हमारा|यह|ये) (?:\S+ )?नंबर (?:को )?(?:(?:\S+ ){1,3}से )?(?:हटा|निकाल|डिलीट|मिटा)\S*(?: (?:दो|दें|दीजिए|दीजिये|देना|करो|करें|कीजिए|कर))*|"
    r"(?:செய்தி|மெசேஜ்)\S*\s*(?:எல்லாம் |எல்லாத்தையும் |எனக்கு )?(?:அனுப்பாதீர்கள்|அனுப்ப வேண்டாம்|அனுப்பாதே|அனுப்பாதீங்க|பண்ணாதீங்க|பண்ண வேண்டாம்|வேண்டாம்|வேணாம்|நிறுத்து\S*)|(?:அனுப்பு(?:வத|றத|ற|கிறத)|அனுப்பறத|பண்(?:ற|ணுற|ணுவ)த|போட(?:ற|ுற)த)(?:ை|ையே)? ?(?:நிறுத்து|ஸ்டாப் பண்ணு|விடு(?:ங்க|ங்கள்)|விட்டுடு|விட்ரு)\S*|"
    r"தொடர்பு ?கொள்ள(?:ாதீ\S*| வேண்டாம்)|(?:நம்பர|எண்ண)\S* (?:\S+ ){0,3}(?:எடுத்து|நீக்கு|நீக்கி|அழி|டெலிட்|ரிமூவ்)\S*(?: பண்\S*)?")
AROUND_STOP = set("""
    me us my number this that these those any more again anymore ever now on from off here list whatsapp chat message messages msg msgs text texts sending
    just so but you your i said told already asked want not interested no stop at once immediately to would like wish kindly wish system records record database contacts future every day daily before can could u contact messaging have has been am also people guys phone mobile yaar
    mujhe mujhko mere mera pe par se hame humko aur ab abhi aage se dobara phir fir kabhi koi bhi ye yeh sab aap log kripya na plz bhejna karna band bandh roz aapke aapka aapki apne apni system list ku baar bar baarbaar barbaar
    मुझे मुझको मुझसे मेरे मेरा हमें हमारे नंबर पर अपने अपनी लिस्ट सिस्टम से अब आगे से दोबारा फिर कभी और कोई भी ये सब आप लोग मैसेज मेसेज संदेश भेजना करना इन की बंद दीजिए दें
    आपके आपका आपकी इस इसपर बार व्हाट्सएप व्हाट्सऐप व्हाट्सअप वॉट्सऐप वाट्सएप यार
    enakku enaku ini inime inimel inimey en ah indha endha unga ungaloda ungal thirumba thirumbavum adikadi idhuku idhukku mela dayavu dhayavu senju seidhu seithu
    எனக்கு என் இனி இனிமே இனிமேல் இனிமேலும் இந்த எந்த மெசேஜ் செய்தி ப்ளீஸ் உங்க உங்களோட உங்கள் திரும்ப திரும்பவும் அடிக்கடி நம்பருக்கு நம்பர்க்கு எண்ணுக்கு
    இதுக்கு மேல தயவு தயவுசெஞ்சு செஞ்சு செய்து வாட்ஸ்அப்ல வாட்ஸப்ல
    sms notification notifications update updates reminder reminders so too many much very really constantly unnecessary busy annoyed annoying irritated irritating disturbed disturbing disturbance disturb fed up tired sick getting
    pareshan paresan preshan tang ho gaya gya gayi gyi gaye hu hun hoon raha rahi rahe hai bahut bohot itne itna dimag dimaag kharab kar diya
    परेशान तंग हो गया गई गयी गए हूँ हूं हु रहा रही रहे है बहुत इतने इतना दिमाग खराब ख़राब कर दिया डिस्टर्ब
    vendam venam வேண்டாம் வேணாம் romba tholla thollai thollaiya thondharavu iruku irukku ரொம்ப தொல்லை தொல்லையா தொந்தரவா கடுப்பா எரிச்சலா டிஸ்டர்பா இருக்கு இருக்குது ஆகுது""".split())
# "No thanks. Stop." and "leave it, stop": they are done with us, and not with a wrong address.
LEAVE_IT = set("leave dont thanks nahi nahin nhi rehne do dijiye jaane chhodo chodo bas enough नहीं रहने दो दीजिए छोड़ो बस वापस வேண்டாம் போதும் விடுங்க vendam venam podhum vidunga".split())
# "Don't message me at night" and "leave me alone" may mean less than that. They lead to "Reply STOP to stop these messages".
SOFT_STOP = rx(r"leave me alone|(?<!\w )(?:band|bandh) (?:karo|kar do|kijiye)|(?:do not|don'?t|stop) (?:bother|disturb|trouble)(?:ing)? me|(?:pareshan|paresan|preshan|tang|disturb) (?:mat|na) kar\w*|dimaa?g (?:mat )?kh?ara?b\w*|(?:thol+ai?|thondh?arav\w*|disturb) pan+a+(?:dh?|th)\w+", "^\\s*(?:बंद|बन्द) (?:करो|कर दो|कीजिए)|(?:எனக்கு )?(?:தொந்தரவு|தொல்லை|டிஸ்டர்ப்) (?:செய்ய|பண்ண|குடுக்க|கொடுக்க)|(?:परेशान|तंग|डिस्टर्ब) (?:मत|न|ना) कर|दिमाग (?:मत )?(?:ख़राब|खराब)")
CLAUSE = re.compile(r"[.,;:!?\n।]+|(?<![a-z])(?:and|aur|or|ya)(?![a-z])|और|மற்றும்")

# "Don't message me now, I am driving" (but "stop these messages now" is for good), and "never message me again", which is for good.
_NOW = rx(r"now|busy|abhi|at (?:this|the) (?:time|moment)|ippo\w*|ippa", "अभी|व्यस्त|बिज़ी|बिजी|இப்ப|இப்போ|பிஸி")
_NOT = rx(r"do not|don'?t|mat|na|\w+a+(?:dh?|th)(?:ee?|ii?)ng\w*|vendam|venam", "मत|न(?![\u0900-\u0963])|ना(?![\u0900-\u0963])|ாதீ|வேண்டாம்|வேணாம்")
FOR_GOOD = rx(r"again|any ?more|ever|never|for good|unsubscribe\w*|opt(?: me)? out|remove|delete|number|list|dobara|phir|fir|kabhi|aage se|inime\w*|ini",
              "दोबारा|फिर|कभी|आगे से|नंबर|लिस्ट|இனி|நம்பர|எண்ண")

# "Don't message, call me": not a customer who wants to hear nothing, but one who wants to talk to somebody.
_THEN = re.compile(r"[.,;:!?\n।]+|(?<![a-z])(?:but|just|only|instead|rather|lekin|balki|sirf|bas)(?![a-z])|लेकिन|बल्कि|सिर्फ|ஆனா|மட்டும்")
_CALL = rx(r"(?:please |pls |you can |directly |direct )*(?:call|phone|ring|fone)(?: me| us| kar\w*| pe\w*| pan+u\w*)?|baat kar\w*", "कॉल|फ़ोन|फोन|बात कर|கால்|போன்|ஃபோன்|பேசு")
_NO_CALL = rx(r"not|no|never|stop|mat|na|nah?i\w*|band|without|don'?t|vendam|venam|\w+a+dh?ee?ng\w*|i (?:will|can|shall|did|got)|i'll|main|got|came|aay[ai]", "n't|मत|न(?![\u0900-\u0963])|नहीं|बंद|வேண்டாம்|ாதீ|நிறுத்|आया")


def opts_out(text: str, low: str, insults: re.Pattern) -> str:
    """
    "plain" if they tell us to stop writing, "word" if it is only the word STOP beside something else, "maybe" if they
    may mean that, or nothing. `text` is the message in their own letters, `low` the same in small ones.
    """
    if STOP_ALONE.fullmatch(NOT_WORDS.sub("", low).strip()):
        return "plain"
    maybe, limited = bool(SOFT_STOP.search(low)), False
    if MESSAGES.search(low) and any(_CALL.search(part) and not _NO_CALL.search(part) for part in _THEN.split(low)):
        return ""
    for clause in CLAUSE.split(low):
        if m := STOP_PHRASE.search(clause):
            rest = insults.sub(" ", clause[:m.start()] + " " + clause[m.end():])  # an insult beside it does not make it less clear
            if not set(WORDS.findall(rest.replace("'", ""))) - PLAIN - AROUND_STOP and not (_NOW.search(rest) and _NOT.search(m.group())):
                return "plain"
            limited = True  # "don't message me every hour" may mean: less often
    if re.search(r"[a-z\u0900-\u0D7F]", text) and (_SHOUTED.search(text) or (
            re.search(r"(?<![\w-])STOP(?![\w-])", text) and not set(WORDS.findall(low.replace("'", ""))) - PLAIN - AROUND_STOP - LEAVE_IT - SAYS_STOP)):
        return "word"
    clauses = [clause.strip() for clause in CLAUSE.split(low) if clause.strip()]
    for n, clause in enumerate(clauses):
        if STOP_ALONE.fullmatch(clause) or _BAND_KARO.fullmatch(clause):
            rest = " ".join(clauses[:n] + clauses[n + 1:]).replace("'", "")
            if (MESSAGES.search(rest) and not limited) or not set(WORDS.findall(rest)) - PLAIN - AROUND_STOP - LEAVE_IT:
                return "word"
    return "maybe" if maybe or limited else ""


def without_the_messages(text: str) -> str:
    """"Don't message me before 10. Come on Wednesday": what is left when we take out what they say about the messages."""
    kept, start = "", 0
    for end in [*CLAUSE.finditer(text), None]:
        clause = text[start:end.start() if end else len(text)]
        about = STOP_PHRASE.search(clause.lower()) or SOFT_STOP.search(clause.lower())
        if not about or ABOUT_DELIVERY.search(clause.lower().replace(about.group(), " ", 1)):
            kept += clause + (end.group() if end else "")
        start = end.end() if end else len(text)
    return kept
