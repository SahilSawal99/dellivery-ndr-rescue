"""
"Please send a landmark near your home": what people answer to that. A place, "there is none", or something else.

What we take here goes to the courier, so "landmark: ok" or "landmark nahi" is worse than none at all. Whoever has no landmark
is not asked for ever: we go on without one.
"""
import re

from .agreed import ALSO_PLAIN, INSISTS, PLAIN_ADDRESS, WITH_ADDRESS, WITH_DELIVERY
from .words import ASKING, HELLO, PLAIN, WORDS, rx

NONE = "not given"  # the TMS wants some text here
LANDMARK_WORD = re.compile("landmark|लैंडमार्क|लैण्डमार्क|லேண்ட்மார்க்|லாண்ட்மார்க்|அடையாள", re.I)

_NO = set("""
    no nope not non none nothing nowhere nil na nill without isnt arent aint dont doesnt cant cannot
    nahi nahin nhi nai nahee nah illa illai illainga illenga ille illeenga onnumilla theriyala theriyalai theriyadhu theriyathu theriyadu kidaiyadhu kidaiyathu
    नहीं नही नहि ना न இல்ல இல்லை இல்லைங்க இல்லீங்க இல்லங்க தெரியல தெரியலை தெரியாது தெரியவில்லை கிடையாது ஒண்ணுமில்ல ஒன்றுமில்லை""".split())
# "There is no landmark near here", "mujhe nahi pata", "அப்படி எதுவும் இல்ல": all that may stand beside the no.
_BESIDE_NO = set("""
    landmark landmarks mark nearby near by around close closeby here there any anything a an as such like kind sort that this it its is are exist exists there theres theyre place places spot thing things special famous big known popular particular specific
    in our area areas locality region side have has had i we he she they know think remember idea clue available need needed needs require required requirement necessary necessity give
    koi kuch kuchh khas khaas aas paas pas pass me mein mai main aisa aisi waisa jagah jagha cheez hai h he hain pata pta ptaa maloom malum se aa jayega jayenge aayega ayega mil milega milta milti chalega hoga mujhe mujhko hume humko hamare humare mere ghar ke ki ka ko zarurat zaroorat jarurat jaroorat to toh yahan yaha wahan idhar udhar bhi bada badi mashhoor idea
    nu nnu edhuvum ethuvum edhum onnum onnume oru apdi appadi pakkathula pakkathil pakkam kitta inga ingaye anga veettu veetu enakku ennaku engalukku thevai theva solla
    कोई कुछ जगह चीज़ चीज ख़ास खास आस पास आसपास में मे ऐसा ऐसी वैसा है हैं पता मालूम मुझे मुझको हमें हमारे मेरे घर के की का को ज़रूरत जरूरत यहाँ यहां वहाँ वहां इधर उधर भी तो बड़ा बड़ी मशहूर लैंडमार्क लैण्डमार्क
    எதுவும் எதும் ஒண்ணும் ஒன்னும் ஒன்றும் அப்படி பக்கத்துல பக்கத்தில் பக்கத்திலே பக்கம் அருகில் கிட்ட இங்க இங்கே இங்கு அங்க அங்கே வீட்டு வீட்டுக்கு எனக்கு எங்களுக்கு தேவை தேவையில்லை லேண்ட்மார்க் லாண்ட்மார்க் அடையாளம்""".split())
# "The address is enough", "bas itna hi", "only houses here": no landmark either.
_ENOUGH = set("""enough sufficient complete full only just alone bas sirf itna itnaa kaafi kafi pura poora podhum pothum mattum
    बस सिर्फ़ सिर्फ इतना काफ़ी काफी पूरा போதும் மட்டும் இவ்வளவு இவ்வளவுதான் முழு""".split())
_ALL_THERE_IS = set("houses homes flats fields farms residential residence area jungle khet makaan makan घर मकान खेत வீடு வீடுகள்".split())
_RIGHT = set("correct right sahi theek thik fine सही ठीक சரி சரியா சரியான".split())  # only beside "address"
THEY_KNOW = rx(r"(?:(?:the |your )?(?:he|she|they|courier|(?:delivery )?(?:boy|guy|man|person|bhaiya|wala))(?: \w+)? knows?|(?:usko|unko|use|courier ko|(?:delivery |courier )?(?:boy|bhaiya|wale|wala) ko) (?:sab |ghar |address )?(?:pata|maloom) (?:hai|h)|avanukku theriyum|avarukku theriyum)"
               r"(?: (?:the|my|our|this|where|it|is|i|we|live|place|house|home|address|way|location|area|well|already|very))*",
               r"(?:उसे|उसको|उनको|उन्हें|कूरियर को|डिलीवरी (?:बॉय|वाले) को) (?:सब |घर )?(?:पता|मालूम) है|(?:அவருக்கு|அவனுக்கு)(?: \S+)? தெரியும்")
# Words that people write when they say something else: "what do you mean", "I already told you", "ek minute", "jaldi bhejo".
_TALK = _BESIDE_NO | _ALL_THERE_IS | PLAIN | HELLO | ASKING | ALSO_PLAIN | WITH_DELIVERY | WITH_ADDRESS | INSISTS | set("""
    sorry sory srry maaf oh ah oops actually look listen suno sunno dekho dekhiye माफ़ माफ सुनो सुनिए देखो देखिए மன்னிக்கவும் hii hlo helloo what whats which where who whom whose why when how much many times means mean meaning meant explain example understand understood get
    did didnt does have has had wont know knew told tell telling said say gave given sent sending send share type typing will wait waiting hold minute minutes min mins sec second seconds moment
    later after before now then let check checking ask asking find search same soon fast quick quickly hurry urgent urgently asap today already again late long since still yet ever last next
    i ill im ive id you youre youve u ur he hes she they theyre we were us about already landmark near parcel phone call number message msg reply
    nearby close closest stop asking keep repeat repeating same question questions need needed want why bot robot human person agent really serious seriously god sake idk
    matlab mtlb kaunsa konsa kaun kaise kab kahan kaha kyun kyu kyo hota hoti hote samajh samaj samjha samjhi samjhe samjhao aaya ayaa aayi nahi nhi batata batati bata bataun batau batana bataya bataaya batao bol bolo diya diye dia dunga dungi deta deti
    baad pehle phele pahle kitni kitna kitne baar bar ruko rukiye rukna ek minute abhi jaldi jaldii bhejo bhejta bhejti bhej raha rahi hu hoon zaruri jaruri zaroori puch puchh pooch rahe message karke dekh dekhta dekhke leta
    thoda thodi thode chuka chuki chuke kijiye likhu likhun likhna edhuku edhukku venum vendum pannunga
    puriyala puriyalai puriyale purila ethana eththana ethanai evlo thadava thadavai solla solren solrathu solradhu solluven solven sonnen sonnene munnadiye apram apparam appuram aprama konjam iru irunga poruga wait panren anuppuren enna edhu eppadi yen
    क्या कौन कौनसा कौन-सा कैसे कब कहाँ कहां क्यों मतलब होता होती समझ समझा समझी समझाओ आया आयी आई नहीं बताता बताती बताऊँ बताऊं बताओ बताया बता दिया दिए दूँगा दूंगा दूँगी दूंगी बाद पहले कितनी कितना कितने बार
    चुका चुकी चुके थोड़ा थोड़ी चाहिए लिखूँ लिखूं रुको रुकिए एक मिनट अभी जल्दी भेजो भेज भेजता भेजती रहा रही हूँ ज़रूरी जरूरी पूछ रहे
    எதுக்கு எதற்கு வேணும் வேண்டும் என்ன எது எங்க எங்கே எப்படி ஏன் எப்போ புரியல புரியலை புரியவில்லை எத்தனை தடவை சொல்ல சொல்றது சொன்னேன் சொன்னேனே சொல்றேன் சொல்கிறேன் முன்னாடியே ஏற்கனவே அப்புறம் அப்பறம் கொஞ்சம் இருங்க இரு நிமிஷம் நிமிடம் ஒரு அனுப்புறேன் சீக்கிரம் அவசரம் இப்போ""".split())
# Whoever says "I", "please" or "call" in a part without a number is talking, and not writing an address.
TALKING = rx(r"i|you|me|he|she|they|we|will|please|pls|plz|call|ring|come|send|deliver|bring|can|could|thanks?|mujhe|aap|bhej\w*|dena|aana|aao|kar(?:o|na|iye)|yahan|yahin|here",
              "मुझे|मैं|आप|भेज|दीजिए|यहाँ|यहां|यहीं|நான்|என்ன|அனுப்ப|வாங்க|இங்க")
_ASKS = rx("what|which|why|how|when|who|kya|kaun|kyu?n?|kaise|enna|yen|eppadi", "क्या|कौन|क्यों|कैसे|ஏன்|எப்படி")
# "You will see a red gate", "I live above the medical store": talk, and still a place.
_SPOT = rx(
    r"temple|mandir|masjid|mosque|church|gurudwara|dargah|kovil|koil|school|college|palli|hospital|clinic|nursing home|pharmacy|medicals?|chemist|bank|atm|mall|market|bazaa?r|shops?|stores?|mart|dukaa?n|kadai|hotel|restaurant|cafe|bakery|dhaba|mess|"
    r"park|garden|ground|maidan|stadium|station|stand|stop|depot|signal|circle|square|chowk|chauraha|junction|crossing|corner|kona|mod|gate|arch|tanki?|bridge|flyover|pul|pump|bunk|theatre|cinema|hall|gym|library|police|post office|"
    r"lake|talab|pond|kulam|river|canal|nala|kuan|tree|ped|maram|pole|khamba|pillar|statue|left|right turn",
    "मंदिर|मस्जिद|गुरुद्वारा|चर्च|दरगाह|स्कूल|विद्यालय|कॉलेज|अस्पताल|हॉस्पिटल|क्लिनिक|मेडिकल|बैंक|एटीएम|मॉल|बाज़ार|बाजार|मार्केट|दुकान|स्टोर|होटल|ढाबा|पार्क|मैदान|स्टेशन|स्टैंड|स्टॉप|सिग्नल|चौक|चौराह|मोड़|गेट|टंकी|पुल|पंप|थाना|सिनेमा|हॉल|तालाब|पेड़|खंभा|"
    "கோவில்|கோயில்|மசூதி|சர்ச்|பள்ளி|ஸ்கூல்|கல்லூரி|காலேஜ்|ஆஸ்பத்திரி|மருத்துவமனை|பேங்க்|வங்கி|ஏடிஎம்|மால்|மார்க்கெட்|கடை|ஹோட்டல்|பூங்கா|பார்க்|நிலையம்|ஸ்டாண்ட்|ஸ்டாப்|சிக்னல்|சந்திப்பு|முனை|கேட்|டேங்க்|பாலம்|பங்க்|தியேட்டர்|ஏரி|குளம்|மரம்|கம்பம்")
_STREET = rx("road|street|lane|gali|building|tower|apartments?|society|complex|colony|nagar|house|wall|deewar", "रोड|सड़क|गली|टावर|ரோடு|சாலை|தெரு|டவர்")
_HOUSE = rx("flat|house|door|plot|room|makan|ghar|wing|floor|block|sector|shop no|shop number", "फ्लैट|मकान|घर|मंज़?िल|फ्लोर|பிளாட்|வீட்டு|மாடி")
_A_NAME = re.compile(r"(?:[A-Z][\w&.'-]*(?:\s+|$)){2,6}")  # "Thank You Jewellers"


def place_in(answer: str, says_no: bool = False) -> str:
    """The answer itself if it names a place, NONE if they have no landmark, and "" if it says something else."""
    said = [_said(part, says_no) for part in re.split(r"[,.;!?।\n]+(?!\w)", answer) if part.strip()]
    return answer if any(part not in ("", NONE) for part in said) else NONE if NONE in said else ""


def _said(answer: str, says_no: bool) -> str:
    low = re.sub(r"(?<![a-z])n ?[/.] ?a(?![a-z])", "na", re.sub("['’`]", "", answer.lower()))
    without = THEY_KNOW.sub(" ", low)
    words = {word for word in WORDS.findall(without) if not word.isdigit()}  # "2 min"
    no_landmark = says_no or words & _NO or words & _ENOUGH or without != low or (words & PLAIN_ADDRESS and words & _RIGHT)
    if no_landmark and words <= _NO | _BESIDE_NO | _ENOUGH | _ALL_THERE_IS | PLAIN | ALSO_PLAIN | PLAIN_ADDRESS:
        return NONE
    if words <= _TALK | _NO:
        return ""  # "what do you mean by landmark?"
    if names_a_place(low) or (_A_NAME.fullmatch(answer.strip()) and not answer.isupper()):
        return answer
    if says_no:
        return NONE
    return "" if TALKING.search(low) or _ASKS.search(low) else answer


def names_a_place(text: str) -> bool:
    return bool(_SPOT.search(text.lower()) or _STREET.search(text.lower()))


def is_a_spot(answer: str) -> bool:
    """Is it a landmark with a number in it, and not a house? "Gate no 3", "metro pillar 45", "2nd cross corner"."""
    low = answer.lower()
    return bool(re.search(r"\d", low) and _SPOT.search(low)) and not (
        "," in low or _HOUSE.search(low) or TALKING.search(low) or _ASKS.search(low) or len(WORDS.findall(low)) > 7 or re.search(r"\d{6}", low))
