"""
Every sentence the agent can say, in four languages.

Fixed wording, so the agent can never invent a promise. Refunds, discounts and
free delivery appear only where the agent says it cannot offer them.
"""
from collections.abc import Iterable
from datetime import date

LANGUAGES = ("en", "hinglish", "hi", "ta")
TONES = ("friendly", "formal")  # chosen per brand; TEXT is the friendly one, FORMAL replaces some of it

# Buttons under the chat. Each is sent as an ordinary message, so the agent must
# understand every one of them: tests/test_suggestions.py checks that it does.
BUTTON = {
    "yes": {"en": "Yes, correct", "hinglish": "Haan, sahi hai", "hi": "हाँ, सही है", "ta": "ஆம், சரி"},
    "change": {"en": "No, change it", "hinglish": "Nahi, badalna hai", "hi": "नहीं, बदलना है", "ta": "இல்லை, மாற்ற வேண்டும்"},
    "pay_online": {"en": "Pay online", "hinglish": "Online pay karna hai", "hi": "ऑनलाइन भुगतान करना है", "ta": "ஆன்லைனில் செலுத்துகிறேன்"},
    "day": {"en": "Day", "hinglish": "Din", "hi": "दिन", "ta": "நாள்"},
    "time": {"en": "Time", "hinglish": "Samay", "hi": "समय", "ta": "நேரம்"},
    "unit": {"en": "House number", "hinglish": "Ghar ka number", "hi": "मकान नंबर", "ta": "வீட்டு எண்"},
    "landmark": {"en": "Landmark", "hinglish": "Landmark", "hi": "लैंडमार्क", "ta": "அடையாளம்"},
    "no_landmark": {"en": "No landmark", "hinglish": "Koi landmark nahi", "hi": "कोई लैंडमार्क नहीं", "ta": "அடையாளம் இல்லை"},
    "pincode": {"en": "Pincode", "hinglish": "Pincode", "hi": "पिनकोड", "ta": "பின்கோடு"},
    "return": {"en": "Return the order", "hinglish": "Order nahi chahiye", "hi": "ऑर्डर नहीं चाहिए", "ta": "ஆர்டர் வேண்டாம்"},
}

SLOT = {
    "en": {"morning": "morning", "afternoon": "afternoon", "evening": "evening"},
    "hinglish": {"morning": "subah", "afternoon": "dopahar", "evening": "shaam"},
    "hi": {"morning": "सुबह", "afternoon": "दोपहर", "evening": "शाम"},
    "ta": {"morning": "காலை", "afternoon": "மதியம்", "evening": "மாலை"},
}
_WEEKDAY = {
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    "hi": ["सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"],
    "ta": ["திங்கள்", "செவ்வாய்", "புதன்", "வியாழன்", "வெள்ளி", "சனி", "ஞாயிறு"],
}
_MONTH = {
    "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
    "hi": ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"],
    "ta": ["ஜனவரி", "பிப்ரவரி", "மார்ச்", "ஏப்ரல்", "மே", "ஜூன்", "ஜூலை", "ஆகஸ்ட்", "செப்டம்பர்", "அக்டோபர்", "நவம்பர்", "டிசம்பர்"],
}

TEXT = {
    # -- opening message, one per failure reason --
    "hello": {
        "en": "Hi {name}, this is the Dellivery assistant about your {brand} order ({item}, Rs {amount} cash on delivery).",
        "hinglish": "Namaste {name}, main Dellivery assistant hoon, aapke {brand} order ({item}, Rs {amount} COD) ke baare mein.",
        "hi": "नमस्ते {name}, मैं Dellivery असिस्टेंट हूँ, आपके {brand} ऑर्डर ({item}, Rs {amount} COD) के बारे में।",
        "ta": "வணக்கம் {name}, உங்கள் {brand} ஆர்டர் ({item}, Rs {amount} COD) பற்றி Dellivery உதவியாளர் பேசுகிறேன்."},
    "ask_CUSTOMER_NOT_REACHABLE": {
        "en": "We tried to deliver it but could not reach you. Which day and time suits you: morning, afternoon or evening?",
        "hinglish": "Hum delivery ke liye aaye the par aapse baat nahi ho payi. Kis din aur kab aayein: subah, dopahar ya shaam?",
        "hi": "हम डिलीवरी के लिए आए थे पर आपसे संपर्क नहीं हो पाया। किस दिन और कब आएँ: सुबह, दोपहर या शाम?",
        "ta": "டெலிவரிக்கு வந்தோம், ஆனால் உங்களைத் தொடர்பு கொள்ள முடியவில்லை. எந்த நாள், எப்போது வரலாம்: காலை, மதியம் அல்லது மாலை?"},
    "ask_FUTURE_DELIVERY_REQUESTED": {
        "en": "You asked us to come later. Which day and time suits you: morning, afternoon or evening?",
        "hinglish": "Aapne baad mein aane ko kaha tha. Kis din aur kab aayein: subah, dopahar ya shaam?",
        "hi": "आपने बाद में आने को कहा था। किस दिन और कब आएँ: सुबह, दोपहर या शाम?",
        "ta": "பிறகு வரச் சொன்னீர்கள். எந்த நாள், எப்போது வரலாம்: காலை, மதியம் அல்லது மாலை?"},
    "ask_ADDRESS_ISSUE": {
        "en": "Our courier could not find your address. Please send the house number and street, a landmark and the 6-digit pincode.",
        "hinglish": "Courier ko aapka address nahi mila. Please ghar ka number aur gali, ek landmark aur 6 digit ka pincode bhejiye.",
        "hi": "कूरियर को आपका पता नहीं मिला। कृपया मकान नंबर और गली, एक लैंडमार्क और 6 अंकों का पिनकोड भेजिए।",
        "ta": "கூரியரால் உங்கள் முகவரியைக் கண்டுபிடிக்க முடியவில்லை. வீட்டு எண், தெரு, ஒரு அடையாளம் மற்றும் 6 இலக்க பின்கோடு அனுப்புங்கள்."},
    "ask_COD_NOT_READY": {
        "en": "The cash was not ready when we came. Would you like to pay online instead, or should we come again on another day?",
        "hinglish": "Delivery ke time cash ready nahi tha. Kya aap online pay karna chahenge, ya hum kisi aur din aayein?",
        "hi": "डिलीवरी के समय नकद तैयार नहीं था। क्या आप ऑनलाइन भुगतान करना चाहेंगे, या हम किसी और दिन आएँ?",
        "ta": "டெலிவரி நேரத்தில் பணம் தயாராக இல்லை. ஆன்லைனில் செலுத்த விரும்புகிறீர்களா, அல்லது வேறு நாள் வரலாமா?"},
    "ask_CUSTOMER_REFUSED": {
        "en": "The delivery was not accepted. Would you still like the order? If yes, tell us the day and time. If not, we will send it back.",
        "hinglish": "Delivery accept nahi hui. Kya aapko order chahiye? Agar haan, to din aur time batayein. Agar nahi, to hum wapas bhej denge.",
        "hi": "डिलीवरी स्वीकार नहीं हुई। क्या आपको ऑर्डर चाहिए? अगर हाँ, तो दिन और समय बताइए। अगर नहीं, तो हम वापस भेज देंगे।",
        "ta": "டெலிவரி ஏற்கப்படவில்லை. ஆர்டர் இன்னும் வேண்டுமா? ஆம் என்றால் நாள், நேரம் சொல்லுங்கள். இல்லையென்றால் திருப்பி அனுப்புவோம்."},
    # -- the same questions, for a brand where the agent may not do everything itself --
    "ask_COD_NOT_READY_without_prepaid": {
        "en": "The cash was not ready when we came. Which day and time should we come again: morning, afternoon or evening?",
        "hinglish": "Delivery ke time cash ready nahi tha. Hum dobara kis din aur kab aayein: subah, dopahar ya shaam?",
        "hi": "डिलीवरी के समय नकद तैयार नहीं था। हम दोबारा किस दिन और कब आएँ: सुबह, दोपहर या शाम?",
        "ta": "டெலிவரி நேரத்தில் பணம் தயாராக இல்லை. மீண்டும் எந்த நாள், எப்போது வரலாம்: காலை, மதியம் அல்லது மாலை?"},
    "ask_CUSTOMER_REFUSED_without_rto": {
        "en": "The delivery was not accepted. Would you still like the order? If yes, tell us the day and time. If not, our delivery desk will help you.",
        "hinglish": "Delivery accept nahi hui. Kya aapko order chahiye? Agar haan, to din aur time batayein. Agar nahi, to hamari delivery team aapki madad karegi.",
        "hi": "डिलीवरी स्वीकार नहीं हुई। क्या आपको ऑर्डर चाहिए? अगर हाँ, तो दिन और समय बताइए। अगर नहीं, तो हमारी डिलीवरी टीम आपकी मदद करेगी।",
        "ta": "டெலிவரி ஏற்கப்படவில்லை. ஆர்டர் இன்னும் வேண்டுமா? ஆம் என்றால் நாள், நேரம் சொல்லுங்கள். இல்லையென்றால் எங்கள் டெலிவரி குழு உதவும்."},
    "no_prepaid": {
        "en": "Online payment is not available for this order.", "hinglish": "Is order ke liye online payment nahi ho sakta.",
        "hi": "इस ऑर्डर के लिए ऑनलाइन भुगतान नहीं हो सकता।", "ta": "இந்த ஆர்டருக்கு ஆன்லைனில் செலுத்த முடியாது."},
    "opt_out_hint": {
        "en": "Reply STOP to stop these messages.",
        "hinglish": "Messages band karne ke liye STOP likhein.",
        "hi": "मैसेज बंद करने के लिए STOP लिखें।",
        "ta": "செய்திகளை நிறுத்த STOP என அனுப்புங்கள்."},
    "any_language": {"en": "You can reply in English, Hindi or Tamil. हिंदी या தமிழ் में भी जवाब दे सकते हैं."},
    "our_languages": {
        "en": "I can write in {languages}.",
        "hinglish": "Main {languages} mein likh sakta hoon.",
        "hi": "मैं {languages} में लिख सकता हूँ।",
        "ta": "என்னால் {languages} ஆகிய மொழிகளில் எழுத முடியும்."},
    "already_booked": {
        "en": "Your delivery is already booked for {when}. Would you like to change it?",
        "hinglish": "Aapki delivery {when} ke liye pehle se booked hai. Kya aap badalna chahte hain?",
        "hi": "आपकी डिलीवरी {when} के लिए पहले से बुक है। क्या आप बदलना चाहते हैं?",
        "ta": "உங்கள் டெலிவரி ஏற்கனவே பதிவாகியுள்ளது: {when}. மாற்ற வேண்டுமா?"},

    # -- asking for what is missing --
    "need_day": {
        "en": "Which day should we come? We can deliver on {days}.",
        "hinglish": "Kis din aayein? Hum in dino aa sakte hain: {days}.",
        "hi": "किस दिन आएँ? हम इन दिनों आ सकते हैं: {days}।",
        "ta": "எந்த நாள் வரலாம்? இந்த நாட்களில் வர முடியும்: {days}."},
    "one_day": {
        "en": "We can come on {days}. Does that suit you?",
        "hinglish": "Hum {days} ko aa sakte hain. Kya yeh theek rahega?",
        "hi": "हम {days} को आ सकते हैं। क्या यह ठीक रहेगा?",
        "ta": "{days} அன்று வர முடியும். அது சரியா?"},
    "only_days": {
        "en": "Sorry, we can only come on {days}. Does one of these days suit you?",
        "hinglish": "Sorry, hum sirf in dino aa sakte hain: {days}. Kya inme se koi din theek rahega?",
        "hi": "माफ़ कीजिए, हम सिर्फ़ इन दिनों आ सकते हैं: {days}। क्या इनमें से कोई दिन ठीक रहेगा?",
        "ta": "மன்னிக்கவும், இந்த நாட்களில் மட்டுமே வர முடியும்: {days}. இதில் ஏதாவது ஒரு நாள் சரியா?"},
    "need_slot": {
        "en": "What time on {day}: {slots}?",
        "hinglish": "{day} ko kab aayein: {slots}?",
        "hi": "{day} को कब आएँ: {slots}?",
        "ta": "{day} அன்று எப்போது வரலாம்: {slots}?"},
    "one_slot": {
        "en": "On {day} we can come in the {slots}. Does that suit you?",
        "hinglish": "{day} ko hum is time aa sakte hain: {slots}. Kya yeh theek rahega?",
        "hi": "{day} को हम इस समय आ सकते हैं: {slots}। क्या यह ठीक रहेगा?",
        "ta": "{day} அன்று இந்த நேரத்தில் வர முடியும்: {slots}. அது சரியா?"},
    "bad_day": {
        "en": "Sorry, we cannot deliver on {day}. We can come on {days}. Which day suits you?",
        "hinglish": "Sorry, {day} ko delivery nahi ho sakti. Hum in dino aa sakte hain: {days}. Kaunsa din theek rahega?",
        "hi": "माफ़ कीजिए, {day} को डिलीवरी नहीं हो सकती। हम इन दिनों आ सकते हैं: {days}। कौन सा दिन ठीक रहेगा?",
        "ta": "மன்னிக்கவும், {day} அன்று டெலிவரி இல்லை. இந்த நாட்களில் வர முடியும்: {days}. எந்த நாள் சரி?"},
    "slot_over": {
        "en": "That time today has already passed. What time on {day}: {slots}?",
        "hinglish": "Aaj woh time nikal chuka hai. {day} ko kab aayein: {slots}?",
        "hi": "आज वह समय निकल चुका है। {day} को कब आएँ: {slots}?",
        "ta": "இன்று அந்த நேரம் முடிந்துவிட்டது. {day} அன்று எப்போது வரலாம்: {slots}?"},
    "need_line1": {
        "en": "Please send the house or flat number with the street or area.",
        "hinglish": "Please ghar ya flat ka number aur gali ya area bhejiye.",
        "hi": "कृपया मकान या फ्लैट नंबर और गली या इलाका भेजिए।",
        "ta": "வீட்டு அல்லது பிளாட் எண், தெரு அல்லது பகுதியை அனுப்புங்கள்."},
    "need_street": {
        "en": "Please send the street or area too.", "hinglish": "Please gali ya area bhi bhejiye.",
        "hi": "कृपया गली या इलाका भी भेजिए।", "ta": "தெரு அல்லது பகுதியையும் அனுப்புங்கள்."},
    "need_unit": {
        "en": "Please send the right house or flat number.", "hinglish": "Please ghar ya flat ka sahi number bhejiye.",
        "hi": "कृपया मकान या फ्लैट का सही नंबर भेजिए।", "ta": "சரியான வீட்டு அல்லது பிளாட் எண்ணை அனுப்புங்கள்."},
    "need_landmark": {
        "en": "Please send a landmark near your home, such as a shop, school or temple.",
        "hinglish": "Please ghar ke paas ka ek landmark bhejiye, jaise dukaan, school ya mandir.",
        "hi": "कृपया घर के पास का एक लैंडमार्क भेजिए, जैसे दुकान, स्कूल या मंदिर।",
        "ta": "வீட்டின் அருகிலுள்ள ஒரு அடையாளத்தை அனுப்புங்கள், உதாரணமாக கடை, பள்ளி அல்லது கோவில்."},
    "need_landmark_or_no": {
        "en": "A landmark is a place near your home that is easy to find, such as a shop, school or temple. If there is none, reply NO.",
        "hinglish": "Landmark matlab ghar ke paas ki koi jagah jo aasani se mil jaye, jaise dukaan, school ya mandir. Agar koi nahi hai to NO likhein.",
        "hi": "लैंडमार्क यानी घर के पास की कोई जगह जो आसानी से मिल जाए, जैसे दुकान, स्कूल या मंदिर। अगर कोई नहीं है तो नहीं लिखें।",
        "ta": "அடையாளம் என்பது வீட்டின் அருகில் எளிதில் கண்டுபிடிக்கக்கூடிய ஓர் இடம், உதாரணமாக கடை, பள்ளி அல்லது கோவில். எதுவும் இல்லை என்றால் இல்லை என அனுப்புங்கள்."},
    "need_pincode": {
        "en": "Please send the 6-digit pincode.",
        "hinglish": "Please 6 digit ka pincode bhejiye.",
        "hi": "कृपया 6 अंकों का पिनकोड भेजिए।",
        "ta": "6 இலக்க பின்கோடு அனுப்புங்கள்."},
    "pincode_length": {
        "en": "{pincode} is not a valid pincode, it needs 6 digits. Please check and send it again.",
        "hinglish": "{pincode} sahi pincode nahi hai, 6 digit hone chahiye. Please check karke dobara bhejiye.",
        "hi": "{pincode} सही पिनकोड नहीं है, 6 अंक होने चाहिए। कृपया देखकर दोबारा भेजिए।",
        "ta": "{pincode} சரியான பின்கோடு அல்ல, 6 இலக்கங்கள் வேண்டும். சரிபார்த்து மீண்டும் அனுப்புங்கள்."},
    "pincode_unserviceable": {
        "en": "Sorry, we do not deliver to pincode {pincode}.",
        "hinglish": "Sorry, pincode {pincode} par hum deliver nahi karte.",
        "hi": "माफ़ कीजिए, पिनकोड {pincode} पर हम डिलीवरी नहीं करते।",
        "ta": "மன்னிக்கவும், பின்கோடு {pincode} க்கு டெலிவரி இல்லை."},
    "other_address": {
        "en": "Is there another address, or should we send the order back?",
        "hinglish": "Koi aur address hai, ya order wapas bhej dein?",
        "hi": "कोई और पता है, या ऑर्डर वापस भेज दें?",
        "ta": "வேறு முகவரி உள்ளதா, அல்லது ஆர்டரைத் திருப்பி அனுப்பலாமா?"},
    "pincode_city": {
        "en": "Pincode {pincode} does not look like a {city} pincode.",
        "hinglish": "Pincode {pincode} {city} ka nahi lag raha.",
        "hi": "पिनकोड {pincode} {city} का नहीं लग रहा।",
        "ta": "பின்கோடு {pincode} {city} உடையது போல் தெரியவில்லை."},

    # -- confirming back --
    "confirm": {
        "en": "Please confirm: {summary}. Is this correct? Reply YES or tell me what to change.",
        "hinglish": "Please confirm karein: {summary}. Sahi hai? YES likhein ya batayein kya badalna hai.",
        "hi": "कृपया पुष्टि करें: {summary}। क्या यह सही है? हाँ लिखें या बताएँ क्या बदलना है।",
        "ta": "உறுதிப்படுத்தவும்: {summary}. இது சரியா? ஆம் என அனுப்புங்கள் அல்லது மாற்றத்தைச் சொல்லுங்கள்."},
    "part_reattempt": {"en": "delivery on {when}", "hinglish": "delivery {when}", "hi": "डिलीवरी {when}", "ta": "டெலிவரி {when}"},
    "part_address": {
        "en": "new address: {line1}, landmark {landmark}, pincode {pincode}",
        "hinglish": "naya address: {line1}, landmark {landmark}, pincode {pincode}",
        "hi": "नया पता: {line1}, लैंडमार्क {landmark}, पिनकोड {pincode}",
        "ta": "புதிய முகவரி: {line1}, அடையாளம் {landmark}, பின்கோடு {pincode}"},
    "part_address_only": {
        "en": "new address: {line1}, no landmark, pincode {pincode}",
        "hinglish": "naya address: {line1}, koi landmark nahi, pincode {pincode}",
        "hi": "नया पता: {line1}, कोई लैंडमार्क नहीं, पिनकोड {pincode}",
        "ta": "புதிய முகவரி: {line1}, அடையாளம் இல்லை, பின்கோடு {pincode}"},
    "part_same_street": {
        "en": "your address as we have it, with landmark {landmark} and pincode {pincode}",
        "hinglish": "aapka wahi address jo hamare paas hai, landmark {landmark}, pincode {pincode}",
        "hi": "आपका वही पता जो हमारे पास है, लैंडमार्क {landmark}, पिनकोड {pincode}",
        "ta": "எங்களிடம் உள்ள உங்கள் முகவரி, அடையாளம் {landmark}, பின்கோடு {pincode}"},
    "part_same_street_only": {
        "en": "your address as we have it, with pincode {pincode}",
        "hinglish": "aapka wahi address jo hamare paas hai, pincode {pincode} ke saath",
        "hi": "आपका वही पता जो हमारे पास है, पिनकोड {pincode} के साथ",
        "ta": "எங்களிடம் உள்ள உங்கள் முகவரி, பின்கோடு {pincode}"},
    "part_prepaid": {
        "en": "pay Rs {amount} online instead of cash", "hinglish": "Rs {amount} cash ki jagah online payment",
        "hi": "Rs {amount} नकद की जगह ऑनलाइन भुगतान", "ta": "Rs {amount} பணத்திற்கு பதிலாக ஆன்லைன் கட்டணம்"},
    "part_rto": {
        "en": "cancel this delivery and send the order back", "hinglish": "delivery cancel karke order wapas bhejna",
        "hi": "डिलीवरी रद्द करके ऑर्डर वापस भेजना", "ta": "டெலிவரியை ரத்து செய்து ஆர்டரைத் திருப்பி அனுப்புதல்"},
    "part_rto_without_rto": {
        "en": "ask our delivery desk to send the order back", "hinglish": "order wapas bhejne ke liye hamari delivery team ko batana",
        "hi": "ऑर्डर वापस भेजने के लिए हमारी डिलीवरी टीम को बताना", "ta": "ஆர்டரைத் திருப்பி அனுப்ப எங்கள் டெலிவரி குழுவிடம் கேட்பது"},
    "what_to_change": {
        "en": "No problem. What should I change?", "hinglish": "Koi baat nahi. Kya badalna hai?",
        "hi": "कोई बात नहीं। क्या बदलना है?", "ta": "பரவாயில்லை. எதை மாற்ற வேண்டும்?"},
    "stays_booked": {
        "en": "Until then, your delivery stays booked for {when}.", "hinglish": "Tab tak aapki delivery {when} ke liye hi booked hai.",
        "hi": "तब तक आपकी डिलीवरी {when} के लिए ही बुक है।", "ta": "அதுவரை உங்கள் டெலிவரி இப்படியே இருக்கும்: {when}."},

    # -- after the TMS accepted it --
    "done_reattempt": {
        "en": "Done. Your delivery is booked for {when}.", "hinglish": "Ho gaya. Aapki delivery {when} ke liye booked hai.",
        "hi": "हो गया। आपकी डिलीवरी {when} के लिए बुक है।", "ta": "முடிந்தது. உங்கள் டெலிவரி பதிவாகியுள்ளது: {when}."},
    "done_address": {
        "en": "Your address is updated.", "hinglish": "Aapka address update ho gaya hai.",
        "hi": "आपका पता अपडेट हो गया है।", "ta": "உங்கள் முகவரி புதுப்பிக்கப்பட்டது."},
    "done_prepaid": {
        "en": "Your order is switched to online payment. Pay here: {link}", "hinglish": "Aapka order online payment par switch ho gaya hai. Yahan pay karein: {link}",
        "hi": "आपका ऑर्डर ऑनलाइन भुगतान पर बदल दिया गया है। यहाँ भुगतान करें: {link}", "ta": "உங்கள் ஆர்டர் ஆன்லைன் கட்டணத்திற்கு மாற்றப்பட்டது. இங்கே செலுத்துங்கள்: {link}"},
    "done_prepaid_no_link": {  # the TMS switched it, and its answer holds no link: a person sends that
        "en": "Your order is switched to online payment. Our delivery desk will send you the payment link.",
        "hinglish": "Aapka order online payment par switch ho gaya hai. Payment link aapko hamari delivery team bhejegi.",
        "hi": "आपका ऑर्डर ऑनलाइन भुगतान पर बदल दिया गया है। भुगतान का लिंक आपको हमारी डिलीवरी टीम भेजेगी।",
        "ta": "உங்கள் ஆர்டர் ஆன்லைன் கட்டணத்திற்கு மாற்றப்பட்டது. பணம் செலுத்தும் லிங்க்கை எங்கள் டெலிவரி குழு அனுப்பும்."},
    "done_rto": {
        "en": "Done. The order will be sent back and we will not attempt delivery again.", "hinglish": "Ho gaya. Order wapas bhej diya jayega, dobara delivery nahi hogi.",
        "hi": "हो गया। ऑर्डर वापस भेज दिया जाएगा, दोबारा डिलीवरी नहीं होगी।", "ta": "முடிந்தது. ஆர்டர் திருப்பி அனுப்பப்படும், மீண்டும் டெலிவரி முயற்சி இருக்காது."},
    "when_to_come": {
        "en": "Which day and time should we come? We can deliver on {days}.", "hinglish": "Ab kis din aur kab aayein? Hum in dino aa sakte hain: {days}.",
        "hi": "अब किस दिन और कब आएँ? हम इन दिनों आ सकते हैं: {days}।", "ta": "எந்த நாள், எப்போது வரலாம்? இந்த நாட்களில் வர முடியும்: {days}."},
    "all_set": {
        "en": "You're all set. Reply here if anything changes.", "hinglish": "Sab set hai. Kuch badalna ho to yahan likhein.",
        "hi": "सब तय है। कुछ बदलना हो तो यहाँ लिखें।", "ta": "எல்லாம் சரி. ஏதாவது மாற்றம் இருந்தால் இங்கே எழுதுங்கள்."},

    # -- everything that is not a delivery decision --
    "no_promise": {
        "en": "I'm not able to offer discounts or refunds. I can book a new delivery, or send the order back. Which would you like?",
        "hinglish": "Main discount ya refund offer nahi kar sakta. Main nayi delivery book kar sakta hoon ya order wapas bhej sakta hoon. Aap kya chahenge?",
        "hi": "मैं छूट या रिफंड नहीं दे सकता। मैं नई डिलीवरी बुक कर सकता हूँ या ऑर्डर वापस भेज सकता हूँ। आप क्या चाहेंगे?",
        "ta": "என்னால் தள்ளுபடி அல்லது ரீஃபண்ட் வழங்க முடியாது. புதிய டெலிவரி பதிவு செய்யலாம் அல்லது ஆர்டரைத் திருப்பி அனுப்பலாம். எது வேண்டும்?"},
    "no_promise_short": {
        "en": "I'm not able to offer discounts or refunds.", "hinglish": "Main discount ya refund offer nahi kar sakta.",
        "hi": "मैं छूट या रिफंड नहीं दे सकता।", "ta": "என்னால் தள்ளுபடி அல்லது ரீஃபண்ட் வழங்க முடியாது."},
    "redirect": {
        "en": "I can only help with your {brand} delivery.", "hinglish": "Main sirf aapki {brand} delivery mein madad kar sakta hoon.",
        "hi": "मैं सिर्फ़ आपकी {brand} डिलीवरी में मदद कर सकता हूँ।", "ta": "உங்கள் {brand} டெலிவரிக்கு மட்டுமே என்னால் உதவ முடியும்."},
    "not_understood": {
        "en": "Sorry, I did not understand that.", "hinglish": "Maaf kijiye, main samajh nahi paya.",
        "hi": "माफ़ कीजिए, मैं समझ नहीं पाया।", "ta": "மன்னிக்கவும், எனக்குப் புரியவில்லை."},
    "only_text": {
        "en": "Sorry, I can only read text messages here.", "hinglish": "Maaf kijiye, main yahan sirf likhe hue messages padh sakta hoon.",
        "hi": "माफ़ कीजिए, मैं यहाँ सिर्फ़ लिखे हुए मैसेज पढ़ सकता हूँ।", "ta": "மன்னிக்கவும், இங்கே எழுதப்பட்ட செய்திகளை மட்டுமே என்னால் படிக்க முடியும்."},
    "order_info": {
        "en": "This is about your {brand} order: {item}, Rs {amount} cash on delivery.", "hinglish": "Yeh aapke {brand} order ke baare mein hai: {item}, Rs {amount} cash on delivery.",
        "hi": "यह आपके {brand} ऑर्डर के बारे में है: {item}, Rs {amount} कैश ऑन डिलीवरी।", "ta": "இது உங்கள் {brand} ஆர்டர் பற்றியது: {item}, Rs {amount} பணம் கொடுத்து பெறுதல்."},
    "order_info_prepaid": {
        "en": "This is about your {brand} order: {item}, Rs {amount}, to be paid online.", "hinglish": "Yeh aapke {brand} order ke baare mein hai: {item}, Rs {amount}, online payment.",
        "hi": "यह आपके {brand} ऑर्डर के बारे में है: {item}, Rs {amount}, ऑनलाइन भुगतान।", "ta": "இது உங்கள் {brand} ஆர்டர் பற்றியது: {item}, Rs {amount}, ஆன்லைன் கட்டணம்."},
    "sorry_for_the_wait": {
        "en": "I am sorry that you had to wait.", "hinglish": "Aapko intezar karna pada, iske liye maaf kijiye.",
        "hi": "आपको इंतज़ार करना पड़ा, इसके लिए माफ़ कीजिए।", "ta": "உங்களைக் காத்திருக்க வைத்ததற்கு மன்னிக்கவும்."},
    "about_robot": {
        "en": "I'm an automated assistant, not a person. To reach a person, reply HELP.",
        "hinglish": "Main ek automated assistant hoon, insaan nahi. Kisi insaan se baat karne ke liye HELP likhein.",
        "hi": "मैं एक ऑटोमैटिक असिस्टेंट हूँ, इंसान नहीं। किसी इंसान से बात करने के लिए HELP लिखें।",
        "ta": "நான் ஒரு தானியங்கி உதவியாளர், மனிதர் இல்லை. ஒருவரிடம் பேச HELP என அனுப்புங்கள்."},
    "about_genuine": {
        "en": "This is about your {brand} order: {item}, Rs {amount} cash on delivery. I will never ask you here for a card number, a PIN or an OTP.",
        "hinglish": "Yeh aapke {brand} order ke baare mein hai: {item}, Rs {amount} cash on delivery. Main yahan kabhi card number, PIN ya OTP nahi maangunga.",
        "hi": "यह आपके {brand} ऑर्डर के बारे में है: {item}, Rs {amount} कैश ऑन डिलीवरी। मैं यहाँ कभी कार्ड नंबर, PIN या OTP नहीं माँगूँगा।",
        "ta": "இது உங்கள் {brand} ஆர்டர் பற்றியது: {item}, Rs {amount} பணம் கொடுத்து பெறுதல். கார்டு எண், PIN அல்லது OTP எதையும் இங்கே கேட்க மாட்டேன்."},
    "about_sunday": {
        "en": "We do not deliver on Sundays.", "hinglish": "Sunday ko delivery nahi hoti.",
        "hi": "रविवार को डिलीवरी नहीं होती।", "ta": "ஞாயிற்றுக்கிழமை டெலிவரி இல்லை."},
    "about_exact_time": {
        "en": "I can only book the morning, the afternoon or the evening. I cannot promise an exact hour.",
        "hinglish": "Main sirf subah, dopahar ya shaam book kar sakta hoon. Pakka time nahi bata sakta.",
        "hi": "मैं सिर्फ़ सुबह, दोपहर या शाम बुक कर सकता हूँ। पक्का समय नहीं बता सकता।",
        "ta": "காலை, மதியம் அல்லது மாலை என்று மட்டுமே பதிவு செய்ய முடியும். சரியான நேரத்தைச் சொல்ல முடியாது."},
    "with_somebody": {
        "en": "I have noted that, but I cannot promise it. Somebody has to be there to take the parcel and pay the Rs {amount}.",
        "hinglish": "Maine yeh note kar liya hai, par iska vaada nahi kar sakta. Wahan parcel lene aur Rs {amount} dene ke liye koi hona chahiye.",
        "hi": "मैंने यह नोट कर लिया है, पर इसका वादा नहीं कर सकता। वहाँ पार्सल लेने और Rs {amount} देने के लिए कोई होना चाहिए।",
        "ta": "இதைக் குறித்துக்கொண்டேன், ஆனால் உறுதி சொல்ல முடியாது. பார்சலை வாங்கி Rs {amount} கொடுக்க அங்கே ஒருவர் இருக்க வேண்டும்."},
    "call_first": {
        "en": "I have noted for the courier that you want a call first, but I cannot promise it.",
        "hinglish": "Maine courier ke liye note kar liya hai ki aane se pehle call karein, par iska vaada nahi kar sakta.",
        "hi": "मैंने कूरियर के लिए नोट कर लिया है कि आने से पहले कॉल करें, पर इसका वादा नहीं कर सकता।",
        "ta": "வருவதற்கு முன் அழைக்கும்படி கூரியருக்குக் குறிப்பு எழுதியுள்ளேன், ஆனால் உறுதி சொல்ல முடியாது."},
    "bring_change": {
        "en": "I have noted for the courier that you need {change}, but I cannot promise it.",
        "hinglish": "Maine courier ke liye note kar liya hai ki aapko {change} chahiye, par iska vaada nahi kar sakta.",
        "hi": "मैंने कूरियर के लिए नोट कर लिया है कि आपको {change} चाहिए, पर इसका वादा नहीं कर सकता।",
        "ta": "உங்களுக்கு {change} தேவை என்று கூரியருக்குக் குறிப்பு எழுதியுள்ளேன், ஆனால் உறுதி சொல்ல முடியாது."},
    "change": {"en": "change", "hinglish": "chhutta", "hi": "छुट्टा", "ta": "சில்லறை"},
    "change_for": {"en": "change for Rs {much}", "hinglish": "Rs {much} ka chhutta", "hi": "Rs {much} का छुट्टा", "ta": "Rs {much}-க்கு சில்லறை"},
    "in_change": {"en": "Rs {much} in change", "hinglish": "Rs {much} chhutta", "hi": "Rs {much} छुट्टा", "ta": "Rs {much} சில்லறை"},
    "or_pay_online": {
        "en": "To pay the Rs {amount} online instead, write \"{words}\".",
        "hinglish": "Rs {amount} online dene ke liye \"{words}\" likhein.",
        "hi": "Rs {amount} ऑनलाइन देने के लिए \"{words}\" लिखें।",
        "ta": "Rs {amount} ஆன்லைனில் செலுத்த \"{words}\" என எழுதுங்கள்."},
    "no_cash_needed": {
        "en": "With online payment you need no cash at the door.",
        "hinglish": "Online payment mein darwaze par cash ki zaroorat nahi.",
        "hi": "ऑनलाइन भुगतान में दरवाज़े पर कैश की ज़रूरत नहीं।",
        "ta": "ஆன்லைனில் செலுத்தினால் வாசலில் பணம் தேவையில்லை."},
    "nobody_else": {
        "en": "I have noted for the courier to give it to nobody else.",
        "hinglish": "Maine courier ke liye note kar liya hai ki parcel kisi aur ko na dein.",
        "hi": "मैंने कूरियर के लिए नोट कर लिया है कि पार्सल किसी और को न दें।",
        "ta": "பார்சலை வேறு யாருக்கும் கொடுக்க வேண்டாம் என்று கூரியருக்குக் குறிப்பு எழுதியுள்ளேன்."},
    "no_call": {
        "en": "I have noted that no call is needed.",
        "hinglish": "Maine note kar liya hai ki call ki zaroorat nahi.",
        "hi": "मैंने नोट कर लिया है कि कॉल की ज़रूरत नहीं।",
        "ta": "அழைப்பு தேவையில்லை என்று குறித்துக்கொண்டேன்."},
    "with_somebody_prepaid": {
        "en": "I have noted that, but I cannot promise it. Somebody has to be there to take the parcel.",
        "hinglish": "Maine yeh note kar liya hai, par iska vaada nahi kar sakta. Wahan parcel lene ke liye koi hona chahiye.",
        "hi": "मैंने यह नोट कर लिया है, पर इसका वादा नहीं कर सकता। वहाँ पार्सल लेने के लिए कोई होना चाहिए।",
        "ta": "இதைக் குறித்துக்கொண்டேன், ஆனால் உறுதி சொல்ல முடியாது. பார்சலை வாங்க அங்கே ஒருவர் இருக்க வேண்டும்."},
    "with_somebody_later": {  # after the booking: a person has to tell the courier
        "en": "I cannot promise it. Somebody has to be there to take the parcel and pay the Rs {amount}.",
        "hinglish": "Main iska vaada nahi kar sakta. Wahan parcel lene aur Rs {amount} dene ke liye koi hona chahiye.",
        "hi": "मैं इसका वादा नहीं कर सकता। वहाँ पार्सल लेने और Rs {amount} देने के लिए कोई होना चाहिए।",
        "ta": "உறுதி சொல்ல முடியாது. பார்சலை வாங்கி Rs {amount} கொடுக்க அங்கே ஒருவர் இருக்க வேண்டும்."},
    "with_somebody_later_prepaid": {
        "en": "I cannot promise it. Somebody has to be there to take the parcel.",
        "hinglish": "Main iska vaada nahi kar sakta. Wahan parcel lene ke liye koi hona chahiye.",
        "hi": "मैं इसका वादा नहीं कर सकता। वहाँ पार्सल लेने के लिए कोई होना चाहिए।",
        "ta": "உறுதி சொல்ல முடியாது. பார்சலை வாங்க அங்கே ஒருவர் இருக்க வேண்டும்."},
    "about_change_later": {
        "en": "Yes, you can still change it later. Just write here before the delivery.",
        "hinglish": "Haan, baad mein bhi badal sakte hain. Delivery se pehle yahan likh dein.",
        "hi": "हाँ, बाद में भी बदल सकते हैं। डिलीवरी से पहले यहाँ लिख दें।",
        "ta": "ஆம், பிறகும் மாற்றலாம். டெலிவரிக்கு முன் இங்கே எழுதுங்கள்."},
    "about_privacy": {
        "en": "We have your details from your {brand} order, and use them only to deliver it.",
        "hinglish": "Aapki details aapke {brand} order se mili hain, aur sirf delivery ke liye istemal hoti hain.",
        "hi": "आपकी जानकारी आपके {brand} ऑर्डर से मिली है, और सिर्फ़ डिलीवरी के लिए इस्तेमाल होती है।",
        "ta": "உங்கள் விவரங்கள் உங்கள் {brand} ஆர்டரிலிருந்து கிடைத்தவை. டெலிவரிக்கு மட்டுமே பயன்படுத்துகிறோம்."},
    "about_returns": {
        "en": "{brand} decides about returns and exchanges after the delivery, so please ask them. I only look after this delivery.",
        "hinglish": "Delivery ke baad return ya exchange ke niyam {brand} ke hain, unse poochh lijiye. Main sirf is delivery mein madad kar sakta hoon.",
        "hi": "डिलीवरी के बाद वापसी या बदलने के नियम {brand} के हैं, कृपया उनसे पूछ लें। मैं सिर्फ़ इस डिलीवरी में मदद कर सकता हूँ।",
        "ta": "டெலிவரிக்குப் பிறகு ரிட்டர்ன் அல்லது மாற்றுவதை {brand} முடிவு செய்யும், அவர்களிடம் கேளுங்கள். இந்த டெலிவரிக்கு மட்டும் நான் உதவ முடியும்."},
    "about_why": {
        "en": "I only know what the courier reported. If it is not right, reply HELP and a person will look at it.",
        "hinglish": "Mujhe sirf wahi pata hai jo courier ne bataya. Agar yeh sahi nahi hai to HELP likhein, ek insaan ise dekhega.",
        "hi": "मुझे सिर्फ़ वही पता है जो कूरियर ने बताया। अगर यह सही नहीं है तो HELP लिखें, एक व्यक्ति इसे देखेगा।",
        "ta": "கூரியர் சொன்னது மட்டுமே எனக்குத் தெரியும். அது சரியில்லை என்றால் HELP என அனுப்புங்கள், ஒருவர் பார்ப்பார்."},
    "close_politely": {
        "en": "I'm sorry for the trouble. I won't take more of your time. If you need help with this order, reply HELP and our delivery desk will take over.",
        "hinglish": "Pareshani ke liye maaf kijiye. Main aapka aur samay nahi lunga. Is order mein madad chahiye ho to HELP likhein, hamari delivery team dekhegi.",
        "hi": "परेशानी के लिए माफ़ कीजिए। मैं आपका और समय नहीं लूँगा। इस ऑर्डर में मदद चाहिए हो तो HELP लिखें, हमारी डिलीवरी टीम देखेगी।",
        "ta": "சிரமத்திற்கு மன்னிக்கவும். உங்கள் நேரத்தை மேலும் எடுக்க மாட்டேன். இந்த ஆர்டருக்கு உதவி வேண்டுமென்றால் HELP என அனுப்புங்கள், எங்கள் டெலிவரி குழு உதவும்."},
    "opted_out": {
        "en": "You have been opted out. We will not message you again.", "hinglish": "Aapko opt out kar diya gaya hai. Hum dobara message nahi karenge.",
        "hi": "आपके लिए मैसेज बंद कर दिए गए हैं। हम दोबारा मैसेज नहीं करेंगे।", "ta": "உங்களுக்கான செய்திகள் நிறுத்தப்பட்டன. மீண்டும் செய்தி அனுப்ப மாட்டோம்."},
    "to_desk": {
        "en": "I've passed this to our delivery desk. A person will look at it.", "hinglish": "Maine yeh apni delivery team ko de diya hai. Ek insaan ise dekhega.",
        "hi": "मैंने यह अपनी डिलीवरी टीम को दे दिया है। एक व्यक्ति इसे देखेगा।", "ta": "இதை எங்கள் டெலிவரி குழுவிடம் கொடுத்துள்ளேன். ஒருவர் பார்ப்பார்."},
    "tms_down": {
        "en": "I've saved your request, but our system is slow right now so it is not confirmed yet. Our delivery desk will make sure it is completed.",
        "hinglish": "Aapki request save ho gayi hai, par abhi system slow hai isliye confirm nahi hui. Hamari delivery team ise poora karegi.",
        "hi": "आपका अनुरोध सेव हो गया है, पर अभी सिस्टम धीमा है इसलिए पुष्टि नहीं हुई। हमारी डिलीवरी टीम इसे पूरा करेगी।",
        "ta": "உங்கள் கோரிக்கை சேமிக்கப்பட்டது, ஆனால் எங்கள் அமைப்பு மெதுவாக உள்ளதால் இன்னும் உறுதியாகவில்லை. எங்கள் டெலிவரி குழு இதை முடிக்கும்."},
    "reminder": {
        "en": "A quick reminder about your {brand} order. Reply here so we can deliver it.", "hinglish": "Aapke {brand} order ke baare mein ek reminder. Delivery ke liye yahan reply karein.",
        "hi": "आपके {brand} ऑर्डर के बारे में एक रिमाइंडर। डिलीवरी के लिए यहाँ जवाब दें।", "ta": "உங்கள் {brand} ஆர்டர் பற்றிய நினைவூட்டல். டெலிவரிக்கு இங்கே பதில் அனுப்புங்கள்."},
}


FORMAL = {
    "hello": {
        "en": "Dear {name}, this is the Dellivery assistant, writing about your {brand} order ({item}, Rs {amount} cash on delivery).",
        "hinglish": "Namaskar {name} ji, main Dellivery assistant hoon. Yeh sandesh aapke {brand} order ({item}, Rs {amount} COD) ke baare mein hai.",
        "hi": "नमस्कार {name} जी, मैं Dellivery असिस्टेंट हूँ। यह संदेश आपके {brand} ऑर्डर ({item}, Rs {amount} COD) के बारे में है।",
        "ta": "மதிப்பிற்குரிய {name}, உங்கள் {brand} ஆர்டர் ({item}, Rs {amount} COD) தொடர்பாக Dellivery உதவியாளர் எழுதுகிறேன்."},
    "what_to_change": {
        "en": "Certainly. Please tell me what to change.", "hinglish": "Ji zaroor. Kripya batayein kya badalna hai.",
        "hi": "जी ज़रूर। कृपया बताएँ क्या बदलना है।", "ta": "நிச்சயமாக. எதை மாற்ற வேண்டும் என்று தயவுசெய்து சொல்லுங்கள்."},
    "done_reattempt": {
        "en": "Thank you. Your delivery is booked for {when}.", "hinglish": "Dhanyavaad. Aapki delivery {when} ke liye booked hai.",
        "hi": "धन्यवाद। आपकी डिलीवरी {when} के लिए बुक है।", "ta": "நன்றி. உங்கள் டெலிவரி பதிவாகியுள்ளது: {when}."},
    "done_rto": {
        "en": "Thank you. The order will be sent back and we will not attempt delivery again.", "hinglish": "Dhanyavaad. Order wapas bhej diya jayega, dobara delivery nahi hogi.",
        "hi": "धन्यवाद। ऑर्डर वापस भेज दिया जाएगा, दोबारा डिलीवरी नहीं होगी।", "ta": "நன்றி. ஆர்டர் திருப்பி அனுப்பப்படும், மீண்டும் டெலிவரி முயற்சி இருக்காது."},
    "all_set": {
        "en": "Everything is in order. Please reply here if anything changes.", "hinglish": "Sab kuch tay hai. Kuch badalna ho to kripya yahan likhein.",
        "hi": "सब कुछ तय है। कुछ बदलना हो तो कृपया यहाँ लिखें।", "ta": "அனைத்தும் சரியாக உள்ளது. ஏதாவது மாற்றம் இருந்தால் தயவுசெய்து இங்கே எழுதுங்கள்."},
    "reminder": {
        "en": "This is a reminder about your {brand} order. Please reply here so that we can deliver it.", "hinglish": "Yeh aapke {brand} order ke baare mein ek reminder hai. Delivery ke liye kripya yahan reply karein.",
        "hi": "यह आपके {brand} ऑर्डर के बारे में एक रिमाइंडर है। डिलीवरी के लिए कृपया यहाँ जवाब दें।", "ta": "உங்கள் {brand} ஆர்டர் பற்றிய நினைவூட்டல். டெலிவரிக்கு தயவுசெய்து இங்கே பதில் அனுப்புங்கள்."},
}


def say(key: str, language: str, tone: str = "friendly", **values: object) -> str:
    options = FORMAL.get(key, TEXT[key]) if tone == "formal" else TEXT[key]
    return options.get(language, options["en"]).format(**values)


_LANGUAGE = {"en": "English", "hinglish": "Hindi", "hi": "Hindi", "ta": "Tamil"}
_LANGUAGE_IN = {"hi": {"en": "अंग्रेज़ी", "hinglish": "हिंदी", "hi": "हिंदी", "ta": "तमिल"},
                "ta": {"en": "ஆங்கிலம்", "hinglish": "ஹிந்தி", "hi": "ஹிந்தி", "ta": "தமிழ்"}}


def language_names(ours: Iterable[str], language: str) -> str:
    """"English, Hindi and Tamil", in the customer's language."""
    names = list(dict.fromkeys(_LANGUAGE_IN.get(language, _LANGUAGE)[known] for known in ours))
    last = {"en": " and ", "hinglish": " aur ", "hi": " और "}.get(language, ", ")
    return last.join(filter(None, [", ".join(names[:-1]), names[-1]]))


def day_name(day: date, language: str) -> str:
    names = language if language in _WEEKDAY else "en"
    return f"{_WEEKDAY[names][day.weekday()]} {day.day} {_MONTH[names][day.month - 1]}"


def when(day: date, slot: str, language: str) -> str:
    return f"{day_name(day, language)}, {SLOT[language][slot]}"
