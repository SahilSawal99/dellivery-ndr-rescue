"""
Who says that it was refused? Often not the customer.

"I never refused it" answers what the courier wrote down. "It says refused", "who cancelled my order?" and "usne khud
refuse likh diya" tell what somebody else did, or ask about it. All of them want the parcel: a return needs the
customer's own word for it.
"""
import re

from .when import find_day, find_slot
from .words import rx

# "I never refused it", "maine mana nahi kiya": they are answering what the courier wrote down, and they want the parcel.
_REFUSE = r"(?:refus(?:e|ed|ing)|reject(?:ed|ing)?|cancel(?:l?ed|l?ing)?|return(?:ed|ing)?|declin(?:e|ed|ing)|den(?:y|ied)|turn(?:ed)? (?:it |him |them )?(?:down|away))"
_SEND_BACK = rf"(?:{_REFUSE}|take it back|send it back|not to (?:come|deliver)|go (?:away|back))"
_MANA = r"(?:mana+|refuse|reject|cancel|return|inkaa?r|wapas)"
_MANA_HI = "(?:मना|कैंसिल|कैंसल|रद्द|रिजेक्ट|रिफ्यूज|इनकार|इंकार|वापस|रिटर्न)"
_MARU = "(?<![\u0B80-\u0BFF])(?:மறு|ரத்து|ரிஜெக்ட்|கேன்சல்|கான்சல்|ரிட்டர்ன்|ரெஃப்யூஸ்|திருப்பி)"
NEVER_REFUSED = rx(
    rf"(?:did ?n[o']?t|did not|have ?n'?t|have not|had ?n'?t|had not|never|(?:was|were)(?: ?n'?t| not) (?:me|us|the one|(?:my|our) \w+) (?:who|that)|(?:nobody|no ?one|none of us)(?: here| (?:at|in|from) (?:my |our )?(?:home|house|family|place))?)(?: (?:has|had|have|ever|even|really|actually|myself|personally|want to|ask(?:ed)? to|try to|mean to|say to))* {_REFUSE}(?: (?:it|this|that|him|them|anything|any (?:order|parcel|delivery)|(?:the|my|this|your) (?:order|parcel|delivery|package|courier)))?|"
    r"(?:did ?n'?t|did not|have ?n'?t|have not|never) (?:(?:send|sent|give|gave) (?:it|this|the \w+|my \w+) back|(?:say|said) no(?: to (?:it|this|him|the \w+|any\w*))?(?! (?:one|thing)))|"
    rf"(?:did ?n'?t|did not|have ?n'?t|have not|never) (?:say|said|tell|told|ask|asked)(?: (?:him|her|them|you|anyone|anybody|the \w+|that|i|we|any such thing))* (?:to )?{_SEND_BACK}(?: (?:it|this|the \w+))?|"
    r"(?:did ?n'?t|did not|have ?n'?t|have not|never) (?:say|said|tell|told)(?: (?:him|her|them|you|anyone|anybody|the \w+|that))*(?: (?:i|we))? (?:do ?n[o']?t|did ?n[o']?t|do not|did not) (?:want|need)(?: (?:it|this|the \w+|my \w+))?|"
    rf"(?:who (?:said|says|told|wrote|claims)|when did|why (?:do|does|did)|how can(?= (?:you|he|it|they|the)(?![a-z])))(?: (?:you|him|he|it|they|the \w+|that|say|says|think|write))* (?:i|we)(?: (?:have|had|ever|say|said|tell|told|you|him|that|i|we))* (?:{_REFUSE}|(?:do ?n[o']?t|did ?n[o']?t|do not|did not) want)(?: (?:it|this|that|the \w+|my \w+))?|"
    rf"{_MANA}(?: (?:karne|karna|bhejne|karwane))?(?: (?:ko|ka|ke liye|to|toh|bhi|hi))?(?: (?:kiya|kia|kara|ki))?(?: (?:to|toh|hi|bhi))* (?:nah?i?n?|nhi) (?:kiya|kia|kari|kara|karaya|karwaya|bola|kaha|ki|tha|hai|hua)(?: (?:tha|thi|hai|maine|humne))*|{_MANA} (?:kiya|kia|kara) (?:to |toh |hi )*(?:nah?i?n?|nhi)(?: (?:tha|hai))?|"
    rf"(?:maine|mene|main ne|humne|hum ne)(?: (?:kabhi|to|toh|aisa|kisi ko|usko|unko))* nah?i?n? (?:bola|kaha)(?: (?:tha|ki|ke|kabhi))* (?:mujhe |parcel |order )?(?:nah?i?n? (?:chahiye|chaiye|lena|lunga|lungi)|mat (?:bhej|la)\w*|{_MANA}\w*)|{_MANA} kis ?ne (?:kiya|kia)|"
    rf"(?:nah?i?n?|nhi) (?:kiya|kia) (?:tha |hai )?{_MANA}|(?:kab|kisne kaha|kis ?ne bola|kaun bola|kisne bola)(?: (?:ki|ke|maine|mene|main ne|humne|hum ne|mai ne))* {_MANA}(?: (?:kiya|kia|kar diya|bola|kaha))*|"
    r"(?:cancel|reject|refuse|return)(?: ?ah?)? (?:pan+a|seiya|sei[yj]a)(?:la|lai|ve ?illa\w*|villai\w*)|v[ae]n(?:da+|na+|a+)(?>m n?nu|mnu|nnu|nu|m)+(?: \w+)? (?:sol+a(?:la|lai|ve ?illa\w*|villai\w*))|yaa?ru? son+a\w*(?: \w+){0,2} v[ae]n(?:da+|na+|a+)m?n*u?(?: son+[ea]\w*)?",
    rf"{_MANA_HI}(?: (?:करने|भेजने|को|का|के लिए|तो|ही|भी|किया|की|कराया))* नहीं (?:किया|की|कराया|करवाया|बोला|कहा|था|हुआ)(?: (?:था|थी|है|मैंने|हमने))*|{_MANA_HI} (?:किया|की) (?:तो |ही )*नहीं(?: (?:था|है))?|नहीं (?:किया|की) (?:था |है )?{_MANA_HI}|"
    rf"(?:मैंने|मैने|हमने)(?: (?:कभी|तो|ऐसा|किसी को|उसको|उनको))* नहीं (?:कहा|बोला)(?: (?:था|कि|की|कभी))* (?:मुझे |पार्सल |ऑर्डर )?(?:नहीं (?:चाहिए|लेना|लूँगा|लूंगा|लूँगी|लूंगी)|मत (?:भेज|ला)\S*|{_MANA_HI}\S*)|{_MANA_HI} किसने (?:किया|की)|"
    rf"(?:कब|किसने (?:कहा|बोला|बताया|लिखा))(?: (?:कि|मैंने|मैने|हमने))* {_MANA_HI}(?: (?:किया|की|कर दिया|कहा|बोला))*|"
    rf"வே(?:ண்டா|ணா)(?:ம்னு|ம்ன்னு|ம் ?என்று|ம் ?என)(?: \S+)? சொல்ல(?:ல(?![\u0BBE-\u0BCC])|லை|வில்லை|வே ?இல்ல)[\u0B80-\u0BFF]*|{_MARU}[\u0B80-\u0BFF]*(?: (?:அனுப்ப|செய்ய|பண்ண|கொடுக்க))?(?:ல(?![\u0B80-\u0BFF])|லை|லைங்க|லங்க|வில்லை|வே ?இல்ல)[\u0B80-\u0BFF]*|"
    r"யார் சொன்ன[\u0B80-\u0BFF]*(?: \S+){0,2} வே(?:ண்டா|ணா)ம்[\u0B80-\u0BFF]*(?: சொன்ன[\u0B80-\u0BFF]*)?")
_I_NEVER = re.compile(rf"(?:(?:(?<![a-z])(?:i|we|mai?ne|mene|main ne|humne|hum ne|naa?n|naanga)|मैंने|मैने|हमने|நான்|நாங்க) )?(?:{NEVER_REFUSED.pattern})")

# -- somebody else says so --------------------------------------------------------------------

_DONE = r"(?:refused|rejected|cancell?ed|returned|declined|denied|turned (?:it |him |them )?(?:down|away))"
_WHO = (r"(?:(?:you|u|they)(?: (?:people|guys|folks|all))?|he|she|it|this|someone|somebody|(?:(?:the|your|ur|my|that|this|a|some|delivery|courier) ){0,3}"
        r"(?:courier|delivery|app|status|tracking|track|site|website|message|msg|sms|mail|order|parcel|package|system|rider|driver|agent|boy|guy|man|person|fellow|company|update|page|notification|partner)"
        r"(?: (?:boy|guy|man|person|agent|partner|status|page|company|people|app|website|site|details?|message|history))?)")
_HAS = (r"(?> (?:has|have|had|is|was|are|were|be|been|being|just|also|still|already|simply|falsely|wrongly|only|again|always|now|even|directly|clearly|may|might|must|keeps?|himself|themselves|itself|yourself|yourselves)"
        r"(?![a-z]))*")
_MARKS = r"(?:mark(?:ed|s|ing)|wr(?:ote|ites|itten|iting)|puts?|putting|updat(?:ed|es|ing)|enter(?:ed|s)|sets?|report(?:ed|s|ing)|record(?:ed|s)|list(?:ed|s)|noted|show(?:s|ed|n|ing)?|display(?:s|ed|ing)?)"
_SAYS = r"(?:sa(?:ys|id|ying)|t(?:ells|old|elling)|claim(?:s|ed|ing)|stat(?:es|ed)|mention(?:s|ed)|thinks?|thought|reads|informed|lied)"
_WHAT = (r"(?> (?:it'?s|it|this|that|me|us|my|the|an?|as|is|was|has|have|had|been|i|we|he|she|they|you|customers?|cust|order|parcel|package|delivery|shipment|status|be|down|here|there|in|on|app|now|already|just|like|"
         r"undelivered|wrongly|falsely)(?![a-z]))*[ \"':(=-]+")
_TAIL = (r"(?> (?:it|this|that|by (?:me|us|mistake|(?:the )?(?:customer|receiver|consignee|user|buyer))|delivery|order|parcel|package|the|my|in|on|app|tracking|system|site|website|status|again|already|to (?:the )?(?:seller|sender|origin))"
         r"(?![a-z]))*")
_MISTAKE = r"(?:mistake|accident|error|confusion|misunderstanding)"

_NO_H = r"(?:refus(?:e|ed|al)|rejec?t(?:ed)?|cancel(?:l?ed|lation)?|cancil|cancle|return(?:ed)?|mana+|inkaa?r|rto)"
_BACK_H = r"(?:wapas|vapas|wapis)(?: (?:bhej\w*|le|kar|ho|chal\w*|ja))?"
_WHY_H = r"(?:kis ?ne|kaun|kon|kyu+n?|kyo+n?|kiu|kis ?liye|kaiku)"
_FILL_H = (r"(?> (?:mera|mere|meri|hamara|humara|ye|yeh|is|isko|ise|usko|use|order|parcel|saa?maa?n|delivery|ko|ka|ki|ke|to|toh|aapne|aap|ap|tumne|tum|logon|logo|log|ne|boy|wal[aei]|courier|bina|poo?chh?e|puchh?e|bataa?ye|batae|"
           r"bola|kaha|likha|likh|status|phir|fir|khud|hi|bhi|bhai|maine|mujhse|humse|mujhe|se|jaldi|app|me|mein|pe|par|kal|aaj|jhoo?th?|galat|galti|gh?alti|apne aap|hai|h|call|kiye|kiya|diya|humne|aake|aakar)(?![a-z]))*")
_DID_H = (r"(?> (?:kar|kr|kiya|kia|kara|karaya|karwaya|diya|dia|diye|di|hua|hui|ho|ga?ya|ga?yi|raha|rahe|rahi|rha|rhe|hain|hai|he|h|tha|thi|likha|likhe|likh|dikha|dikhara|bola|bataya|daala|dala|mark|status|order|parcel|mera|ko|"
          r"rakha|rakhe|aapne|aap|tumne|usne|unhone|logo|ne|bhai|sir|na|ji|khud)(?![a-z]))*")
_NO_WISH_H = r"(?! (?:nah?i?n?|nhi|mat|kar ?(?:o|do|dena|dijiye|dijie)|kr ?(?:do|dena)|krdo|karn[aei]|karw\w*|karun?|karein|kare|kariye|kijiye)(?![a-z]))"
_SHOWS_H = (r"(?:dikh(?:a|aa)?(?: ?(?:raha|rahe|rahi|rha|rhe|ra|diya|deta))?|dikh(?:ata|aata|aya|e)|bata(?: (?:raha|rahe|rahi|rha|rhe|diya)|ta|te|ya|raha|rahe)|bol (?:raha|rahe|rahi|rha|rhe)|likh[aei]|"
            r"likh (?:diya|dia|di|rakha|raha|rahe|liya)|show (?:ho|kar)|aa (?:raha|rha|ga?ya|rahi)|aaya|mark (?:kiya|kia|kar (?:diya|dia|rakha)|hai|hua)|daa?l (?:diya|dia|rakha)|daa?la)(?![a-z])(?! (?:do|dena|dijiye|de)(?![a-z]))")
_BY_THEM_H = (r"(?:us ?ne|unho+ ?ne|unhonne|aap ?ne|tum ?ne|kisi ?ne|(?:(?:delivery|courier|app|company|aapke|tumhare|wo|us|uss) ){0,2}(?:boy|wal[aei]|guy|agent|driver|ladk[ae]|bande|aadmi|rider|courier|company|app|logon|logo|log) ne)")
_GALTI = r"(?:(?:gh?al?ti|galati|bhoo?l|bhul) se)"

_NO_HI = "(?:मना|कैंसि?ल|कैन्सि?ल|केंसि?ल|कैंसिल|रद्द|रिजेक्ट|रिफ\u093c?्यूज|रेफ्यूज|इनकार|इंकार|रिटर्न|आरटीओ)(?:\u093c)?(?:्ड|ेड|ड)?"
_H = r"(?![\u0900-\u0963])"
_BACK_HI = f"वापस(?: (?:भेज|ले|कर|हो|चला|जा){_H})?"
_WHY_HI = "(?:किस ?ने|कौन|क्यों|क्यूँ|क्यूं|क्यो|क्यु|किसलिए)"
_FILL_HI = (r"(?> (?:मेरा|मेरे|मेरी|हमारा|यह|ये|इसे|इसको|उसे|उसको|ऑर्डर|आर्डर|पार्सल|सामान|डिलीवरी|को|का|की|के|तो|आपने|आप|तुमने|लोगों|लोग|ने|बॉय|वाले|वाला|कूरियर|कुरियर|बिना|पूछे|बताए|बोला|कहा|लिखा|लिख|कि|फिर|खुद|ख़ुद|ही|भी|भाई|"
            f"मैंने|हमने|मुझसे|मुझे|स्टेटस|से|जल्दी|झूठ|गलत|ग़लत|गलती|ग़लती|अपने आप|है|कॉल|किए|किया|दिया|में|पर|कल|आज){_H})*")
_DID_HI = (r"(?> (?:कर|किया|की|कराया|करवाया|दिया|दी|हुआ|हुई|हो|गया|गई|गयी|रहा|रहे|रही|हैं|है|था|थी|लिखा|लिख|दिखा|बोला|बताया|डाला|मार्क|स्टेटस|ऑर्डर|पार्सल|मेरा|को|रखा|आपने|आप|उसने|उन्होंने|लोगों|ने|भाई|सर|जी|खुद)" + _H + ")*")
_NO_WISH_HI = "(?! (?:नहीं|नही|मत|करो|करना|कर दो|कर दीजिए|कर दीजिये|कर देना|कीजिए|करिए|करें|करवा|करने|करूँ|करूं)" + _H + ")"
_SHOWS_HI = ("(?:दिख(?:ा|ाया|ाता|ता|े)?(?: (?:रहा|रहे|रही|दिया|देता))?|बता (?:रहा|रहे|रही|दिया)|बताया|बताता|बोल (?:रहा|रहे|रही)|लिख[ाेी]|लिख (?:दिया|दी|रखा|रहा|रहे)|शो (?:हो|कर)|आ (?:रहा|गया|रही)|आया|"
             "मार्क (?:किया|कर दिया|कर रखा|है|हुआ)|डाल (?:दिया|रखा)|डाला)" + _H + "(?! (?:दो|देना|दीजिए)" + _H + ")")
_BY_THEM_HI = ("(?:उस ?ने|उन्होंने|उन्होने|आप ?ने|तुम ?ने|किसी ?ने|(?:(?:डिल[ीि]वरी|कूरियर|कुरियर|ऐप|कंपनी|आपके|उस) ){0,2}(?:बॉय|वाले|वाला|लड़के|एजेंट|ड्राइवर|आदमी|कूरियर|कुरियर|कंपनी|ऐप|लोगों) ने)")

_NO_TL = r"(?:refus(?:ed|e)|rejec?t(?:ed)?|cancel(?:l?ed)?|return(?:ed)?|rto)"
_AH = r"(?: ?(?:nnu|n nu|nu|innu|ah|aa)(?![a-z]))?"
_WHY_TL = r"(?:yaa?ru?|yen|yaen|edh?ukk?u|ethukk?u|yedhukk?u|edhukaaga)"
_FILL_TL = (r"(?> (?:en+oda|en|indha|intha|andha|order|parcel|delivery|ah|a|neengale|neenga|ninga|nee|adhai|adha|idhai|idha|adhu|idhu|unga|courier|boy|kekk?aama|kelkaama|sollaama|sollama|ippadi|dhaane|dhaan|thaan|than|poi|poiyaa|"
            r"thappaa|thappa|thappu|call|pann?aama|phone|avanga|avare|avan|avar|naan|summa)(?![a-z]))*")
_PAST_TL = (r"(?:pan+(?:itt?\w*|aa?nga|i+nga|ee+nga|ineenga|inaa?nga|inadhu|adhu|adhu+|athu|inaaru?|aaru?|irukk?\w*|ineergal|raanga|reenga|ringa)|a+chu|aa?(?:gi|yi|i)?du?chu|aa?yiru?chu|aagiruchu|po+t+(?:ing\w*|ee?ng\w*|aa?ng\w*|ut\w*|u ?iru\w*|iru\w*|aa?ru?|u)|"
            r"e(?:zh|l)udh?i\w*|kaa?tudh?u\w*|kaa?t+udh?u\w*|kaa?m+i\w*|varudh?u|vandh?\w*|iruk(?:k?u|k?udhu)\w*|sol+i(?:t|r)\w*|solr\w*|son+(?:aa|ee|i)\w*|mark pan+i\w*)(?![a-z])")
_BY_THEM_TL = r"(?:avar[ue]?|avanga(?:le)?|avan(?:e)?|neenga(?:le|lae|lum)?|ninga|delivery (?:boy|kaararu?|karar|guy|person|aal)|courier(?: (?:boy|kaararu?|karar|aal))?|yaaro)"
_NO_WISH_TL = r"(?! ?pan+(?:u|un+ga|idu\w*|iru\w*|a ?num|a ?vendum|a ?mudi\w*|a ?sol\w*|ala+ma?|ara?dhu)(?![a-z]))"

_NO_TA = "(?<![\u0B80-\u0BFF])(?:ரெஃப்யூஸ்|ரெப்யூஸ்|ரிஃப்யூஸ்|ரிஜெக்ட்|கேன்சல்|கான்சல்|ரிட்டர்ன்|ரத்து)(?:ட்|டு|ட)?"
_T = r"(?![\u0B80-\u0BFF])"
_AH_TA = "(?:(?:ன்னு|னு|ஆ| என்று| என)" + _T + ")?"
_WHY_TA = "(?:யாரு|யார்|ஏன்|எதுக்கு|எதற்கு|எதுக்காக)" + _T
_FILL_TA = "(?> (?:என்னோட|என்|இந்த|அந்த|ஆர்டரை|ஆர்டர|ஆர்டர்|பார்சலை|பார்சல|பார்சல்|நீங்களே|நீங்க|அதை|அத|இதை|இத|அது|இது|கேக்காம|கேட்காம|சொல்லாம|அவரே|அவர்|அவங்க|தான்|பொய்யா|தப்பா|தப்பு|கால்|பண்ணாம|போன்)" + _T + ")*"
_PAST_TA = ("(?:பண்ணிட்ட|பண்ணுன|பண்ணின|பண்ணா|பண்ணீ|பண்ணது|பண்ணிருக்|பண்ணி இருக்|பண்றீ|பண்றா|செய்த|செஞ்ச|ஆச்சு|ஆயிடுச்சு|ஆகிடுச்சு|ஆயிருச்சு|ஆனது|ஆகியிருக்|போட்ட|போட்டி|போட்டு|போட்டா|போட்டீ|எழுதி|காட்டுது|காட்டுகிறது|காமிக்குது|"
            r"வருது|வந்து|வந்திரு|இருக்கு|சொல்லிட்ட|சொல்றா|சொல்றீ|சொல்லுது|சொன்ன|மார்க் பண்ணி)[\u0B80-\u0BFF]*")
_BY_THEM_TA = "(?:அவரு|அவர்|அவங்களே|அவங்க|அவன்|நீங்களே|நீங்க|டெலிவரி (?:பாய்|பையன்|ஆள்|காரர்)|கூரியர்(?: (?:பாய்|காரர்|ஆள்))?|யாரோ)" + _T
_NO_WISH_TA = "(?! ?(?:பண்ணுங்க|பண்ணிடுங்க|பண்ணிருங்க|பண்ணனும்|பண்ண ?வேண்டும்|பண்ண முடி|பண்ணு" + _T + "|செய்யுங்க|செய்யவும்))"

# They ask about it, or tell what the app or the courier says. We answer with what we know.
TOLD = rx(
    rf"{_WHO}{_HAS} {_MARKS}{_WHAT}{_REFUSE}(?![a-z]){_TAIL}|{_WHO}{_HAS} {_SAYS}{_WHAT}{_DONE}{_TAIL}|"
    rf"(?:(?:order|delivery|the|your|my|current|parcel) ){{0,3}}(?:status|tracking|reason|remarks?|comments?)(?> (?:is|was|now|still|as|of|my|the|order|parcel|says|has|have|been|changed|change|became|to|it|shows|customer)(?![a-z]))*[ :=\"'(-]+{_REFUSE}(?![a-z]){_TAIL}|"
    rf"(?:who|which (?:person|guy|boy|one|idiot|fool))(?> (?:has|have|had|all|the hell|on earth|is|was|are|asked|told|gave|permission|allowed|you|to|it|that|ever|even|actually|exactly|else|the one who)(?![a-z]))* {_REFUSE}(?![a-z]){_TAIL}|"
    rf"(?:why|how come|for what|what for|on what basis|for what reason|what(?:'s| is| was) the reason(?: (?:for|of|behind|that))?)(?> (?:is|was|are|were|has|have|had|did|does|do|it'?s|it|this|that|my|the|your|an?|order|parcel|delivery|package|shipment|"
    rf"item|you|u|they|he|she|people|guys|been|being|be|get|gets|got|getting|marked|marking|mark|shown|showing|shows?|says?|saying|said|as|still|courier|boy|guy|man|agent|driver|rider|company|reported|status|app|tracking|again|already|automatically|"
    rf"suddenly|directly|just|without (?:asking|telling|informing|calling)(?: me| us)?|to|or|and|told|tell|me)(?![a-z]))* {_REFUSE}(?![a-z]){_TAIL}|"
    rf"how (?:(?:can|could|dare) (?:you|u|they|he|she)|(?:did|was|were|is|has|have|come)(?: (?:it|this|that|my|the|you|they|he))?)(?> (?:people|guys|just|simply|even|be|have|say|mark|marked|it|this|that|is|was|as|my|the|order|parcel|delivery|get|got|been)(?![a-z]))* {_REFUSE}(?![a-z]){_TAIL}|"
    rf"when (?:was|did|were|is|has)(?> (?:it|this|that|my|the|order|parcel|delivery|package|they|you|he|she|get|got|been|i|we|ever|even)(?![a-z]))* {_REFUSE}(?![a-z]){_TAIL}|"
    rf"what (?:do|did) you mean(?> (?:by|it'?s|it|is|was|has|been|that|order|the|my|parcel|a|with|saying)(?![a-z]))*[ \"']+{_REFUSE}(?![a-z]){_TAIL}|"
    rf"(?<!it )(?<!be )(?<!please )(?<!pls )(?<!plz )(?<!i )(?<!we )(?<!have )(?<!already )(?<!ve )(?<!just )(?:marked|shown|showing|shows|written|reported|listed|entered|updated|noted){_WHAT}{_REFUSE}(?![a-z]){_TAIL}|"
    rf"{_DONE} by who(?:m|se)?|"
    rf"(?:i|we)(?: (?:was|were|am|are|got|have been|had been|just|also|now))* (?:told|informed|notified|shocked|surprised)(?> (?:that|it'?s|it|the|my|order|parcel|is|was|has|have|been|got|as|to see|to know|to hear|by|app|courier|you|them|him|boy|guy|delivery|saying)(?![a-z]))* {_DONE}{_TAIL}|"
    rf"(?:(?:i|we) )?(?:(?:got|received|had|have|saw|see|there (?:is|was)|there's)(?> (?:an?|the|one|your|this|that|some|on|in|my|app|phone|whatsapp)(?![a-z]))* )?(?:message|msg|sms|mail|email|notification|call|update|alert)"
    rf"(?> (?:that|saying|says|said|it'?s|it|the|my|your|order|parcel|is|was|has|have|been|got|as|of|about|from|you|dellivery|courier|them|stating|telling|like|yesterday|today)(?![a-z]))* {_DONE}{_TAIL}|"
    rf"(?:i|we)(?: (?:can|could|just|now|also|still))* (?:see|saw|found(?: out)?|noticed|heard|learnt|learned|came to know|read)(?> (?:that|it'?s|it|the|my|order|parcel|is|was|has|have|been|got|as|in|on|app|status|tracking|website|site|from|shown|showing|marked|says|saying|"
    rf"written|here|there|delivery|by|you)(?![a-z]))* {_DONE}{_TAIL}|"
    # Hinglish
    rf"{_WHY_H}{_FILL_H} (?:{_NO_H}|{_BACK_H})(?![a-z]){_NO_WISH_H}{_DID_H}|(?:{_NO_H}|{_BACK_H})(?> (?:order|parcel|delivery|ko|toh|to|hi|status|mera|ka|kar|likha|hua|kiya|hai|diya|gaya|ho)(?![a-z]))* {_WHY_H}(?! (?:nah?i?n?|na|nhi)(?![a-z])){_DID_H}|"
    rf"(?:{_NO_H}|{_BACK_H})(?: (?:order|parcel|ko|toh|to|hi))* kaise(?= (?:ho ga?y|hu[ai]|kiya|kar di|kr di|likh)){_DID_H}|kaise{_FILL_H} (?:{_NO_H}|{_BACK_H}) (?:ho ga?y[ai]|hu[ai]|kiya|k[a]?r di(?:y?a)?)(?![a-z]){_DID_H}|"
    rf"(?<!maine )(?<!mene )(?<!humne )(?<!main ne )(?<!hum ne ){_NO_H}(?> (?:karke|kar ke|hi|toh|to|status|ka|aisa|order|parcel|mein|me|mai|mark|hua|ho|gaya|kar|hai|bhi|customer|ne|app|delivery|phir|fir|se|aaj|kal|abhi|message|msg|sms)(?![a-z]))* {_SHOWS_H}{_DID_H}|"
    rf"{_BY_THEM_H}{_FILL_H} {_NO_H}(?![a-z]){_NO_WISH_H}{_DID_H}|"
    rf"(?:maine|mene|main ne|mai ne|humne|hum ne)(?: (?:toh|to|bhi|khud|yeh?|isko|order|parcel|ko|bhai))* (?:kab|kahan?|kidhar|kis ?ko|kis ?se)(?: (?:bola|kaha|yeh?|order|isko|ko))* {_MANA}(?![a-z]){_DID_H}|"
    rf"(?:message|msg|sms|notification|mail|phone|call)(?: (?:aa?ya|mila|aa ?ga?ya|aa (?:raha|rha)|hai|tha|ki|ke|likha|mera|order|parcel|app|pe|se|ka|yeh?|mujhe))* {_NO_H}(?![a-z]){_NO_WISH_H}(?: (?:ho ga?y[ai]|hua|hai|h|kar diya))*|"
    # Tamil in Latin letters
    rf"{_NO_TL}(?: ?(?:ah|aa))? ?(?:a+chu|aa?(?:gi|yi)?du?chu|aa?yiru?chu) ?(?:nnu|n nu|nu) (?:oru )?(?:message|msg|sms|mail|call|phone)(?: (?:van|varu)\w*)?|"
    rf"{_WHY_TL}{_FILL_TL} {_NO_TL}(?![a-z]){_AH}{_NO_WISH_TL}(?> {_PAST_TL})*|{_NO_TL}(?![a-z]){_AH}(?: (?:order|parcel|status))* {_WHY_TL}(?![a-z]){_NO_WISH_TL}(?> {_PAST_TL})*|"
    rf"{_NO_TL} ?(?:nnu|n nu|nu|innu|nru|endru)(?> (?:yen|status|dhaan|than|app|la|ye|app ?la|neenga|avaru?|avanga)(?![a-z]))* {_PAST_TL}(?> {_PAST_TL})*|"
    rf"{_BY_THEM_TL}{_FILL_TL} {_NO_TL}(?![a-z]){_AH} {_PAST_TL}(?> {_PAST_TL})*|"
    rf"(?:(?:naa?n|naanga) )?(?:epp?o|epp?a|eppadh?u|yeppo)(?: (?:naa?n|naanga|adha|adhai|idha))* (?:{_NO_TL}(?![a-z]){_AH} (?:pan+(?:en|inen|om|inom)|son+(?:en|om))|v[ae]n(?:d|n)?a+m? ?(?:nnu|nu|n nu)? ?son+(?:en|om))",
    # Hindi
    f"{_WHY_HI}{_FILL_HI} (?:{_NO_HI}|{_BACK_HI}){_H}{_NO_WISH_HI}{_DID_HI}|(?:{_NO_HI}|{_BACK_HI}){_H}(?> (?:ऑर्डर|आर्डर|पार्सल|डिलीवरी|को|तो|ही|स्टेटस|मेरा|का|कर|लिखा|हुआ|किया|है|दिया|गया|हो){_H})* {_WHY_HI}(?! (?:नहीं|नही|न|ना){_H}){_DID_HI}|"
    f"(?:{_NO_HI}|{_BACK_HI}){_H}(?: (?:ऑर्डर|पार्सल|को|तो|ही))* कैसे(?= (?:हो ग|हुआ|हुई|किया|कर दि|लिख)){_DID_HI}|कैसे{_FILL_HI} (?:{_NO_HI}|{_BACK_HI}) (?:हो ग[यई]ा?|हुआ|हुई|किया|कर दिया){_H}{_DID_HI}|"
    f"(?<!मैंने )(?<!मैने )(?<!हमने ){_NO_HI}{_H}(?> (?:करके|ही|तो|स्टेटस|का|ऐसा|ऑर्डर|आर्डर|पार्सल|में|मार्क|हुआ|हो|गया|कर|है|भी|कस्टमर|ने|ऐप|डिलीवरी|फिर|से|आज|कल|अभी|मैसेज){_H})* {_SHOWS_HI}{_DID_HI}|"
    f"{_BY_THEM_HI}{_FILL_HI} {_NO_HI}{_H}{_NO_WISH_HI}{_DID_HI}|"
    f"(?:मैंने|मैने|हमने)(?: (?:तो|भी|खुद|यह|ये|इसको|ऑर्डर|पार्सल|को|भाई))* (?:कब|कहाँ|कहां|किसको|किससे)(?: (?:बोला|कहा|यह|ये|ऑर्डर|इसको|को))* {_NO_HI}{_H}{_DID_HI}|"
    f"(?:मैसेज|मेसेज|एसएमएस|फोन|फ़ोन|कॉल)(?: (?:आया|मिला|है|था|कि|मेरा|ऑर्डर|आर्डर|पार्सल|में|मुझे))* {_NO_HI}{_H}{_NO_WISH_HI}(?: (?:हो गया|हुआ|है|कर दिया))*|"
    # Tamil
    f"{_NO_TA} ?(?:ஆச்சு|ஆயிடுச்சு|ஆகிடுச்சு|ஆயிருச்சு)(?:ன்னு|னு) (?:ஒரு )?(?:மெசேஜ்|எஸ்எம்எஸ்|கால்)(?: வ[\u0B80-\u0BFF]*)?|"
    f"{_WHY_TA}{_FILL_TA} {_NO_TA}{_AH_TA}{_T}{_NO_WISH_TA}(?> {_PAST_TA})*|{_NO_TA}{_AH_TA}{_T}(?: (?:ஆர்டர்|பார்சல்|ஸ்டேட்டஸ்))* {_WHY_TA}{_NO_WISH_TA}(?> {_PAST_TA})*|"
    f"{_NO_TA}(?:ன்னு|னு| என்று| என){_T}(?: (?:ஏன்|ஸ்டேட்டஸ்|தான்|ஆப்ல|நீங்க|அவர்|அவங்க){_T})* {_PAST_TA}(?> {_PAST_TA})*|{_BY_THEM_TA}{_FILL_TA} {_NO_TA}{_AH_TA}{_T} {_PAST_TA}(?> {_PAST_TA})*|"
    f"(?:(?:நான்|நாங்க) )?எப்(?:போது|போ|ப){_T}(?: (?:நான்|நாங்க|அதை|இதை))* (?:{_NO_TA}{_AH_TA} (?:பண்ணேன்|பண்ணினேன்|பண்ணோம்|செய்தேன்|சொன்னேன்|சொன்னோம்)|வே(?:ண்டா|ணா)ம்(?:ன்னு|னு| ?என்று| ?என)? ?சொன்ன(?:ேன்|ோம்))")
# It happened by mistake or by itself, or it was the courier who refused to come up.
NOT_MEANT = rx(
    rf"(?:(?:my|the|this) )?(?:(?:order|parcel|delivery|package|it) )?(?:(?:has|have|had|is|was|got|gets?|been|already|just|also) )*{_DONE} (?:automatically|on its own|by itself|without (?:my|any|asking|telling|informing|calling)(?: (?:me|us|knowledge|consent|permission|reason|asking|call|\w+ing))?)|"
    rf"{_DONE}(?> (?:it|this|that|the|my|order|parcel|delivery|package|was|got|already|just|only)(?![a-z]))* (?:by|in|due to|out of|because of)(?: an?| some| my)? {_MISTAKE}|"
    rf"(?:mistakenly|accidentally|wrongly|falsely|unknowingly|unintentionally|incorrectly|(?:by|in) {_MISTAKE})(?> (?:i|we|it|my|the|order|parcel|was|got|has|have|been|just|he|she|they)(?![a-z]))* (?:{_DONE}|(?<=got )cancel)(?: (?:it|this|that|the \w+|my \w+))?|"
    rf"(?:he|she|they|you|(?:(?:the|your|that|this|delivery|courier) ){{0,3}}(?:courier|boy|guy|man|person|driver|rider|agent|fellow|partner)(?: (?:boy|guy|man|person|agent|partner))?)(?: (?:has|had|have|just|simply|also|again|even|always|directly))* "
    r"(?:refus(?:ed|es|ing) to (?!(?:take|accept|receive|collect) (?:it|this|that|the (?:parcel|order|package|delivery)|my (?:parcel|order|package))(?![a-z]))\w+(?> (?:it|me|us|up|here|there|upstairs|inside|in|to|the \w+|my \w+)(?![a-z]))*|"
    r"refused(?= ?(?:[.,;!?]|$|(?:because|bcoz|coz|cuz|as|since|and|but|saying)(?![a-z]))))|"
    rf"{_GALTI}(?: (?:mer[aei]|order|parcel|ko|maine|mene|humne|kisi ne|usne|unhone|button|hi))* {_NO_H} (?:ho|hu[ai]|kiya|kia|k[a]?r (?:diya|dia|di)|likh\w*|bol (?:diya|dia)|dab\w*|mark\w*)(?![a-z]){_DID_H}|"
    rf"{_NO_H}(?: (?:order|ko|toh|to|hi|maine|mene|usne))* {_GALTI}(?: (?:ho|hu[ai]|kiya|kia|k[a]?r (?:diya|dia)|dab\w*)(?![a-z]))?{_DID_H}|"
    rf"(?:thappaa?|theri(?:y|i)?a+ma+l?|by mistake)(?: (?:order|parcel|ah|a|naan|en))* {_NO_TL}(?: ?ah)? (?:pan+it\w*|pan+i\w*en|pan+en|a+chu|aa?(?:gi|yi)?du?chu)",
    f"(?:ग\u093c?लती|भूल) से(?: (?:मेर[ाेी]|ऑर्डर|आर्डर|पार्सल|को|मैंने|हमने|किसी ने|उसने|उन्होंने))* {_NO_HI}{_H} (?:हो|हुआ|हुई|किया|कर दिया|लिख|बोल|मार्क|दब)\\S*{_DID_HI}|{_NO_HI}{_H}(?: (?:ऑर्डर|को|तो|ही|मैंने|उसने))* (?:ग\u093c?लती|भूल) से(?: (?:हो|हुआ|किया|कर दिया)\\S*)?{_DID_HI}|"
    f"(?:தப்பா|தவறுதலா|தவறா|தெரியாம){_T}(?: (?:ஆர்டர்|பார்சல்|நான்|என்))* {_NO_TA}{_T} (?:பண்ணிட்டேன்|பண்ணிட்டோம்|பண்ணேன்|ஆயிடுச்சு|ஆகிடுச்சு|ஆச்சு)")

# "Parcel chahiye mujhe": they want it, but do not say when.
WANTS_IT = rx(r"(?<!not )(?<!n't )(?<!no )(?<!never )(?:(?:i|we)(?:'m|'re| am| are)|still|very|yes) (?:still |very |really |much )*interested(?! in (?:online|pay|upi|prepaid|a |an |any))|"
              r"(?:i|we) (?:still |do |really |just |also |would |will )*(?:want|need|take) (?:it|this|that|(?:the|my|this|that) (?:order|parcel|package|delivery|item|product))(?! (?:back|gone|to go|removed|cheaper))|"
               r"(?:parcel|order|saa?maa?n|product) (?:to |toh |abhi |mujhe )?(?:chahiye|venum|vendum)|mujhe (?:to |toh |ye |yeh |wo )?chahiye|"
               r"(?:enak+u|ennaku) (?:kandippa |adhu |athu |parcel |order )?(?:venum|vendum)",
               r"(?:पार्सल|ऑर्डर|सामान) (?:तो |अभी |मुझे )?चाहिए|मुझे (?:तो |यह |ये )?चाहिए|(?:பார்சல்|ஆர்டர்|பொருள்|எனக்கு)\S* (?:கண்டிப்பா |இன்னும் |அது |பார்சல் |ஆர்டர் )?(?:வேணும்|வேண்டும்|வேணுங்க)")

# "My order got cancelled" may be their own doing. With "please deliver it tomorrow" in the same message it is not.
IT_GOT_CANCELLED = rx(
    rf"(?:(?:my|the|this) )?(?:order|parcel|delivery|package|it)(?:'s)? (?:(?:has|have|had|is|was|got|gets?|been|already|just|also|now|shown|showing|marked|as) )*{_DONE}(?: (?:by (?:you|them|the courier|the company|mistake)|already|now|yesterday|today))?|got {_DONE}|"
    rf"(?:(?:mer[aei]|yeh?|order|parcel|delivery|to|toh) )*{_NO_H} (?:ho ga?y[ai]|hua|ho chuka)(?: (?:hai|h|tha))?|(?:(?:en|en+oda|order|parcel) )*{_NO_TL}(?: ?(?:ah|aa))? (?:a+chu|aa?(?:gi|yi)?du?chu|aa?yiru?chu)",
    f"(?:(?:मेर[ाेी]|यह|ये|ऑर्डर|आर्डर|पार्सल|डिलीवरी|तो) )*{_NO_HI}{_H} (?:हो ग[यई]\\S*|हुआ|हो चुका)(?: (?:है|था))?|(?:(?:என்|என்னோட|ஆர்டர்|பார்சல்) )*{_NO_TA}(?:ஆ)? ?(?:ஆச்சு|ஆயிடுச்சு|ஆகிடுச்சு|ஆயிருச்சு)")
# "Why have you not cancelled it yet?" is about something that they still want to be done.
STILL_NOT = rx(
    r"(?<!i )(?<!we )(?:why|still|yet)(?: (?:have|has|had|is|are|did|do|was|were|you|they|it|my|the|order|parcel|still|yet))* ?(?:not|n'?t)(?: (?:you|they|it|been|yet|still|my|the|order|parcel))* (?:cancel\w*|return\w*)(?: (?:it|my \w+|the \w+|yet))*|"
    r"(?:(?:you|they|it) )?(?:have|has|is|did|was) ?(?:not|n'?t)(?: (?:been|yet))* (?:cancel\w*|return\w*)(?: (?:it|my \w+|the \w+))? (?:yet|till now|so far|still)|"
    r"(?:abhi ?tak|ab tak|aap ?ne|tum ?ne|kyu+n?|kyo+n?)(?: (?:mer[aei]|order|parcel|ko|isko|ise|abhi ?tak|ab tak|aap ?ne|kyu+n?|kyo+n?))* (?:cancel|return)(?: kyu+n?)? (?:nah?i?n?|nhi) (?:kiya|kia|hua|kar (?:rahe|rhe)|karte|karoge)(?: (?:hai|h|ho|aap ?ne|abhi ?tak|ab tak|kyu+n?))*|"
    r"(?<!maine )(?<!mene )(?<!humne )(?:cancel|return)(?: kyu+n?)? (?:nah?i?n?|nhi) (?:kiya|kia|hua)(?: hai| h)? (?:aap ?ne|abhi ?tak|ab tak|tum ?ne|kyu+n?)(?: (?:abhi ?tak|ab tak))?|in+um (?:order |parcel )?(?:cancel|return) (?:pan+ala|aagala|seiyala)\w*|yen (?:in+um )?(?:cancel|return) (?:pan+ala|aagala)\w*",
    f"(?:अभी तक|अब तक|आपने|तुमने|क्यों|क्यूँ|क्यूं)(?: (?:मेरा|ऑर्डर|आर्डर|पार्सल|को|इसे|आपने|अभी तक|क्यों))* {_NO_HI}{_H} (?:क्यों )?नहीं (?:किया|हुआ|कर रहे|करते)(?: (?:है|हो|अभी तक|आपने|क्यों))*|"
    "இன்னும் (?:ஆர்டர் |பார்சல் )?(?:கேன்சல்|ரிட்டர்ன்|ரத்து) ?(?:பண்ணல|பண்ணலை|ஆகல|ஆகலை|செய்யல)[\u0B80-\u0BFF]*|ஏன் (?:இன்னும் )?(?:கேன்சல்|ரிட்டர்ன்) (?:பண்ணல|பண்ணலை|ஆகல)[\u0B80-\u0BFF]*")
AGAIN_PLEASE = rx(r"(?:deliver|send|bring|dispatch|ship|attempt|try)(?: (?:it|this|the \w+|my \w+))? (?:again|once more|now|soon|asap|fast)|re-?(?:deliver|send|attempt)\w*|(?:phir|fir) se (?:bhej\w*|la\w*|deliver)|do?ubara (?:bhej\w*|la\w*|deliver)|"
                  r"bhej ?(?:do|dijiye|dena|o)|de ja[ao]\w*|le ?a+o|deliver kar ?(?:do|dena|dijiye|o)|marupadiyum (?:anup\w*|kondu\w*)", "(?:फिर से|दोबारा) (?:भेज|ला|डिलीवर)|भेज (?:दो|दीजिए|दीजिये|देना)|भेजो|भेजिए|डिलीवर कर (?:दो|दीजिए)|மறுபடி(?:யும்)? (?:அனுப்பு|கொண்டு)|அனுப்புங்க")

DENIED, ASKED = "denied", "asked"


def without_a_refusal_not_theirs(text: str) -> tuple[str, str]:
    """The message without "I never refused it" and "it says refused", and which of the two it was."""
    if STILL_NOT.search(text):
        return STILL_NOT.sub(" cancel ", text), ""
    left = NOT_MEANT.sub(" ", _I_NEVER.sub(" ", text))
    without = TOLD.sub(" ", left)
    said = ASKED if without != left else DENIED if left != text else ""
    if not said and IT_GOT_CANCELLED.search(text):
        others = IT_GOT_CANCELLED.sub(" ", text)
        if (WANTS_IT.search(others) or AGAIN_PLEASE.search(others) or find_day(others) or find_slot(others)):
            return others, DENIED
    return without, said
