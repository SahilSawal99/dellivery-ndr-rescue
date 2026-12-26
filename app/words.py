"""Matching words in English, Hinglish, Hindi and Tamil, repairing typing mistakes, and the plain words that several modules need."""
import re
import unicodedata
from difflib import SequenceMatcher


# \b does not work for Hindi and Tamil (vowel signs are not "word" characters),
# so Latin words get explicit boundaries and Indic words match as substrings.
def rx(latin: str = "", indic: str = "") -> re.Pattern:
    parts = [rf"(?<![a-z])(?:{latin})(?![a-z])"] if latin else []
    return re.compile("|".join(parts + ([indic] if indic else [])))


def hindi(words: str) -> str:
    """Not inside another word: "कल" (tomorrow) is in "निकल" (leave), "रात" (night) in "गुजरात"."""
    return rf"(?:(?<![\u0900-\u0963])|(?<=कल)|(?<=आज)|(?<=परसों))(?:{words})(?=को|का|की|के|से|तक|ही|भी|तो|सुबह|शाम|रात|दोपहर|[^\u0900-\u0963]|$)"


# A month in Latin letters, and not just how it begins: "market 5" and "maybe 24" are no dates, nor is "24 may be fine".
MONTH = (r"(?:jan(?:\w{0,3}r[iy])?|feb(?:\w{0,4}r[iy])?|mar(?:ch)?|apr(?:i?l)?|may(?! (?:be|come|not|work|suit|do|i|we|you|he|they|have|need|also|go|take)(?![a-z]))|june?|july?|"
         r"aug(?:u?st)?|sep(?:t|t?\w{0,2}mb?\w?r)?|oct(?:\w{0,3}b?\w?r)?|nov(?:\w{0,2}mb?\w?r)?|dec(?:\w{0,3}mb?\w?r)?)")
INDIC = r"\u0900-\u0963\u0966-\u0D7F"  # letters and vowel signs, without the Hindi full stop (।)
# "2nd", "ground", "dusri", "दूसरी", "மூன்றாவது", and what stands behind it in "2nd floor"
NTH = (r"(?:\d{1,2} ?(?:st|nd|rd|th)|ground|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|top|last|"
        r"pehl[aei]|pahl[aei]|dusr[aei]|doosr[aei]|teesr[aei]|tisr[aei]|chau?t+h[aei]|paa?nchv?[aei]n?|\d{1,2} ?(?:v?i|va|ve|ven|vin|vaa?n|a?avadh?u|vadh?u|vathu)|"
        r"mudhal|muthal|irandavadh?u|rendavadh?u|moonavadh?u|moondravadh?u|naalavadh?u|anjavadh?u|"
        r"ग्राउंड|ग्राउण्ड|पहल[ाीे]|दूसर[ाीे]|तीसर[ाीे]|चौथ[ाीे]|(?:पाँ|पां)चव[ाीे][ँं]?|छठ[ाीे]|\d{1,2} ?(?:वीं|वी|वें|वे|वां|वाँ|वा)|"
        r"முதல்|முதலாவது|முதலாம்|இரண்டாவது|இரண்டாம்|ரெண்டாவது|மூன்றாவது|மூன்றாம்|மூணாவது|நான்காவது|நான்காம்|நாலாவது|ஐந்தாவது|அஞ்சாவது|தரை|கீழ்|மேல்|\d{1,2} ?(?:வது|ஆவது|ஆம்|ம்))")
FLOORS = r"floor|flr|manzil|manjil|manzeel|maala|mala|maadi|madi|फ्लोर|फ़्लोर|मंज़?िल|मंजिल|माला|மாடி|தளம்|தள|ஃப்ளோர்|பிளோர்"
WORDS = re.compile(rf"[\w{INDIC}]+")
NOT_WORDS = re.compile(rf"[^\w\s{INDIC}]")
# At the confirm step only a clear yes counts: every word must be on this list, or repeat the day and time.
# Anything else ("yes, I won't be home", "haan ruko") may change the decision, so the agent asks again.
PLAIN = set("""
    y h yes yess yesss yeah yep yup yea ok okay okey k kk correct right sure confirm confirmed confirming done fine absolutely definitely of course
    great go ahead perfect please pls plz kindly do good alright cool nice works work for me suits got that thats this is it its i im am we all set looks sounds
    the and thanks thank you thx ty so much very bro brother bhai bhaiya bhaiyya sir madam mam maam dear anna
    one everything percent 100 hundred exactly super
    haan haa han ha hanji haanji yahi yehi ye yeh sab ji sahi ekdum ekdam bilkool theek thik bilkul pakka accha acha hai hain hu hun hoon kar karo kardo kariye kijiye dijiye ko chalega chalegi rahega
    dhanyavaad dhanyawad shukriya aama aamam aamaam seri sari nandri dhaan
    pannunga pannidunga panniduga idhu idhuthaan idhudhaan ellam ellaam
    हाँ हां हा यही सब एकदम सोलह आने बेशक जी सही ठीक ओके बिल्कुल बिलकुल पक्का अच्छा है हैं हूँ हूं धन्यवाद शुक्रिया कृपया कर दो दें दीजिए करो कीजिए कन्फर्म भाई भैया सर मैडम यह ये मैं को चलेगा रहेगा
    ஆம் ஆமா ஆமாம் ஆமாங்க சரி சரிங்க சரிதான் கரெக்ட் கரெக்டு ஓகே ஓகேங்க நன்றி நல்லது சரியானது கண்டிப்பாக உறுதி தயவுசெய்து அண்ணா சார் மேடம் இது தான் இதுதான் எல்லாம் எல்லாமே பண்ணிடுங்க பண்ணுங்க பண்ணிடலாம் செய்யுங்க""".split())
HELLO = set("bye hmm hi hello hey helo hii namaste namaskar vanakkam good morning afternoon evening नमस्ते नमस्कार हेलो हैलो வணக்கம் ஹலோ".split())
ABOUT_DELIVERY = rx(r"deliver\w*|come|send|bring|bh[ei]j\w*|p[ao]h[aou]?n?ch\w*|aa+o?|aana|lao|laana|parcel|order|package|available|free|home|ghar|"
                     r"chahiye|rakh\w*|vaanga|anuppunga|re-?attempt|try|keep|hold|back|travell?ing", "भेज|आ जा|आइए|आना|डिलीवर|पार्सल|ऑर्डर|घर|(?<![\u0B80-\u0BFF])வா|அனுப்ப|டெலிவரி|பார்சல்|வீட்ட")
FINE = re.compile(r"(?:(?<![a-z])(?:ok|okay|fine|alright|all right|good|cool|possible|chaleg[ai]|theek|thik|sahi|(?:theek|thik|sahi) (?:hai|rahega)|okva|okaya?|sariya|paravala\w*)|ठीक(?: है| रहेगा)?|चलेगा|ஓகே\S*|சரி\S*|பரவாயில்ல\S*)(?: (?:na|naa|kya|with you|for you|ना|न|क्या))?\s*\?")
# "Can I confirm tomorrow?" is not about a delivery tomorrow.
SAYS_LATER = rx("(?:let|know|tell|inform|call|message|text|ping|reply|update|confirm|decide|think|get back|check|bata|bolunga|bolungi|solr|sollu)\\w*", "बता|सोच|சொல்")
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


# -- words that were typed in a hurry ----------------------------------------------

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


# Hindi typed in a hurry, without its dots: "नही" (no), "हा" (yes). But "हा हा हा" is a laugh.
_DOTS = {"नही": "नहीं", "नहि": "नहीं", "नहीँ": "नहीं", "नहिं": "नहीं", "मै": "मैं", "मे": "में", "हा": "हां"}
_WITHOUT_DOTS = re.compile(r"(?<![\u0900-\u0963])(?:नही|नहि|नहीँ|नहिं|मै|मे|हा(?! ?हा)(?<!हा हा)(?<!हाहा))(?![\u0900-\u0963])")


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFC", text).replace("’", "'").replace("\u200b", "").replace("\ufeff", "")
    text = _WITHOUT_DOTS.sub(lambda m: _DOTS[m.group()], text)
    # Some rules look back over spaces, so a thousand of them in a row would keep the server busy for seconds.
    text = re.sub(r"\s*\n\s*", "\n", re.sub(r"[^\S\n]+", " ", text))
    # And nearly every rule begins again at each digit. No house, phone or order number has more than 20 of them.
    text = re.sub(r"(\d{20})\d+", r"\1", text)
    # Hindi and Tamil digits to 0-9.
    return "".join(str(unicodedata.digit(c)) if c.isdigit() and not c.isascii() and unicodedata.digit(c, -1) >= 0 else c
                   for c in text).strip()
