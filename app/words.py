"""Matching words in English, Hinglish, Hindi and Tamil, and the plain words that understand.py and when.py both need."""
import re


# \b does not work for Hindi and Tamil (vowel signs are not "word" characters),
# so Latin words get explicit boundaries and Indic words match as substrings.
def rx(latin: str = "", indic: str = "") -> re.Pattern:
    parts = [rf"(?<![a-z])(?:{latin})(?![a-z])"] if latin else []
    return re.compile("|".join(parts + ([indic] if indic else [])))


def hindi(words: str) -> str:
    """Not inside another word: "कल" (tomorrow) is in "निकल" (leave), "रात" (night) in "गुजरात"."""
    return rf"(?:(?<![\u0900-\u0963])|(?<=कल)|(?<=आज)|(?<=परसों))(?:{words})(?=को|का|की|के|से|तक|ही|भी|तो|सुबह|शाम|रात|दोपहर|[^\u0900-\u0963]|$)"


INDIC = r"\u0900-\u0963\u0966-\u0D7F"  # letters and vowel signs, without the Hindi full stop (।)
WORDS = re.compile(rf"[\w{INDIC}]+")
NOT_WORDS = re.compile(rf"[^\w\s{INDIC}]")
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
ABOUT_DELIVERY = rx(r"deliver\w*|come|send|bring|bh[ei]j\w*|p[ao]h[aou]?n?ch\w*|aa+o?|aana|lao|laana|parcel|order|package|available|free|home|ghar|"
                     r"chahiye|rakh\w*|vaanga|anuppunga|re-?attempt|try|keep|hold|back|travell?ing", "भेज|आ जा|आइए|आना|डिलीवर|पार्सल|ऑर्डर|घर|(?<![\u0B80-\u0BFF])வா|அனுப்ப|டெலிவரி|பார்சல்|வீட்ட")
FINE = re.compile(r"(?:(?<![a-z])(?:ok|okay|fine|alright|all right|good|cool|possible|chaleg[ai]|theek|thik|sahi|(?:theek|thik|sahi) (?:hai|rahega)|okva|okaya?|sariya|paravala\w*)|ठीक(?: है| रहेगा)?|चलेगा|ஓகே\S*|சரி\S*|பரவாயில்ல\S*)(?: (?:na|naa|kya|with you|for you|ना|न|क्या))?\s*\?")
# "Can I confirm tomorrow?" is not about a delivery tomorrow.
SAYS_LATER = rx("(?:let|know|tell|inform|call|message|text|ping|reply|update|confirm|decide|think|get back|check|bata|bolunga|bolungi|solr|sollu)\\w*", "बता|सोच|சொல்")
