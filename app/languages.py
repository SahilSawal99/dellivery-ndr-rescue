"""
Which language do they ask us to write in? "Hindi please", "I can't read English", "தமிழ்ல பேசுங்க".

We answer in the language that the customer writes in. But our first message may reach somebody who cannot read it, and they
ask for theirs in whatever words they have. What they asked for holds until they ask for another one.
"""
import re

from .words import WORDS, rx

OTHER = "other"  # a language that we do not write, or "which languages do you know?"
_ROMAN = rx(r"hinglish|roman hindi|hindi (?:written )?(?:in|with|using) (?:english|roman|latin) (?:letters?|script|alphabets?|words|font)")
NAMES = {
    "hi": rx(r"hindi|hindhi", r"हिंदी|हिन्दी|ஹிந்தி[\u0B80-\u0BFF]*|இந்தி(?!யா(?![\u0B80-\u0BFF]))[\u0B80-\u0BFF]*"),
    "ta": rx(r"(?:tamil|tamizh|thamizh|thamil)(?:la|le|il)?(?! ?nadu)", r"तमिल(?! ?नाडु)|தமிழ(?! ?நாடு)[\u0B80-\u0BFF]*"),
    "en": rx(r"english(?:la|le)?|inglish|englis|ang?re[zj]i+", r"अंग्रे(?:ज\u093c|ज)ी|इंग्लिश|(?:இங்கிலீ|இங்கிலி|இங்லீ|இங்லி|ஆங்கில)[\u0B80-\u0BFF]*"),
    OTHER: rx(r"marathi|kannada(?:dalli)?|telugu(?:lo)?|bengali|bangla|gujarat?i|malayalam|punjabi|urdu|od?riya|odia|assamese|konkani|bhojpuri|maithili|tulu",
              r"मराठी|कन्नड\u093c?|तेलुगु|तेलुगू|बंगाली|बांग्ला|गुजराती|मलयालम|पंजाबी|उर्दू|भोजपुरी|தெலுங்கு[\u0B80-\u0BFF]*|கன்னட[\u0B80-\u0BFF]*|மலையாள[\u0B80-\u0BFF]*|"
              r"[\u0C00-\u0C7F]+|[\u0C80-\u0CFF]+|[\u0D00-\u0D7F]+|[\u0980-\u09FF]+|[\u0A80-\u0AFF]+|[\u0A00-\u0A7F]+"),
}
# "Which languages do you know?", "in my own language", "change the language".
_WHICH = rx(r"(?:which|what|how many)(?: all| other)? languages?|(?:any |some |an)?other languages?|(?:my|our|regional|local|native|mother)(?: own| local| mother)? (?:languages?|tongue)|"
            r"(?:change|switch) (?:the |your )?languages?|(?:kaun ?si|kon ?si|apni|meri|hamari|du?oo?sri) (?:bha+sha|language)|(?:bha+sha|language) (?:change|bad[a]?l\w*)|vera (?:language|mozhi|bashai)",
            r"(?:कौन ?सी|अपनी|मेरी|हमारी|दूसरी|किसी और) (?:भाषा|लैंग्वेज)|भाषा (?:बदल|चेंज)\S*|(?:வேற|வேறு|எந்த|என்ன) (?:மொழி|பாஷை|லாங்குவேஜ்)[\u0B80-\u0BFF]*")
# Beside the name of a language, these words make a request for it, or say that they do not know it.
ASKS = set("""
    can could would will shall should do does did you u ya i im we me us my to in into on only just please pls plz kindly the a an this that it its is are be was were am your
    speak speaking speaks talk talking chat chatting write writing writes written reply replying respond answer message messages messaging msg msgs text texts texting type typing send sending sent
    say saying tell explain translate translated communicate converse conversation continue use using switch change convert give get read reading know knows follow understand understands understood understanding
    language languages lang version also too instead rather better best easier easy comfortable prefer preferred want need like not no dont doesnt cant cannot wont unable able never why stop nothing much
    very well really properly hi hello hey sorry sir madam bro bhai yaar thanks thank ok okay yes here if possible or all know with for as of any from now
    mein mai main mujhe muje mujhko mereko hame hamein hum humko aap aapko tum tumko tumhe kya baat bat baate karo kariye kijiye kijiyega kare karein karte karta karti karna karni kar sakte sakta sakti ho hai hain hu hoon toh hi bhi
    sirf thoda thodi ki ka ke ko ne na se likho likhiye likhe likhein likh likhna likhte bolo boliye bolein bol bolna bolte batao bataiye batana bataye batayiye bhejo bhejiye bheje bhejna samjhao samjha samajh samjh samjhta samajhta samajhti
    samjhti aata aati ata ati aate padh padhna padhni pata nahi nhi nahin nahee dijiye de dena dedo jawab haan ji kyu kyun kyon mat band bhasha zubaan ab
    la le ila pesunga pesungal pesu pesa pesuveengala pesuvingala pesuvengala pesalama pesalaama sollunga solunga sollu anuppunga anupunga ezhudhunga eludhunga ezhuthunga theriyadhu theriyathu theriyaadhu theriyum theriyuma therla
    lo gotta gottu barutta baruttha maatadi mathadi matladandi matladu telusa yeta yete bola jano ariyamo
    theriyala puriyala puriyadhu puriyathu puriyaadhu puriyum puriyuma varadhu varathu enakku enaku unga ungalukku neenga naan mattum dhaan than thaan konjam dhayavu seidhu senju mudiyuma bathil badhil kudunga pannunga podunga vendam venum illa
    में मे मुझे मुझको हमें हमको आप आपको तुम क्या बात बातें करो करें कीजिए कीजिये कीजिएगा करिए करना करनी करते कर सकते सकता सकती हैं हो है हूँ हूं तो ही भी सिर्फ केवल थोड़ा थोड़ी की का के को ने ना न से
    लिखो लिखिए लिखिये लिखें लिख लिखना लिखते बोलो बोलिए बोलिये बोलें बोल बोलना बोलते बताओ बताइए बताइये बताएं बताएँ बताना भेजो भेजिए भेजिये भेजें भेजना समझ समझाओ समझाइए समझता समझती आता आती आते पढ़ पढ़ना पढ़नी पता नहीं मत क्यों
    दो दीजिए दीजिये दें जवाब उत्तर मैसेज संदेश कृपया प्लीज़ प्लीज मैं हम जी हाँ हां भाषा जानता जानती अब बंद
    பேசுங்க பேசுங்கள் பேசு பேச பேசலாமா பேசுவீங்களா பேசுவீர்களா சொல்லுங்க சொல்லுங்கள் சொல்லு சொல்ல அனுப்புங்க அனுப்புங்கள் அனுப்பு அனுப்ப எழுதுங்க எழுதுங்கள் எழுது தெரியாது தெரியலை தெரியல தெரியும் தெரியுமா
    புரியல புரியலை புரியாது புரியவில்லை புரியலங்க புரியும் வராது வரும் எனக்கு உங்களுக்கு நீங்க நான் மட்டும் தான் கொஞ்சம் ப்ளீஸ் தயவுசெய்து தயவு செய்து செஞ்சு தயவுசெஞ்சு மெசேஜ் செய்தி பதில் பண்ணுங்க பண்ணுங்கள் போடுங்க
    கொடுங்க குடுங்க முடியுமா மன்னிக்கவும் சாரி வேண்டாம் வேணும் சார் ஏன் மொழி ல""".split())
_CLAUSE = re.compile(r"[.,;:!?\n।]+|(?<![a-z])(?:and|but|so|because|aur|lekin|isliye)(?![a-z])|और|लेकिन|इसलिए|ஆனா(?:ல்)?|அதனால")
_CAN_YOU_NOT = rx(r"(?:can|won|could|would|do|why don|why can|why do|why can) ?(?:not |n?'?t )(?:you|u)|(?:can|could|will|would|do|why do|why can) (?:you|u) not")  # "can't you write in Hindi?"
_WHY = rx(r"why|kyu|kyun|kyon|yen", "क्यों|ஏன்")
_NO = rx(r"not|no|n'?t|dont|cant|cannot|wont|doesnt|unable|never|stop|nah?i?n?|nhi|nahee|mat|band|theriy?a+(?:dh?|th)u|theriyala|therla|puriya(?:la|dhu|thu|adhu)|vara(?:dh|th)u|vendam",
         "n't|नहीं|मत|बंद|தெரியாது|தெரியல|புரியல|புரியாது|புரியவில்லை|வராது|வேண்டாம்")
_JUST_BEFORE = re.compile(r"(?:not|no|instead of|rather than|than)(?: in| to)? $")
_JUST_AFTER = re.compile(r"(?: (?:me|mein|mai|la|में|में))? (?:nah?i?n?|nhi|mat|not|vendam|नहीं|मत|வேண்டாம்)(?![a-z\u0900-\u0963])")
TAMIL_CITIES = set("chennai madras coimbatore kovai madurai trichy tiruchirappalli salem tirunelveli vellore erode tiruppur thoothukudi thanjavur puducherry pondicherry".split())


def _asked_in(clause: str) -> tuple[set[str], set[str]] | None:
    """The languages that this clause asks for, and the ones that it says no to. None if it is about something else."""
    names = [(m, language) for language, pattern in NAMES.items() for m in pattern.finditer(clause)]
    left = _WHICH.sub(" ", clause)
    for pattern in NAMES.values():
        left = pattern.sub(" ", left)
    if not (names or left != clause) or set(WORDS.findall(left.replace("'", ""))) - ASKS:
        return None
    if not names:
        return {OTHER}, set()
    said = _CAN_YOU_NOT.sub(" ", clause)
    against = bool(_NO.search(said)) != bool(_WHY.search(said))  # "aap Hindi me kyu nahi likhte?" asks for Hindi
    if len({language for _, language in names}) == 1:
        return (set(), {names[0][1]}) if against else ({names[0][1]}, set())
    refused = {language for m, language in names if _JUST_BEFORE.search(clause[:m.start()]) or _JUST_AFTER.match(clause[m.end():])}
    return {language for _, language in sorted(names, key=lambda name: name[0].start()) if language not in refused}, refused


def asked_language(text: str, written: str | None, city: str = "") -> tuple[str, str]:
    """
    The language that they ask for (or OTHER, or nothing), and the message without that. `written` is the language of the
    message itself: "I can't read Hindi" is a request for that one.
    """
    if not any(pattern.search(low := text.lower()) for pattern in (_ROMAN, _WHICH, *NAMES.values())):
        return "", text
    wanted, refused, kept, start = [], set(), "", 0
    if m := _ROMAN.search(low):
        wanted, low, text = ["hinglish"], low[:m.start()] + "hindi" + low[m.end():], text[:m.start()] + "hindi" + text[m.end():]
    found = False
    for end in [*_CLAUSE.finditer(low), None]:
        until = end.start() if end else len(low)
        if (said := _asked_in(low[start:until])) is not None:
            found = True
            wanted += [language for language in NAMES if language in said[0]]
            refused |= said[1]
        else:
            kept += text[start:end.end() if end else len(text)]
        start = end.end() if end else len(text)
    if not found:
        return "", text
    if wanted:
        language = next((known for known in wanted if known != OTHER), OTHER)
        return "hinglish" if language == "hi" and written == "hinglish" else language, kept
    if written and written not in refused:
        return written, kept
    return ("ta" if city.lower() in TAMIL_CITIES and "ta" not in refused else "hi" if "hi" not in refused else "en"), kept
