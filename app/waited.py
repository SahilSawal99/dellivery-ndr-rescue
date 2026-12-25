"""
How long they have waited, that nothing has come yet, and how often nobody came: "3 din se wait kar raha hu", "my order has not
come yet", "this is the third time".

The days and times in it are over, so they are no wish, and "not come yet" is no no. `without_the_wait()` takes all that out
before a day is looked for, and what is left is read as always. `TIMES` and `AGAIN` are how often it happened.
"""
import re

from .words import NTH, rx

_NUMBER = (r"(?:\d{1,3}(?: ?(?:-|to|ya|or|se) ?\d{1,3})?|an?|one|two|three|four|five|six|seven|eight|nine|ten|a few|few|a couple of|couple of|several|many|so many|too many|some|"
           r"ek|do|teen|tin|cha+r|pa+n?ch|chh?e|sa+t|a+th|nau|das|dus|ka[iy]+|kitne|itne|kuch|ka+fi|bah?ut|bohot|(?:ek|do|teen|cha+r) (?:do|teen|cha+r|pa+n?ch))")
_NUMBER_HI = r"(?:[\d०-९]{1,3}(?: ?(?:-|से) ?[\d०-९]{1,3})?|एक|दो|तीन|चार|पाँच|पांच|छह|छः|सात|आठ|नौ|दस|कई|कितने|इतने|कुछ|काफ़ी|काफी|बहुत|दो[- ]तीन|दो[- ]चार|तीन[- ]चार)"
_NUMBER_TA = r"(?:\d{1,3}|ஒரு|ரெண்டு|இரண்டு|மூணு|மூன்று|நாலு|நான்கு|அஞ்சு|ஐந்து|ஆறு|ஏழு|எட்டு|பத்து|பல|எத்தனை|இத்தனை|எவ்வளவு|இவ்வளவு)"
_NUMBER_TL = r"(?:\d{1,3}|oru|rendu|irandu|moonu|munu|moondru|naalu|nalu|anju|ainthu|aaru|ezhu|ettu|pathu|pala|ethana|ethanai|ithana|evlo|ivlo)"
_UNIT = r"(?:days?|weeks?|months?|hours?|hrs?)"
_UNIT_HI = r"(?:din|dino+n?|days?|haft[ae]|hafto+n?|weeks?|mahin[ae]|mahino+n?|months?|ghant[ae]|ghanto+n?|hours?)"
_END, _H_END, _T = r"(?![a-z\d])", r"(?![\u0900-\u0963])", r"[\u0B80-\u0BFF]*"
_ON = r"(?! (?:and|but|so|please|pls|plz|kindly|come|send|deliver|bring|call|now)(?![a-z]))"  # there the next thing begins

_FOR = rf"(?:{_NUMBER} (?:more |full |whole |long |straight )?{_UNIT}|(?:so|too|very) long|(?:a )?long time|long|ages|hours|days|weeks)"
_POINT = (r"(?:yesterday|(?:(?:this|today|yesterday|early|the) )?(?:morning|afternoon|evening|noon)|last (?:night|week|month|\w+day)|(?:mon|tues|wednes|thurs|fri|satur|sun)day|"
          r"(?:the )?\d{1,2}(?:st|nd|rd|th)|\d{1,2}(?:[:.]\d\d)? ?(?:am|pm|o'?clock)?)")
_WE = r"(?:(?:i|we)(?:'m| am| are|'re|'ve| have| had|'d| was| were)? )?(?:(?:still|just|already|also|only|been|continuously|constantly|really|literally) )*"
_WAITING = r"(?:waiting|waited|awaiting|sitting|calling|chasing|following up|trying|asking|requesting|complaining|messaging|mailing)"
_FOR_IT = r"(?: for (?:you|it|him|them|this|that|(?:the|my|your|this|that) (?:\w+ )?(?:parcel|order|delivery|package|courier|product|item|guy|boy|man|person|call|team))(?![a-z]))"
_NOW = r"(?: (?:now|already|only|itself|and counting|in a row|straight|today|yesterday))*"
_WAS = r"(?:(?:i|we) )?(?:(?:was|were|had|have|'ve)(?: been)? (?:(?:at )?home|there|in|waiting|sitting|here|available|free)|waited|sat|stayed|wasted)"
_CALLING = rf"(?:,? (?:i|we)(?:'m| am|'re| are|'ve been| have been) {_WAITING}(?: (?:you|your|the|my|number|numbers|customer|care|helpline|office|team|courier|guys|people|for|about|it|this|parcel|order|delivery)(?![a-z]))*)?"
_WHOLE = r"(?:the |my |a )?(?:whole|entire|full|all)(?: of)?(?: the)? (?:day|morning|afternoon|evening|night|week)(?: long)?"

# How they say "I am waiting" in the other languages.
_KAR_RAHA = r"(?:(?:kar|kr|karta|karti|karte) (?:raha|rahi|rahe|rha|rhi|rhe)|kiya|kia|kari|karte karte)(?: (?:hu|hoon|hun|hoo|hai|hain|h|tha|thi|the))*"
_INTEZAR = r"(?:wait|weight|int[ez]+j?a+r|intz?a+r|intj?a+r|intezz?a+r|intajar|intzar)"
_MAIN = r"(?:(?:main?|hum(?: log)?|parcel|order|delivery|aapka|apka|iska|uska|ka|ke liye|abhi tak|ab tak|ghar|pe|par|me|mein|baith ke|baithe|khali|sirf|to|toh|bas) )*"
_WAITS_HINGLISH = rf"{_MAIN}(?:{_INTEZAR}(?: (?:hi|to|bhi|me|mein))? {_KAR_RAHA}|baith[aei]+ (?:hu|hoon|hun|hain|hai|h|tha|thi|the|rah[aei])(?: (?:tha|thi|the|hu|hain|hai))?)"
_WAITS_HINDI = ("(?:(?:मैं|हम|हम लोग|पार्सल|ऑर्डर|डिलीवरी|आपका|इसका|का|के लिए|अभी तक|अब तक|घर|पर|पे|में|सिर्फ|बस|तो) )*(?:(?:इंतज़ार|इंतजार|इन्तज़ार|इन्तजार|वेट)(?: (?:ही|तो|भी|में))? (?:(?:कर|करता|करती|करते) (?:रहा|रही|रहे)|किया)|बैठ[ाेी])"
                "(?: (?:हूँ|हूं|हु|हैं|है|था|थी|थे))*")
_WAITS_TAMIL = rf"(?:(?:வீட்ல|வீட்டுல|வீட்டில்|பார்சலுக்கு|ஆர்டருக்கு|டெலிவரிக்கு|உங்களுக்கு|நான்|நாங்க|இன்னும்) )*(?:(?:வெயிட்|வெய்ட்) (?:பண்ற|பண்ணிட்டு|பண்ணி|பண்ணின|பண்ண|செய்|செஞ்ச){_T}|காத்து{_T}|காத்தி{_T})(?: (?:இருக்{_T}|இருந்{_T}|கிடக்{_T}))?"
_WAITS_TL = r"(?:(?:veetla|veetula|parcelukku|orderukku|deliverykku|ungalukku|naan|naanga|innum) )*(?:wait (?:pan+\w*|sei\w*|senj\w*)|kaa?th\w*)(?: (?:iruk\w*|irun\w*|kid\w*))?"

THE_WAIT = [re.compile(pattern, re.I) for pattern in (
    # "I've been waiting for 4 days", "calling since yesterday", "sitting at home from morning for your parcel"
    rf"(?<![a-z]){_WE}(?<!be ){_WAITING}{_FOR_IT}?(?:{_ON} [\w']+){{0,5}}? (?:for (?:the )?(?:(?:last|past) )?{_FOR}|(?:since|from) (?:the )?(?:(?:last|past) )?(?:{_FOR}|{_POINT})){_END}(?! ?(?:to|till|until|-) ?\d){_FOR_IT}?{_NOW}",
    rf"(?<![a-z])(?:(?:i|we)(?:'ve| have) (?:been )?)?(?:at home|home|here|available|free|in) since (?:{_FOR}|{_POINT}){_END}{_FOR_IT}?{_NOW}",
    # "since 3 days", "for the last 3 days", "past 2 days"
    rf"(?<![a-z])(?:(?:since|from|for|over|in|within) )?(?:the )?(?:last|past) {_NUMBER} {_UNIT}{_END}{_CALLING}|(?<![a-z])since (?:{_NUMBER} {_UNIT}|last (?:night|week|month)|so long|(?:a )?long(?: time)?|yesterday(?: \w+ing| night)?){_END}|"
    r"(?<![a-z])since (?:this |early |today )?morning(?! (?:is|isn|will|won|works?|would|suits?|time|slot|hours?|has|does|doesn|are)(?![a-z]))(?![a-z])",
    # "it's been 5 days", "3 days have passed", "2 days late", "10 days ago", "3 days I'm waiting", "3 days and still nothing"
    rf"(?<![a-z])it(?:'s| is| has)?(?: already)? been(?: (?:already|more than|over|almost|nearly|about))* {_FOR}{_END}(?: since(?:{_ON} [\w']+){{1,6}})?{_NOW}",
    rf"(?<![a-z\d])(?:(?:it(?:'s| is)|already|more than|over|almost|nearly|about) )*{_NUMBER} {_UNIT}(?: (?:have|has|are|is|already|now))* (?:passed|gone|over|completed|ago|back(?! (?:at|in|on|by))|late|overdue|waiting|(?:i'm|i am|we are|we're|i've been|i have been) waiting){_END}",
    rf"(?<![a-z\d])(?:already {_NUMBER} {_UNIT}|{_NUMBER} {_UNIT} (?:already|now)|{_NUMBER} {_UNIT}(?=,? and (?:still|no|nothing|nobody|yet|not)(?![a-z]))|(?:delayed|late) (?:by|for) {_NUMBER} {_UNIT}){_END}",
    # "I waited the whole day yesterday", "all day I was sitting at home", "I waited till evening"
    rf"(?<![a-z])(?:(?:yesterday|today),? )?{_WAS}(?:{_ON} [\w']+){{0,4}}? (?:{_WHOLE}|(?:till|until|up ?to) (?:the )?(?:(?:late )?(?:evening|night|noon|afternoon|morning)|late|\d{{1,2}}(?:[:.]\d\d)? ?(?:am|pm|o'?clock)?)){_END}{_FOR_IT}?"
    r"(?: (?:yesterday|today|at home|there|at night))*",
    rf"(?<![a-z])(?:(?:yesterday|today),? )?{_WHOLE}(?: yesterday| today)?,? {_WAS}{_END}(?: at home)?{_FOR_IT}?(?: yesterday)?",
    # "3 din se wait kar raha hu", "4 din ho gaye", "5 din late hai", "2 din pehle bola tha"
    rf"(?<![a-z\d])(?:{_NUMBER} )?{_UNIT_HI} se(?! (?:pe?h?a?hle|kam)(?![a-z])){_END}(?: (?:zyada|jyada|jada|upar) (?:ho ga?y?[aei]+|hua|hue|se))?(?: {_WAITS_HINGLISH})?|(?<![a-z])(?:kab ?se(?: {_WAITS_HINGLISH})?|(?:itni|kitni) der se(?: {_WAITS_HINGLISH})?|der se {_WAITS_HINGLISH})(?![a-z])",
    rf"(?<![a-z\d]){_NUMBER} {_UNIT_HI} (?:se (?:zyada|jyada) )?(?:ho+ (?:ga?y?[aei]+|gya|gye|chuk[aei]|rah[aei])|hue|hua|beet ga?y?[aei]+|nikal ga?y?[aei]+|late(?: ho ga?y?[aei]+)?|over(?: ho ga?y?[aei]+)?|pe?h?a?hle){_END}(?: (?:hai|hain|h))?",
    rf"(?<![a-z])(?:(?:aaj|aj|kal|parso) )?(?:(?:subah|subha|savere|shaam|sham|raat|dopahar)(?: se)?(?: hi)?|\d{{1,2}} baje|kal|parso|(?:som|mangal|budh|guru|shukra|shani|ravi)va+r|(?:mon|tues|wednes|thurs|fri|satur|sun)day) se(?: hi)? {_WAITS_HINGLISH}{_END}",
    rf"(?<![a-z])(?:aaj |aj )?(?:subah|subha|savere)(?: \d{{1,2}} baje)? se(?: hi)? (?:main? |hum )?ghar (?:pe|par|me|mein)(?: hi)? (?:hu|hoon|hun|hai|hain|h|tha|thi|the){_END}",
    rf"(?<![a-z])(?:(?:kal|aaj|parso|main?|hum) )*(?:pu+r[aei]|poor[aei]|sa+r[aei]|full) din {_MAIN}(?:{_WAITS_HINGLISH}|(?:tha|thi|the)){_END}",
    # Hindi
    f"(?:{_NUMBER_HI} )?(?:दिन(?:ों)?|हफ़्ते|हफ्ते|हफ़्तों|हफ्तों|सप्ताह|महीने|महीनों|घंटे|घंटों) से(?! (?:पहले|कम)){_H_END}(?: (?:ज़्यादा|ज्यादा) (?:हो गए|हो गये|हो गया|हुए))?(?: {_WAITS_HINDI})?|(?:कब|(?:इतनी|कितनी) देर) से(?: {_WAITS_HINDI})?|देर से {_WAITS_HINDI}",
    f"{_NUMBER_HI} (?:दिन|हफ़्ते|हफ्ते|हफ्ता|सप्ताह|महीने|महीना|घंटे) (?:से (?:ज़्यादा|ज्यादा) )?(?:हो (?:गए|गये|गया|चुके|चुका|रहे)|हुए|बीत (?:गए|गये|चुके)|निकल (?:गए|गये)|लेट|पहले){_H_END}(?: (?:हैं|है))?",
    rf"(?:(?:आज|कल|परसों) )?(?:(?:सुबह|सवेरे|शाम|रात|दोपहर)|[\d०-९]{{1,2}} बजे|कल|परसों|(?:सोम|मंगल|बुध|गुरु|शुक्र|शनि|रवि)वार) से(?: ही)? {_WAITS_HINDI}{_H_END}",
    rf"(?:आज )?(?:सुबह|सवेरे)(?: [\d०-९]{{1,2}} बजे)? से(?: ही)? (?:मैं |हम )?घर (?:पर|पे|में)(?: ही)? (?:हूँ|हूं|हैं|था|थी|थे){_H_END}",
    f"(?:(?:कल|आज|परसों|मैं|मैंने|हम|हमने) )*(?:पूरा|पूरे|सारा|सारे) दिन (?:(?:घर|पर|पे|में|आपका|मैंने|मैं|हम) )*(?:{_WAITS_HINDI}|(?:था|थी|थे)){_H_END}",
    # Tamil, in both scripts
    rf"{_NUMBER_TA} ?(?:நாளா|நாட்களா|வாரமா|மாசமா|மாதமா|மணி ?நேரமா){_T}(?: {_WAITS_TAMIL})?",
    rf"{_NUMBER_TA} ?(?:நாள்|நாளு|நாட்கள்|வாரம்|மாசம்|மாதம்|மணி ?நேரம்) ?(?:ஆச்சு|ஆயிடுச்சு|ஆயிருச்சு|ஆகுது|ஆகிவிட்டது|ஆகிடுச்சு|ஆயாச்சு|லேட்|முன்னாடி|முன்பு|தாமதம்){_T}",
    rf"(?:(?:இன்னைக்கு|இன்னிக்கு|இன்று|நேத்து|நேற்று) )?(?:காலை{_T}|மதிய{_T}|நேத்து{_T}|நேத்தி{_T}|நேற்றி{_T}|நேற்று{_T}|எப்ப{_T}) ?(?:இருந்து|இருந்தே|லேர்ந்து|லருந்து){_T} {_WAITS_TAMIL}",
    rf"(?:நேத்து|நேற்று|இன்னைக்கு|இன்று) (?:நாள் ?)?(?:முழுசும்|முழுக்க|முழுவதும்|முழுதும்|ஃபுல்லா|ஃபுல்){_T}(?: நாளும்)? (?:{_WAITS_TAMIL}|(?:வீட்ல|வீட்டுல|வீட்டில்){_T} ?(?:தான் )?இருந்{_T})",
    rf"(?<![a-z\d]){_NUMBER_TL} ?(?:naa?la+(?:ga)?|naatkala\w*|vaa?ramaa?(?:ga)?|maa?samaa?(?:ga)?|mani ?nerama\w*){_END}(?: {_WAITS_TL})?",
    rf"(?<![a-z\d])(?:naan(?:ga)? )?{_NUMBER_TL} ?(?:naa?l|vaa?ram|mani ?neram) (?:wait (?:pan+(?:[re]n|[ro]m|ren|rom|it+u\w*|ikit+u\w*)|senj\w*)|kaa?thiru[nk]\w*){_END}(?: iru[nk]\w*)?",  # not "3 naal wait pannunga"
    rf"(?<![a-z\d]){_NUMBER_TL} ?(?:naa?l|vaa?ram|maa?sam|mani ?neram) (?:aa?chu|aa?yi(?:du|ru)?chu|aa?g[ua](?:dh|th)u|late|munn?a+di\w*|munbu){_END}",
    rf"(?<![a-z])(?:(?:innaikku|innaiku|indru|nethu|naethu) )?(?:kaa?lai\w*|madhiya\w*|mathiya\w*|n[ea]+th[ui]\w*|epp?o\w*) ?(?:irun(?:dh|th)u|irundhe|lerndhu|lendhu|rundhu){_END} {_WAITS_TL}",
    rf"(?<![a-z])(?:nethu|naethu|innaikku|innaiku|indru) (?:naa?l )?(?:muzhu[sk]\w*|mulu[sk]\w*|full?ah?|fulla){_END}(?: naal\w*)? (?:{_WAITS_TL}|veet(?:la|ula)(?: dhaan)? irun\w*)")]

_ONCE = r"(?!(?:one|an?|ek|oru|1|1st|first|pehl[aei]|pahl[aei]|mudhal|muthal)(?![a-z\d]))(?!एक(?![\u0900-\u0963])|पहल|ஒரு|முதல்)"  # "ek baar phone kar lena" counts nothing
_TIMES_HI, _TIMES_TL, _TIMES_TA = r"(?:baar|bar|dafa|attempt|times?|chance)", r"(?:thada?va\w*|murai\w*|va+t+i\w*|time)", f"(?:தடவ|முறை|வாட்டி|டைம்){_T}"
_AGAIN = r"(?:again|once again|once more|every ?time|each time|always|repeatedly|also|already|daily|every ?day)"
# "This is the third time", "3 baar ho gaya", "har baar yahi hota hai", "the same story again": that alone says that nobody came.
TIMES = re.compile(
    rf"(?<![a-z\d])(?:(?:(?:this|it|that)(?:'s| is| was| has been)? )?(?:(?:already|now|for|the|a) )*{_ONCE}{NTH} (?:times?|attempts?|chance)(?: (?:now|already|that|when|in a row|running|today|this (?:week|month)))*|"
    rf"already {_ONCE}{_NUMBER} (?:times|attempts)|{_ONCE}{_NUMBER} (?:times|attempts) (?:now|already|in a row)|"
    rf"(?:(?:this|it|the same(?: thing)?|same(?: thing)?) )?(?:(?:has|have|is) )*(?:(?:keeps|{_AGAIN}) happen(?:s|ed|ing)?|happen(?:s|ed|ing)? (?:{_AGAIN}|before))(?: (?:{_AGAIN}|to me|with me))*|(?:the )?same (?:story|thing|excuse|problem|drama)(?: {_AGAIN})*|"
    r"again and again|every ?time|each time|repeatedly|twice|thrice|"
    r"(?:(?:the |your |this )?(?:delivery|attempt|courier|you(?: guys| people)?|they|he)(?: (?:have|has|had|also|just))* failed(?: (?:to (?:deliver|come|attempt)(?: it)?))?|also failed)|"
    rf"(?:(?:yeh?|yah|ab|abhi) )?(?:to |toh )?{_ONCE}(?:{NTH} {_TIMES_HI}(?: (?:hai|h|ho|ga?ya|ga?yi|hua|hui|chuka|chuki|already|bhi))*|{_NUMBER} {_TIMES_HI}(?: (?:already|ho|hai|ga?ya|ga?yi|hua|hui|chuka|chuki))+)|har ba+r|ba+r ba+r|"
    r"(?:(?:yahi|wahi|same|aisa)(?: hi)? )(?:(?:hota|hoti|hua|hui|ho|karte|baat|cheez|problem|story|kahani|drama|bahana)(?: (?:hai|h|raha|rahi|ho|jata|jaata))*)|"
    rf"(?:idhu |ithu |innum )?{_ONCE}(?:{NTH} ?{_TIMES_TL}(?: (?:aa?chu|aa?yiduchu|aa?gudhu))?|{_NUMBER_TL} ?{_TIMES_TL} (?:aa?chu|aa?yiduchu|aa?gudhu))|ov+oru (?:thada?va\w*|murai\w*)){_END}|"
    f"(?:(?:यह|ये|अब) )?(?:तो )?{_ONCE}(?:{NTH} (?:बार|दफ़ा|दफा)(?: (?:है|हो|गया|गई|हुआ|हुई|चुका|चुकी|भी))*|{_NUMBER_HI} (?:बार|दफ़ा|दफा)(?: (?:है|हो|गया|गई|हुआ|हुई|चुका|चुकी))+)|(?:हर बार|बार[- ]बार){_H_END}|(?:यही|वही|ऐसा)(?: ही)? (?:होता|हुआ|हो|बात)(?: (?:है|रहा|जाता))*|"
    rf"(?:இது |இன்னும் )?{_ONCE}(?:{NTH} ?{_TIMES_TA}(?: (?:ஆச்சு|ஆயிடுச்சு|ஆகுது){_T})?|{_NUMBER_TA} ?{_TIMES_TA} (?:ஆச்சு|ஆயிடுச்சு|ஆகுது){_T})|ஒவ்வொரு (?:தடவ|முறை){_T}", re.I)
# "Again", "3 times", "phir se", "daily": only something beside "nobody came". "Send it again" is a wish.
AGAIN = re.compile(
    rf"(?<![a-z\d])(?:{_AGAIN}|{_NUMBER} {_TIMES_HI}|{_NUMBER_TL} ?{_TIMES_TL}|(?:first|pehl[aei]) (?:baar|bar|time)|(?:phir|fir)(?: (?:se|bhi))?|(?:do ?ba+ra|duba+ra)|har (?:din|roz)|hamesha|ro[jz](?: ro[jz])?(?: ka)?|marupadi\w*|thirumba\w*|ov+oru naal\w*|ep+avum|adhe dhaan|dhinamum){_END}|"
    rf"(?:{_NUMBER_HI} (?:बार|दफ़ा|दफा)|फिर(?: (?:से|भी))?|दोबारा|दुबारा|हर (?:दिन|रोज़|रोज)|हमेशा|रोज़|रोज){_H_END}|{_NUMBER_TA} ?{_TIMES_TA}|(?:மறுபடி|திரும்ப){_T}|ஒவ்வொரு நாள்{_T}|எப்பவும்|எப்போதும்|தினமும்|அதே தான்", re.I)


def how_often(text: str) -> str:
    """The message without "again" and "for the third time"."""
    return AGAIN.sub(" ", TIMES.sub(" ", text))


# -- "it has not come yet" --------------------------------------------------------------------

_THING = r"(?:parcels?|orders?|packages?|packets?|delivery|deliveries|products?|items?|courier|shipment|consignment|stuff|goods|sa+ma+n|maal)"
# "My salary has not come yet", "no call came": these are not the parcel.
_OTHER = (r"(?:calls?|phones?|rings?|messages?|msgs?|sms|texts?|mails?|emails?|otps?|codes?|links?|salary|salaries|sallary|pay|payments?|paid|refunds?|money|cash|pais[ae]y?|pension|amount|rupees|rs|notifications?|"
          r"boys?|guys?|man|men|person|people|agent|rider|driver|wife|husband|father|mother|brother|sister|son|daughter|parents|family|friends?|guests?|maid|reply|response|replacement|exchange|receipt|bill|invoice)")
_MY_THING = rf"(?:(?:my|the|this|that|our|your|any|a|single|whole) ){{0,4}}(?:(?!{_OTHER}(?![a-z]))(?!(?:my|the|this|that|our|your|any|a|and|but|or|if)(?![a-z]))\w+ )?{_THING}"
_YET = r"(?:yet|still|till (?:now|date|today)|until now|up ?to now|so far|even now|at all|by now|today|yesterday|also|either|even once)"
_NOT_YET = r"(?:(?:still|yet|just|also) ){0,4}(?:(?:has|have|had|is|was|were|did)(?: (?:still|yet|also))?(?: not| never| ?n'?t)|still not|not|never)(?: (?:yet|still|been|even|actually|really|ever|also)){0,6}"
_CAME = r"(?:come|came|arrived?|reach(?:ed)?|deliver(?:ed)?|(?:done|made|completed)(?= (?:yet|till|until|so far))|showed up|shown up|turned up|here|with me)(?: (?:to |at |in )?(?:me|us|here|my (?:place|home|house|address|door|flat|hands?)|home)){0,6}"
_ENDS = r"(?=\s*(?:$|[.,;:!?।\n]|(?:and|so|but|or|please|pls|plz|kindly|can|could|when|why|where|what|how|come|send|deliver|bring|from|since|because|i|we|you|even|it|then|do|will|now|by|if)(?![a-z])))"

_TILL_H = r"(?:(?:abhi|ab|aaj|aj) (?:tak|tk|taq)|abhi(?: bhi)?|ab bhi|aaj bhi|abh?i?tak|filhaa?l)"
_THING_H = rf"(?:(?:mera|meri|mere|hama+ra|hama+ri|huma+ra|apna|yeh?|wo|woh|koi|kuch|jo) ){{0,4}}{_THING}(?: (?:to|toh|hi|bhi|hai|jo)){{0,6}}"
_TO_ME_H = r"(?:mujhe|muje|mereko|hume|hame|hamko|humko|(?:mere|hamare) paa?s|(?:mere )?ghar(?: (?:pe|par|tak|me|mein))?|idhar|yaha+n?)"
_NO_H = r"(?:nah?i?n?|nhi|nai)(?: (?:hi|bhi|to))?"
_AGAIN_H, _AGAIN_HI = rf"(?:{_NUMBER} {_TIMES_HI}|(?:phir|fir)(?: (?:se|bhi))?|do?ubara|kal bhi)", rf"(?:{_NUMBER_HI} बार|फिर(?: (?:से|भी))?|दोबारा|कल भी)"
_AGAIN_TA, _AGAIN_TL = rf"(?:{_NUMBER_TA} ?{_TIMES_TA}|(?:மறுபடி|திரும்ப|இன்னைக்கு|நேத்து)யு?ம்)", rf"(?:{_NUMBER_TL} ?{_TIMES_TL}|marupadi\w*|thirumba\w*|innaikkum|nethum)"
_CAME_H = r"(?:(?:deliver|receive|dispatch|delivery|ship) )?(?:a+y[aei]+|mil[aei]+|p[ao]h?[aou]?n?ch[aei]+|hu[aei]+)(?: (?:hai|hain|h|he|tha|thi)(?![a-z]))?"
_TILL_HI, _TO_ME_HI = "(?:(?:अभी|अब|आज) (?:तक|भी)|अभी)", "(?:मुझे|हमें|मुझको|हमको|(?:मेरे|हमारे) पास|(?:मेरे )?घर(?: (?:पर|पे|तक|में))?)"
_THING_HI = "(?:(?:मेर[ाीे]|हमार[ाीे]|अपना|यह|ये|वो|वह|कोई|कुछ) ){0,4}(?:पार्सल|ऑर्डर|आर्डर|डिल[ीि]वरी|सामान|कूरियर|कोरियर|प्रोडक्ट|पैकेज|पैकेट)(?: (?:तो|ही|भी)){0,6}"
_CAME_HI = "(?:(?:डिल[ीि]वर|रिसीव) )?(?:आया|आई|आयी|आए|आये|मिला|मिली|मिले|पह(?:ुँ|ुं|ु)च[ाीे]|हुआ|हुई|हुए)(?: (?:है|था|थी))?"
_TILL_TA, _TO_ME_TA = "(?:இன்னும்|இன்னமும்|இது ?வரை(?:க்கும்|யும்)?|இப்(?:ப|போ) ?வரை(?:க்கும்|யும்)?)", "(?:எனக்கு|எங்களுக்கும்|எங்களுக்கு|எதுவுமே|எதுவும்|ஒண்ணும்|ஒன்னும்|எதும்|ஆனால்|ஆனா)"
_THING_TA = rf"(?:(?:என்|என்னோட|என்னுடைய|எங்க|எங்கள்|எங்களோட|அந்த|இந்த|எனக்கு|எங்களுக்கு) ){{0,4}}(?:பார்சல|ஆர்டர|டெலிவரி|பொருள|கூரியர|கொரியர|பாக்கெட்|பேக்கேஜ){_T}"
_CAME_TA = r"(?:(?:வந்து ?சேர|கொண்டு ?வர|கைக்கு ?வர|வர|கிடைக்க|(?:டெலிவரி )?ஆக)(?:ல|லை|வில்லை|வில்ல|வே ?(?:இல்ல|யில்ல|இல்லை|யில்லை))(?:ங்க|யே|ப்பா)?)(?![\u0B80-\u0BFF])"
_TILL_TL, _TO_ME_TL = r"(?:in+um|in+amum|i(?:dh|th|d|t)u ?varai\w*|ip+o ?varai\w*)", r"(?:enak+u|yenak+u|engaluk+u|edh?uvum|ethuvum|on+um|aana|aanaa|aanal)"
_THING_TL = rf"(?:(?:en|yen|en+oda|enga|engaloda|andha|antha|indha|intha|enak+u|engaluk+u) ){{0,4}}(?:{_THING}|porul)(?:um|u)?"
_CAME_TL = r"(?:(?:vandhu sera|kondu ?vara|vaa?ra|k[ie]dai?k+a|(?:delivery )?aa?ga)(?:la|lai|le|laye|langa|lainga|vill?ai?|ve ?ill?a\w*))(?![a-z])"

# "Nobody came today": the day is part of what happened, and no wish.
THAT_DAY = (r"(?:(?<![a-z])(?:today|yesterday|this (?:morning|afternoon|evening)|last night|aaj(?: subah| shaam)?|kal(?: subah| shaam)?|parso|subah|shaam ko|innaikku|innaiku|innikku|nethu|nethikku)(?![a-z])|"
            r"(?<![\u0900-\u0963])(?:आज|कल|परसों|सुबह)(?![\u0900-\u0963])|இன்னைக்கு|இன்னிக்கு|இன்று|நேத்து|நேத்திக்கு|நேற்று)")
NOT_COME = [re.compile(pattern, re.I) for pattern in (
    # "my order has not come yet", "it never reached me", "not delivered"
    rf"(?<![a-z'])(?!(?:the |your |any |a )?courier (?:never|did|was)(?![\w' ]* (?:yet|till now|so far)))(?:{_MY_THING}|it|this|(?:my|the) (?!{_OTHER}(?![a-z]))\w+(?=(?: \w+){{1,3}} (?:come|arrived|reached|delivered) (?:yet|till|until|so far)))(?:'s)? {_NOT_YET} {_CAME}(?: {_YET})*{_ENDS}",
    rf"(?<![a-z'])(?:(?:has|have|had|was|did)(?: not|n'?t|n't)(?: yet| been| still)*|still not|not yet|not|never)(?: (?:yet|been)){{0,6}} (?:came|arrived|reached(?: me| us)?|delivered|showed up|(?:come|reach|deliver)(?= (?:yet|till|until|so far)))(?: {_YET})*{_ENDS}",
    rf"(?<![a-z])(?:has|have|had|is|was|did) (?:{_MY_THING}|it|this|you) (?:still )?not (?:(?:yet|been) ){{0,4}}(?:{_CAME})(?: (?:it|my \w+|the \w+))?(?: {_YET}){{1,3}}{_ENDS}",
    # "I have not received it yet", "didn't get my parcel", "yet to receive". "I did not get it" is about what we wrote
    rf"(?<![a-z'])(?:(?:i|we)(?:'ve| have| had| am|'m)? )?(?:(?:still|yet|just|also) ){{0,4}}(?:(?:has|have|had|did)(?: (?:still|yet|also))?(?: not| never| ?n'?t)|still not|not|never|yet to)(?: (?:yet|still|been|even|actually|really|ever|also)){{0,6}} (?!get(?: it| you| this)?(?:\s*(?:$|[.,!?])| (?:please|what|sir|bro)))"
    rf"(?:rec[ei]+ve?d?|got|gotten|get)(?: (?:{_MY_THING}|it|this|that|anything|any|(?:the|my|this) (?!{_OTHER}(?![a-z]))\w+(?= (?:yet|till|until|so far))))?(?: {_YET})*{_ENDS}",
    # "nothing has come", "still nothing", "no parcel yet", "and still no delivery", "no sign of it"
    rf"(?<![a-z])(?:still nothing|nothing(?: (?:has|had|is|was))?(?: (?:been|yet|still)){{0,6}}(?: (?:come|came|arrived|received|reached|delivered|here)| (?:yet|till now|until now|so far)))(?: {_YET})*{_ENDS}",
    rf"(?<![a-z])(?:(?:there(?:'s| is) )?(?:still|and|but|yet) (?:(?:still|yet|there is|there's) ){{0,4}}no (?:sign of \w+|(?:news|updates?)(?: (?:of|on|about|from) (?:the |my )?\w+)?|{_THING}|response|reply)|no (?:{_THING}|news|updates?|response|reply) (?:yet|till now|until now|so far)|no sign of (?:it|him|{_MY_THING}))(?: {_YET})*{_ENDS}",
    # "still waiting", "I'm waiting for my parcel", "still pending", "it was supposed to come on Monday"
    rf"(?<![a-z])(?:(?:i|we)(?:'m| am|'re| are)?(?: (?:still|just|already|only|also|here|eagerly)){{0,6}} |still |^\s*)(?:waiting|awaiting)(?:{_FOR_IT}| for (?:(?:the|my|a) )?{_THING})?(?: (?:now|here|at home|patiently|eagerly|still|only)){{0,6}}{_ENDS}",
    rf"(?<![a-z])(?:(?:{_MY_THING}|it)(?:'s| is| was| has been)? (?:still )?|still )(?:pending|undelivered){_ENDS}",
    rf"(?<![a-z])(?:{_MY_THING}|it|they|he|you)?(?: ?(?:was|were|is|are))? ?(?:supposed|promised|scheduled|expected|due) (?:to (?:come|arrive|reach|deliver|be (?:here|delivered))|for)?(?> (?:on |by |for |the ){{0,4}}(?:{_POINT}|today|tomorrow)(?! (?:is|works|suits|please)(?![a-z]))){{0,6}}{_ENDS}",
    rf"(?<![a-z])(?:{_MY_THING}|it|you|they|he) should have (?:come|arrived|reached|delivered|been (?:here|delivered))(?: it)?(?> (?:on |by |the ){{0,4}}(?:{_POINT}|today|now|already)){{0,6}}{_ENDS}",
    # Hinglish: "abhi tak nahi aaya", "mera order nahi mila", "parcel aaya hi nahi"
    rf"(?<![a-z])(?>(?:{_THING_H}|{_TILL_H}|{_TO_ME_H}|{_AGAIN_H}|kuch+(?: bhi)?|to|toh|kyu+n?|kyo+n?|(?:meri|mera|mere) (?!(?:{_OTHER}|{_THING})(?![a-z]))\w+(?= {_TILL_H})) ){{1,8}}(?:(?:deliver|receive) )?{_NO_H} {_CAME_H}(?: (?:{_TILL_H}|{_TO_ME_H})){{0,6}}(?![a-z])|^\s*{_NO_H} {_CAME_H}(?: (?:{_TILL_H}|{_TO_ME_H})){{0,6}}(?![a-z])",
    rf"(?<![a-z])(?:(?:{_TILL_H}|{_TO_ME_H}) ){{0,4}}{_THING_H}(?: (?:{_TILL_H}|{_TO_ME_H})){{0,6}} {_CAME_H}(?: (?:hi|to|bhi)){{0,6}} {_NO_H}(?: (?:hai|h))?(?: (?:{_TILL_H}|{_TO_ME_H})){{0,6}}(?![a-z])",
    rf"(?<![a-z])(?:(?:main?|hum|{_TILL_H}) ){{0,4}}{_WAITS_HINGLISH}(?![a-z])",
    # Hindi
    rf"(?>(?:{_THING_HI}|{_TILL_HI}|{_TO_ME_HI}|{_AGAIN_HI}|कुछ(?: भी)?|तो|क्यों|क्यूँ|क्यूं) ){{1,8}}(?:डिल[ीि]वर )?नहीं?(?: (?:ही|भी|तो))? {_CAME_HI}(?: (?:{_TILL_HI}|{_TO_ME_HI})){{0,6}}{_H_END}|^\s*नहीं? {_CAME_HI}(?: (?:{_TILL_HI}|{_TO_ME_HI})){{0,6}}{_H_END}",
    f"(?:(?:{_TILL_HI}|{_TO_ME_HI}) ){{0,4}}{_THING_HI}(?: (?:{_TILL_HI}|{_TO_ME_HI})){{0,6}} {_CAME_HI}(?: (?:ही|तो|भी)){{0,6}} नहीं?(?: है)?(?: (?:{_TILL_HI}|{_TO_ME_HI})){{0,6}}{_H_END}",
    f"(?:(?:मैं|हम|{_TILL_HI}) ){{0,4}}{_WAITS_HINDI}{_H_END}",
    # Tamil, in both scripts: "இன்னும் வரல", "parcel innum varala"
    rf"(?>(?:{_THING_TA}|{_TILL_TA}|{_TO_ME_TA}|{_AGAIN_TA}) ?){{1,8}}{_CAME_TA}(?: {_TILL_TA})?",
    rf"(?:(?:நான்|நாங்க|நாங்கள்|{_TILL_TA}) ){{0,4}}(?:(?:வெயிட்|வெய்ட்) (?:பண்ற(?:ேன்|ோம்)|பண்ணிட்டு ?(?:இருக்|இருந்){_T}|பண்ணிகிட்டு ?(?:இருக்|இருந்){_T})|காத்து ?(?:ட்டு|கிட்டு|கொண்டு)? ?(?:இருக்|இருந்){_T}|காத்திரு(?:க்|ந்){_T}|காத்துட்டு ?(?:இருக்|இருந்){_T})",
    rf"(?<![a-z])(?>(?:{_THING_TL}|{_TILL_TL}|{_TO_ME_TL}|{_AGAIN_TL}) ){{1,8}}{_CAME_TL}(?: {_TILL_TL})?",
    rf"(?<![a-z])(?:(?:naa?n|naanga|nanga|{_TILL_TL}) ){{0,4}}(?:wait pan+(?:r[ea]+n|rom|(?:itu|ittu|ikitu|ikittu) ?iru(?:k|n)\w*)|kaa?th(?:u|utu|uttu|ukitu|ukittu|i) ?iru(?:k|n)\w*)(?![a-z])")]

# "Why is my order so late", "it is taking too long", "itni der kyu ho rahi hai". "Too late now" is something else: they may not need it any more.
_YOU = r"(?:you(?: guys| people| all| folks)?|they|your (?:service|team|delivery)|service)"
_SO_LATE = r"(?:so|very|too|really|already|always|still|getting|being|just|much|again|extremely|super|quite|badly|been|not|never|yet|this|that)"
_LATE = r"(?:late|delayed|delaying|slow)"
_WORDS_H = r"(?:kyu+n?|kyo+n?|ho|hua|hui|hai|h|hain|raha|rahi|rahe|rha|rhi|rhe|ga?ya|ga?yi|ga?ye|kar|kr|karte|karti|krte|diya|di|laga|lagi|lagate|lag|lagta|lagti|lagte|lagega|lagenge|le|lete|loge|liya|se|aap|tum|log|ek|is|delivery|order|parcel|me|mein|ke|liye|aane|karne|aa?t[aei]|pahu+n?cht[aei]|hi|bhi)"
_WORDS_HI = "(?:क्यों|क्यूँ|क्यूं|हो|हुआ|हुई|है|हैं|रहा|रही|रहे|गया|गई|गयी|गए|गये|कर|करते|दिया|दी|लगा|लगी|लगाते|लग|लगता|लगती|लगते|लगेगा|लगेंगे|ले|लेते|लोगे|से|आप|तुम|लोग|एक|इस|डिलीवरी|ऑर्डर|पार्सल|में|के|लिए|आने|करने|आता|आती|आते|पहुँचता|पहुँचते|ही|भी)"
_NEXT_H = r"(?=\s*(?:$|[.,;:!?।\n]|(?:kal|aaj|parso|jaldi|please|pls|plz|ab|abhi|lekin|par|aur|mujhe|muje|cancel|bhej\w*|aa+o|aa jao|main|mai|to|toh|isliye|kyu?n?ki|\w+day|bhai|yaar|sir|i|and|so|come|send)(?![a-z])))"
_VERY_H = r"(?:itn[aei]|kitn[aei]|bah?u?t|bohot|boht|kaa?fi|zyada|jyada|aur)"
SO_LATE = [re.compile(pattern, re.I) for pattern in (
    rf"(?<![a-z'])(?:{_MY_THING}|{_YOU}|(?:your|the) (?:delivery |courier )?(?:boys?|guys?|men|man|people|team|agents?|service))(?:'s|'re| is| are| was| were| has been| have been| gets?| got)*(?: {_SO_LATE})* {_LATE}(?: (?:this time|again(?: and again)?|always|now|already|every ?time)){{0,6}}{_ENDS}",
    rf"(?<![a-z'])(?!(?:it(?:'s| is) )?too late|it(?:'s| is) (?:very |so )?late (?:now|today))(?:(?:there(?:'s| is)|it(?:'s| is)|why|what(?: a)?|such(?: a)?|{_SO_LATE}) ){{1,8}}(?:(?:much|long|big|many|more) ){{0,4}}(?:delays?|{_LATE})(?: (?:delivery|service|in (?:the |my |this )?(?:delivery|order|parcel|service)))?{_ENDS}",
    rf"(?<![a-z'])(?:(?:{_YOU}|he|she|(?:(?:the|your|this) )?(?:courier|delivery|boy|guy|man|agent)(?: (?:boy|guy|man|agent))?) (?:(?:always|usually|often|never|every ?time|keeps?) )+(?:com(?:e|es|ing)|deliver(?:s|ing)?|reach(?:es|ing)?|arriv(?:e|es|ing))(?: (?:it|here|so|very|too))* (?:late|on ?time)|"
    rf"(?:{_YOU}|he|she|(?:(?:the|your|this) )?(?:courier|delivery|boy|guy|man|agent)(?: (?:boy|guy|man|agent))?) (?:com(?:e|es|ing)|deliver(?:s|ing)?)(?: (?:it|here|so|very|too))* late (?:every ?time|always|each time|all the time))(?: (?:every ?time|always))*{_ENDS}",
    # "why was it not delivered" without "yet" is a plain question, and has its own answer
    rf"(?<![a-z])why (?:(?:is|are|was|were|has|have|had|did|does|do)(?:n'?t| not)?) (?:{_MY_THING}|it|this|{_YOU})(?: {_SO_LATE}| taking){{0,4}} (?:(?:{_LATE}|long)|(?:come|came|coming|arrived?|reach(?:ed)?|deliver(?:ed|ing)?)(?: (?:it|me|my \w+|the \w+)){{0,2}} {_YET})(?: (?:to (?:come|deliver|arrive|reach)|{_YET})){{0,3}}{_ENDS}",
    rf"(?<![a-z])(?:what(?:'s| is)|why (?:is|are)|{_MY_THING}|it(?:'s| is| has been)?|this(?: is)?|{_YOU})?(?:'re| is| are)?(?: (?:it|this|you|they))? ?(?<![a-z])taking (?:so |too |very |this |that |such a |more ){{0,4}}(?:long(?: time)?|much time|time|forever|ages|a lot of time|many days)(?: (?:to (?:come|arrive|deliver|reach)|(?:for|in) (?:this|the|a|my) (?:delivery|order|parcel))){{0,6}}{_ENDS}",
    r"(?<![a-z])how (?:much(?: more)? time|long|many(?: more)? days)(?: (?!(?:ago|since|open|can|is it)(?![a-z]))\w+){0,4}? (?:take|taking|wait|waiting|need)(?: (?:to (?:come|arrive|deliver|reach)|for (?:this|the|a|my|it) ?\w*)){0,6}" + _ENDS,
    rf"(?<![a-z])(?>(?:(?:(?:delivery|courier) (?:boy|guy|man|wal[ae]?)|courier)(?: (?:log|bhi))?|delivery (?:me|mein|m)|{_THING_H}|aap(?: log\w*)?|tum(?: log\w*)?|yeh?|woh?(?: log)?|{_VERY_H}|kyu+n?|kyo+n?|har ba+r|hamesha|hi|bhi|to|toh|phir|fir) ){{1,8}}(?:late|let|der|deri|delay|slow)(?: {_WORDS_H})*{_NEXT_H}",
    rf"(?<![a-z]){_VERY_H}(?: (?:zyada|jyada|hi|aur))? (?:time|samay|waqt|din)(?: {_WORDS_H})+{_NEXT_H}",
    f"(?>(?:(?:डिल[ीि]वरी|कूरियर) (?:बॉय|वाल[ाे])|डिल[ीि]वरी में|{_THING_HI}|आप(?: लोग)?|तुम(?: लोग)?|यह|ये|(?:वो|वह|वे)(?: लोग)?|इतन[ाीे]|कितन[ाीे]|बहुत|काफ़?ी|ज़्यादा|ज्यादा|क्यों|हर बार|हमेशा|ही|भी|तो|और|फिर) ){{1,8}}(?:लेट|देरी|देर|डिले){_H_END}(?>(?: {_WORDS_HI}{_H_END})*)(?! (?:मत|न|ना|नहीं|आ (?:सकते|जाना|जाओ|जाइए)|आना|आओ|आइए|आइएगा|भेज[ना-ो]*|लाना|लाओ|लाइए){_H_END})",
    f"(?:इतन[ाीे]|कितन[ाीे]|बहुत|काफ़?ी|और)(?: (?:ज़्यादा|ज्यादा|और|ही))? (?:टाइम|समय|वक़्त|वक्त|दिन)(?: {_WORDS_HI})+{_H_END}",
    rf"(?>(?:{_THING_TA}|ரொம்ப|இவ்வளவு|இவ்ளோ|எவ்வளவு|எப்பவும்|ஏன்|எதுக்கு|நீங்க|மறுபடியும்|ஆனா) ?){{1,8}}(?:லேட்|தாமதம்|டிலே)(?>{_T}(?> ?(?:தான்|வர்?[ீி]ங்க|வர்ற|வருவ|ஆகு|ஆச்சு|ஆயி|ஆகி|ஆக்கு|பண்ற|பண்ணு|இருக்கு){_T})*)(?! ?(?:வேண்டா|வேணா|பண்ணா|ஆகா|ஆகக் ?கூடா|ஆக்கா|வாங்க|வரலா|வரவு|வரா|வர ?(?:வேண்டா|வேணா|கூடா)|அனுப்பு|கொண்டு ?வா))",
    rf"(?<![a-z])(?>(?:{_THING_TL}|rom?bh?a|ivlo|ivvalavu|evlo|eppavum[ae]?|yea?n|edh?ukku|neenga|marupadi\w*|aana) ){{1,8}}(?:late\w?|delay|tha+madh?am|slow)(?>(?: (?:a+h?|dh?aa?n|thaa?n|v[ae]r[ei]+nga|aa?g[iu]\w*|aa?chu|aa?yi\w*|pan(?!na+(?:dh|th|m))\w*|iru\w*)(?![a-z])){{0,6}})(?![a-z])(?! ?(?:v[ae]n(?:d|n)?a|panna+(?:dh|th|m)|aa?gaa?|koo?da|va+nga|varala+m|varavum|vara+(?:dh|th|m)|vara (?:v[ae]n|koo?da)|anup+u|kondu ?va))")]
NOT_COME = [re.compile(rf"(?:{THAT_DAY},? )?(?:{pattern.pattern})(?:,? {THAT_DAY}(?=\s*(?:[.,;:!?।\n]|$)))?", re.I) for pattern in (*SO_LATE, *NOT_COME)]  # "kal parcel nahi mila"

# What may stand before it. After anything else it is about something else: "my mother has not come yet".
_BEFORE_IT = re.compile(
    r"(?:^|[.,;:!?।\n(])\s*(?:(?:hi|hello|hey|sir|madam|bro|bhai|bhaiya|bhaiyya|ji|sorry|yes|yeah|ok|okay|no|haa?n|and|but|also|so|because|as|since|then|the|i|we|it|look|see|dear|team|yaar|arre|are|lekin|par|magar|aur|phir|fir|kyunki|kyuki|isliye|nahi|"
    r"till now|until now|even now|still|again|today|yesterday|kal|aaj|anna|akka|aana|aanaa|why|kyu|kyun|kyon|yen|en|"
    r"नमस्ते|हाँ|हां|भाई|भैया|जी|सर|मैडम|लेकिन|पर|मगर|और|फिर|क्योंकि|आज|कल|क्यों|नहीं|வணக்கம்|ஆனா|ஆனால்|அண்ணா|சார்|மேடம்|இன்னைக்கு|நேத்து|ஆமா|ஆமாம்|ஏன்|இல்ல|இல்லை)[\s]+)*$")
_IF = re.compile(r"(?<![a-z])(?:if|unless|until|till|once|when|in case|agar|agr|jab tak|jabtak|jab)(?![a-z])(?! (?:now|date|today))|अगर|यदि|जब")
# "It shows delivered, but I have not got it": a person has to look at that one.
_SAYS_IT_CAME = re.compile(r"(?:show|mark|status|says|saying|tracking|website|app |likha|dikha)[\w ]*deliver|deliver\w*[\w ]*(?:show|mark|status|likha|dikha|bol|bata)|डिल[ीि]वर\S*[\s\S]{0,12}(?:दिखा|लिखा|बता)|டெலிவர்\S*[\s\S]{0,12}(?:காட்டு|காமி|போட்டிருக்)")


WHAT_HAPPENED = re.compile(r"\s*(?:(?:hi|hello|sir|madam|sorry|ok|but|bhai|ji|anna|हेलो|सर|भाई|ஹலோ|சார்)[ ,]+)*(?:what(?:'s| has| is)? happened|what (?:went|is) wrong|what(?:'s| is|s) the (?:problem|issue|reason|matter)|(?:kya|kyaa) (?:hua|huaa|ho gaya|dikkat|problem|baat)|"
                           r"क्या (?:हुआ|हो गया|दिक्कत|दिक़्क़त|प्रॉब्लम|समस्या)|enna (?:aa?chu|problem|pirachanai|achu)|என்ன (?:ஆச்சு|ஆச்சுங்க|பிரச்சனை|பிரச்சினை|ப்ராப்ளம்))(?: (?:today|yesterday|exactly|now|here|hai|h|bhai|sir|aaj|है|सर|आज))*[\s?!.]*", re.I)
WHY = rx("why|how come|kyu+n?|kyo+n?|ku+n|kis ?liye|ye+a?n|edh?ukku|ethukku", "क्यों|क्यूँ|क्यूं|ஏன்|எதுக்கு|எதற்கு")
# Beside "for 3 days" or "not come yet" these say nothing more: "ordered it 10 days ago", "the parcel is 3 days late".
NOTHING_MORE = {"?"} | set("""
    ordered placed booked order orders parcel package packet delivery product item courier service the my our your a an this that these those it its is was were are am be been being has have had i we me us you u they he she him
    and but so still only also even just very too much many long late delay delayed delaying pending over nothing none anything same thing things story answer excuse saying telling said told says say tell promised supposed expected
    to for from by on of at in with as since till until yet now already after before all about again every day days time times week month will would should come coming came arrive arrived reach reached deliver delivered send sent guys people team sir madam bro
    why how where what happened reason
    mera meri mere mujhe hamara yeh ye wo woh to toh bhi hi hai hain h he tha thi the ho gaya gaye hua hue raha rahi rahe hu hoon abhi ab tak se ka ke ki ko pe par aur lekin magar phir fir kuch koi bola bole kaha kehte bol
    keh rahe aayenge aayega aaoge aane aaye aaya aayi late same baat kyu kyun kyon kab saman samaan sab log aap tum apne aapne itna itne kitna kitne din dino bahut bohot zyada
    मेरा मेरी मेरे मुझे हमारा यह ये वो वह तो भी ही है हैं था थी थे हो गया गए हुआ हुए रहा रही रहे हूँ हूं अभी अब तक से का के की को पे पर और लेकिन मगर फिर कुछ कोई बोला बोले कहा कहते बोल कह आएंगे आएँगे आएगा आओगे आने आए आया आई लेट वही बात क्यों पार्सल ऑर्डर आर्डर
    डिलीवरी सामान सब लोग आप तुम आपने इतना इतने बहुत ज़्यादा ज्यादा दिन
    en ennoda enakku andha indha idhu adhu innum innamum aana aanaa dhaan than thaan nu sonninga sonneenga solringa varuvom varum varala vandhu yen late romba
    என் என்னோட எனக்கு அந்த இந்த இது அது இன்னும் இன்னமும் ஆனா ஆனால் தான் னு சொன்னீங்க சொன்னாங்க சொல்றீங்க வரும் வருவோம் வரல வந்து ஏன் லேட் ரொம்ப ஆர்டர் பார்சல் டெலிவரி பண்ணி பண்ணேன் பண்ணினேன் போட்டேன் போட்டு ஆகுது ஆச்சு""".split())


# What `without_the_wait()` found: that they still wait, some time that has passed, or that they had to wait and say so.
WAITS, SOME_TIME, WAITED = "waits", "some time", "waited"
_ONLY_WAITS = re.compile(r"wait|weight|int[ez]*[zj]?a+r|इंत|इन्त|वेट|வெயிட்|வெய்ட்|காத்|kaa?th", re.I)
_LONG = re.compile(r"still|late|delay|overdue|pass|gone|over|already|been|whole|entire|full|all day|till|until|since|from|for (?!you|it|him|them|this|that|the|my|your|parcel|order|delivery)|abhi|ab |aaj|se |tak|ga?y|hue|din|beet|nikal|अभी|अब|आज|से|दिन|हुए|गए|गये|लेट|बीत|innum|naal|aa?chu|aa?yi|இன்னும்|நா|ஆச்சு|ஆயி|லேட்", re.I)
_ELAPSED = re.compile(r"been|pass|gone|over|late|overdue|delay|already|still|ho+ (?:ga?y|gy|chuk|rah)|hue|hua|beet|nikal|हो (?:ग|च|र)|हुए|बीत|निकल|लेट|aa?chu|aa?yi|aa?gu|late|ஆச்சு|ஆயி|ஆகு|ஆகி|லேட்|தாமதம்", re.I)
_MONTHS = re.compile(r"month|mahin|महीन|मास|மாச|மாத|maasam|masam", re.I)


def without_the_wait(text: str) -> tuple[str, str]:
    """The message without how long they have waited and that nothing has come yet, and which of the three it was."""
    said = ""

    def take(meaning: str) -> str:
        nonlocal said
        said = max(said, meaning, key=("", WAITS, SOME_TIME, WAITED).index)
        return " "

    def a_wait(m: re.Match) -> str:
        waited = _ONLY_WAITS.search(m.group()) or (_ELAPSED.search(m.group()) and not _MONTHS.search(m.group()))
        return take(WAITED if waited else SOME_TIME)

    def not_come(m: re.Match) -> str:
        if not _BEFORE_IT.search(m.string[:m.start()].lower()):
            return m.group()
        return take(WAITS if _ONLY_WAITS.search(m.group()) and not _LONG.search(m.group()) else WAITED)

    for pattern in THE_WAIT:
        text = pattern.sub(a_wait, text)
    text = re.sub("  +", " ", text) if said else text
    if not (_IF.search(text.lower()) or _SAYS_IT_CAME.search(text.lower())):
        for pattern in NOT_COME:
            text = pattern.sub(not_come, text)
    return text, said
