"""
"Don't deliver it", "delivery mat karo", "கொண்டு வராதீங்க": a refusal in other words.

Only where that part of the message ends there. "Don't deliver it late", "don't bring it to my office" and "don't come before
five" go on, and want the parcel. "Don't come, nobody is home" is about now: we ask for another day.
"""
import re

from .explains import without_explanation
from .when import AWAY_THEN
from .words import rx

_START, _END = r"(?:^\s*|(?<=[.,!?;:।\n])\s*)", r"\s*(?:$|[.,!?;:।\n]"  # the end stays open: each language adds how a reason begins

# English
_PLEASE = (r"(?>(?:please|pls|plz|kindly|so|then|just|ok|okay|no|nope|sorry|hi|hello|hey|sir|madam|bro|bhai|bhaiya|now|and|but|also|i said|i told you|you people|you guys|you|u|they|he|"
           r"tell (?:him|them|the \w+) to)(?![a-z]) ?)*")
_DONT = (r"(?:do ?n[o']?t|do not|donot|never|(?:need|should|must)(?: not|n'?t)(?: to)?|(?:do|does)(?: not|n'?t) (?:have|need) to|(?:there(?:'s| is) )?no need(?: for (?:you|him|them))?(?: (?:to|(?:of|for)(?: (?:the|this|that|my|any))?))?|"
         r"not (?:necessary|required|needed)(?: to)?|no point(?: in)?|stop)")
_EVEN = r"(?> (?:bother(?:ing)?(?: to)?|even|ever|you|please|again)(?![a-z]))*"
_BRING = (r"(?:(?:re ?-?)?deliver(?:y|ing)?|bring(?:ing)?|com(?:e|ing)|ship(?:ping)?|dispatch(?:ing)?|(?:re ?-?)?send(?:ing)?(?= (?:it|that|them|the|my|any|your|parcel|order|package|please)(?![a-z])|\s*(?:$|[.,!]))|"
          r"(?:try|attempt)(?:ing)?(?: (?:to deliver(?: it)?|(?:the )?delivery|it))?(?= again))")
_PARCEL = r"(?:parcels?|orders?|packages?|packets?|products?|items?|courier|stuff|thing|delivery|shipment)"
_IT = rf"(?: (?:it|this|that|them|anything|(?:(?:the|my|this|that|your|any) )?{_PARCEL}))?"
_MORE = r"(?> (?:please|pls|plz|kindly|any ?more|any longer|now|again|at all|ever|to me|to us|for me|sir|madam|bro|bhai|yaar|ji|thanks|thank you|thank u|ok|okay)(?![a-z]))*"
_BECAUSE = r"|(?:i|i'm|im|we|because|bec[ao]?u[sz]e?|bcoz|bcz|coz|cuz|cos|as|since|it'?s|my|just|nobody|no one|and (?:cancel|return|refund|send|take|i|we|please|don'?t|do not))(?![a-z]))"
_ENGLISH = (rf"{_START}{_PLEASE}(?:{_DONT}{_EVEN} {_BRING}{_IT}|(?:do ?n[o']?t|do not) bother|no (?:more )?deliver(?:y|ies) (?:please|pls|plz|needed|required|wanted|necessary|thanks|thank you|for me|any ?more)|"
            rf"stop (?:(?:the|my|this|that|your) )?{_PARCEL}){_MORE}(?={_END}{_BECAUSE})")

# Hinglish
_MAT, _NAHI = "(?:mat|na)", "(?:nah?i?n?|nhi)"
_DELIVER_H = r"(?:re ?-?)?(?:deliver|delivery)"
_KARO = r"(?:kar(?:o|na|iye|iyega|ein|en|e|wao|wana|aao|ana|vao|vana)?(?: (?:do|dena|dijiye|dijiyega))?|kr(?:o|na|iye)?|kijiye|kijiyega|kijie|dena|do|dijiye)"
_LAO = r"(?:(?:le (?:kar |ke )?)?(?:la+na|la+o|la+iye(?:ga)?|la+ye|la+e?in|la+en|a+na|a+o|aa?iye(?:ga)?|a+ye|a+yen|a+ein)|bhej(?:na|o|iye|iyega| do| dena| dijiye)|bhi?je?wa(?:na|o|iye))"
_ZARURAT = r"(?:zaroorat|zarurat|jarurat|jaroorat|zaroorath|jarurt|zarurt)"
_FOR_H = (r"(?>(?:mujhe|muje|mereko|hume|hame|humko|hamko|humein|ab|abhi|bhai|bhaiya|sir|madam|ji|please|pls|plz|yeh|ye|yah|isko|iski|iska|ise|is|wo|usko|use|order|parcel|saa?maa?n|product|cheez|courier|delivery|ko|ki|ka|"
          r"toh|to|mera|meri|mere|hamara|hamare|ghar|pe|par|aap ?log|aap|log|tum|nahi|nhi|haan|han|no|ok|okay|sorry|phir|fir|se|dobara|koi|bas|aur)(?![a-z]) ?)*")
_SO_H = (r"(?> (?:please|pls|plz|bhai|bhaiya|sir|madam|ji|yaar|ab|hai|h|na|mujhe|humko|hame|ise|isko|yeh|ye|is|parcel|order|delivery|dobara|phir|fir|se|kabhi|ghar|mere|hamare|ok|okay|thanks|thank you)(?![a-z]))*")
_BECAUSE_H = r"|(?:mujhe|main|mai|mein|maine|hum|hame|humko|kyu?n?ki|kyonki|ghar|koi|i|we|because)(?![a-z]))"
_HINGLISH = (rf"{_START}{_FOR_H}(?:{_DELIVER_H} (?:{_MAT} {_KARO}|{_NAHI} (?:karna|karni|karo|kariye|kijiye|karein|karwana|karwani|leni|lena))|{_MAT} {_DELIVER_H} {_KARO}|{_MAT} {_LAO}|{_NAHI} (?:la+na|a+na|bhejna)|"
             rf"(?:la+na|a+na|bhejna|bhejo) mat|(?:la+ne|a+ne|bhejne|{_DELIVER_H}(?: karne)?) ki (?:(?:ab|koi) )*{_ZARURAT} (?:(?:hi|bhi|to) )?{_NAHI}|(?:koi )?{_ZARURAT} {_NAHI} (?:hai )?(?:la+ne|a+ne|bhejne|{_DELIVER_H}(?: karne)?) ki|"
             rf"(?:wapas|vapas) mat a+(?:na|o)|(?:{_DELIVER_H}|order|parcel) (?:ko )?(?:rok|rukwa) (?:do|dena|dijiye|lo|de)){_SO_H}(?={_END}{_BECAUSE_H})")

# Tamil in Latin letters
_ADHINGA = r"(?:(?:dh?|th)(?:ee?|ii?|a)(?:nga\w*|ngo|rgal)?| ?(?:ve+n[dn]?a+m?(?:nga|pa)?|ko+da+dh?u|ku+da+dh?u))"
_FOR_TL = (r"(?>(?:ah|a|enak+u|ennaku|engaluk+u|idh?u|adh?u|indha|intha|andha|order|parcel|porul|courier|delivery|inime+l?|ini|please|sir|anna|akka|illai|illa|ve+n[dn]?a+m|sorry|no|pa|neenga|veetuk+u|veettuk+u|innum|seri|sari)(?![a-z]) ?)*")
_SO_TL = r"(?> (?:please|sir|anna|akka|pa|enak+u|idh?u|parcel|order|thanks|nandri|inime+l?|ini|ok|okay|ve+n[dn]?a+m)(?![a-z]))*"
_TANGLISH = (rf"{_START}{_FOR_TL}(?:(?:re ?-?)?deliver(?:y)?(?: ?ah)? (?:pan+a+|seyya+|sei?ya+){_ADHINGA}|(?:(?:kondu|eduthu(?:t+u|kit+u)?|yeduthu|thirumba|thirumbi|marupadi(?:yum)?) ?)?vara+{_ADHINGA}|anup+a+{_ADHINGA}|"
             rf"(?:delivery|parcel|order) ?(?:ah |a )?(?:ve+n[dn]?a+m?(?:nga|pa)?|the+vai? ?y?ill?a\w*|niruth\w*)){_SO_TL}(?={_END}|(?:naa?n|naanga|enak+u|veetla|yaarum|yen+a+)(?![a-z])))")

# Hindi
_H = r"(?![\u0900-\u0963])"
_FOR_HI = (r"(?>(?:जी|हाँ|हां|नहीं|भाई|भैया|सर|मैडम|अब|अभी|मुझे|मुझको|हमें|हमको|यह|ये|इसे|इसको|इस|उसे|उसको|वो|ऑर्डर|आर्डर|पार्सल|सामान|डिलीवरी|डिलिवरी|को|की|का|तो|कृपया|प्लीज़|प्लीज|आप|लोग|तुम|मेरा|मेरे|मेरी|हमारे|घर|पर|"
           rf"दोबारा|फिर|से|कोई|बस|और|सॉरी){_H} ?)*")
_SO_HI = rf"(?> (?:जी|भाई|भैया|सर|अब|है|ना|मुझे|हमें|इसे|इसको|ये|यह|पार्सल|ऑर्डर|डिलीवरी|दोबारा|फिर|से|कभी|घर|मेरे|प्लीज़|प्लीज|धन्यवाद|शुक्रिया){_H})*"
_HINDI = (rf"{_START}{_FOR_HI}(?:(?:डिल[ीि]वरी|डेलिवरी|डिल[ीि]वर) (?:मत|न|ना|नहीं) (?:करो|करना|करनी|करें|कीजिए|कीजिये|कीजिएगा|करिए|करिएगा|करवाओ|करवाना|करवानी|लेनी|दो|देना)|(?:मत|न|ना) (?:डिल[ीि]वरी|डिल[ीि]वर) (?:करो|करना|करें|कीजिए|करिए)|"
          r"(?:मत|न|ना|नहीं) (?:ले (?:कर |के )?)?(?:आ|ला)(?:ना|ओ|इए|इये|इएगा|एँ|एं|ये)|(?:मत|न|ना) भेज(?:ना|ो|िए|िये|िएगा|ें|वाना|वाओ| देना| दो| दीजिए)|(?:लाना|लाओ|आना|भेजना|भेजो) मत|"
          r"(?:लाने|आने|भेजने|डिल[ीि]वरी|डिल[ीि]वरी करने|डिल[ीि]वर करने) की (?:(?:अब|कोई) )*(?:ज़रूरत|जरूरत|आवश्यकता) (?:(?:ही|भी|तो) )?(?:नहीं|नही)|"
          rf"(?:डिल[ीि]वरी|ऑर्डर|आर्डर|पार्सल) (?:को )?(?:रोक|रुकवा) (?:दो|देना|दीजिए|दीजिये|दें)){_H}{_SO_HI}(?={_END}|(?:मुझे|मैं|मैंने|हम|हमें|क्योंकि|घर|कोई){_H}))")

# Tamil
_T = r"[\u0B80-\u0BFF]*"
_VENDAM = "(?:வேண்டாம்|வேணாம்|வேண்டா|வேணா)"
_ADHINGA_TA = f"(?:ாதீங்க|ாதீர்கள்|ாதேங்க|ாதீ|ாதே|ாத| ?{_VENDAM}|க்? ?கூடாது){_T}"
_T_END = r"(?![\u0B80-\u0BFF])"
_FOR_TA = (r"(?>(?:எனக்கு|எங்களுக்கு|இந்த|அந்த|இதை|அதை|இது|அது|ஆர்டரை|ஆர்டர்|பார்சலை|பார்சல்|பொருளை|பொருள்|கூரியர்|டெலிவரி|இனிமேல்|இனிமே|இனி|தயவுசெய்து|ப்ளீஸ்|சார்|அண்ணா|நீங்க|நீங்கள்|வீட்டுக்கு|இல்லை|இல்ல|"
           rf"வேண்டாம்|வேணாம்|சாரி|சரி){_T_END} ?)*")
_SO_TA = f"(?> (?:எனக்கு|இது|இதை|பார்சல்|ஆர்டர்|சார்|அண்ணா|ப்ளீஸ்|இனி|இனிமே|இனிமேல்|நன்றி|வேண்டாம்|வேணாம்){_T_END})*"
_TAMIL = (rf"{_START}{_FOR_TA}(?:டெலிவ(?:ரி|ர்) ?(?:பண்ண|செய்ய){_ADHINGA_TA}|(?:(?:கொண்டு|எடுத்துட்டு|எடுத்து|திரும்ப|மறுபடியும்|மறுபடி) ?)?வர{_ADHINGA_TA}|அனுப்ப{_ADHINGA_TA}|"
          rf"(?:டெலிவரி|பார்சல்|ஆர்டர்)(?:யை|ய|ஐ|ை)? ?(?:{_VENDAM}|தேவை ?(?:யில்லை|யில்ல|இல்லை|இல்ல)|நிறுத்து{_T}|நிறுத்த{_T}|நிப்பாட்டு{_T})){_SO_TA}(?={_END}|(?:நான்|நாங்க|எனக்கு|வீட்ல|வீட்டில்|யாரும்|ஏன்னா){_T_END}))")
DONT_BRING = re.compile("|".join((_ENGLISH, _HINGLISH, _TANGLISH, _HINDI, _TAMIL)))

# What else they say, if they do want it: at another place, from another hand, at another time.
_BUT_DO = rx(
    r"deliver\w*|bring|send|come|drop|leave|give|hand|keep|collect|pick|instead|unless|until|till|only|if|when|wait|later|after|before|bhej\w*|la+(?:na|o|iye)|a+(?:na|o|iye)|de (?:do|dena|dijiye)|rakh\w*|chh?o[dr]\w*|"
    r"jab|agar|tab|baad|pehle|vaanga|kudu\w*|kodu\w*|anup+u\w*|kondu\w*|vai\w*",
    f"भेज|ला(?:ना|ओ|इए){_H}|आ(?:ना|ओ|इए){_H}|दे (?:दो|देना|दीजिए)|रख|छोड़|जब{_H}|अगर|बाद|पहले|வாங்க{_T_END}|அனுப்பு|குடு|கொடு|கொண்டு|வை")

RETURN, NOT_NOW = "return", "not now"


def dont_bring(text: str) -> str:
    """Do they refuse the parcel with "don't bring it", or only this visit? "Don't come, I'm at work" is about now."""
    left = DONT_BRING.sub(" ", text)
    if left == text or _BUT_DO.search(left):
        return ""
    return NOT_NOW if AWAY_THEN.search(left) or without_explanation(left).split() != left.split() else RETURN
