"""
Where is the address in what the customer wrote? Its house and street, landmark and pincode, in all four languages, and
what of the message is something else: "Flat 8, Rose Villa, Baner Road, near SBI ATM, 411045. Come tomorrow evening".

`find_address()` is called by understand.py. The customer sees what it found before anything is saved.
"""
import re

from .agreed import PLAIN_DELIVERY, besides_yes
from .landmark import LANDMARK_WORD, NONE, TALKING, names_a_place, place_in
from .numerals import dates_in, plain_numbers
from .when import COUNTED, DAY_IN_A_NAME, RELATIVE, SLOT_WORDS, WEEKDAYS, find_day, find_slot
from .words import ASKING, FLOORS, HELLO, NTH, PLAIN, QUESTION, WORDS, fix_typos, normalise, rx

# "The address is wrong", "I want to change my address": they have not sent the right one yet, so we ask for it.
_WORK = "office|shop|store|work ?place|clinic|hostel|college|factory"
_FAMILY = r"(?:parents?|sister|brother|friend|uncle|aunt\w*|mother|father|mom|dad|son|daughter|cousin|in-?laws?)"
NEW_ADDRESS = rx(rf"(?:i|we)(?:'ve| have| had)? (?:\w+ )?(?:moved|shifted|relocated)(?! (?:it|the|my|this|your))|(?:moved|shifted|relocated) (?:(?:to|from)(?! (?:the |next |this )?(?:\w+day|tomorrow|tmrw|morning|afternoon|evening|night|kal|parso|\d))|house|home|flat)|(?:ghar|makan|flat|room) (?:\w+ )?(?:badal|shift) (?:li|di|ga|gy|ho|kar|ch)\w*|shift ho ga?y\w*|"
                  r"(?:dusr[aei]|doosr[aei]|nay[aei]|alag|kisi aur) (?:colony|jagah|ghar|makan|flat|area|society|building|mohall[ae]|galli?)(?! (?:ka (?:pata|address)|se))|(?:to|at|in) (?:a |the |another )?(?:different|other|new) (?:place|house|home|flat|area|city|building)|"
                  rf"(?:but|only|just|instead|rather)(?: (?:please|pls|not (?:at |to )?home|deliver|send|bring))* (?:to|at) (?:my |our |the )?(?:{_WORK})(?! (?:till|until|by|from|between|now|today|tomorrow))|(?<!go )(?<!going )(?<!went )(?<!gone )(?<!come )(?<!coming )(?<!get )(?<!back )(?<!reach )(?<!drive )(?<!close )(?<!next )to (?:my|our) (?:{_WORK})|"
                  rf"(?:lekin|par|magar|bas|sirf) (?:mere |hamare |apne )?(?:{_WORK}|dukaa?n) (?:me|mein|pe|par|ke address)|(?:{_WORK}|dukaa?n) (?:me|mein|pe|par|ko) (?:hi )?(?:bhej|deliver|mangw?a)\w*|(?:mere|hamare|apne) (?:{_WORK}|dukaa?n) (?:me|mein|pe|par) (?:hi )?(?:de|la)\w*|(?:{_WORK}|kadai) ?k?ku (?:anup+u|kondu|k[ou]d+u|deliver)\w*|"
                  rf"(?:send|deliver|bring|drop|ship)(?: (?:it|this|that|(?:the|my) (?:parcel|order)|parcel|order))?(?: off)? (?:to|at) (?:my |our |the )?(?:(?:office|shop|store|workplace|clinic|hostel|college|factory)|{_FAMILY}'?s?'? (?:place|house|home|flat|address|office|shop))|"
                  r"(?:change|update|correct|edit|give|send|share|add) (?:you |my |the |an? )?(?:(?:new|different|another|other|correct|right|delivery) )*address|"
                  r"(?:new|different|another|other|wrong|incorrect|old) address|address (?:is |was |has )?(?:been )?(?:changed?|different|wrong|incorrect|old|not (?:right|correct))|"
                  r"(?:address|pata) (?:\w+ )?(?:change|badal\w*|galat|alag|naya|purana|missing|incomplete|adhura|tha?ppu|maa?tha?\w*|(?:sahi|theek) nah?i?n?)|(?:naya|dusra|doosra|alag|galat|purana) (?:address|pata)|"
                  r"(?:house|flat|door|plot|makan|ghar)(?: ka)? (?:number|no\.?|num) (?:\w+ )?(?:missing|wrong|incomplete|galat|tha?ppu|not there|left out|(?:reh|chh?ut) ga?y\w*|nah?i?n?)|(?:forgot|missed) (?:the |my )?(?:house|flat|door) (?:number|no)",
                  r"(?:घर|मकान|फ्लैट) (?:\S+ )?बदल|शिफ्ट हो ग|(?:दूसर[ीेा]|नई|नए|नये|अलग|किसी और) (?:कॉलोनी|जगह|घर|मकान|फ्लैट|सोसाइटी|बिल्डिंग|मोहल्ले)(?! से)|வேற (?:வீடு|வீட்டு|இடம்|இடத்து|ஏரியா)|வீடு (?:\S+ )?(?:மாறி|மாத்தி|மாற்றி)|"
                  r"(?:मकान|घर|फ्लैट) (?:का )?न(?:ंब|म्ब)र (?:\S+ )?(?:छूट|गलत|ग़लत|रह गय|नहीं)|வீட்டு (?:நம்பர்|எண்)\S* (?:\S+ )?(?:விட்டு|தப்பு|தப்பா|தவறு|இல்ல)|"
                  r"அட்ர[ஸெ]\S* (?:\S+ )?(?:மாற்ற|மாத்த|மாறி|தப்பு|தப்பா|தவறு)|पता (?:\S+ )?(?:अधूरा|बदल|गलत|ग़लत|अलग|नया|पुराना|(?:सही|ठीक) नहीं)|(?:नया|दूसरा|अलग|गलत|ग़लत|पुराना) पता|"
                  r"(?:लेकिन|पर|मगर|बस|सिर्फ|सिर्फ़) (?:मेरे |हमारे |अपने )?(?:ऑफिस|ऑफ़िस|दफ्तर|दफ़्तर|दुकान) (?:में|पर|पे)|(?:ऑफिस|ऑफ़िस|दफ्तर|दफ़्तर|दुकान) (?:में|पर|पे) (?:ही )?(?:भेज|डिलीवर)|(?:मेरे|हमारे|अपने) (?:ऑफिस|ऑफ़िस|दफ्तर|दफ़्तर|दुकान) (?:में|पर|पे) (?:ही )?(?:दे|ला)|"
                  r"(?:ஆபீஸ்?|ஆபிஸ்?|ஆஃபீஸ்?|கடை|அலுவலகத்?)(?:ு?க்கு|்?துக்கு|்?திற்கு|ுல|ல|லே|யில்|்?தில்) (?:வந்து )?(?:கொண்டு|அனுப்பு|கொடு|குடு|டெலிவரி)|"
                  r"முகவரி\S* (?:\S+ )?(?:மாற்ற|மாறி|தவறு|தப்பு|பழைய)|(?:புதிய|வேறு|வேற|தவறான|பழைய) முகவரி")

# "Yes, we have shifted to Noida", when we had read their new address out to them: it says why that one is right.
_ON = r"(?:(?! (?:but|and|so|lekin|par|aur|magar|please|pls)(?![a-z])| (?:लेकिन|और|मगर)|(?: ஆனா))[^.,;:!?।\n])*"
MOVED = re.compile(
    rf"(?<![a-z])(?:(?:because|since|as|cause) )?(?:i|we)(?:'ve| have|'m| am|'re| are)? (?:\w+ ){{0,2}}?(?:moved|shifted|relocated|live|living|stay|staying)(?![a-z]){_ON}|"
    rf"(?<![a-z])(?:(?:ab|abhi|main|mai|hum|ham|log|kyu?n?ki) )+(?:[a-z]+ ){{0,3}}?(?:(?:shift|move) (?:ho|kar)|(?:mein|me|main) re?ht[aei])(?![a-z]){_ON}|"
    rf"(?:(?:अब|अभी|मैं|हम|लोग|क्योंकि) )+(?:[^\s.,]+ ){{0,3}}?(?:(?:शिफ्ट|मूव) हो|में रहत){_ON}|"
    rf"(?<![a-z])(?:(?:naan|naanga|ippo|ippodhu) )+(?:[a-z]+ ){{0,3}}?(?:maari[td]\w+|iruk+[eo]\w+){_ON}|"
    rf"(?:(?:நான்|நாங்க|நாங்கள்|இப்போ|இப்போது) )+(?:[^\s.,]+ ){{0,3}}?(?:மாறிட்|மாறிவிட்|இருக்கே|இருக்கோ|வசிக்){_ON}", re.I)

# "Send it to the office", "mummy ke ghar pe": somewhere else, so nothing of the address we had belongs to it.
# At the office, at their sister's. "College Road" and "Anna Nagar" are streets.
_IN_A_NAME = (r"(?! (?:[a-z]+ )?(?:road|rd|street|st|lane|salai|theru|nagar|colony|marg|gali|galli|chowk|circle|cross|layout|puram|pet|peth|bazaa?r|market|garden|illam|apartments?|residency|towers?)(?![a-z])|"
              r"(?: \S+)? (?:रोड|मार्ग|गली|नगर|कॉलोनी|சாலை|தெரு|நகர்|ரோடு|காலனி))")
ANOTHER_PLACE = rx(rf"(?:office|shop|store|dukaa?n|work ?place|factory|clinic|hostel|college|{_FAMILY}(?:'?s)?|mummy|papa|didi|bhaiya ke|dost|padosi|neighbou?rs?|akka|anna|appa|amma){_IN_A_NAME}|instead(?! of)|somewhere else|kahin aur",
                   f"(?:ऑफिस|ऑफ़िस|दफ़्तर|दफ्तर|दुकान|मम्मी|पापा|दीदी|दोस्त|पड़ोसी|ஆபீஸ்|ஆஃபீஸ்|அலுவலக|கடைக்கு|அக்கா|அம்மா|அப்பா|நண்பர்){_IN_A_NAME}")
NO_OTHER_ADDRESS = rx(r"only (?:\w+ )?(?:address|one|place)|no (?:other|another|different) (?:address|place)|(?:do not|don'?t|dont) have (?:any |an )?(?:other|another)|"
                       r"(?:aur|dusra|doosra|dusri) (?:\w+ )?(?:\w+ )?nah?i?n?|yahi (?:ek |ek hi )?(?:address|pata)|vera (?:address )?illa",
                       r"(?:दूसरा|और|अन्य) (?:\S+ ){0,2}नहीं|यही (?:एक )?पता|வே(?:று|ற) (?:\S+ )?இல்ல|இது(?: மட்டும்|தான்| ஒண்ணு)")

# Where a word starts and ends, in all four languages. To Python a Hindi or Tamil vowel sign is no letter, so with \b
# alone "ला" (bring) would be cut off "पटियाला", and "हम" (we) off "हमीरपुर".
_STARTS, _ENDS = r"(?<![^\W\d_])(?<![\u0900-\u0963\u0B80-\u0BFF])", r"(?![^\W\d_]|[\u0900-\u0963\u0B80-\u0BFF])"

ADDRESS_WORD = rx(r"address|pata|flat|house|plot|door|shop|h\.? ?no|nagar|road|street|colony|apartments?|sector|lane|society|"
                   r"cross|layout|block|tower|building|gali|mohalla|village|enclave|residency|extension|floor|landmark|pin ?code|pin|"
                   r"wing|c/o|care of|theru|teru|salai|veedhi|phase|chowk|peth|heights|villa|marg|vihar|bha[vw]an|ni[vw]as|complex|plaza|chawl|hostel|estate|bungalow|quarters",
                   r"पता|मकान|फ्लैट|नगर|रोड|गली|कॉलोनी|पिन|लैंडमार्क|मंज़?िल|फ्लोर|अपार्टमेंट|बिल्डिंग|सोसा[इय]टी|முகவரி|வீட்டு எண்|தெரு|நகர்|பின்\s?கோடு|சாலை|மாடி|தளம்|அபார்ட்மெ[\u0B80-\u0BFF]*|பிளாட்|ரோடு|காலனி|அபார்ட்மெண்ட்|டவர்|வில்லா")
PIN_LABEL = r"(?:pin ?code|pin|पिन ?कोड|पिन|பின் ?கோடு|பின்)"
# "Only the pincode is wrong, it's 411006": then the street that we have is right. Not if they name anything else of the address.
_WRONG = "wrong|incorrect|not (?:right|correct)|galat|change|update|correct|mistake|instead|sahi (?:nahi|karo|kar do)|theek (?:karo|kar do)|badal\\w*|tha?ppu|maa?th?t?h?\\w*"
_WRONG_INDIC = "गलत|ग़लत|बदल|सही (?:नहीं|कर)|ठीक कर|தப்பு|தவறு|மாத்த|மாற்ற"
ONLY_PINCODE = re.compile(
    rf"(?<![a-z]){PIN_LABEL}(?![a-z])(?: ?(?!{PIN_LABEL})[\w'\u0900-\u0963\u0B80-\u0BFF]+){{0,5}}? (?:(?:{_WRONG})(?![a-z])|{_WRONG_INDIC})|"
    rf"(?<![a-z])(?:{_WRONG}|only|just|sirf|bas)(?: (?:the|my|only|just|this|to|ka|hi|address))* {PIN_LABEL}(?![a-z])|(?:सिर्फ|सिर्फ़|बस|केवल) {PIN_LABEL}|"
    rf"(?<![a-z]){PIN_LABEL}(?![a-z])[^\d]{{0,20}}\d{{6}}[^\d]{{0,12}}(?<![a-z])(?:not|nah?i?n?|instead of|नहीं|இல்ல)", re.I)
_OF_THE_ADDRESS = rx("flat|house|door|plot|shop|road|street|lane|colony|nagar|sector|building|society|apartments?|tower|floor|gali|makan|landmark|area|city",
                     "मकान|फ्लैट|गली|रोड|कॉलोनी|नगर|लैंडमार्क|வீட்டு|தெரு|நகர்|ரோடு")
PIN = re.compile(rf"{PIN_LABEL}\s*(?:is|hai|no\.?|number|है|:|-|=)*\s*(\d[\d ]{{1,8}}\d)|(?<![\d-])(\d{{3}} \d{{3}}|\d{{4,8}})(?![\d-])", re.I)
SENTENCE = re.compile(r"(?<=[^\W\d_]{3})[.!?]+\s+|(?<=\b(?:do|ho|me|hu|lo|go|it|is|us|ok|wo|vo|he|up|on|in|am|pe|se))[.!?]+\s+|(?<=\bh)[!?]+\s+|(?<=[\u0900-\u0D7F])[.!?]+\s*|[।\n]+")
COMPLAINT = rx(r"wrong|galat|incorrect|missing|not (?:right|correct)|(?:sahi|theek) nah?i?n?|nah?i?n? mil\w*|incomplete|adhura|went|chala gaya|poi?yittaa?r?\w*",
                "गलत|ग़लत|अधूरा|सही नहीं|चला गया|தவறு|தவறான|சரியில்லை|போயிட்ட|போய்ட்ட|போய்விட்ட")
COURTESY = re.compile(r"(?:thanks?|thank you|please|ok|okay|hai|hi|hello|dhanyavad|shukriya|है|धन्यवाद|நன்றி)?")
# "Rose Villa, MG Road" has no number but is an address; "the address is wrong" is not.
STREET = rx(r"road|rd|street|st|nagar|colony|apartments?|sector|lane|society|cross|layout|enclave|residency|villa|marg|vihar|gali|mohalla|salai|theru|teru|veedhi",
             "रोड|मार्ग|गली|कॉलोनी|नगर|मोहल्ला|अपार्टमेंट|தெரு|நகர்|சாலை|ரோடு|காலனி|அபார்ட்மெண்ட்|டவர்|வில்லா")
UNIT = re.compile(r"(?:(?:flat|house|h|door|d|plot|shop|room|makan|ghar|फ्लैट|मकान|வீட்டு|கதவு)\.? ?)?(?:(?:no|number|num|नंबर|நம்பர்|எண்)\.? ?)?[a-z]?[ -]?\d+[ -]?[a-z]?(?:[/-]\d+[a-z]?){0,3}", re.I)
# "Sorry, I typed 5 digits" and "I called 3 times" have a number in them, but no address.
NOT_ADDRESS = rx(r"digits?|typ(?:o|ed|ing)|miss(?:ed|ing)|mistake\w*|extra|zyada|jyada|ch+h?u?t\w* ga?y\w*|(?:lag|reh|rah) ga?y\w*|call(?:s|ed|ing)?|phone[ds]?|times|"
                  r"hours?|minutes?|mins?|ghant[ea]|baa?r|wait\w*|paid|rupees|rs\.? ?\d+|percent|order(?:s|ed)?|nobody|no one",
                  "अंक|ज़्यादा|ज्यादा|छूट गय|रह गय|गलती|कॉल|फ़ोन|फोन|घंटे|मिनट|बार |இலக்க|தப்பா|விட்டு போச்|கால் |போன் |தடவை|மணி நேர")
# "The society gate is closed at night", "gali patli hai": how it is there, and not where.
HOW_IT_IS = rx(r"(?:is|are|was|were) (?:not|no|very|so|too|always|still)|has (?:no|a|an|two|many)|nah?i?n? (?:hai|hota|hoti|aat[aei]|milt[aei])|chal rah[aei]|closed|locked|(?:is|are|stays?|remains?|keep|kept) open|under construction|(?:not|stopped) working|broken|narrow|blocked|flooded|dug(?: up)?|dark|easy to|hard to|difficult to|"
               r"band (?:hai|h|re?ht[aei]|raht[aei]|ho\w*|kar\w*)|khul[aei] (?:hai|h|re?ht[aei]|raht[aei])|patl[aei]|sankr[aei]|toot[aei]|khud[aei]|kharab|moodi\w*",
               "बंद (?:है|रहत|हो|कर)|खुल[ाीे] (?:है|रहत)|पतली|संकरी|टूटी|खराब|ख़राब|மூடி|குறுகலா|சின்ன சந்து")
LEAD_IN = re.compile(
    r"^\s*(?>(?:(?:my|the|new|old|main|our)(?! (?:road|rd|street|colony|nagar|residency|enclave|apartments?|society|towers?|heights|villa|market|bazaa?r|chowk|layout|lane|cross|park|town|city|plaza|complex|gardens?|estate|area)(?![a-z]))|"
    r"likh (?:lo|do|lijiye)|एड्रेस|ऐड्रेस|yes|ok|sorry|no(?!\.? ?\d)|haan|nahi|please|pls|plz|kindly|note|sir|and|mera|hamara|full|correct|complete|sahi|naya|poora|pura|(?:address|pata|ye|yeh|naya) h(?= ?[-:,])|likho|likhiye|likhna|note kar\w*|"
    r"address|pata|it|is|its|hai|ye|yeh|should be|wrong|galat|update|change|karn[ai](?: (?:h|hai|tha))?\.?|to|deliver|send|at|on|i|live|stay|we|am|hum|hi|hello|use|this|bhai|bhaiya|गलत|தவறு|मेरा|नया|सही|पूरा|पता|है|लिखिए|लिखिये|लिखो|लिखें|लिख लीजिए|नोट|यह|என்|புதிய|சரியான|முகவரி|"
    r"one(?='s| is| hai| ?[:,-])|that|there|here|you|go|are|have|has|been|just|recently|actually|now|shifted|moved|relocated|living|lives|staying|stays|residing|reside|located|so|then|in|for|as|right|current|currently|present|permanent|updated|corrected|parcel|order|bring|drop|come|make|"
    r"redirect|re-?route|divert|forward|ship|should|must|needs|go|goes|new one|correct one|"
    r"wal[ai]|ghar(?= (?:hai|h|ka (?:address|pata))(?![a-z]))|ka|ko|ab|abhi|mai|reht[aie]|hu|hoon|hain|kal|en|enga|enoda|naan|naanga|idhu|idhuth?aan|idhudhaan|ithu|pudhu|मैं|हम|हमारा|मेरे|मेरी|घर(?= (?:है|का पता))|का|को|अब|ये|हैं|वाला|रहता|रहती|रहते|हूँ|हूं|எங்க|எங்கள்|நான்|நாங்க|வீடு|இது|இதுதான்|இதுதாங்க|புது|அட்ரஸ்)"
    r"(?:'(?:s|m|re|ve|ll|d))?(?!')" + _ENDS + r"[\s:,\-]*)+", re.I)
# The end of an address that somebody wrote into a sentence: "... Wakad is my address", "... me rehta hu", "... pe bhej do".
TAIL = re.compile(
    r"[\s,.;:-]*" + _STARTS + r"(?:(?:(?:this|that|it|ye|yeh|yahi|यह|ये|यही|இது|இதுதான்|idhu|is|hai|mera|my|our|the|hamara|naya|new|sahi|correct|right|full|complete|poora|en|enga|मेरा|हमारा|नया|सही|पूरा|என்|எங்க) ?)*" + _STARTS + r"(?:address|pata|पता|एड्रेस|முகவரி|அட்ரஸ்)(?: (?:hai|h|है))?|"
    r"(?:(?:mein|me|pe|par|में|पर) )?(?:reh?t[aie]|raht[aie]|रहता|रहती|रहते) (?:hu|hun|hoon|hai|hain|h|हूँ|हूं|हैं|है)|(?:mein|me|में) (?:hai|hain|h|है|हैं)|(?:la|le|லே?) (?:iruk+\w*|இருக்[\u0B80-\u0BFF]*)|"
    r"(?:(?:mein|me|pe|par|ko|yahan|yahin|yaha|idhar|isi|is|hi|पर|में|पे|यहाँ|यहां|यहीं) )*(?:(?:bhej|dena|de|la|aa|deliver)(?:o|na|iye|ein|en|na|ana|ao|do)?|भेज[\u0900-\u0963]*|दे|ला|आ|डिलीवर)(?: (?:do|dijiye|dena|jao|jana|jaiye|karo|kar|karna|kariye|hai|h|hoga|दो|दें|दीजिए|दीजिये|देना|जाओ|जाइए|कर|करो|करना|है|होगा))*|"
    r"(?:ku |க்கு )?(?:anup+u\w*|அனுப்பு[\u0B80-\u0BFF]*|கொண்டு வாங்க|vaanga|வாங்க|k[ou]d+unga|குடுங்க|கொடுங்க|கொடுங்கள்)|only|itself|please|pls|plz|thanks|thank you|sir|ji|bhai|madam|and|aur|और|dhaan|dhan|தான்|hi|ही)[\s,.!]*$", re.I)
_UNIT_NO = r"(?:[a-z]{1,2}[ -]?)?\d{1,5}[a-z]{0,2}(?:[/-][a-z0-9]{1,5}){0,3}"
_LABEL = _STARTS + r"(?:flat|house|door|plot|shop|room|makan|ghar|फ्लैट|मकान|घर|प्लॉट|दुकान|கதவு|வீட்டு|வீடு|பிளாட்|ஃப்ளாட்|ஃபிளாட்)"
_NUMBER = r"(?:(?:ka|का) )?(?:number|no\.?|num|nambar|नंबर|नम्बर|எண்|நம்பர்)"
# "17/3 not 71/3", and in Hindi the other way round: "71/3 nahi, 17/3".
NOT_THIS = re.compile(rf"[\s,.]*(?<![a-z])(?:and )?(?:not|instead of|rather than) {_UNIT_NO}(?![\w/-])[\s,.]*|(?<![\w/-]){_UNIT_NO} (?:nahi+n?|nahin|nhi|नहीं|இல்ல|இல்லை|illa|is wrong|galat|wrong)(?: (?:hai|है))?(?![\w])[\s,.]*", re.I)
TWICE = re.compile(rf"^((?:{_LABEL} )?(?:{_NUMBER}[ ,]+)?({_UNIT_NO})(?: (?:hai|h|है))?)[\s,.।]+(?=(?:{_LABEL} )?\2(?![\w/-]))", re.I)
NUMBER_IS = re.compile(rf"({_LABEL}) ?{_NUMBER} ?(?:is(?![a-z])|hai(?![a-z])|h(?= )|है|=|:)\s*", re.I)
# "Ghar ka number 88 hai, gali number 2": the house is 88.
NUMBER_THEN_IS = re.compile(rf"({_LABEL}) (?:{_NUMBER} )?({_UNIT_NO}) (?:hai|he|h|है)(?=\s*(?:[,.;।\n]|$))", re.I)
# "B-12 hai ghar ka number", "14B is our door number", "45/2 தான் வீட்டு நம்பர்": the number first.
_OURS = r"(?:(?:my|our|the|mera|mere|hamara|hamare|enga|en|मेरा|मेरे|हमारा|हमारे|எங்க|என்|எங்கள்) )*"
_A_HOME = rf"{_LABEL}|{_STARTS}(?:vee?t+u|veedu)"
NUMBER_FIRST = re.compile(
    rf"(?<![\w/-])(?P<number>{_UNIT_NO}) (?:(?:hai|is|h|dhaan|dhan|than|thaan|है|தான்) {_OURS}(?P<label>{_A_HOME})(?: ?{_NUMBER})?|{_OURS}(?P<label2>{_A_HOME}) ?{_NUMBER})(?: (?:hai|h|he|है))?(?=\s*(?:[,.;।\n]|$))", re.I)
# "The boy could not find it because the lane has two names" is a story about the address.
STORY = rx(r"because|as the|since the|looking for|dhoo?nd\w*|theditt?\w*|thedin\w*|couldn'?t|could not|didn'?t|did not|doesn'?t|does not|wasn'?t|isn'?t|has|have|had|was|were|find|found|confus\w*|kyu?n?ki|isliye|gaya|gaye|gayi|tha|thi|raha|rahe",
            "क्योंकि|इसलिए|गया|गए|गये|था|थी|थे|रहा|रहे|ढू[ँं]ढ|தேடி|ஏன்னா|ஏனென்றால்|கண்டுபிடிக்க|தெரியல|போனா")
# "This is the 2nd time", "he had to climb 3 floors", "she is 70 years old": none of these numbers is a house.
HOW_OFTEN = re.compile(rf"(?<![\w/.-])\d{{1,3}} ?(?:st|nd|rd|th|a?vadh?u|vathu)? ?(?:{COUNTED}|thada?va\w*|murai|floors|flights|stairs|storeys|rooms|members|kids|children|minutes?|mins?|kms?|met(?:er|re)s?)(?![a-z])")
CAME = rx(r"when|while|until|came|went|rang|stops?|takes?|took", "आया|आए|आये|வந்தா|வந்தப்ப|போனப்ப")
HERE = set("""
    here there over itself place now nowadays currently these days abhi ab aajkal yahan yahin yaha yahi idhar isi wahan wahin waha wahi vahan vahin udhar usi us jagah pe par ko hi soon fast jaldi asap kripya
    अब अभी आजकल यहाँ यहां यहीं इधर इसी इस वहाँ वहां वहीं उधर उसी उस जगह को पर पे
    ippo ippodhu inga ingaye inge anga angaye ange kudunga kodunga kuduthudunga இப்போ இப்போது இங்க இங்கே இங்கேயே அங்க அங்கே அங்கேயே குடுங்க கொடுங்க கொடுங்கள்""".split())
# What stands before "ke paas", from the last comma or full stop. Tried from there only: a long message must not keep the server busy.
_PLACE = r"(?:^|(?<=[,.;।\n]))([^,.;।\n\x01]+?)"
# "Nearby there is a big Croma store", "paas mein ek mandir hai", "பக்கத்துல ஒரு ஸ்கூல் இருக்கு": (and, near, the place, there is)
_NEARBY = (
    ("(?:and|also)", "", r"(?:a |an |the )?([^,.;।\n\x01]+?)", " (?:is|are) (?:the |my |our |a )?(?:(?:nearest|closest|main) )?(?:landmark|near ?by|close ?by|next door|(?:just |right )?opposite|in front)(?: (?:of )?(?:it|us|me|my (?:house|building)))?(?![a-z])"),
    ("(?:and|also|just|right)", r"(?:near ?by|close ?by|next door|opposite|in front|behind)(?: (?:it|us|the building|my (?:house|building)))?,? (?:there(?:'s| is)|is|we have|you(?:'ll| will)? (?:see|find))", r"(?:a |an |the |one )?([^,.;।\n\x01]+)", ""),
    ("(?:and|also)", r"(?:there(?:'s| is)|we have|you(?:'ll| will)? (?:see|find))", r"(?:a |an |the |one )?([^,.;।\n\x01]+?)", " (?:near ?by|close ?by|next door|(?:just |right )?(?:opposite|in front|behind|outside)|next to (?:it|us|the building)|around here|near (?:it|us|my (?:house|home|place)|the (?:house|building|gate)))(?: (?:it|us|the building|my (?:house|building)))?(?![a-z])"),
    ("(?:aur|and|wahan|yahan|just|bilkul|ekdum|thik|theek)", r"(?:(?:(?:mere|hamare|apne) )?(?:ghar|makan|building|flat|society|us|is) ?ke )?(?:aas ?)?(?:paas|pass|pas|nazdee?k|najdee?k|bagal|samne|saamne|peeche|piche|kareeb)(?: (?:hi|mein|me|main))*", r"(?:ek |1 )?([^,.;।\n\x01]+?)", " (?:hai|he|h|hain|padta hai|padega|dikhega|milega)(?![a-z])"),
    ("(?:और|वहाँ|वहां|यहाँ|यहां|ठीक|बिल्कुल|बिलकुल)", "(?:(?:(?:मेरे|हमारे) )?(?:घर|मकान|बिल्डिंग|फ्लैट|सोसाइटी|उस|इस) ?के )?(?:आस ?-?)?(?:पास|नज़दीक|नजदीक|बगल|सामने|पीछे|करीब|क़रीब)(?: (?:ही|में|मे))*", r"(?:एक )?([^,.;।\n\x01]+?)", " (?:है|हैं|पड़ता है|दिखेगा|मिलेगा)(?![\u0900-\u0963])"),
    ("(?:um|and|aprom)", r"(?:(?:veetu|veetuku|veettukku|building) ?)?(?:pakkathu?la(?:ye)?|pakkathil\w*|pakkam|arugil\w*|kitta(?:ye)?|[ei]dh?ir\w*|[ei]thir\w*|pinnadi|munnadi)", r"(?:oru )?([^,.;।\n\x01]+?)", r" (?:ir[ru]?uk+\w*|ul+adh?u|ul+athu|undu)(?![a-z])"),
    ("(?:மற்றும்|வீட்டு|வீட்டுக்கு|என்|எங்க)", "(?:அருகில்|அருகிலேயே|அருகே|பக்கத்தில்|பக்கத்துல|பக்கத்துலயே|எதிரில்|எதிர்ல|எதிரே|பின்னாடி|முன்னாடி|பின்னால்|கிட்ட)", r"(?:ஒரு )?([^,.;।\n\x01]+?)", " (?:உள்ளது|உண்டு|இருக்(?:கு|கிறது|குது|குதுங்க|குங்க))(?![\u0B80-\u0BFF])"),
)
HOME_IS_NEAR = re.compile(r"(?:^|(?<=[,.;।\n])) *(?:(?:mera|hamara|humara|apna) )?ghar ([^,.;।\n\x01]+?) ke (?:paas|pass|pas|nazdeek|nazdik|kareeb|bagal|saa?mne|pee?che)(?: (?:hi|mein|me))? (?:hai|he|h)(?![a-z])", re.I)
LANDMARK = [
    re.compile(r"(?:(?<![a-z])(?:(?:and|the|my|our|a) )*(?:(?:nearest|near ?by|closest|main|famous) )?landmarks?(?![a-z])(?! (?:heights|residency|towers?|apartments?|enclave|society|homes|greens|villas?|lane|road|street|colony|nagar)(?![a-z]))|लैंडमार्क|லேண்ட்மார்க்)(?: near ?by)?\s*(?:(?:is|hai)(?![a-z])|है|:|-)*\s*(?:near\s+)?([^,.;।\n\x01]+)", re.I),
    *(re.compile(rf"(?:^|(?<=[,.;।\n])) *(?:{also} )*{near}{' ' if near else ''}{thing}{there_is}", re.I) for also, near, thing, there_is in _NEARBY),
    re.compile(r"(?<![a-z])(?:near(?: to| by)?|close to|adjacent to|adjoining|facing|across from)\s+([^,.;।\n\x01]+)", re.I),
    re.compile(r"(?<![a-z])((?:opposite|opp\.?|behind|beside|next to|in front of|(?:right |just )?(?:above|on top of)(?! (?:the )?(?:address|mentioned|given|said|details?|number|all|one)))\s+[^,.;।\n\x01]+)", re.I),
    HOME_IS_NEAR,
    re.compile(_PLACE + r" +ke +(?:paas|pass|pas|samne|saamne|samney|peeche|piche|peechhe|bagal|nazdeek|najdeek|nazdik|najdik|kareeb|karib|upar|oopar|neeche|niche)(?: mein| me)?(?![a-z])", re.I),
    re.compile(_PLACE + r"(?: +k?ku|kku)? +(?:pakkathu?la|pakkathil\w*|pakkam|arugil\w*|kitta(?!\s+(?:pes|sol|kel|ket|kek|k[uo]du|vi[dt]|thar))|[ei]dh?irla|[ei]thiril\w*|[ei]thirla|pinnadi|munnadi)(?![a-z])", re.I),
    re.compile(_PLACE + r" *के *(?:पास|सामने|पीछे|बगल|नज़दीक|नजदीक|करीब|क़रीब|ऊपर|नीचे)(?: में)?"),
    re.compile(_PLACE + r"(?: +க்கு)? *(?:அருகில\S*|அருகே|பக்கத்தில\S*|பக்கத்துல\S*|எதிரில\S*|எதிர்ல\S*|எதிரே|பின்னால்|பின்னாடி|முன்னாடி|கிட்ட(?!\s*(?:பேச|சொல்|கேள்|கேட்|கேக்|குடு|கொடு|விடு|விட்டு|தர)))"),
]


_TO = r"(?:[:.]\d\d)?(?: ?(?:to|-|and|se|till|until) ?\d{1,2}(?:[:.]\d\d)?)?"  # "from 9 to 11"
CLOCK = re.compile(rf"(?<![a-z])(?:after|before|by|around|at|between|from|till|until) (?:[01]?\d|2[0-3])(?!\d){_TO}(?![\d/])(?: ?(?:am|pm|a\.m|p\.m|baje|o'?clock)(?![a-z]))?|(?<!\d)\d{{1,2}}{_TO} ?(?:am|pm|a\.m|p\.m|baje|bje|o'?clock|बजे|மணி)")


def best_pincode(text: str) -> re.Match | None:
    """
    The pincode the customer means. "400012 nahi 400021 hai" is the second.
    Prefers six digits, then one that was called a pincode, then the last.
    Four digits alone are a flat number, unless they were called a pincode.
    """
    options = []
    for m in PIN.finditer(text):
        digits = re.sub(r"\D", "", m[1] or m[2])
        refused = re.match(r"\s*(?:is wrong|nah?i?n?(?![a-z])|नहीं|இல்லை|இல்ல|அல்ல|illa|galat)", text[m.end():], re.I) \
            or re.search(r"(?<![a-z])(?:not|instead of|rather than)\s*$", text[:m.start()], re.I)
        if len(digits) <= 8 and (m[1] or len(digits) >= 5) and not refused:
            options.append((len(digits) == 6, bool(m[1]), m.start(), m))
    return max(options, key=lambda o: o[:3])[3] if options else None


PHONE = re.compile(r"(?<!\d)(?:\+?91[ -]?)?[6-9]\d{4}[ -]?\d{5}(?!\d)")
CUT = "\x01"  # stands where the pincode was: that is where people end an address
STATE = re.compile(r"[\s,.-]*,\s*(?:india|bharat|maharashtra|karnataka|tamil ?nadu|delhi ncr|rajasthan|telangana|uttar pradesh|u\.?p\.?|bihar|haryana|भारत|महाराष्ट्र|कर्नाटक|राजस्थान|तेलंगाना|उत्तर प्रदेश|बिहार|तमिलनाडु|தமிழ்நாடு|இந்தியா)[\s.]*$", re.I)


_DIGIT = re.compile(r"\d")
_HOME_WORD = rx("ni[vw]as|kunj|villas?|bh?a[vw]an|sadan|residency|residences?|heights|enclave|vihar|puram|pura|apartments?|apts?|nagar|colony|society|towers?|greens|layout|phase|sector|road|street|lane|gali|peth|wadi|chawl|estate|complex|building|bungalow|mansion|house",
           "निवास|भवन|कुंज|विहार|नगर|कॉलोनी|सोसाइटी|सोसायटी|अपार्टमेंट|रोड|गली|இல்லம்|நகர்|காலனி|தெரு|ரோடு|அபார்ட்")
_NAME = re.compile(r"[A-Z][\w.'&-]*(?: [A-Z][\w.'&-]*){0,4}")
# "The address is correct, then opposite the temple", "write down Sai Baba temple": not a part of the landmark's name.
_SAID_FIRST = re.compile(r"^\s*(?>(?:(?:address|pata|likh|likho|likhiye|note|landmark|एड्रेस|ऐड्रेस|पता|लिख|लिखो|नोट|लैंडमार्क|முகவரி|அட்ரஸ்)(?![a-z\u0900-\u0963\u0B80-\u0BFF])"
                         r"(?: (?:is|hai|h|lo|do|lijiye|karo|kar lo|correct|sahi|right|theek|thik|than|dhan|thaan|dhaan|है|सही|ठीक|लो|दो|करो|சரி|சரியான|தான்)(?![a-z\u0900-\u0963\u0B80-\u0BFF])){0,4}[\s,:-]*){1,3})", re.I)
_HOUSE_THEN_PLACE = re.compile(r"(.*\d[\w/-]*),? +(\D+)", re.S)
_FLOOR = rf"(?:{NTH}) ?-?(?:{FLOORS})"  # it has to come first, or behind a name: "refused to climb to the fourth floor" is no address
NO_STREET = re.compile(rf"(?:{UNIT.pattern})(?:,? {_FLOOR})?|{_FLOOR}", re.I)  # "flat 8", "ground floor", "flat 8, 2nd floor": only a part of an address
_NUMBER_OR_FLOOR = re.compile(rf"\d|^\W*{_FLOOR}|^\W*(?:(?!(?:the|to|on|at|up|till|did|not|he|she|they|courier|pe|par|tak|nahi|for|my|a)(?![a-z]))[^\s,]+ ){{1,3}}{_FLOOR}\W*$", re.I)


def _label_first(text: str) -> str:
    return NUMBER_FIRST.sub(lambda m: f"flat {m['number']}" if re.search("flat|फ्लैट|பிளாட்|ஃப்ளாட்|ஃபிளாட்", (m["label"] or m["label2"]).lower()) else m["number"], text)


def only_the_pincode(text: str) -> bool:
    """Do they say that the pincode is wrong, and nothing about the rest of the address?"""
    return bool(ONLY_PINCODE.search(text)) and not _OF_THE_ADDRESS.search(text.lower())


def starts_an_address(text: str) -> bool:
    """"Shanti Niwas, Kothrud": names of places with a comma, and no house number yet."""
    parts = [part.strip(" .") for part in text.split(",")]
    return len(parts) > 1 and (bool(_HOME_WORD.search(text.lower())) or all(_NAME.fullmatch(part) for part in parts))


def _house_before(place: str) -> tuple[str, str]:
    """"Makan no 45 gali no 3 shiv mandir (ke paas)", written without a comma: the house, and then the landmark."""
    m = _HOUSE_THEN_PLACE.fullmatch(place.strip())
    return (m[1], m[2]) if m and names_a_house(m[1]) and names_a_place(m[2]) else ("", place)


def find_address(text: str, city: str = "", expected: bool = False) -> tuple[dict[str, str], str]:
    """Return (what was found of line1 / landmark / pincode, the text that was not address)."""
    found: dict[str, str] = {}
    text = re.sub(r"\s*[()]\s*", ", ", PHONE.sub(" ", text))
    if m := best_pincode(text):
        found["pincode"] = re.sub(r"\D", "", m[1] or m[2])
        before, after = (PIN.sub(lambda other: "" if other[1] or len(re.sub(r"\D", "", other[2])) >= 5 else other.group(), part)
                         for part in (text[:m.start()], text[m.end():]))
        text = re.sub(r"(\d)(\s*[.!?])(?=\s+[^\W\d_])", "\\1\n", f"{before}\n{CUT}\n{after}")  # "Flat 8. Rose Villa"
    a_number = _NUMBER_OR_FLOOR if expected or found else _DIGIT  # "second floor, Shalimar Tower" is one when we asked for it, or beside a pincode
    for pattern in LANDMARK:
        if m := pattern.search(text):
            house, place = _house_before(m[1])
            landmark, talk = part_talk(place)
            talk = f"{house}, {talk}" if house and talk else house or talk
            if (landmark := tidy(_SAID_FIRST.sub("", landmark))) and not (ONLY_A_HOME.fullmatch(landmark) or A_KIND.fullmatch(landmark)) and place_in(landmark) not in ("", NONE):  # "there is a shop below the building"
                found["landmark"] = landmark
                text = f"{text[:m.start()]}, {talk}{text[m.end():]}" if talk else text[:m.start()] + text[m.end():]
                break
    parts = re.split(r"([,.;।\n\x01])", text) if LANDMARK_WORD.search(text) else []
    says_none = [bool(LANDMARK_WORD.search(part)) and place_in(part) == NONE for part in parts]  # "koi landmark nahi hai"
    has_none = any(says_none) and "landmark" not in found
    text = "".join(part for part, none in zip(parts, says_none, strict=True) if not (none or LANDMARK_WORD.fullmatch(part.strip()))) or text

    text = NUMBER_IS.sub(r"\1 ", _label_first(text))
    text = NUMBER_THEN_IS.sub(lambda m: m[2] if m[1].lower() in ("ghar", "makan", "house", "घर", "मकान") else f"{m[1]} {m[2]}", text)
    # "I'm at 22, Palm Grove Road" is no time, and "come at 5, please" is one
    text = AT_NUMBER.sub(lambda m: m.group() if m[1] and (has_time(m[1].lower()) or is_talk(m[1].lower())) else "", text)
    pieces: list[tuple[str, str, str]] = []  # (as they wrote it, what of it may be the address, the talk around that)
    chosen: list[int] = []                   # the ones that belong to the address
    after_a_stop: set[int] = set()           # the first of a new sentence
    in_capitals = bool(re.search(r"(?<=[\w,.:\n] )[A-Z][a-z]", text))  # "Orchid Greens", and not "sorry for the trouble"
    for n_part, part in enumerate(text.split(CUT)):
        complete = n_part and any(re.search(r"\d", pieces[n][1]) for n in chosen)  # and now comes what they wrote after the pincode
        for stop, sentence in zip(["", *SENTENCE.findall(part)], SENTENCE.split(part), strict=True):
            first = len(pieces)
            if stop.strip():
                after_a_stop.add(first)
            for piece in (sentence.split(",") if sentence else []):
                before, colon, after = piece.partition(":")
                if colon and not re.search(r"\d", before):  # "Tomorrow evening to my new place: 21 Hill Road"
                    pieces.append((before, "", before))
                    piece = after
                street, talk = part_talk(piece)
                pieces.append((piece, street, talk))
                if COURTESY.fullmatch(piece.lower().strip(" .!-")) or not WORDS.search(street):
                    continue  # this "ok" may be the yes we are waiting for
                if (said := says_a_name(street, in_capitals)) and not re.search(r"\d", street):
                    street = said[1]  # "the building name is Rose Villa"
                    pieces[-1] = (piece, street, talk if street else piece)
                    if not street:
                        continue  # "the road is dug up"
                low = HOW_OFTEN.sub(" ", street.lower())
                if ONLY_A_HOME.fullmatch(LEAD_IN.sub("", low).strip(" .!-")):
                    continue  # "new house, flat 8": the address is what follows
                digits, named, has_day = a_number.search(low), ADDRESS_WORD.search(low), has_time(low)
                if COMPLAINT.search(low) and not digits or NOT_ADDRESS.search(low) and not named or HOW_IT_IS.search(low) and not digits:
                    continue
                if has_day:
                    digits = a_number.search(A_DATE.sub(" ", CLOCK.sub(" ", low)))  # "on Friday after 5" has no house number
                if digits and not names_a_house(low) and (TALKING.search(low) or STORY.search(low) or CAME.search(low)):
                    continue  # "my neighbour on the 3rd floor will take it"
                # Once an address has started, later parts belong to it: "Flat 302, Shanti Nivas, Andheri".
                goes_on = bool(chosen) and (chosen[-1] == len(pieces) - 2 and chosen[-1] >= first if complete else True)
                if (digits and not complete) or not has_day and (named or (goes_on and not TALKING.search(low))):
                    chosen.append(len(pieces) - 1)
            if chosen and chosen[-1] >= first and not any(a_number.search(pieces[n][1]) for n in chosen):
                low = LEAD_IN.sub("", sentence).lower()
                if expected and STREET.search(low) and len(WORDS.findall(low)) > 1 and not (
                        COMPLAINT.search(low) or NOT_ADDRESS.search(low) or HOW_IT_IS.search(low) or QUESTION.search(low) or NEW_ADDRESS.search(low) or STORY.search(low)):
                    chosen = [n for n in range(first, len(pieces)) if WORDS.search(pieces[n][1]) and not has_time(pieces[n][1].lower())]
                else:
                    chosen = []  # "The address is wrong." mentions an address but is not one
    chosen = _after_the_story(pieces, chosen)
    while chosen and chosen[0] and chosen[0] not in after_a_stop and len(chosen) < 9 and (name := _name_of_a_building(pieces[chosen[0] - 1], in_capitals)):
        chosen.insert(0, chosen[0] - 1)
        pieces[chosen[0]] = (name, name, "")
    other = [talk if n in chosen else piece for n, (piece, _, talk) in enumerate(pieces)]
    line1 = ", ".join(pieces[n][1].strip() for n in chosen)
    line1, corrected = NOT_THIS.subn(", ", LEAD_IN.sub("", line1))
    line1 = _from_the_number(LEAD_IN.sub("", line1.strip(" ,.")) if corrected else line1)
    if corrected:  # "flat number 12 nahi 21 hai. 21, Shyam Kunj"
        line1 = re.sub(r"\s+(?:hai|है)(?=\s*,)", "", TWICE.sub("", re.sub(rf"({_LABEL}) (?:{_NUMBER})?\s*,\s*(?=\d)", r"\1 ", line1, flags=re.I)))
    line1 = tidy(line1)
    while (shorter := STATE.sub("", line1)) != line1:
        line1 = shorter
    if city:
        line1 = tidy(re.sub(rf"(?:,\s*|(?<=[\w)])(?<! old)(?<! new)(?<! near)(?<! greater)\s+){re.escape(city)}\s*$", "", line1, flags=re.I))
    if (re.search(r"\d", line1) or chosen) and re.search(r"[^\W\d_]", line1):
        found["line1"] = line1
    if has_none and found:
        found["landmark"] = NONE
    return found, ", ".join(piece.strip() for piece in other if piece.strip())


FULL_ADDRESS = rx(r"(?:full|complete|whole|entire|correct|right|exact|proper|actual|new|poora|pura|sahi|naya|muzhu|sariyana|pudhu) (?:delivery )?(?:address|pata)|"
                   r"it (?:should|must|has to|is supposed to) be|now (?:we|i)(?:'re|'m)?|(?:we|i) (?:are |am )?now|(?:ab|abhi) (?:hum|ham|main?)|ippo(?:dhu)? naa?n(?:ga)?",
                   "(?:पूरा|सही|नया) (?:पता|एड्रेस)|(?:अब|अभी) (?:हम|मैं)|(?:முழு|சரியான|புது|புதிய) (?:முகவரி|அட்ரஸ்)|இப்போ(?:து)? நா(?:ங்க|ன்)")
# "He rang at flat 12 but my flat is 22": what counts is the second one.
BUT = re.compile(r"^(?P<told>.*\d.*?)(?:(?<![a-z])(?:but|lekin|magar|whereas|jabki|aana|aanal)(?![a-z])|लेकिन|मगर|जबकि|ஆனா(?:ல்)?(?![\u0B80-\u0BFF]))\s+(?P<right>.*\d.*)$", re.I)


def _after_the_story(pieces: list[tuple[str, str, str]], chosen: list[int]) -> list[int]:
    """"He was looking for number 40 but we are at 14. So the full address is 14, Hill Road": without what they tell first."""
    numbers = [n for n in chosen if re.search(r"\d", pieces[n][1])]
    if numbers and (m := BUT.match(pieces[numbers[-1]][1])):
        last = numbers[-1]
        pieces[last] = (pieces[last][0], m["right"], f"{m['told']} {pieces[last][2]}")
        return [n for n in chosen if n >= last]
    start = next((n for n in numbers[:0:-1] if FULL_ADDRESS.search(f"{'' if pieces[n - 1][1] else pieces[n - 1][0]} {pieces[n][0]}".lower())), None)
    if start is None and (told := [n for n in numbers if STORY.search(LEAD_IN.sub("", pieces[n][1]).lower())]):
        start = next((n for n in numbers if n > told[-1]), None)
    return chosen if start is None else [n for n in chosen if n >= start]


# What stands right before the house number is the name of a building, unless one of these words is in it.
NO_BUILDING = set("""
    a an all also am and any are as at back be been below but by can could day did do does down each every for from full get give given go got had has have he her here his how i if in info into is it its just know last let like
    live lives long look made make many me mine more most much must need never new next no nor not now of off old on once one only or other our out over own per please ready right same say see send she should so some soon still such sure
    take tell than that the their them then there these they thing this those time to told too two until up us use very was way we well were what when where which while who why will wish with would yes yet you your
    actually again already alone always apology apologies attention bad because before after between boss
    january february march april may june july august september october november december big small narrow wide closed open blocked broken locked dug damaged flooded far gated safe dark clean dirty buddy call called cash change changed check clear cod complete contact correct customer dear delivery deliver delivered delivery details detail
    different done driver email emergency exact exactly extra final first follows following friend glad good got great guy guys hearing hey hi hold home said says house husband information kindly listen locality location madam mail main mam message mistake
    mobile mom mother dad father sister brother wife son daughter uncle aunty family parents name named noted number office okay online oops order parcel package paid payment people perfect permanent person phone pin pincode place prepaid problem
    quick quickly read really receive received redirect reference regards residence respected resident rider sec second shipment shipping shop sir sis someone sorry support team temporary thanks thing trouble try typo understood upi urgent urgently
    wait waiting wanted week welcome wise work working worry worries write writing wrong yours fyi btw asap important confused confusion inconvenience mention mentioned noted previous earlier security guard watchman neighbour neighbor
    aap aapka aapko abhi achha acha accha agar andar apna apne apni are arre arey aur baad baar baat bahar bas bata batana batao batata batati bataya bhabhi bhai bhaiya bhejo bhi bhool bol bolo call chahiye correct dekh dekhiye dekho dena
    dhanyavad dhyan didi diya dobara dost dubara dukaan dusra doosra ek ekdum fir galat galti gaya gayi ghar haan hai hain ham hamara hamare hamari ho hoga hu hum idhar isi jaldi jara zara jaruri zaroori zaruri ji kaam kal kar karna karo karta
    ke khud ki kindly kijiye kiya ko koi kripya kya le lekin likh likhna likho lijiye lo log maaf mai main makan mera mere meri mujhe mummy nah nahi naya naye nayi niche neeche note number office papa pata pehle pehla phir phone please poora
    poori pura puri purana purani raha rahi rehta rehte sab saab sahab sahi samajh se shukriya sir suniye suno sun taaki tak tension theek thik thoda to toh turant udhar wahan wala wale wali wo woh yaar yaad yahan ye yeh zyada
    akka amma anna anga appa avasaram correct dhan dhaan enga ennoda enoda idhu inga inge innum ippo irukku kelunga konjam mannichidunga mannikkavum marubadiyum meendum nalla naan naanga nandri paarunga paaru pannunga pathukonga podunga pottuten
    badalna badla badli badal shift shifted moved maaritom maaritten maarittom maarittom mathanum maathanum बदलना बदला बदल बदली शिफ्ट மாறிட்டோம் மாறிட்டேன் மாறிவிட்டோம் மாத்தணும் மாற்றணும்
    ezhudhikonga ezhuthikonga mannikkanum moodi irukkum irukku irukum irukken iruken periya chinna
    kisi kisko sabko sabhi patli patla choti chhoti chota chhota badi bada band khula khuli tooti toota pooch puch sakte sakta milega milti rakho rakhna
    romba sari seri sariya solren sollren solluren soldren solren sollunga thambi thappa thappu thirumba udane unga veedu veetu venum
    अगर अच्छा अपना अपने अपनी अब अभी अरे अर्जेंट आप आपका आपको और एक ऑफिस कर करो का कि की कीजिए कीजिएगा कृपया के को कोई क्या गया गलत गलती घर जगह जरा जरूरी जल्दी जी डिटेल डिटेल्स तक तो था थी थे थैंक्यू दीजिए दीदी दुकान दूसरा दे देखिए देखो देना दो
    दोबारा धन्यवाद ध्यान नंबर नम्बर नया नई नये नहीं ना नाम नीचे नोट पता पर पहले पार्सल पुराना पूरा पूरी फिर फोन बता बताता बताती बार बाहर भाई भी भूल भेज मकान मम्मी माफ माफ़ मुझे में मेरा मेरी मेरे मैं यह यहाँ यहां यार याद ये रहा रही रहे लिख लिखिए लिखो लीजिए ले लेकिन लो
    वहाँ वहां वाला वाली वाले वो शुक्रिया सब समझ सर सही साहब सुनिए सुनो से हम हमारा हमारी हमारे हाँ हां ही हूँ हूं है हैं हो
    அக்கா அங்க அங்கே அண்ணா அது அப்பா அம்மா அவசரம் அவசரமா ஆபீஸ் ஆம் ஆமா ஆமாம் ஆனா ஆனால் இங்க இங்கே இது இதோ இப்போ இப்போது இருக்கு என் என்ன என்னோட எங்க எங்கள் எண் எழுதிக்கோங்க எனக்கு ஒரு கீழே கேளுங்க கொஞ்சம் கொஞ்சம் சரி சரியான சார் சொல்றேன் சொல்கிறேன் தப்பா தப்பு தம்பி தயவுசெய்து திரும்ப
    நம்பர் நல்லா நன்றி நான் நாங்க நாங்கள் நீங்க நோட் பண்ணிக்கோங்க பண்ணுங்க பாருங்க பார்சல் புது புதிய பெயர் போன் போட்டுட்டேன் மறுபடியும் மன்னிக்கவும் மன்னிச்சிடுங்க மீண்டும் முகவரி முழு ரொம்ப வணக்கம் விவரம் வீடு வீட்டு வேணும் வேற வேறு""".split())
_HOME = r"(?:(?:rented|rental|own|kiraye ka|kiraye ki) )?(?:house|home|flat|place|building|society|apartments?|office|shop|ghar|makan|dukaan|घर|मकान|फ्लैट|बिल्डिंग|सोसाइटी|ऑफिस|दुकान|வீடு|வீட்டு|வீட்டுக்கு|ஆபீஸ்)"
_NEW = r"(?:my|our|the|a|new|old|other|another|mera|mere|hamara|hamare|naya|naye|nayi|dusra|doosra|मेरा|मेरे|हमारा|हमारे|नया|नए|नये|दूसरा|என்|எங்க|எங்கள்|புது|புதிய)"
ONLY_A_HOME = re.compile(rf"(?:{_NEW} )*{_HOME}(?: (?:is|hai|h|है|hain|இது|இதுதான்))?", re.I)
MY_HOME = re.compile(rf"^(?:(?:{_NEW} )*{_HOME}|(?:my|our|mera|hamara) )(?: (?:is|in|at|on))*(?=\s\S)\s*", re.I)
# "The building name is Rose Villa", "road ka naam Hill Road hai". "The road is dug up" names nothing.
KINDS = {
    "street": r"street|road|gali|galli|lane|theru|teru|salai|saalai|veedhi|गली|सड़क|रोड|தெரு|ரோடு|சாலை",
    "building": r"building|bldg|society|apartments?|complex|tower|kattidam|बिल्डिंग|सोसा[इय]टी|अपार्टमेंट|कॉम्प्लेक्स|பில்டிங்|அபார்ட்மெண்ட்|சொசைட்டி|கட்டிடம்",
    "area": r"area|colony|locality|layout|mohalla|इलाका|कॉलोनी|मोहल्ला|ஏரியா|பகுதி|காலனி"}
A_NAME = re.compile(
    r"^(?:(?:no|sorry|actually|oh|ok|okay|yes|haan|but|and|aur|please|pls|the|my|our|new|correct|right|mera|hamara|naya|sahi|जी|हाँ|और|मेरा|हमारा|सही|नया|ஆனா|என்|எங்க|எங்கள்|சரியான)[\s,]+)*"
    rf"(?:{'|'.join(f'(?P<{kind}>{words})' for kind, words in KINDS.items())})(?P<name>(?: (?:ka|का))? (?:name|naam|peyar|peya?ru?|peru|per|नाम)| பெயர்| பேர்| பேரு)?"
    r"\s*(?P<says>(?:(?:is|hai|to|ko|should be|will be|has to be|must be)(?![a-z])|है|को|:|=)\s*)*(?P<value>.+?)(?P<hai> (?:hai|h|he|hain|tha|thi|है|हैं|था|थी))?$", re.I)
A_KIND = re.compile(rf"{_STARTS}(?:{'|'.join(KINDS.values())}){_ENDS}", re.I)
CALLED = {  # what their names end in
    "street": rx(r"road|rd|street|st|lane|marg|galli|gali|cross|main|salai|theru", "रोड|मार्ग|गली|தெரு|சாலை|ரோடு"),
    "building": rx(r"villa|apartments?|apts?|residency|towers?|heights|society|enclave|complex|house|ni[vw]as|bha[vw]an|kunj|plaza|chawl|gardens?|sadan|mansion|palace|arcade|homes|greens|estate|building|court|manor|terraces?|chambers|castle|nest|haven|abode|mahal|ku[tn]ir|nilayam|illam|bungalow|height|meadows|pride|elite",
                   "विला|अपार्टमेंट|टावर|हाइट्स|सोसा[इय]टी|निवास|भवन|कुंज|सदन|बिल्डिंग|कोर्ट|महल|कुटीर|வில்லா|அபார்ட்மெண்ட்|டவர்|இல்லம்|பில்டிங்|நிலையம்|கோர்ட்"),
    "area": rx(r"nagar|colony|layout|vihar|sector|phase|park|puram?|pet|mohalla", "नगर|कॉलोनी|विहार|सेक्टर|मोहल्ला|நகர்|காலனி|புரம்|பேட்டை")}
NAMED = re.compile(r"(?:^|\s)(?:in|at|to|is|called|named)\s+((?:The )?[A-Z][\w'.]*(?:\s(?:of |and )?[A-Z][\w'.]*){0,3})$")
SMALL = {"of", "the", "and", "by", "at", "on", "n"}  # in a name with capitals: "House of Lords"
I_AM = re.compile(r"(?<![a-z])(?:(?:i am|i'?m|im|myself)(?! (?:in|at|on|from)(?![a-z]))|(?:my |the )?name(?: is)?|(?:mera |mere )?naam|en peyar)(?![a-z])|नाम|பெயர்|பேர்", re.I)


def _is_a_name(name: str, in_capitals: bool) -> bool:
    words, low = WORDS.findall(name), name.lower()
    if not 1 <= len(words) <= 4 or not any(len(word) > 2 for word in words) or has_time(low) or is_talk(low):
        return False
    if any(pattern.search(low) for pattern in (COMPLAINT, NOT_ADDRESS, HOW_IT_IS, STORY, TALKING, QUESTION, NEW_ADDRESS)):
        return False
    plain = sum(word.lower() in NO_BUILDING for word in words)
    if in_capitals and re.search("[a-z]", low):
        return plain < len(words) and all(word[0].isupper() or word in SMALL for word in words)
    return not plain


def _name_of_a_building(piece: tuple[str, str, str], in_capitals: bool) -> str:
    """"Orchid Greens" in "we stay at Orchid Greens" and "mai Orchid Greens me rehta hu", or "" if they only talk there."""
    name = tidy(MY_HOME.sub("", LEAD_IN.sub("", piece[1])))
    if in_capitals and (m := NAMED.search(name)):
        name = m[1]
    return name if _is_a_name(name, in_capitals) and not (re.search(r"\d", name) or I_AM.search(piece[1])) else ""


# "Everything is right but", "sab sahi hai bas", "can you change": it comes before the part that they mean.
ONLY_THIS = rx(r"(?:every ?thing|all|rest|else|other|others|sab|sab ?kuch|baa?ki|ellam|ellaam|but|only|just|bas|sirf|except|lekin|par|magar|aana|and|aur|also|change|correct|update|edit|replace|make|fix|write|there is|there'?s|"
               r"a|an|the|small|little|one|mistake|error|thing|wrong|right|sahi|theek|galat|chota|chhota|sa|in|mein|me|address|pata|name|naam|you|your|got|have|has|written|typed|maathunga|mathunga)",
               "सब|कुछ|बाकी|बाक़ी|बस|सिर्फ|लेकिन|मगर|पर|और|बदल|सही|ठीक|गलत|पता|पते|में|नाम|எல்லாம்|மட்டும்|ஆனா|மற்றது|சரி|முகவரி|பெயர்|பேர்|தப்பு|தவறு")


def says_a_name(part: str, in_capitals: bool = True) -> tuple[str, str] | None:
    """("street", "Hill Road") for "the street is Hill Road", ("street", "") for "the road is dug up", None if it says neither."""
    part = part.strip(" ,.:-")
    if (at := A_KIND.search(part)) and is_talk(ONLY_THIS.sub(" ", part[:at.start()].lower())):
        part = part[at.start():]  # "everything is right but the street is Hill Road"
    if not (m := A_NAME.match(part)):
        return None
    kind, name = next(kind for kind in KINDS if m[kind]), tidy(re.sub(r"^(?:the|my) (?=\S)", "", m["value"], flags=re.I))
    low = name.lower()
    if len(WORDS.findall(name)) < 6 and CALLED[kind].search(low) and not (STORY.search(low) or HOW_IT_IS.search(low) or COMPLAINT.search(low)):
        return kind, name  # also "make the road Hill Road"
    if not (m["name"] or m["says"] or m["hai"]):
        return None
    return kind, name if _is_a_name(name, in_capitals) else ""


# "Can you drop it at 9", "mera naya pata likh lo - 88": the words right before the number that no street or house is called.
BEFORE_A_NUMBER = (ASKING | PLAIN | HELLO | PLAIN_DELIVERY | HERE | set("""
    changed likh likho lo lijiye note noted add addr address pata new mera meri mere hamara naya nayi my our wrong right enga en veedu veetu
    लिख लो लीजिए लिखिए लिखो नोट पता नया नई मेरा मेरे हमारा भैया भाई வீடு எங்க என் முகவரி அட்ரஸ்""".split())) - set("home house ghar घर no one".split())
# "3rd Main", "Road No 2", "Sector 12" and "2nd floor" have a number that is not the one of the house.
STREET_NUMBER = re.compile(
    r"\d+ ?(?:st|nd|rd|th)(?![a-z])|\d+ ?-?(?:वीं|वां|वाँ|वी|வது|ஆவது|ஆம்)|"
    r"(?:(?<![a-z])(?:road|rd|street|st|galli|gali|lane|sector|sec|phase|block|ward|cross|main|stage|floor|gate|tower|building|bldg|wing)|गली|सेक्टर|फेज|फेज़|रोड|लेन|वार्ड|ब्लॉक|தெரு|செக்டர்|பிளாக்)"
    r"\.?(?: ?(?:number|num|no|नंबर|नं|எண்|நம்பர்)\.?)? ?-? ?\d+[a-z]?(?![a-z\d])", re.I)
# "It's 45/2", "ghar ka number 45 hai", "45": a house number, and nothing else.
_ONLY_A_NUMBER = re.compile(
    rf"\W*(?:(?:it'?s|it is|is|my|mera|mere|hamara|the|so|ok|sorry|actually|that'?s|this is|ghar|makan|house|en|enga|veetu|veettu|मेरा|हमारा|मेरे|घर|मकान|यह|என்|எங்க|வீட்டு) )*"
    rf"(?:{_NUMBER} ?)?(?:(?:is|hai|है) )?[:=-]? ?(?P<number>{_UNIT_NO})(?: {_NUMBER})?(?: (?:hai|h|है|only|hi|please|pls|plz|sir|ji|bhai|dhaan|than|தான்))*\W*", re.I)


def house_number(text: str) -> str:
    """Their house number, if they sent that alone."""
    m = None if dates_in(text.lower()) else _ONLY_A_NUMBER.fullmatch(_label_first(" ".join(normalise(text).split())))
    return m["number"] if m and len(re.sub(r"\D", "", m["number"])) < 6 else ""


def names_a_house(line1: str) -> bool:
    return bool(re.search(r"\d", STREET_NUMBER.sub(" ", line1)))


FIRST_NUMBER = re.compile(rf"(?:(?<![a-z])(?:flat|house|door|plot|shop|room|makan|ghar|h|d|no|number|फ्लैट|मकान|घर|दुकान|கதவு|வீட்டு|பிளாட்)[ .]*(?:(?:no|number|num|ka number|नंबर|का नंबर|எண்|நம்பர்)[ .]*)?)?(?<![\w/-])(?!(?:it|at|is|to|my|on|in|of|by|hu|ho|me|pe|ka|ki|ke|ko|lo|so|am|we|us|ab|hi|ye|do|en)[ -]){_UNIT_NO}", re.I)


def _from_the_number(line1: str) -> str:
    if (m := FIRST_NUMBER.search(line1)) and (lead := line1[:m.start()].lower().replace("'", "")) and "," not in lead:
        words = WORDS.findall(lead)
        if words and len(words[-1]) > 1 and words[-1] in BEFORE_A_NUMBER:  # not the wing in "H - 702"
            return line1[m.start():]
    return line1


def has_time(text: str) -> bool:
    text = plain_numbers(fix_typos(text))
    return bool(find_day(text) or find_slot(text))


TAMIL_END = re.compile(r"[\u0B80-\u0BFF]*")  # it adds endings to the words that we look for: "காலைல"
A_DATE = re.compile(r"(?<!\d)\d{1,2}(?:st|nd|rd|th)(?![a-z])(?! (?:floor|main|cross|street|st|road|rd|block|phase|stage|avenue|lane|sector|wing))|(?<!\d)\d{1,2} ?(?:tarikh|tareekh|तारीख|ஆம் தேதி|தேதி)")
AT_NUMBER = re.compile(rf"(?<![a-z])at (?=\d{{1,4}}[a-z]?(?:/\d+)?(?:\s*,\s*([^,.;।\n\x01]+)| [^,.;।\n\x01]*?(?:{STREET.pattern})))", re.I)


def part_talk(piece: str) -> tuple[str, str]:
    """("Baner Road", "tomorrow evening please"): when to come, or what to do, at either end is not part of the address."""
    piece, talk = " ".join(piece.split()), ""
    low = DAY_IN_A_NAME.sub(lambda m: "." * len(m.group()), piece.lower())
    dated = dates_in(low)
    for start, end in dated:
        low = low[:start] + "aaj".ljust(end - start) + low[end:]  # "31 Dec" is a day too
    times = sorted([*dated, *((m.start(), TAMIL_END.match(low, m.end()).end())
                              for rx in (*WEEKDAYS, *(p for _, p in RELATIVE), *SLOT_WORDS.values(), CLOCK) for m in rx.finditer(low))])
    times = times[:6] + times[6:][-6:]  # nobody names more than that
    if (start := next((start for start, _ in times if is_talk(low[start:])), None)) is not None:
        piece, talk = piece[:start], piece[start:]
    elif (end := next((end for _, end in reversed(times) if is_talk(low[:end])), None)) is not None:
        piece, talk = piece[end:], piece[:end]
        if not (re.search(r"\d", piece) or ADDRESS_WORD.search(piece.lower())):  # "kal shaam tak bhijwa do"
            piece, talk = "", f"{talk}{piece}"
    while m := TAIL.search(piece, max(0, len(piece) - 120)):  # word by word from the end: a long row of "hi hi hi" must not take seconds
        piece, talk = piece[:m.start()], f"{talk} {piece[m.start():]}"
    if not re.search(r"\d", piece) and is_talk(piece.lower()):
        piece, talk = "", f"{talk} {piece}"
    return piece, talk.strip()


def is_talk(text: str) -> bool:
    """Only words that people write around a day or a wish, and so nothing that belongs to an address."""
    return not besides_yes(CLOCK.sub(" ", text)) - HELLO - ASKING - PLAIN_DELIVERY - HERE - {"?"}


def may_hold_address(text: str) -> bool:
    """
    Could this hold an address, or any number? True when in doubt: a street or a
    house name cannot be masked the way a phone number can.
    """
    low = normalise(text).lower()
    return bool(re.search(r"\d", low) or ADDRESS_WORD.search(low) or any(pattern.search(low) for pattern in LANDMARK))


def tidy(part: str) -> str:
    part = re.sub(r"\s*,(?:\s*,)*\s*", ", ", re.sub(r"\s+", " ", part))
    part = re.sub(r"(?:\s+(?:hai|please|pls|है|and|aur|और))+[\s,.]*$", "", part.strip(" ,.;:-"), flags=re.I)
    return part.strip(" ,.;:-")
