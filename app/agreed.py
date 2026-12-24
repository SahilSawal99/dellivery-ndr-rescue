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
    r"(?:wapas|waapas|wapis|vapas|vapis) (?:kar|kr|bhej|le|lo)\w*(?: (?:do|dena|dijiye|jao|jaiye|jana|lo))?|lauta (?:do|dena|dijiye)|"
    r"(?:i )?(?:do not|don'?t) (?:want|need)(?: it| this| the order| anymore)*|nah?i?n? chahiye",
    r"(?:वापस )?लौटा (?:दो|दें|देना|दीजिए)|वापस (?:भेज|कर|ले)\S*(?: (?:दो|दें|देना|दीजिए|जाओ|जाइए|जाना|लो))?|नहीं चाहिए|"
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
    bas aap aapka aapki aapke aapne mujhe muje mereko humko hame hi toh to ne ka ki ke ye yeh wo woh ise isko aise aisa waise bahut bohot bahot badhiya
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
    house there here around present waiting someone somebody wife husband mother mom mum mummy father dad papa brother sister son daughter parents
    family we he she time timing slot date schedule reschedule re booking bring visit attempt reattempt again parcel order package product item
    receive collect want need see looking forward soon
    pe koi rahega rahegi rahenge rahoonga rahoongi hoga hogi honge milunga milungi milega milegi milenge mera meri mere hum log wahan wahin yahan yahin
    us usi is isi samay waqt aaiye aaiyega aajao aajana aajaiye aajaiyega bhejdo bhejiye bhijwa bhijva bhejwa chahiye
    veetla veetula vitla veettil iruppen irupen iruppom iruppanga iruken irukken irukkom yaravathu yaaravathu yaravadhu amma appa en
    andha antha indha intha neram naal nal vaanga vanga vaangalam varalam vandhudunga anuppunga anupunga anuppidunga anupidunga kondu venum vendum
    रहेगी रहेंगे होगा होगी होंगे मिलूँगा मिलूंगा मिलूँगी मिलूंगी मिलेंगे कोई मेरी मेरे मेरा हम हमारी पत्नी पति माँ मम्मी पापा भाई बहन बेटा बेटी परिवार वाले
    वहीं वहाँ वहां यहीं यहाँ यहां उस उसी इस इसी समय टाइम वक़्त वक्त आइएगा आना भेजें भेजिएगा भिजवा डिलीवर डिलीवरी बुक बुकिंग शेड्यूल चाहिए
    வீட்டில் வீட்ல வீட்டுல வீட்டிலேயே இருப்பேன் இருப்போம் இருப்பாங்க இருப்பார் இருப்பார்கள் இருக்கேன் இருக்கிறேன் இருக்கோம் யாராவது அம்மா அப்பா மனைவி கணவர் என்
    அந்த இந்த நேரம் நேரத்தில் நேரத்துல நாள் நாளில் டைம் தேதி வரலாம் வந்துடுங்க வந்துருங்க அனுப்பவும் அனுப்பிடுங்க அனுப்பி வைங்க வையுங்கள் விடுங்கள்
    பதிவு புக் புக்கிங் டெலிவரி டெலிவர் வேணும் வேண்டும் காத்திருப்பேன் காத்திருக்கிறேன் காத்திருக்கேன்""".split())
AT_THE_DOOR = set("home house here there come deliver delivery डिलीवरी டெலிவரி aana aao aaiye ghar घर आना आओ आइए வீட்டில் வீட்ல வீட்டுல வாங்க வரலாம் veetla veetula vaanga".split())
WITH_ADDRESS = PLAIN_ADDRESS | set("""
    new updated update full exact current proper actual save use note record records system register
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
    ("", r"you(?: have|ve)? (?:got|understood|heard|read|noted) (?:it|me|that|this|everything)|(?<=sahi )(?:bataya|batayi|samjhe|samjha|samjhi|bola|bole|kaha|likha)",
         r"(?<=सही )(?:समझे|समझा|समझी|बताया|बताई|कहा|लिखा)|சொன்னது(?=\s*சரி)|சொன்ன(?:படி|மாதிரி)"),
    # "Fine by me", "it will be fine", "Wednesday in the evening"
    ("", r"(?<=fine )by me|(?<=good )by me|(?<=okay )by me|(?<=ok )by me|from my (?:side|end)|(?:in|during) the(?= (?:morning|afternoon|evening|night))", ""),
    ("", r"will(?= (?:be|do|work|suit) (?:just |really |absolutely )?(?:fine|good|great|perfect|ok|okay|nice|best|convenient))", ""),
    # "Go on", "make the change", "aage badhiye", "confirm kar raha hu"
    ("", r"carry on|go on|make (?:the |this |these )?changes?|make it happen|get it done|aage ba(?:dh|d|rh)(?:o|iye|e|en|ein)|(?<=confirm )kar (?:raha|rahi|rahe)", r"आगे बढ़?(?:ें|ो|िए|िये)|कर (?:रहा|रही|रहे)"),
    # -- a delivery: "my wife will be at home", "that day is fine", "us din", "main intezaar karunga", "aa jaiye" --
    ("home", r"(?:(?:i|we|he|she|they|one|body|wife|husband|mother|mom|mum|father|dad|brother|sister|son|daughter|parents|family) )?(?:will|shall|ill|well|hell|theyll) (?:definitely |surely |also |all )?"
             r"(?:be (?:at |in |around )?(?:home|there|here|available|around|present|waiting|free|the house)|wait (?:for (?:it|you|the \w+))|receive|collect|accept|take it)", ""),
    ("home", r"at (?:that|this|the) (?:time|hour)|(?:that|this|the|whole|full|all|every) day|(?:us|usi|is|isi|wahi|yahi|ye|yeh|pura|poora) din|(?:is|am|are|be) at home", r"(?:उस|उसी|इस|इसी|यही|वही|पूरे|पूरा) दिन|घर (?:पर|पे|में)"),
    ("home", r"in ?te?zaa?r (?:karunga|karungi|karenge|rahega)|(?:wahi|wahin)(?= (?:rah|mil|hu|hoon))|(?:yahi|yehi|wahi) (?:to )?(?:chahiye|chaiye|chahie)(?: (?:tha|thi))?",
             r"इंतज़?ार (?:करूँगा|करूंगा|करूँगी|करूंगी|करेंगे|रहेगा)|(?:यही|वही) (?:तो )?चाहिए(?: (?:था|थी))?"),
    ("home", r"(?:le|la) (?:aana|aaiye|aaiyega|aao)|(?:aa|de) (?:jana|jaana|jaiye|jaiyega|jaye|jayen)", r"(?:ले|ला) (?:आना|आइए|आइएगा|आओ)|(?:आ|दे) (?:जाना|जाइएगा|जाएँ|जाएं)"),
    # -- an address: "the landmark is also correct", "change it to this address", "address badal do", but not "change the landmark" --
    ("address", rf"(?:land ?mark|pin ?code|pin)(?: (?:and|aur) (?:the )?(?:address|land ?mark|pin ?code|pin))?(?= {_VERY}{_FINE})",
                rf"(?:लैंडमार्क|पिन ?कोड)(?= {_VERY_HINDI}(?:सही|ठीक))|(?:அடையாள|பின் ?கோடு)\S*(?=\s*சரி)"),
    ("address", r"(?:change|edit) (?:(?:it|this|that|the|my|to) ){0,3}address(?: to (?:this|that))?|(?:address|pata) (?:badal|change) (?:do|dijiye|den|dein|dena|kar do|kar dijiye|pannunga|pannidunga)|(?:address|pate) p[ae]r?",
                r"(?:पता|एड्रेस) (?:बदल|चेंज)(?: कर)? (?:दो|दें|दीजिए|दीजिएगा|देना)|(?:पते|एड्रेस) (?:पर|पे)|முகவரி(?:யை)? (?:மாத்த|மாற்ற)\S*"),
    # -- online payment: "I'll pay now", "change it to online", "instead of cash", "abhi pay karta hu", "once I get the link" --
    ("online", r"(?:change|move|make) (?:(?:it|this|that|the|my|payment|order|mode) ){0,3}(?:to |as )?(?:online|prepaid|upi)|by(?= (?:upi|gpay|phonepe|paytm|link))|instead of cash|(?<=pay )(?:right )?now", ""),
    ("online", r"(?:(?:i|we) (?:will|shall|am going to|am ready to|prefer to|want to)|ill|well)(?= (?:pay|(?:do|make) (?:the|it|online)))", ""),
    ("online", r"(?:abhi|ippove|ippave)(?= (?:online |upi se |link se )?(?:pay|payment|kat|sel))|(?:once|when|as soon as) (?:i|we) (?:get|receive) (?:it|the (?:payment )?link)|link (?:aate|milte) hi",
               r"अभी (?=(?:ऑनलाइन )?(?:भुगतान|पेमेंट|पे))|இப்போ?(?:வே|தே)? (?=ஆன்லைன்|பே|செலுத்|கட்ட)"),
    # -- a return: "I no longer need it", "I want to cancel it", "send it to the seller", "ab nahi chahiye", "le jao wapas" --
    ("return", r"(?:(?:i|we) )?(?:no longer|really do not|really dont) (?:want|need|require)(?: (?:it|this|the order|the parcel))?|not (?:needed|required|interested|wanted)(?: any ?more)?", ""),
    ("return", r"(?:i |we )?(?:want|would like|need) to(?= (?:cancel|return))|(?<=cancel )the delivery|with the(?= (?:return|cancellation))|to(?= (?:the )?(?:seller|shop|store|brand|company|warehouse|sender))|(?:cancel|return) process", ""),
    ("return", r"(?:mujhe |muje |hame |humko )?ab (?:ye |yeh )?nah?i?n? (?:chahiye|chaiye|chahie)|nah?i?n? (?:chahiye|chaiye|chahie) ab|nah?i?n? lena(?: hai)?|(?:zaroorat|zarurat|jarurat) nah?i?n?(?: hai)?",
               r"अब (?:यह |ये )?नहीं चाहिए|नहीं लेना(?: है)?|(?:ज़रूरत|जरूरत) नहीं(?: है)?"),
    ("return", r"le (?:jao|jaiye|jana)(?: (?:wapas|waapas|vapas|wapis))?|thirup+i (?:anup+\w*|edu\w*)", r"ले (?:जाओ|जाइए|जाना)"),
))


def more_than_yes(text: str) -> set[str]:
    """The words of a message with a yes in it that may say more than that yes. agent.py knows which of them fit the wish."""
    text = text.replace("'", "")
    for phrase, word in SAY_AGAIN:
        text = phrase.sub(word, text)
    return besides_yes(text) - ALSO_PLAIN
