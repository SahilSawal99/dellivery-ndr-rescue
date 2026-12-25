"""
Is it a clear yes to what we just read out? "Yes, please go ahead", "haan ab sahi hai", "ஆம், சரியாக உள்ளது".

Only the customer's own yes writes to the TMS, so nothing may stand beside it that could change, question or delay it.
`besides_yes()` takes out what is only polite, or says the same again, and returns the words that are left. agent.py knows
what was asked, and which of these words fit it: "yes, send it back" is a clear yes to a return, and none to a delivery.
"""
import re

from .when import MONTHS_INDIC, RELATIVE, SLOT_WORDS, WEEKDAYS
from .words import MONTH, PLAIN, WORDS, rx

ADDRESS_RIGHT = rx(r"address (?:is|hi|to|bilkul)? ?(?:(?!not |nah)\w+ )?(?:correct|right|sahi|same|fine|theek)(?! nah| nhi)(?: \w+)?|(?:same|wahi|wohi|us+i|purane?a?|old) (?:address|pata)|(?:pata|address) (?:sahi|theek|wahi)(?! nah| nhi)",
                    "पता (?:सही|ठीक|वही)(?! नहीं)|(?:वही|उसी|पुराने|पुराना) (?:पता|पते|एड्रेस)|அதே முகவரி|முகவரி (?:சரி(?!யில்லை|யான)[\u0B80-\u0BFF]*|அதே)")

# Also fine when the question was about sending the order back.
PLAIN_RETURN = set("cancel return back order parcel wapas रद्द कैंसिल कैंसल वापस ऑर्डर ரத்து கேன்சல் ஆர்டர்".split())
RETURN_IT = rx(
    r"(?:send|take) (?:it|this|(?:the |my )?(?:order|parcel)) back|return (?:it|this|kar\w*|kr\w*)|"
    r"(?:wapas|waapas|wapis|vapas|vapis) (?:kar|kr|bhej|le(?! ?(?:ke |kar )?a)|lo)\w*(?: (?:do|dena|dijiye|jao|jaiye|jana|lo))?|lauta (?:do|dena|dijiye)|"
    r"(?:i )?(?:do not|don'?t) (?:want|need)(?: it| this| the order| anymore)*|nah?i?n? chahiye",
    r"(?:वापस )?लौटा (?:दो|दें|देना|दीजिए)|वापस (?:भेज|कर|ले(?! ?(?:कर |के )?आ))\S*(?: (?:दो|दें|देना|दीजिए|जाओ|जाइए|जाना|लो))?|नहीं चाहिए|"
    r"(?:திருப்பி|திரும்ப|வாபஸ்)\s*(?:அனுப்பு|அனுப்பி|எடுத்து)\S*|(?:ரிட்டர்ன்|கேன்சல்|ரத்து)\s*(?:பண்ணு|பண்ணி|செய்யு)\S*|வேண்டாம்")
# "I told you I did not order this": insisting is a yes to the return, because the client's rule is not to argue.
# But "wait, let me ask my wife, I did not order it" is not settled, so beside it only the words in INSISTS may stand.
NEVER_ORDERED = rx(r"never ordered|(?:did ?n'?t|did not|never|have ?n'?t|have not) (?:order|place)(?:e?d)?|(?:is ?n'?t|not) (?:my (?:order|parcel)|mine)|maine (?:ye |yeh )?(?:order )?(?:hi )?nah?i?n? (?:kiya|mangaya|mangwaya)|"
                    r"mera (?:order |parcel )?nah?i?n? hai|en+(?:oda|udaiya)dh?u illa\w*|order (?:\w+ ){0,2}(?:kiya|kia) (?:hi |to |bhi )?nah?i?n?|order (?:hi )?nah?i?n? kiya|nah?i?n? (?:mangaya|mangwaya|mangvaya)|(?:mangaya|mangwaya|mangvaya) (?:hi |to |toh |bhi )?nah?i?n?|order (?:to )?(?:maine|mene|humne) (?:to )?nah?i?n? (?:diya|dia|kiya)|(?:idhu |ithu |adhu )?en(?:noda|nudaiya)? (?:order|parcel) illa\w*|(?:edhuvum|ethuvum|onnum|order) (?:\w+ )?(?:podala|pannala|podave ?illa|pannave ?illa|vaangala)", "मेरा (?:ऑर्डर |पार्सल )?नहीं है|என் (?:ஆர்டர்|பார்சல்) இல்ல|(?:என்னுடையது|என்னோடது|என்னுது|எங்களுடையது|எங்களோடது|எங்களுது) இல்ல|म[ंँ]ग(?:व)?ा(?:या|ई|यी) (?:ही |तो |भी )?नहीं|ऑर्डर (?:ही )?नहीं किया|(?:ऑर्डर|आर्डर) (?:तो )?(?:मैंने|मैने|हमने) (?:तो )?नहीं (?:किया|दिया|मंगाया|मंगवाया)|(?:ऑर्डर|आर्डर) किया (?:ही |तो )?नहीं|नहीं मं?गवाया|नहीं मँगवाया|नहीं मंगाया|ஆர்டர் (?:செய்யவில்லை|பண்ணவில்லை|பண்ணல|போடல|(?:பண்ணவே|செய்யவே|போடவே) ?இல்ல(?!ன))")
INSISTS = set("""
    told tell telling said saying already again really never ever any anything order orders ordered item product parcel not mine by from here you
    maine mene bola bol kaha raha rahi na toh to tha thi ye yeh hi bhi kabhi kuch koi sach mein me yaar
    मैंने मैने कहा बोला रहा रही ना तो था थी ही भी कभी कुछ कोई सच में ऑर्डर நான் நாங்க இதை எதுவும் சொன்னேன் ஆர்டர்""".split())
SEND_LINK = rx(r"(?:send|share|give) (?:me |us )?(?:the |a )?(?:payment |upi )?link|(?:bhej|de) (?:do|dijiye|dena) link|bhejo link|(?:payment |upi )?link (?:to |hi )?(?:bhej\w*|send|share|de|do|dedo|anup\w*)(?: (?:do|dena|dijiye|kar do|karo|pannunga|me))?",
                r"(?:पेमेंट )?लिंक (?:भेज|दे|दो)\S*(?: (?:दो|दीजिए|देना))?|(?:பேமெண்ட் )?லிங்க்\S* (?:அனுப்பு|கொடு|குடு)\S*")
PAY_ONLINE = set("online pay payment upi link gpay phonepe paytm ऑनलाइन यूपीआई पेमेंट भुगतान ஆன்லைனில் யூபிஐ ஜிபே".split())
PLAIN_ADDRESS = set("address pata पता एड्रेस முகவரி அட்ரஸ்".split())  # "yes, this is the address"
THE_OLD_ONE = re.compile("same|w[ao]hi|us+i|old|puran|वही|उसी|पुरान|அதே")
SAME_ADDRESS = PLAIN_ADDRESS | set("same wahi wohi usi ussi purana purane old वही उसी पुराना पुराने அதே pe par to at पर पे".split())
# Fine next to a yes to a delivery, but not next to a yes to sending the order back.
PLAIN_DELIVERY = set("""
    home available free then book booked send deliver delivery come on time fast soon de dena
    ghar bhej bhejo bhejna aao aana aa jao jaana main rahunga rahungi घर भेज भेजो भेजिए आओ आइए आ जाओ जाइए रहूँगा रहूंगा रहूँगी रहूंगी
    வாங்க வாருங்கள் அனுப்புங்க அனுப்புங்கள் நேரத்துக்கு நேரத்திற்கு கொண்டு""".split())
AT_HOME = re.compile(r"(?<![a-z])(?:ghar p(?:ar|e)|at home|(?:i )?(?:will|ill) be (?:at )?(?:there|here|home|available|free)|"
                     r"(?:please )?call (?:me )?before (?:coming|you come|delivery|reaching))(?![a-z])|घर पर")


def besides_yes(text: str) -> set[str]:
    if NEVER_ORDERED.search(text) and "?" not in text:
        return {"return"} | set(WORDS.findall(RETURN_IT.sub(" ", NEVER_ORDERED.sub(" ", text)).replace("'", ""))) - PLAIN - PLAIN_RETURN - INSISTS
    text = SEND_LINK.sub(" link ", RETURN_IT.sub(" return ", text))
    text = ADDRESS_RIGHT.sub(lambda m: m.group() if THE_OLD_ONE.search(m.group()) else " ", text).replace("'", "")
    text = re.sub(r"(?<![a-z])(?:go for it|spot on|lock it in)(?![a-z])|அதே ?தான்", " ", text)
    text = AT_HOME.sub(" home ", re.sub(r"(?<![a-z])with me(?![a-z])|^\s*ya+\W*$", " ", text))
    by_then = {"by"} if "க்குள்" in text else set()  # "by evening" is not "in the evening"
    for name, words in MONTHS_INDIC.items():
        text = re.sub(words, name, text)
    text = re.sub(rf"(?<!\d)\d{{1,2}}(?:st|nd|rd|th)?\s*{MONTH}(?![a-z])", " ", text)
    text = re.sub(r"(?<!\d)(\d{1,2})(?:st|nd|rd|th)(?![a-z])", r"\1", text)
    for pattern in (*WEEKDAYS, *(p for _, p in RELATIVE), *SLOT_WORDS.values()):
        text = re.sub(rf"(?:{pattern.pattern})[\u0B80-\u0BFF]*", " ", text)  # Tamil adds endings: "மாலையில்"
    left = set(WORDS.findall(text)) - PLAIN
    return left | by_then | ({"?"} if "?" in text else set())


# -- a yes in more words ----------------------------------------------------------
# "Yes, that is correct. Thank you for your help." Beside a yes, these words say nothing new, whatever the wish is and in any
# combination. So "wait", "but", "if", "after", "at", "by", "which" and "now" are not here: what is left over makes us ask again.
ALSO_PLAIN = set("""
    are you your youre our my they theyre them these those be to with as like only just can would should id
    agree agreed accept accepted approve approved indeed certainly surely totally completely perfectly truly really obviously finally
    noted understood excellent wonderful awesome brilliant lovely superb fantastic amazing great better best well cheers welcome glad happy
    both above mentioned proceed arrange process finalize finalise complete
    hi hello hey helo hii bye god bless namaste namaskar vanakkam boss yaar sirji madamji didi uncle aunty
    anna bas aap aapka aapki aapke aapne mujhe muje mereko humko hame hi toh to ne ka ki ke ye yeh wo woh ise isko aise aisa waise bahut bohot bahot badhiya
    kr karein karen karde karden kardijiye krdo karna kijiyega dijiyega dena den dein deejiye karta karti karte
    manzoor manjoor manjur sehmat sahmat raazi razi zaroor zarur saari saare poori puri sabhi kuch
    ah main mai naan nan enaku enakku unga ungal neenga romba mikka seriya seriyaga seriyana sariya correcta correctah correctu crct iruku irukku irukkuthu adhu athu
    ellame ella apdiye appadiye apadiye pannuga panunga pannalam pannalaam pannidalam panren pandren pannuren seiyunga seinga seyyunga nichayama kandippa
    नमस्ते नमस्कार हेलो हैलो बस आप आपका आपकी आपके आपने मुझे हमें ही तो ने का की के यह ये वह वो इसे इसको ऐसे ऐसा वैसे बहुत बढ़िया
    करें करना करिए कीजिएगा दीजिएगा देना करता करती करते हो सहमत मंज़ूर मंजूर राज़ी राजी ज़रूर जरूर
    सारी सारे सभी पूरी पूरा दी गई कुछ पुष्टि कंफर्म कन्फ़र्म
    வணக்கம் ஹலோ நான் நாங்க நாங்கள் எனக்கு நீங்க நீங்கள் உங்க உங்கள் ரொம்ப மிக மிகவும் மிக்க அது அதுதான் அதுவே சரியா சரியாக சரியாகவே
    இருக்கு இருக்கிறது இருக்குது உள்ளது உள்ளன எல்லா அனைத்து அனைத்தும் அப்படி அப்படியே நிச்சயமாக நிச்சயம் கண்டிப்பா
    செய்யுங்கள் செய்யவும் செய்யலாம் செய்துவிடுங்கள் செய்திடுங்கள் செஞ்சிடுங்க பண்ணுங்கள் பண்ணவும் பண்ணலாம் பண்றேன் பண்ணுகிறேன் செய்கிறேன்
    உறுதிப்படுத்துகிறேன் உறுதிப்படுத்துறேன் உறுதிப்படுத்துங்கள் கன்ஃபார்ம் கன்பார்ம் கன்பர்ம்""".split())
# These fit only one wish, so "yes, cancel the order" is a clear yes to a return, and none to a delivery.
WITH_DELIVERY = PLAIN_DELIVERY | set("""
    laana lana laao lao laiye laiyega laaiye laaiyega लाना लाओ लाइए लाइएगा
    house there here around present waiting someone somebody wife husband mother mom mum mummy father dad papa brother sister son daughter parents
    family we he she time timing slot date schedule reschedule re booking bring visit attempt reattempt again parcel order package product item
    receive collect want need see looking forward soon
    pe koi rahega rahegi rahenge rahoonga rahoongi hoga hogi honge hongi hongey hoge milunga milungi milega milegi milenge mera meri mere hum log wahan wahin yahan yahin
    us usi is isi samay waqt aaiye aaiyega aajao aajana aajaiye aajaiyega bhejdo bhejiye bhijwa bhijva bhejwa chahiye
    veetla veetula vitla veettil iruppen irupen iruppom iruppanga iruken irukken irukkom yaravathu yaaravathu yaravadhu amma appa en
    andha antha indha intha neram naal nal vaanga vanga vaangalam varalam vandhudunga anuppunga anupunga anuppidunga anupidunga kondu venum vendum
    रहेगी रहेंगे रहेंगी होगा होगी होंगे होंगी मिलूँगा मिलूंगा मिलूँगी मिलूंगी मिलेंगे कोई मेरी मेरे मेरा हम हमारी पत्नी पति माँ मम्मी पापा भाई बहन बेटा बेटी परिवार वाले
    वहीं वहाँ वहां यहीं यहाँ यहां उस उसी इस इसी समय टाइम वक़्त वक्त आइएगा आना भेजें भेजिएगा भिजवा डिलीवर डिलीवरी बुक बुकिंग शेड्यूल चाहिए
    வீட்டில் வீட்ல வீட்டுல வீட்டிலேயே இருப்பேன் இருப்போம் இருப்பாங்க இருப்பார் இருப்பார்கள் இருக்கேன் இருக்கிறேன் இருக்கோம் யாராவது அம்மா அப்பா மனைவி கணவர் என்
    அந்த இந்த நேரம் நேரத்தில் நேரத்துல நாள் நாளில் டைம் தேதி வரலாம் வந்துடுங்க வந்துருங்க அனுப்பவும் அனுப்பிடுங்க அனுப்பி வைங்க வையுங்கள் விடுங்கள்
    பதிவு புக் புக்கிங் டெலிவரி டெலிவர் வேணும் வேண்டும் காத்திருப்பேன் காத்திருக்கிறேன் காத்திருக்கேன்""".split())
AT_THE_DOOR = set("home house here there come deliver delivery डिलीवरी டெலிவரி aana aao aaiye ghar घर आना आओ आइए வீட்டில் வீட்ல வீட்டுல வாங்க வரலாம் veetla veetula vaanga".split())
WITH_ADDRESS = PLAIN_ADDRESS | set("""
    new updated update full exact current proper actual save use note record records system register
    hamara hamari hamare mera meri mere हमारा हमारी हमारे मेरा मेरी मेरे
    naya nayi naye poora pura pate idhar udhar pudhu puthu pudhiya mugavari mugavariku maathunga mathunga maathidunga anga ange angaye inga inge ingaye
    नया नई नए पते अपडेट सेव नोट
    புது புதிய சரியான முகவரிக்கு முகவரியை முகவரிதான் புதுப்பிக்கவும் புதுப்பியுங்கள் புதுப்பிச்சிடுங்க அப்டேட் மாத்துங்க மாத்திடுங்க மாற்றவும் மாற்றுங்கள் மாற்றிவிடுங்கள்
    அங்க அங்கே அங்கேயே இங்க இங்கே இங்கேயே எங்க எங்கள்""".split())
ONLINE = set("online upi link gpay phonepe paytm prepaid ऑनलाइन यूपीआई लिंक ஆன்லைனில் ஆன்லைன் ஆன்லைன்ல ஆன்லைன்லயே ஆன்லைனிலேயே யூபிஐ யுபிஐ ஜிபே லிங்க்".split())
PAYS = set("""
    pay paying payment dunga doonga dungi doongi denge karunga karungi karenge deta deti भुगतान पेमेंट पे दूँगा दूंगा दूँगी दूंगी देंगे करूँगा करूंगा करूँगी करूंगी करेंगे
    பே பேமெண்ட் செலுத்துகிறேன் செலுத்துறேன் செலுத்திடுறேன் செலுத்திவிடுகிறேன் கட்டுறேன் கட்டிடுறேன் கட்டுகிறேன் pannidren panniduren katturen kattidren kattiduren""".split())
WITH_ONLINE = PAY_ONLINE | ONLINE | PAYS | set("""
    switch convert shift mode method send share via through using se la laye
    से दे""".split())
SENDS_BACK = set("""
    cancel cancelled cancellation return returned back wapas reject refuse रद्द कैंसिल कैंसल वापस रिटर्न ரத்து கேன்சல் ரிட்டர்ன்""".split())
WITH_RETURN = PLAIN_RETURN | SENDS_BACK | set("""
    seller shop store brand company warehouse sender
    ஆர்டரை பார்சலை எடுத்துக்கோங்க""".split())
_FINE = "(?:correct|right|fine|good|ok|okay|perfect|great|alright|sahi|theek|thik|seri|sari|crct)"
_VERY = "(?:(?:is|are|it|its|this|that|thats|look|looks|all|also|both|now|the|address|bhi|ab|sab|bilkul|bilkool|ekdum|to|ye|yeh|um|ellam) ){0,3}"
_VERY_HINDI = "(?:(?:बिल्कुल|बिलकुल|एकदम|सब|सब कुछ|यह|ये|तो|भी|अब) ){0,2}"
# Phrases, for words that are not harmless alone: "help", "now", "will". Each becomes a word of the lists above, or nothing.
SAY_AGAIN = tuple((rx(latin, indic), f" {word} ") for word, latin, indic in (
    # "Thanks for your help", "I really appreciate it", "madad ke liye dhanyavaad"
    ("", r"for (?:(?:your|the|ur|all|this|that|such|a|so|very|quick|fast|prompt|kind|great|good|nice) ){0,4}"
         r"(?:help\w*|support|assistance|service|response|reply|update|time|patience|understanding|co-?operation|checking|arranging|informing|reminder)(?: (?:me|us|this|that|it)){0,2}", ""),
    ("", r"(?:(?:i|we) )?(?:really |highly |much )?appreciated?(?: (?:it|that|this|(?:the|your) (?:help|support|service)))?|take care", ""),
    ("", r"(?:madad|help|support|sahayata) (?:karne )?ke li?ye|(?:udh?avi|uthavi|help)k+u", r"(?:मदद|सहायता|हेल्प|सहयोग) (?:करने )?के लिए|உதவி(?:க்கு|யதற்கு|னதுக்கு)"),
    # "Now it is right", "that's correct now", "ab sahi hai", "இப்போ சரி"
    ("", rf"(?:now|ab|ippo|ippa|ipo|ippodhu)(?= {_VERY}(?:{_FINE}|address|pata))", rf"अब(?= {_VERY_HINDI}(?:सही|ठीक|पता))|இப்(?:போ|ப)(?:து|வே)?(?=\s*(?:எல்லாம் )?(?:சரி|கரெக்ட்|ஓகே))"),
    ("", r"(?<=correct )now|(?<=perfect )now|(?<=fine )now|(?<=good )now|(?<=[it]s right )now|(?<=[it]s ok )now|(?<=[it]s okay )now", ""),
    # "All details are correct", but not "send me the details"
    ("", rf"(?:details?|information|info|jaa?nkaa?ri|vivaram|vivarangal)(?= {_VERY}{_FINE})",
         rf"(?:जानकारी|जानकारियाँ|डिटेल्स?|विवरण)(?= {_VERY_HINDI}(?:सही|ठीक))|(?:விவர|தகவல்)\S*(?=\s*(?:எல்லாம் |அனைத்தும் )?(?:சரி|கரெக்ட்|ஓகே))"),
    # "That's what I want", "as I said", "you got it right", "aap sahi samjhe", "நீங்க சொன்னது சரி"
    ("", r"(?:what|how|the way) (?:i|we) (?:want|wanted|need|needed|said|meant|asked for|asked|told|requested)|(?:as|like) (?:i|you|we) (?:said|told|mentioned|discussed|asked)|as requested", ""),
    ("", r"you(?: have|ve)? (?:got|understood|heard|read|noted) (?:it|me|that|this|everything)|(?:(?<=sahi )|(?<=theek ))(?:bataya|batayi|samjhe|samjha|samjhi|bola|bole|kaha|likha)",
         r"(?:(?<=सही )|(?<=ठीक ))(?:समझे|समझा|समझी|बताया|बताई|कहा|लिखा)|சொன்னது(?=\s*சரி)|சொன்ன(?:படி|மாதிரி)"),
    # "Fine by me", "it will be fine", "Wednesday in the evening"
    ("", r"(?<=fine )by me|(?<=good )by me|(?<=okay )by me|(?<=ok )by me|from my (?:side|end)|(?:in|during) the(?= (?:morning|afternoon|evening|night))", ""),
    ("", r"will(?= (?:be|do|work|suit) (?:just |really |absolutely )?(?:fine|good|great|perfect|ok|okay|nice|best|convenient))", ""),
    # "Go on", "make the change", "aage badhiye", "confirm kar raha hu"
    ("", r"(?:what|the way|how) (?:you|u) (?:have |had )?(?:wrote|written|said|typed|read|put|sent|noted)", r"(?:आपने|तुमने) (?:जो )?(?:सही |ठीक )?(?:लिखा|कहा|बताया|समझा)"),
    ("", r"carry on|go on|make (?:the |this |these )?changes?|make it happen|get it done|aage ba(?:dh|d|rh)(?:o|iye|e|en|ein)|(?<=confirm )kar (?:raha|rahi|rahe)", r"आगे बढ़?(?:ें|ो|िए|िये)|कर (?:रहा|रही|रहे)"),
    # -- a delivery: "my wife will be at home", "that day is fine", "us din", "main intezaar karunga", "aa jaiye" --
    ("home", r"(?:(?:i|we|he|she|they|one|body|wife|husband|mother|mom|mum|father|dad|brother|sister|son|daughter|parents|family) )?(?:will|shall|ill|well|hell|theyll) (?:definitely |surely |also |all )?"
             r"(?:be (?:at |in |around )?(?:home|there|here|available|around|present|waiting|free|the house)|wait (?:for (?:it|you|the \w+))|receive|collect|accept|take it)", ""),
    # "The cash is ready", "paise taiyar rakhunga", "பணம் ரெடியா இருக்கு": at the door, so not beside a switch to online payment
    ("home", r"(?:(?:i|we) (?:have |will |ll |am |are )?)?(?:(?:kept|keep|keeping|have|got|arranged) )?(?:the |my |exact )?(?:cash|money|payment|amount|change)(?: is| are| will be)?(?: kept)? ready|(?:cash|money|paise|paisa|paisay|rupaye|payment|panam|kaasu) (?:ready|taiya+r|tayar|tyar)(?> ?(?:vachiruk+e+n|vachirup+e+n|rakhunga|rakhungi|rakhenge|rahenge|rahega|iruk+u|irukum|rakha|rakhe|honge|hain|hoga|hai|ah|aa|a|h))*",
             r"(?:पैसे|कैश|पेमेंट|रुपये|रुपए) (?:तैयार|रेडी)(?: (?:हैं|है|रखे|रखूँगा|रखूँगी|रखूंगा|रखूंगी|रखेंगे|रहेंगे|होंगे))*|(?:பணம்|பணத்தை|காசு|கேஷ்) (?:ரெடி|தயார்|தயாரா)\S*(?: (?:இருக்கு|வச்சிருக்கேன்|வைச்சிருக்கேன்|வைத்திருக்கிறேன்|இருக்கும்|வச்சிருப்பேன்|வைக்கிறேன்))?"),
    # "That's my day off", "us din chhutti hai", "நாங்க ரெடியா இருப்போம்"
    ("home", r"(?:(?:thats|that is|its|it is|i have|ill be on|i am on|im on) )?(?:my |a |an |the )?(?:day off|weekly off|off day|holiday)(?: (?:that|then|on that) ?(?:day)?)?|chh?ut+i(?: (?:hai|h|hogi|rahegi|hoga|meri|mera|hamari))*|"
             r"(?:(?:i|we|someone|somebody|he|she|they)(?:ll| will| am| are| is|m|re)? )?(?:be )?(?:all )?ready(?: (?:for (?:it|you|the delivery|delivery)|to (?:receive|collect|take)(?: it)?|by then|then|at home))*(?: ?(?:ah|aa|hu|hoon|hain|rahunga|rahungi|rahenge|irup+e+n|irup+o+m|iruk+e+n|iruk+o+m))*|leavu?(?= ?(?:dhan|dhaan|than|thaan))",
             r"छुट्टी(?: (?:है|होगी|रहेगी|मेरी|हमारी))*|(?:तैयार|रेडी) (?:हूँ|हूं|हैं|रहूँगा|रहूंगा|रहूँगी|रहूंगी|रहेंगे)|லீவு?(?:தான்)?|விடுமுறை(?:தான்)?|(?:ரெடியா|தயாரா|தயாராக|ரெடி)(?: ?(?:இருப்பேன்|இருப்போம்|இருக்கேன்|இருக்கோம்|இருக்கிறேன்|இருக்கிறோம்))?"),
    ("home", r"(?:(?:that|this|it)(?: i|'?)s )?(?:a |an |the |very )*(?:convenient|suitable|perfect|good|right|best) (?:time|day|slot)(?: for (?:me|us))?|(?:come )?without fail|"
             r"(?:and )?(?:you (?:can|may) |please |just )*(?:give|hand|deliver) (?:it |the parcel |this )?(?:over )?to (?:her|him|them)|(?:unko|unhe|usko|unhi ko|use) (?:de|pakda) (?:dena|do|dijiye|dijiyega)|(?:mere|hamare) li?ye|"
             r"(?:the |that )?same day|zaroor (?:aana|aao|aaiye|aaiyega)|bh?ool(?:na|iyega)? mat(?: jana)?",
             r"(?:उनको|उन्हें|उसको|उसे) (?:दे|पकड़ा) (?:देना|दो|दीजिए|दीजिएगा)|(?:मेरे|हमारे) लिए|(?:ज़रूर|जरूर) (?:आना|आइए|आइएगा)|भूलना मत|वही दिन"),
    ("home", r"at (?:that|this|the) (?:time|hour)|(?:that|this|the|whole|full|all|every) day|(?:us|usi|is|isi|wahi|yahi|ye|yeh|pura|poora) din|(?:is|am|are|be) at home", r"(?:उस|उसी|इस|इसी|यही|वही|पूरे|पूरा) दिन|घर (?:पर|पे|में)"),
    ("home", r"in ?te?zaa?r (?:karunga|karungi|karenge|rahega)|wait pan+[iu]?(?:d|t)?[iu]?(?:r+|v|dr)[eo]+[nm]|(?:wahi|wahin)(?= (?:rah|mil|hu|hoon))|(?:yahi|yehi|wahi) (?:to )?(?:chahiye|chaiye|chahie)(?: (?:tha|thi))?",
             r"इंतज़?ार (?:करूँगा|करूंगा|करूँगी|करूंगी|करेंगे|रहेगा)|(?:यही|वही) (?:तो )?चाहिए(?: (?:था|थी))?"),
    ("home", r"le (?:lenge|lega|legi|lunga|lungi|loonga|loongi)|(?:khaa?li|free) (?:hu|hun|hoon|hain|rahunga|rahungi|rahenge)|(?:on time|(?:time|tym|waqt) (?:pe|par|se|ku)|in time)|"
             r"(?:i|we) (?:have )?(?:took|taken|take|will take|ll take|applied for|am on|will be on) (?:a |the )?(?:leave|day off|off)|(?:(?:i|we) (?:will |ll )?|ill |well )?make sure(?= (?:someone|somebody|one of us|my \w+) )",
             r"ले (?:लेंगे|लेगा|लेगी|लूँगा|लूंगा|लूँगी|लूंगी)|(?:खाली|ख़ाली|फ्री|फ़्री) (?:हूँ|हूं|हैं|रहूँगा|रहूंगा|रहूँगी|रहूंगी|रहेंगे)|(?:टाइम|समय|वक़्त|वक्त) (?:पर|से)|(?:டைமு?க்கு|நேரத்துக்கு|நேரத்திற்கு|கரெக்ட் டைமுக்கு)"),
    ("home", r"(?:le|la) (?:aana|aaiye|aaiyega|aao)|(?:aa|de) (?:jana|jaana|jaiye|jaiyega|jaye|jayen)", r"(?:ले|ला) (?:आना|आइए|आइएगा|आओ)|(?:आ|दे) (?:जाना|जाइएगा|जाएँ|जाएं)"),
    ("address", r"(?:that|this|it)(?:s| is) (?:our|my|the) (?:new |current )?(?:house|home|place|flat)|(?:wahi|yahi|wohi|ye|yeh) (?:hi )?(?:to )?(?:hamara|mera|humara|hamari|apna) (?:naya |nya |wala )?(?:ghar|makan|flat|pata|address)",
                r"(?:वही|यही|यह|ये) (?:ही )?(?:हमारा|मेरा|अपना) (?:नया )?(?:घर|मकान|फ्लैट|पता)"),
    # "We live here now", "ab hum yahin rehte hain"
    ("address", r"(?:(?:i|we) (?:now )?(?:live|stay|am|are)(?: living| staying)? (?:here|there|at this address|in this (?:house|flat|place))(?: now| only)*|(?:(?:ab|abhi) )?(?:(?:main|mai|hum|ham|hum log) )?(?:yahin|yahi|yahan|idhar|isi (?:ghar|makan|flat|pate|address)) (?:me |mein |pe |par )?(?:hi )?re?ht[aei](?: (?:hu|hun|hoon|hai|hain|h))?)",
                r"(?:(?:अब|अभी) )?(?:(?:मैं|हम|हम लोग) )?(?:यहीं|यहाँ|यहां|इधर|इसी (?:घर|मकान|फ्लैट|पते))(?: (?:में|पर|ही))? रहत[ाीे](?: (?:हूँ|हूं|हैं))?|(?:இப்போ(?:து)? )?(?:நாங்க|நாங்கள்|நான்)? ?(?:இங்க|இங்கே|இங்கேயே) ?(?:தான் )?(?:இருக்கோம்|இருக்கிறோம்|இருக்கேன்|இருக்கிறேன்|வசிக்கிறோம்|வசிக்கிறேன்)"),
    # -- an address: "the landmark is also correct", "change it to this address", "address badal do", but not "change the landmark" --
    ("address", rf"(?:land ?mark|pin ?code|pin|(?:(?:flat|house|door) )?(?:number|no)|street|building)(?: (?:and|aur) (?:the )?(?:address|land ?mark|pin ?code|pin|(?:(?:flat|house|door) )?number))?(?= {_VERY}{_FINE})",
                rf"(?:लैंडमार्क|पिन ?कोड|(?:(?:फ्लैट|मकान) )?नंबर)(?= {_VERY_HINDI}(?:सही|ठीक))|(?:அடையாள|பின் ?கோடு|நம்பர்|எண்)\S*(?=\s*(?:எல்லாம் |எல்லாமே )?சரி)"),
    ("address", r"(?:change|edit) (?:(?:it|this|that|the|my|to) ){0,3}address(?: to (?:this|that))?|(?:address|pata) (?:badal|change) (?:do|dijiye|den|dein|dena|kar do|kar dijiye|pannunga|pannidunga)|(?:address|pate) p[ae]r?",
                r"(?:पता|एड्रेस) (?:बदल|चेंज)(?: कर)? (?:दो|दें|दीजिए|दीजिएगा|देना)|(?:पते|एड्रेस) (?:पर|पे)|முகவரி(?:யை)? (?:மாத்த|மாற்ற)\S*"),
    # -- online payment: "I'll pay now", "change it to online", "instead of cash", "abhi pay karta hu", "once I get the link" --
    ("online", r"(?:change|move|make) (?:(?:it|this|that|the|my|payment|order|mode) ){0,3}(?:to |as )?(?:online|prepaid|upi)|by(?= (?:upi|gpay|phonepe|paytm|link))|instead of cash|(?<=pay )(?:right )?now", ""),
    ("online", r"(?:(?:i|we)?(?: will|ll)? )?(?:do|pay|make) (?:it|that|so|the payment)?(?: right away| immediately| now| soon)? ?(?:once|when|as soon as) (?:the |your |i get the |we get the )?(?:payment )?link(?: (?:comes|is here|arrives|is sent|is there|reaches me))?|"
               r"(?:right away|immediately|link (?:vandha|vantha|vandhadhum|vanthathum|vandhathum|kedacha|kedaichadhum)(?: (?:udane|odane|udaney))?)", r"लिंक (?:आते|मिलते) ही|லிங்க் (?:வந்த|கிடைச்ச|கிடைத்த)\S*(?: உடனே)?"),
    ("online", r"(?:(?:i|we) (?:will|shall|am going to|am ready to|prefer to|want to)|ill|well)(?= (?:pay|(?:do|make) (?:the|it|online)))", ""),
    ("online", r"(?:abhi |turant |main |mai )*(?:(?:upi|gpay|phonepe|paytm|link|online) (?:se |par |pe )?)?(?:kar|bhej|de) (?:deta|deti|dete|dunga|doonga|dungi|doongi|denge) ?(?:hu|hun|hoon|hain)?", r"(?:अभी |तुरंत |मैं )*(?:कर|भेज|दे) (?:देता|देती|देते|दूँगा|दूंगा|दूँगी|दूंगी|देंगे) ?(?:हूँ|हूं|हैं)?"),
    ("", r"panam(?= ?(?:kat|sel|anup|pan+[iu]))|panath+a[iy]?(?= ?(?:kat|sel|anup))", r"பண(?:ம்|த்தை)(?= ?(?:கட்ட|கட்டி|செலுத்|அனுப்ப|அனுப்பி))"),
    ("online", r"(?:abhi|ip+[ao]?ve|udane|odane)(?= (?:online |upi se |link se |panam |link(?:la)? |gpay |phonepe )?(?:pay|payment|kat|sel|anup|pan+[iu]|po+t))|(?:once|when|as soon as) (?:i|we) (?:get|receive) (?:it|the (?:payment )?link)|link (?:aate|milte) hi",
               r"अभी (?=(?:ऑनलाइन )?(?:भुगतान|पेमेंट|पे))|(?:இப்போ?(?:வே|தே)?|உடனே|உடனடியாக) (?=(?:லிங்க்ல |ஜிபேல )?(?:ஆன்லைன்|பே|செலுத்|கட்ட|கட்டி|அனுப்பி|பண்ணி))"),
    # -- a return: "I no longer need it", "I want to cancel it", "send it to the seller", "ab nahi chahiye", "le jao wapas" --
    ("return", r"(?:(?:i|we) )?(?:no longer|really do not|really dont) (?:want|need|require)(?: (?:it|this|the order|the parcel))?|not (?:needed|required|interested|wanted)(?: any ?more)?", ""),
    ("return", r"(?:(?:i|we) )?(?:do not|dont|did not|no longer) (?:need|want|require) (?:it|this|that|them)?(?: (?:now|any ?more|any longer|at all|today))*|(?:please |just )?(?:take|collect|pick) (?:it|this)(?: (?:away|back|up))?|(?:ab |ippo |ipo )?(?:zaroorat|zarurat|jarurat) nah?i?n?(?: hai| rahi)?|"
               r"(?:ippo |ipo |ini )?(?:venam|venaam|vendam|vendaam|theva ?ill?a[i]?)", r"(?:अब |हमें |मुझे )*(?:ज़रूरत|जरूरत) नहीं(?: (?:है|रही))?|(?:இப்ப|இப்போ|இனி|எனக்கு|எங்களுக்கு)? ?தேவை ?(?:இல்லை?|யில்லை?|ப்படாது)"),
    ("online", r"(?:rather |would rather |prefer to )?(?:pay|do it) (?:by|with|on|from|through|over) (?:my |the )?(?:phone|mobile|app|google pay|g ?pay|phone ?pe|paytm|upi)|google pay|(?:on|to) (?:this|my|the same) (?:number|phone|whatsapp)(?: only)?",
               r"फोनपे|फ़ोनपे|गूगल ?पे|जीपे|पेटीएम"),
    ("return", r"(?:(?:i|we) )?(?:have |ve )?(?:already )?(?:bought|got|ordered|purchased|found)(?: (?:it|another|a different|a new|one|the same|cheaper|something|else))+(?: (?:already|elsewhere|somewhere|else|now|from (?:a |the )?\w+|locally))+|(?:(?:i|we) )?(?:have |ve )?already (?:bought|got|ordered|purchased|found) (?:it|one|another|the same)|to them|bhej (?:do|dijiye|dena|den) wapas|(?:unko|unhe|unhi ko|company ko|seller ko)|theva(?:i)? ?(?:illa|illai|yilla)|thevaill?a",
               r"(?:भेज|ले) (?:दो|दें|देना|दीजिए|जाओ|जाइए) वापस|(?:उनको|उन्हें|कंपनी को|दुकान को)|(?:கடைக்கே|கடைக்கு|கம்பெனிக்கு|அவங்களுக்கு)(?: (?:திருப்பி|அனுப்பு|அனுப்பி)\S*)*"),
    ("return", r"(?:i |we )?(?:want|would like|need) to(?= (?:cancel|return))|(?<=cancel )the delivery|with the(?= (?:return|cancellation))|to(?= (?:the )?(?:seller|shop|store|brand|company|warehouse|sender))|(?:cancel|return) process", ""),
    ("return", r"(?:mujhe |muje |hame |humko )?ab (?:ye |yeh )?nah?i?n? (?:chahiye|chaiye|chahie)|nah?i?n? (?:chahiye|chaiye|chahie) ab|nah?i?n? lena(?: hai)?|(?:zaroorat|zarurat|jarurat) nah?i?n?(?: hai)?",
               r"अब (?:यह |ये )?नहीं चाहिए|नहीं लेना(?: है)?|(?:ज़रूरत|जरूरत) नहीं(?: है)?"),
    ("return", r"le (?:jao|jaiye|jana)(?: (?:wapas|waapas|vapas|wapis))?|thirup+i (?:anup+\w*|edu\w*)", r"ले (?:जाओ|जाइए|जाना)"),
))


# Tamil puts its endings on the word: "அனுப்புங்க", "அனுப்புங்கள்", "அனுப்பிடுங்க" and "அனுப்பிவிடுங்கள்" all ask to send it. So here
# it is the beginning of the word that counts, and what may follow. The same for Tamil in Latin letters, where everybody
# spells as they like. Whoever says no ("வரமாட்டேன்", "varathinga", "illa") has a word that is not here.
_DO = "(?:ங்க|ங்கள்|ங்கோ|வும்|ட்டும்|லாம்|டுங்க|டுங்கள்|ருங்க|விடுங்கள்|விடுங்க|வைங்க|ட்டு|டலாம்|டவும்|வையுங்கள்)?"
_I_DO = "(?:றேன்|ரேன்|டுறேன்|டுவேன்|டறேன்|கிறேன்|விடுகிறேன்|விடுவேன்|வேன்|றோம்|டுறோம்|டுவோம்|கிறோம்|வோம்)"
_ONLY = "(?:தான்|தாங்க|யே|வே|ஏ)?"
_I_DO_LATIN = "(?:d|t|r)?(?:u|i|a)?(?:r+|v|d+r|t+r|kir)(?:e+n|o+m)"
_DO_LATIN = "(?:(?:i|u)?(?:d|r)?u?n?ga+(?:l)?|(?:i|u)?vum|la+m|idu|iru|i vidu?ngal?)?"
IN_TAMIL = {
    "": (rf"சரி(?:ங்க|ங்கய்யா|யா|யாக|யான|யானது|யே|ப்பா|மா)?{_ONLY}|ஓகே(?:ங்க|ப்பா|மா)?|சூப்பர்|அருமை|நல்ல(?:து|ா|படியா)?|ஆமா(?:ம்|ங்க|ப்பா|ம்மா|ம்ங்க)?|ஆம்|ஐயா|அய்யா|(?:ப்)?பா|(?:ம்)?மா|சகோ|நண்பா|தம்பி|அக்கா|ஜி|தான்|தாங்க|"
         r"அதே|அதேதான்|அது(?:வே|தான்|தாங்க)?|இது(?:வே|தான்|தாங்க)?|இதே|மிக(?:வும்|ச்)?|ரொம்ப(?:வே|ச்)?|முற்றிலும்|முழுக்க|முழுசா|மொத்தமும்|சொன்ன(?:து|தே|படி|படியே|மாதிரி)?|சொன்னீங்க|சொன்னீர்கள்|எழுதி(?:னது|யது|னதே|ருக்கிறது)|எழுதினீங்க|"
         rf"மறக்கா(?:ம|மல்|மே)|தவறா(?:ம|மல்)|கட்டாய(?:ம்|மா|மாக)|வசதி(?:யான|யா|யாக|தான்)?|(?:பண்ண|பண்ணி|செய்ய|செய்து|செஞ்சி|முடிச்சி|முடி){_DO}|பண்ணு{_DO}|செய்யு{_DO}|இருக்க?ு?(?:ம்|து|ங்க|தே)?|உள்ளது|நடத்து{_DO}|எல்லா(?:ம்|மே)|நீங்க(?:ள்)?|உங்க(?:ள்)?|"
         r"seri(?:nga|ngaiya|ya|yana|yaa|pa|ma|dhan|dhaan)?|sari(?:nga|ya|yana|pa|ma|dhan)?|oke+y?(?:nga|pa)?|super|semma|nalladhu|nallathu|a+ma+(?:m|nga|mnga|pa|ma)?|am|iya|ayya|pa|ma|saar|thambi|akka|dha+n|tha+n|dhanga|"
         r"adh?e+y?|athe|adh?u(?:ve|dhan|dhaan|thaan)?|athu(?:ve|than|thaan)?|idh?u(?:ve|dhan|dhaan|thaan)?|ithu(?:ve|than|thaan)?|rombave?|mikavum|migavum|muzhusa|son+[ae](?:dhu|thu|padi|mathiri|madhiri)?|son+i+n?ga|ezhudh?i(?:nadhu|nathu|nin?ga)|"
         r"kit+[ae]|mara[kc]+a+m[ae]?l?|thavara+m[ae]?l?|ka(?:t+a+yam|ndip+a+ga?)|vasadh?iya+(?:na)?|(?:pan+|seiy?|sey+|mudich+)[iu]?(?:d|r)?[iu]?n?ga|iru[kg]+um|el+a+m[ae]?|neengal?"),
    "home": (rf"எங்க(?:ள்|ளோட)?|என்|என்னோட|(?:வர|வந்து|வாரு|வா|வரு){_DO}|வந்தா|(?:அனுப்பு|அனுப்பி|அனுப்ப){_DO}|(?:கொடு|குடு|கொடுத்து|குடுத்து|தா|தரு){_DO}|கொண்டு|இருப்(?:பேன்|போம்|பாங்க|பார்|பார்கள்|பாள்|பா){_ONLY}|இருக்(?:கேன்|கிறேன்|கோம்|கிறோம்|காங்க){_ONLY}|"
             rf"காத்து(?:ட்டு|க்கிட்டு)?|காத்திரு(?:ப்பேன்|க்கிறேன்|க்கேன்|ப்போம்)|(?:அன்ன|அன்ற?ை|அன்)(?:ை|ி)?க்கு{_ONLY}|அன்னைக்கே|அன்று|அன்றே|அந்த|நாள்(?:ல|ில்|ே|தான்)?|நேரம்{_ONLY}|நேரத்து(?:ல|க்கு|லயே)|வீட்(?:ல|டுல|டில்|டிலேயே|லயே|டுலயே|டுக்கு|டுக்கே){_ONLY}|"
             rf"அவ(?:ங்க|ர்|ங்ககிட்ட|ர்கிட்ட|ரிடம்|ர்களிடம்|ங்களிடம்)|(?:வாங்கி|பெற்று|எடுத்து)(?:க்|க்கொள்)?(?:குவேன்|கிறேன்|வேன்|கறேன்|குவாங்க|வார்|வார்கள்|வோம்)|வாங்கிப்(?:பேன்|பாங்க)|அம்மா|அப்பா|அண்ணன்|அக்கா|தம்பி|மனைவி|கணவர்|"
             r"va+n?ga(?:l|la+m)?|va+nga|va+ru?ngal?|vandh?u?(?:dunga|runga|vidunga|dungal)|varala+m|an+up+[iu]?(?:n?ga|dunga|vidunga|vum)|k(?:o|u)du(?:n?ga|thudunga|ngal)|kondu|iru+p+(?:e+n|o+m|a+nga|a+r)|iru[kc]+(?:e+n|o+m|a+nga)|panr?e+n|ka+thu(?:t+u|kit+u|ndu)?|ka+thiruppe+n|"
             r"an+ai?k+(?:u|ke|e)|an+i[kc]+u|andr?u|andh?a|na+l|neram|nerathu(?:la|ku)|ve+t+(?:la|ula|layee?|ulaye|uku|uke)|vi+t+la|avanga(?:ki+t+a)?|avar(?:ki+t+a)?|va+ng[iu]+(?:p+e+n|kuve+n|karen|p+a+nga|p+a+r|kuva+nga)|am+a|ap+a"),
    "address": (rf"முகவரி(?:க்கு|க்கே|யை|தான்|யில்|யே)?|விலாசம்{_ONLY}|விலாசத்து?க்கு|அட்ரஸ்(?:க்கு|ஸுக்கு)?{_ONLY}|வீடு{_ONLY}|புது|புதிய|இந்த|என்|என்னோட|என்னுடைய|எங்க(?:ள்|ளோட)?|எங்களுடைய|இங்க(?:ே|யே|ேயே)?|(?:மாத்தி|மாத்து|மாற்று|மாற்றி|மாற்ற){_DO}|பின்கோடு|பின்கோடும்|அடையாளம்|அடையாளமும்|"
                r"mu[gk]avari(?:ku|ke|dhan|ye)?|vila+sam|ad+res+(?:u|ku|uke|dhan)?|ve+du|vi+du|pud+h?u|pudh?iya|puth?u|indh?a|en|en+oda|enga(?:l|loda)?|inga(?:e|ye)?|ma+th?[iu]?(?:dunga|nga|ngal)"),
    "return": (rf"(?:வேண்டாம்|வேணாம்|வேண்டா|வேணா){_ONLY}|தேவை(?:யில்லை|யில்ல|ப்படாது)|திரு(?:ப்பி|ம்ப|ம்பவும்)|வாபஸ்|ரத்து|கேன்சல்|ரிட்டர்ன்|எடுத்து(?:ட்டு|ட்டுப்|க்கோங்க|க்கொள்ளுங்கள்|க்குங்க|க்கிட்டு|ச்செல்லுங்கள்|க்கொள்ளவும்)|போ(?:ங்க|ங்கள்|ய்டுங்க|கலாம்|கவும்)|எங்களுக்கு|இனி(?:மே|மேல்)?|"
               r"ve[n]+a+m|ve+nda+m|thiru(?:p+i|mba|mbavum)|wapasu?|va+bas|rath?u|cancel|return|edu?thu?(?:t+u|k+o+n?ga|kunga|kol+ungal)|po+n?ga|po+idunga|engaluk+u|ini(?:me+l?)?"),
    "online": (rf"லிங்க்(?:கை)?|ஜிபே(?:ல|யில்)?|கூகுள்பே|போன்பே|யூபிஐ(?:ல)?|ஆன்லைன்(?:ல|லயே|ில்)?|(?:கட்டி|கட்டு|செலுத்து|செலுத்தி|அனுப்பி|அனுப்பு|பண்ணி|பண்ணு|போட்டு|போடு){_I_DO}|"
               rf"link|gpay|phonepe|online(?:la|laye)?|(?:kat+i?|selut+h?u?|anup+i?|pan+i|po+t+u?){_I_DO_LATIN}"),
}
_ROLES = [(kind, re.compile(pattern)) for kind, pattern in IN_TAMIL.items()]
SAME_AS_BEFORE = rx(r"(?:adh?e|athe) (?:mu[gk]avari|ad+res+|vila+sam)\w*", "அதே (?:முகவரி|அட்ரஸ்|விலாச)")
# Whoever begins with a yes and goes on with these words only talks: "yes, you can come then, somebody is always at home". None of
# them says no, "but", "if", another time or place, or that they still have to think or ask. agent.py looks for that as well.
BESIDE_A_YES = set("""
    absolutely all always and any anybody anyone are aunt aunty because being both brother can carry child children collect collects cousin daughter daughters dear definitely doing each easily elder ensure enough every everybody everyone
    expecting family father folks for friend full fully get gets gives glad good grandfather grandmother granny grandma grandpa great handy happily happy he helper her here hers him his husband i in is it its kid kids kind kindly
    lady lovely lucky maid make makes many members mine most mother much must my neighbour nephew nice niece of ones our ours parents people perfect person planned please prompt properly pure
    receive servant she sister so somebody someone something son sons staff stay staying stays such sure surely
    thats the their them then there these they this those thrilled too total totally truly uncle us usual usually very waiting we well who whole wife 
    with wonderful would your
    aadmi apna apne apni baba baccha bacche bachche badhiya bahu beta beti betiyan bhabhi bhaiya bhi bilkul buaji chacha chachi dada dadi damad ekdam gharwale hamara hamare hamari hamesha hazir hum humare isi
    ji kaamwali kaka kaki khushi ladka ladki lega legi lenge log lungi lunga maa mama mami maid mausi mera mere meri milenge milega milegi milunga milungi mummy naani nana nani padosi pakka papa parivaar pati patni pota poti
    rahega rahegi rahenge rahunga rahungi saas sab sabhi sasur taiyaar taiyar tayaar theek us usi waqt wife waha wahan wahin yahan yahin zaroor
    अपना अपनी अपने आदमी उस उसी एकदम कामवाली काका काकी ख़ुशी खुशी घरवाले चाचा चाची टाइम ठीक तैयार दादा दादी दीदी नानी नाना पति पत्नी पड़ोसी परिवार पापा बच्चा बच्चे बढ़िया बहन बहू बाबा बिल्कुल बेटा बेटी भाई भाभी भैया
    मम्मी मामा मामी माँ मां मिलेगा मिलेगी मिलेंगे मौसी रहेगा लड़का लड़की लूँगा लूंगा लूँगी लूंगी ले लेंगे लेगा लेगी लोग वक़्त वक्त वहाँ वहां वहीं वाइफ सब सभी समय सास ससुर हमेशा हाज़िर हाजिर होंगे होंगी अच्छे अच्छी अच्छा
    அண்ணன் அண்ணி அத்தை அப்பா அம்மா அவங்க அவர் எப்பவும் எல்லாரும் கணவர் குடும்பம் கூட தங்கை தம்பி தாத்தா தான் நல்ல நாங்க நாங்களும் பசங்க பாட்டி பையன் பொண்ணு மகன் மகள் மனைவி மாமா மாமி யாராவது ரெடி ரெடியா வீட்டுக்காரர் எங்க
    annan anni aththai athai kudumbam thangachi thatha paati paatti paiyan ponnu magan magal manaivi purushan veetukaarar veettukaarar yaaravadhu eppavum ellarum naanga""".split())
SAYS_NO = re.compile(r"(?<![a-z])(?:no|not|never|none|nobody|nothing|cannot|\w+n'?t|nah?i?n?|nhi|mat|bina|without|but|if|unless|except|however|though|although|until|instead|rather|before|after|later|or|lekin|par (?!hi|bhi)|agar|magar|warna|varna|ya|phir|baad|"
                     r"ill?ai?|maat+\w*|aana+l?|venda+m?|vena+m?|mudiya\w*|mudiya+dh?u)(?![a-z])|नहीं|नही|(?<![\u0900-\u0963])(?:मत|ना|न|बिना|लेकिन|मगर|पर(?= )|अगर|या|वरना|बाद|फिर)(?![\u0900-\u0963])|இல்ல|மாட்ட|முடியாது|வேண்டா|வேணா|ஆனா|கூடாது|பிறகு|அப்புறம்|அல்லது|ாது|ாதீங்க|ாதீர்", re.I)


def more_than_yes(text: str) -> set[str]:
    """The words of a message with a yes in it that may say more than that yes. agent.py knows which of them fit the wish."""
    text = text.replace("'", "")
    for phrase, word in SAY_AGAIN:
        text = phrase.sub(word, text)
    left = {word for word in besides_yes(text) - ALSO_PLAIN if not _ROLES[0][1].fullmatch(word)}
    return left | {"old"} if SAME_AS_BEFORE.search(text) else left  # "அதே முகவரி" is the one we had before


def fits(kind: str, word: str) -> bool:
    """Is this Tamil word one that people put beside a yes to a delivery ("home"), an address, a return or an online payment?"""
    return any(name == kind and pattern.fullmatch(word) for name, pattern in _ROLES)
