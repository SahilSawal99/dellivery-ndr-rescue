"""
Where is the address in what the customer wrote? Its house and street, landmark and pincode, in all four languages, and
what of the message is something else: "Flat 8, Rose Villa, Baner Road, near SBI ATM, 411045. Come tomorrow evening".

`find_address()` is called by understand.py. The customer sees what it found before anything is saved.
"""
import re

from .agreed import PLAIN_DELIVERY, besides_yes
from .numerals import dates_in, plain_numbers
from .when import DAY_IN_A_NAME, RELATIVE, SLOT_WORDS, WEEKDAYS, find_day, find_slot
from .words import ASKING, HELLO, PLAIN, QUESTION, WORDS, fix_typos, normalise, rx

# "The address is wrong", "I want to change my address": they have not sent the right one yet, so we ask for it.
_FAMILY = r"(?:parents?|sister|brother|friend|uncle|aunt\w*|mother|father|mom|dad|son|daughter|cousin|in-?laws?)"
NEW_ADDRESS = rx(rf"(?:i|we)(?:'ve| have| had)? (?:\w+ )?(?:moved|shifted|relocated)(?! (?:it|the|my|this|your))|(?:moved|shifted|relocated) (?:(?:to|from)(?! (?:the |next |this )?(?:\w+day|tomorrow|tmrw|morning|afternoon|evening|night|kal|parso|\d))|house|home|flat)|(?:ghar|makan|flat|room) (?:\w+ )?(?:badal|shift) (?:li|di|ga|gy|ho|kar|ch)\w*|shift ho ga?y\w*|"
                  r"(?:dusr[aei]|doosr[aei]|nay[aei]|alag|kisi aur) (?:colony|jagah|ghar|makan|flat|area|society|building|mohall[ae]|galli?)(?! (?:ka (?:pata|address)|se))|(?:to|at|in) (?:a |the |another )?(?:different|other|new) (?:place|house|home|flat|area|city|building)|"
                  rf"(?:send|deliver|bring|drop|ship)(?: (?:it|this|that|(?:the|my) (?:parcel|order)|parcel|order))?(?: off)? (?:to|at) (?:my |our |the )?(?:(?:office|shop|store|workplace|clinic|hostel|college|factory)|{_FAMILY}'?s?'? (?:place|house|home|flat|address|office|shop))|"
                  r"(?:change|update|correct|edit|give|send|share|add) (?:you |my |the |an? )?(?:(?:new|different|another|other|correct|right|delivery) )*address|"
                  r"(?:new|different|another|other|wrong|incorrect|old) address|address (?:is |was |has )?(?:been )?(?:changed?|different|wrong|incorrect|old|not (?:right|correct))|"
                  r"(?:address|pata) (?:\w+ )?(?:change|badal\w*|galat|alag|naya|purana|missing|incomplete|adhura|tha?ppu|maa?tha?\w*|(?:sahi|theek) nah?i?n?)|(?:naya|dusra|doosra|alag|galat|purana) (?:address|pata)|"
                  r"(?:house|flat|door|plot|makan|ghar)(?: ka)? (?:number|no\.?|num) (?:\w+ )?(?:missing|wrong|incomplete|galat|tha?ppu|not there|left out|(?:reh|chh?ut) ga?y\w*|nah?i?n?)|(?:forgot|missed) (?:the |my )?(?:house|flat|door) (?:number|no)",
                  r"(?:घर|मकान|फ्लैट) (?:\S+ )?बदल|शिफ्ट हो ग|(?:दूसर[ीेा]|नई|नए|नये|अलग|किसी और) (?:कॉलोनी|जगह|घर|मकान|फ्लैट|सोसाइटी|बिल्डिंग|मोहल्ले)(?! से)|வேற (?:வீடு|வீட்டு|இடம்|இடத்து|ஏரியா)|வீடு (?:\S+ )?(?:மாறி|மாத்தி|மாற்றி)|"
                  r"(?:मकान|घर|फ्लैट) (?:का )?न(?:ंब|म्ब)र (?:\S+ )?(?:छूट|गलत|ग़लत|रह गय|नहीं)|வீட்டு (?:நம்பர்|எண்)\S* (?:\S+ )?(?:விட்டு|தப்பு|தப்பா|தவறு|இல்ல)|"
                  r"அட்ர[ஸெ]\S* (?:\S+ )?(?:மாற்ற|மாத்த|மாறி|தப்பு|தப்பா|தவறு)|पता (?:\S+ )?(?:अधूरा|बदल|गलत|ग़लत|अलग|नया|पुराना|(?:सही|ठीक) नहीं)|(?:नया|दूसरा|अलग|गलत|ग़लत|पुराना) पता|"
                  r"முகவரி\S* (?:\S+ )?(?:மாற்ற|மாறி|தவறு|தப்பு|பழைய)|(?:புதிய|வேறு|வேற|தவறான|பழைய) முகவரி")

# "Yes, we have shifted to Noida", when we had read their new address out to them: it says why that one is right.
_ON = r"(?:(?! (?:but|and|so|lekin|par|aur|magar|please|pls)(?![a-z])| (?:लेकिन|और|मगर)|(?: ஆனா))[^.,;:!?।\n])*"
MOVED = re.compile(
    rf"(?<![a-z])(?:(?:because|since|as|cause) )?(?:i|we)(?:'ve| have|'m| am|'re| are)? (?:\w+ ){{0,2}}?(?:moved|shifted|relocated|live|living|stay|staying)(?![a-z]){_ON}|"
    rf"(?<![a-z])(?:(?:ab|abhi|main|mai|hum|ham|log|kyu?n?ki) )+(?:[a-z]+ ){{0,3}}?(?:(?:shift|move) (?:ho|kar)|(?:mein|me|main) re?ht[aei])(?![a-z]){_ON}|"
    rf"(?:(?:अब|अभी|मैं|हम|लोग|क्योंकि) )+(?:[^\s.,]+ ){{0,3}}?(?:(?:शिफ्ट|मूव) हो|में रहत){_ON}|"
    rf"(?<![a-z])(?:(?:naan|naanga|ippo|ippodhu) )+(?:[a-z]+ ){{0,3}}?(?:maari[td]\w+|iruk+[eo]\w+){_ON}|"
    rf"(?:(?:நான்|நாங்க|நாங்கள்|இப்போ|இப்போது) )+(?:[^\s.,]+ ){{0,3}}?(?:மாறிட்|மாறிவிட்|இருக்கே|இருக்கோ|வசிக்){_ON}", re.I)

NO_OTHER_ADDRESS = rx(r"only (?:\w+ )?(?:address|one|place)|no (?:other|another|different) (?:address|place)|(?:do not|don'?t|dont) have (?:any |an )?(?:other|another)|"
                       r"(?:aur|dusra|doosra|dusri) (?:\w+ )?(?:\w+ )?nah?i?n?|yahi (?:ek |ek hi )?(?:address|pata)|vera (?:address )?illa",
                       r"(?:दूसरा|और|अन्य) (?:\S+ ){0,2}नहीं|यही (?:एक )?पता|வே(?:று|ற) (?:\S+ )?இல்ல|இது(?: மட்டும்|தான்| ஒண்ணு)")

# Where a word starts and ends, in all four languages. To Python a Hindi or Tamil vowel sign is no letter, so with \b
# alone "ला" (bring) would be cut off "पटियाला", and "हम" (we) off "हमीरपुर".
_STARTS, _ENDS = r"(?<![^\W\d_])(?<![\u0900-\u0963\u0B80-\u0BFF])", r"(?![^\W\d_]|[\u0900-\u0963\u0B80-\u0BFF])"

ADDRESS_WORD = rx(r"address|pata|flat|house|plot|door|shop|h\.? ?no|nagar|road|street|colony|apartments?|sector|lane|society|"
                   r"cross|layout|block|tower|building|gali|mohalla|village|enclave|residency|extension|floor|landmark|pin ?code|pin|"
                   r"wing|c/o|care of|phase|chowk|peth|heights|villa|marg|vihar|bha[vw]an|ni[vw]as|complex|plaza|chawl|hostel|estate|bungalow|quarters",
                   r"पता|मकान|फ्लैट|नगर|रोड|गली|कॉलोनी|पिन|लैंडमार्क|मंज़?िल|फ्लोर|अपार्टमेंट|बिल्डिंग|सोसा[इय]टी|முகவரி|வீட்டு எண்|தெரு|நகர்|பின்\s?கோடு|சாலை|மாடி|தளம்|அபார்ட்மெ[\u0B80-\u0BFF]*|பிளாட்")
PIN_LABEL = r"(?:pin ?code|pin|पिन ?कोड|पिन|பின் ?கோடு|பின்)"
PIN = re.compile(rf"{PIN_LABEL}\s*(?:is|hai|no\.?|number|है|:|-|=)*\s*(\d[\d ]{{1,8}}\d)|(?<![\d-])(\d{{3}} \d{{3}}|\d{{4,8}})(?![\d-])", re.I)
SENTENCE = re.compile(r"(?<=[^\W\d_]{3})[.!?]+\s+|(?<=\b(?:do|ho|me|hu|lo|go|it|is|us|ok|wo|vo|he))[.!?]+\s+|(?<=\bh)[!?]+\s+|(?<=[\u0900-\u0D7F])[.!?]+\s*|[।\n]+")
COMPLAINT = rx(r"wrong|galat|incorrect|missing|not (?:right|correct)|(?:sahi|theek) nah?i?n?|nah?i?n? mil\w*|incomplete|adhura|went|chala gaya|poi?yittaa?r?\w*",
                "गलत|ग़लत|अधूरा|सही नहीं|चला गया|தவறு|தவறான|சரியில்லை|போயிட்ட|போய்ட்ட|போய்விட்ட")
COURTESY = re.compile(r"(?:thanks?|thank you|please|ok|okay|hai|hi|hello|dhanyavad|shukriya|है|धन्यवाद|நன்றி)?")
# "Rose Villa, MG Road" has no number but is an address; "the address is wrong" is not.
STREET = rx(r"road|rd|street|st|nagar|colony|apartments?|sector|lane|society|cross|layout|enclave|residency|villa|marg|vihar|gali|mohalla|salai|theru",
             "रोड|मार्ग|गली|कॉलोनी|नगर|मोहल्ला|अपार्टमेंट|தெரு|நகர்|சாலை")
UNIT = re.compile(r"(?:(?:flat|house|h|door|d|plot|shop|room|makan|ghar|फ्लैट|मकान|வீட்டு|கதவு)\.? ?)?(?:(?:no|number|num|नंबर|நம்பர்|எண்)\.? ?)?[a-z]?[ -]?\d+[ -]?[a-z]?(?:[/-]\d+[a-z]?){0,3}", re.I)
# "Sorry, I typed 5 digits" and "I called 3 times" have a number in them, but no address.
NOT_ADDRESS = rx(r"digits?|typ(?:o|ed|ing)|miss(?:ed|ing)|mistake\w*|extra|zyada|jyada|ch+h?u?t\w* ga?y\w*|(?:lag|reh|rah) ga?y\w*|call(?:s|ed|ing)?|phone[ds]?|times|"
                  r"hours?|minutes?|mins?|ghant[ea]|baa?r|wait\w*|paid|rupees|rs\.? ?\d+|percent|order(?:s|ed)?|nobody|no one",
                  "अंक|ज़्यादा|ज्यादा|छूट गय|रह गय|गलती|कॉल|फ़ोन|फोन|घंटे|मिनट|बार |இலக்க|தப்பா|விட்டு போச்|கால் |போன் |தடவை|மணி நேர")
LEAD_IN = re.compile(
    r"^\s*(?:(?:(?:my|the|new|old|main|our)(?! (?:road|rd|street|colony|nagar|residency|enclave|apartments?|society|towers?|heights|villa|market|bazaa?r|chowk|layout|lane|cross|park|town|city|plaza|complex|gardens?|estate|area)(?![a-z]))|"
    r"yes|ok|sorry|no(?!\.? ?\d)|haan|nahi|please|pls|plz|kindly|note|sir|and|mera|hamara|full|correct|complete|sahi|naya|poora|pura|(?:address|pata|ye|yeh|naya) h(?= ?[-:,])|likho|likhiye|likhna|note kar\w*|"
    r"address|pata|it|is|its|hai|ye|yeh|should be|wrong|galat|update|change|karn[ai](?: (?:h|hai|tha))?\.?|to|deliver|send|at|i|live|stay|we|am|hum|hi|hello|use|this|bhai|bhaiya|गलत|தவறு|मेरा|नया|सही|पूरा|पता|है|लिखिए|लिखिये|लिखो|लिखें|लिख लीजिए|नोट|यह|என்|புதிய|சரியான|முகவரி|"
    r"one(?='s| is| hai| ?[:,-])|that|there|here|you|go|are|have|has|been|just|recently|actually|now|shifted|moved|relocated|living|lives|staying|stays|residing|reside|located|so|then|in|for|as|right|current|currently|present|permanent|updated|corrected|parcel|order|bring|drop|come|make|"
    r"redirect|re-?route|divert|forward|ship|should|must|needs|go|goes|new one|correct one|"
    r"wal[ai]|ghar(?= (?:hai|h|ka (?:address|pata))(?![a-z]))|ka|ko|ab|abhi|mai|reht[aie]|hu|hoon|hain|kal|en|enga|enoda|naan|naanga|idhu|idhuth?aan|idhudhaan|ithu|pudhu|मैं|हम|हमारा|मेरे|मेरी|घर(?= (?:है|का पता))|का|को|अब|ये|हैं|वाला|रहता|रहती|रहते|हूँ|हूं|எங்க|எங்கள்|நான்|நாங்க|வீடு|இது|இதுதான்|இதுதாங்க|புது|அட்ரஸ்)"
    r"(?:'(?:s|m|re|ve|ll|d))?(?!')" + _ENDS + r"[\s:,\-]*)+", re.I)
# The end of an address that somebody wrote into a sentence: "... Wakad is my address", "... me rehta hu", "... pe bhej do".
TAIL = re.compile(
    r"[\s,.;:-]*" + _STARTS + r"(?:(?:(?:this|that|it|ye|yeh|yahi|यह|ये|यही|இது|இதுதான்|idhu|is|hai|mera|my|our|the|hamara|naya|new|sahi|correct|right|full|complete|poora|en|enga|मेरा|हमारा|नया|सही|पूरा|என்|எங்க) ?)*" + _STARTS + r"(?:address|pata|पता|एड्रेस|முகவரி|அட்ரஸ்)(?: (?:hai|h|है))?|"
    r"(?:(?:mein|me|pe|par|में|पर) )?(?:reh?t[aie]|raht[aie]|रहता|रहती|रहते) (?:hu|hun|hoon|hai|hain|h|हूँ|हूं|हैं|है)|(?:la|le|லே?) (?:iruk+\w*|இருக்[\u0B80-\u0BFF]*)|"
    r"(?:(?:mein|me|pe|par|ko|yahan|yahin|yaha|idhar|isi|is|hi|पर|में|पे|यहाँ|यहां|यहीं) )*(?:(?:bhej|dena|de|la|aa|deliver)(?:o|na|iye|ein|en|na|ana|ao|do)?|भेज[\u0900-\u0963]*|दे|ला|आ|डिलीवर)(?: (?:do|dijiye|dena|jao|jana|jaiye|karo|kar|karna|kariye|दो|दें|दीजिए|दीजिये|देना|जाओ|जाइए|कर|करो|करना))*|"
    r"(?:ku |க்கு )?(?:anup+u\w*|அனுப்பு[\u0B80-\u0BFF]*|கொண்டு வாங்க|vaanga|வாங்க|k[ou]d+unga|குடுங்க|கொடுங்க|கொடுங்கள்)|only|itself|please|pls|plz|thanks|thank you|sir|ji|bhai|madam|and|aur|और)[\s,.!]*$", re.I)
_UNIT_NO = r"(?:[a-z]{1,2}[ -]?)?\d{1,5}[a-z]{0,2}(?:[/-][a-z0-9]{1,5}){0,3}"
_LABEL = _STARTS + r"(?:flat|house|door|plot|shop|room|makan|ghar|फ्लैट|मकान|घर|प्लॉट|दुकान|கதவு|வீட்டு|வீடு|பிளாட்|ஃப்ளாட்|ஃபிளாட்)"
_NUMBER = r"(?:(?:ka|का) )?(?:number|no\.?|num|nambar|नंबर|नम्बर|எண்|நம்பர்)"
# "17/3 not 71/3", and in Hindi the other way round: "71/3 nahi, 17/3".
NOT_THIS = re.compile(rf"[\s,.]*(?<![a-z])(?:and )?(?:not|instead of|rather than) {_UNIT_NO}(?![\w/-])[\s,.]*|(?<![\w/-]){_UNIT_NO} (?:nahi+n?|nahin|nhi|नहीं|இல்ல|இல்லை|illa|is wrong|galat|wrong)(?: (?:hai|है))?(?![\w])[\s,.]*", re.I)
TWICE = re.compile(rf"^((?:{_LABEL} )?(?:{_NUMBER}[ ,]+)?({_UNIT_NO})(?: (?:hai|h|है))?)[\s,.।]+(?=(?:{_LABEL} )?\2(?![\w/-]))", re.I)
NUMBER_IS = re.compile(rf"({_LABEL}) ?{_NUMBER} ?(?:is(?![a-z])|hai(?![a-z])|h(?= )|है|=|:)\s*", re.I)
# "Ghar ka number 88 hai, gali number 2": the house is 88.
NUMBER_THEN_IS = re.compile(rf"({_LABEL}) (?:{_NUMBER} )?({_UNIT_NO}) (?:hai|he|h|है)(?=\s*(?:[,.;।\n]|$))", re.I)
# "The boy could not find it because the lane has two names" is a story about the address.
STORY = rx(r"because|as the|since the|couldn'?t|could not|didn'?t|did not|doesn'?t|does not|wasn'?t|isn'?t|has|have|had|was|were|find|found|confus\w*|kyu?n?ki|isliye|gaya|gaye|gayi|tha|thi|raha|rahe",
            "क्योंकि|इसलिए|गया|गए|गये|था|थी|थे|रहा|रहे|ஏன்னா|ஏனென்றால்|கண்டுபிடிக்க|தெரியல|போனா")
# Whoever says "I", "please" or "call" in a part without a number is talking, and not writing an address.
TALKING = rx(r"i|you|me|he|she|they|we|will|please|pls|plz|call|ring|come|send|deliver|bring|can|could|thanks?|mujhe|aap|bhej\w*|dena|aana|aao|kar(?:o|na|iye)|yahan|yahin|here",
              "मुझे|मैं|आप|भेज|दीजिए|यहाँ|यहां|यहीं|நான்|என்ன|அனுப்ப|வாங்க|இங்க")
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
    re.compile(r"(?:(?<![a-z])(?:(?:and|the|my|our|a) )*(?:(?:nearest|near ?by|closest|main|famous) )?landmark|लैंडमार्क|லேண்ட்மார்க்)(?: near ?by)?\s*(?:(?:is|hai)(?![a-z])|है|:|-)*\s*(?:near\s+)?([^,.;।\n\x01]+)", re.I),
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


def find_address(text: str, city: str = "", expected: bool = False) -> tuple[dict[str, str], str]:
    """Return (what was found of line1 / landmark / pincode, the text that was not address)."""
    found: dict[str, str] = {}
    text = re.sub(r"\s*[()]\s*", ", ", PHONE.sub(" ", text))
    if m := best_pincode(text):
        found["pincode"] = re.sub(r"\D", "", m[1] or m[2])
        before, after = (PIN.sub(lambda other: "" if other[1] or len(re.sub(r"\D", "", other[2])) >= 5 else other.group(), part)
                         for part in (text[:m.start()], text[m.end():]))
        text = re.sub(r"(\d)(\s*[.!?])(?=\s+[^\W\d_])", "\\1\n", f"{before}\n{CUT}\n{after}")  # "Flat 8. Rose Villa"
    for pattern in LANDMARK:
        if m := pattern.search(text):
            landmark, talk = part_talk(m[1])
            if landmark := tidy(landmark):
                found["landmark"] = landmark
                text = f"{text[:m.start()]}, {talk}{text[m.end():]}" if talk else text[:m.start()] + text[m.end():]
                break

    text = NUMBER_IS.sub(r"\1 ", text)
    text = NUMBER_THEN_IS.sub(lambda m: m[2] if m[1].lower() in ("ghar", "makan", "house", "घर", "मकान") else f"{m[1]} {m[2]}", text)
    # "I'm at 22, Palm Grove Road" is no time, and "come at 5, please" is one
    text = AT_NUMBER.sub(lambda m: m.group() if m[1] and (has_time(m[1].lower()) or is_talk(m[1].lower())) else "", text)
    pieces: list[tuple[str, str, str]] = []  # (as they wrote it, what of it may be the address, the talk around that)
    chosen: list[int] = []                   # the ones that belong to the address
    for n_part, part in enumerate(text.split(CUT)):
        complete = n_part and any(re.search(r"\d", pieces[n][1]) for n in chosen)  # and now comes what they wrote after the pincode
        for sentence in SENTENCE.split(part):
            first = len(pieces)
            for piece in (sentence.split(",") if sentence else []):
                before, colon, after = piece.partition(":")
                if colon and not re.search(r"\d", before):  # "Tomorrow evening to my new place: 21 Hill Road"
                    pieces.append((before, "", before))
                    piece = after
                street, talk = part_talk(piece)
                pieces.append((piece, street, talk))
                if COURTESY.fullmatch(piece.lower().strip(" .!-")) or not WORDS.search(street):
                    continue  # this "ok" may be the yes we are waiting for
                low = street.lower()
                digits, named, has_day = re.search(r"\d", low), ADDRESS_WORD.search(low), has_time(low)
                if COMPLAINT.search(low) and not digits or NOT_ADDRESS.search(low) and not named:
                    continue
                if has_day:
                    digits = re.search(r"\d", A_DATE.sub(" ", CLOCK.sub(" ", low)))  # "on Friday after 5" has no house number
                # Once an address has started, later parts belong to it: "Flat 302, Shanti Nivas, Andheri".
                goes_on = bool(chosen) and (chosen[-1] == len(pieces) - 2 and chosen[-1] >= first if complete else True)
                if (digits and not complete) or not has_day and (named or (goes_on and not TALKING.search(low))):
                    chosen.append(len(pieces) - 1)
            if chosen and chosen[-1] >= first and not any(re.search(r"\d", pieces[n][1]) for n in chosen):
                low = LEAD_IN.sub("", sentence).lower()
                if expected and STREET.search(low) and len(WORDS.findall(low)) > 1 and not (
                        COMPLAINT.search(low) or NOT_ADDRESS.search(low) or QUESTION.search(low) or NEW_ADDRESS.search(low) or STORY.search(low)):
                    chosen = [n for n in range(first, len(pieces)) if WORDS.search(pieces[n][1]) and not has_time(pieces[n][1].lower())]
                else:
                    chosen = []  # "The address is wrong." mentions an address but is not one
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
    return found, ", ".join(piece.strip() for piece in other if piece.strip())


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
    rf"\W*(?:(?:it'?s|it is|its|is|my|mera|mere|hamara|the|so|ok|sorry|actually|that'?s|this is|ghar|makan|house|en|enga|veetu|veettu|मेरा|हमारा|मेरे|घर|मकान|यह|என்|எங்க|வீட்டு) )*"
    rf"(?:{_NUMBER} ?)?(?:(?:is|hai|है) )?[:=-]? ?(?P<number>{_UNIT_NO})(?: {_NUMBER})?(?: (?:hai|h|है|only|hi|please|pls|plz|sir|ji|bhai|dhaan|than|தான்))*\W*", re.I)


def house_number(text: str) -> str:
    """Their house number, if they sent that alone."""
    m = None if dates_in(text.lower()) else _ONLY_A_NUMBER.fullmatch(" ".join(normalise(text).split()))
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
    while (shorter := TAIL.sub("", piece)) != piece:
        piece, talk = shorter, f"{talk} {piece[len(shorter):]}"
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
