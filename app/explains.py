"""
Why nobody opened, and what somebody else did: "my phone was off", "guard ne andar nahi aane diya", "papa ne wapas bhej diya".

None of that is a wish, and a brother's no is not the customer's. `without_explanation()` takes it out of the message, so that
what they do want can be read. `DENIES` is "nobody called me": they say that what the courier reported is not right.
`COMPLAINS` is "he shouted at my mother", and `DAMAGED` "the box was open": a person has to look at those.
"""
import re

from .waited import THAT_DAY, how_often, without_the_wait
from .when import plainly
from .words import normalise, rx

_T = r"[\u0B80-\u0BFF]*"
_HERE = r"(?:at|in|on|out|away|outside|abroad|busy|asleep|sleeping|sick|ill|unwell|stuck|with|off|home|there|inside|upstairs|not (?:at |in )?(?:home|there|around|available|in)|travell?ing|driving|\w+ing)"
_WHO = (r"(?:i|we|he|she|they|nobody|no one|everyone|everybody|(?:all|none|some) of us|(?:my|our|the) (?:wife|husband|mother|father|mom|dad|brother|sister|son|daughter|family|parents|roommate|flatmate|maid|guard|phone|mobile|bell|door|gate))")
_UNTIL_A_WISH = (r"[^.,;:!?\n]*?(?=[.,;:!?\n]|$|(?<![a-z])(?<!to )(?:so|but|and|then|please|pls|plz|kindly|can|could|come|deliver|send|bring|drop|try|today|tonight|tomorrow|day after|"
                 r"(?:mon|tues|wednes|thurs|fri|satur|sun)day)(?![a-z]))")
_CLAUSE = r"(?:^|(?<=[.,;:!?।\n]))"  # from its start only: a long message must not keep the server busy
# Where they were, or are now: "I was at my shop, come tomorrow evening" is neither a new address nor a wish.
EXPLAINS = re.compile(
    rf"(?<![a-z'])(?:(?:(?:{_WHO} )?(?:was|were|wasn'?t|weren'?t)|(?:i am|i'?m|we are|we'?re|he is|she is|they are)(?: still| now| currently| just)*) {_HERE}|(?:{_WHO} )?(?:had gone|had been|had to|went)|"
    rf"(?:i|we) (?:didn'?t|did not|couldn'?t|could not) (?:hear|see|get|pick|answer|take|know|notice|open|attend|reach))(?![a-z]){_UNTIL_A_WISH}|"
    r"^\s*(?:at|in|out) [^.,;:!?\n]*?(?<![a-z])(?:today|now|at the moment|currently|(?:till|until) \w+)(?![a-z])|"
    r"(?:(?:i|we)(?:'ll| will|'m| am|'re| are)? )?(?:be )?(?<![a-z])(?:back|returning|return)(?: home| in town| only)*(?= (?:by |on |from |after )?(?:today|tomorrow|(?:mon|tues|wednes|thurs|fri|satur|sun)day))|"
    rf"{_CLAUSE}[^.,;:!?\n]*(?<![a-z])(?:mein|me|mai|main|pe|par|ghar|bahar|busy|ga?ya|ga?yi|hua|hui|raha|rahi|nah?i?n?|andar|taa?la|lock|band|kharab|meeting|shaa?di|duty)(?: (?:hi|bhi|toh?))? (?:tha|thi|hu|hun|hoon|hoo)(?![a-z])(?: (?:bhai|yaar|ji|sir|abhi|toh?|isliye|na|hum log|hum|us (?:time|waqt)|tab))*|"
    rf"{_CLAUSE}[^.,;:!?\n]*(?<![a-z])(?:ga?ye|hue|rahe|log|nah?i?n?) the(?![a-z])(?: (?:bhai|yaar|ji|sir|toh?|isliye|hum log|hum|sab|us (?:time|waqt)|tab))*|"
    rf"{_CLAUSE}[^.,;:!?\n]*(?<![a-z])(?:p[oa]+y?i?y?irun(?:dh?|th)\w*|irun(?:dh?|th)(?:en|om|aanga)|iruk+(?:e|a?r?e)n|iruk+om|yaarum illa\w*)(?![a-z])(?: (?:appo|apo|adhanala|athanala|sir|anna))*|"
    rf"{_CLAUSE}[^.,;:!?।\n]*(?:में|पर|घर|बाहर|व्यस्त|बिज़ी|गया|गई|गयी|गए|गये|हुआ|हुई|हुए|रहा|रही|रहे|नहीं|ताला|बंद|मीटिंग|शादी) (?:था|थी|थे|हूँ|हूं)(?![\u0900-\u0963])(?: (?:भाई|जी|अभी|तो|इसलिए|ना|न|हम|उस (?:समय|वक़्त|वक्त)|तब))*|"
    rf"{_CLAUSE}[^.,;:!?\n]*(?:இருந்தேன்|இருந்தோம்|இருந்தாங்க|போயிருந்தேன்|போயிருந்தோம்|போயிட்டேன்|இருக்கேன்|இருக்கோம்|இருக்கிறேன்|யாரும் இல்ல{_T})(?: (?:அப்போ|அப்ப|அதனால|அதனால்|சார்))*")
NOT_ABOUT_THEM = rx(r"pais[ae]|rup\w+|money|cash|pa(?:y|id)\w*|kat ga?y\w*|order\w*|mang\w*|dabb?a|box|packet|parcel|address|number|pata", "पैस|रुप|कट गय|ऑर्डर|आर्डर|मंग|मँग|डिब्ब|पैकेट|पार्सल|पता|பணம்|காசு|ஆர்டர்|பார்சல்")

# -- somebody else said no ---------------------------------------------------------

_FAMILY = (r"(?:father|mother|wife|husband|brother|sister|son|daughter|mom|mum|dad|papa|mummy|bhai|maid|guard|security(?: guard)?|watch ?m[ae]n|gate ?keeper|roommate|flatmate|room ?mate|neighbou?r|cousin|friend|colleague|"
           r"uncle|aunt(?:y|ie)?|grand(?:father|mother|pa|ma)|(?:mother|father|brother|sister) in law|in laws|parents|kid|child|servant|cook|driver|someone|somebody|family|he|she|they)")
_HIM = r"(?:him|her|it|them|the \w+(?: (?:boy|guy|man|person))?|your \w+(?: (?:boy|guy|man|person))?)"
_BY_MISTAKE = (r"(?:,? (?:by mistake|mistakenly|accidentally|wrongly|without (?:asking|telling|informing|knowing)(?: (?:me|us))?|(?:(?:because|as|since|coz|cause|bcoz|bcz|cuz) )?(?:he|she|they) (?:did ?n'?t|did not|was not|were not|was ?n'?t|had no) "
               r"(?:know|aware|idea|sure)(?: (?:about|of|that|what|i|it|this|the|my|we|had|ordered|parcel|order|was|for|me))*))*")
_KIN = (r"(?:(?:mer[aei]|ham[a]+r[aei]|apn[aei]) )?(?:guard|security|watch ?m[ae]n|ch[ao]u?kida+r|padosi\w*|padosan|bhai\w*|bhabhi|pa+pa|mumm?[yi]|ma+|mom|dad|pati|husband|biwi|bivi|wife|bet[aei]|be+he?n|didi|dost|friend|"
        r"room ?mate|flatmate|naukar|naukrani|maid|kaam ?wali|bai|kisi|ghar ?wa+lo?n?|gharwa+le|family|unho+n?e?|us|uncle|aunty|nani|dadi|dada|nana|chacha|mama|saas|sasur|colleague|parents|bacch?[eo]n?|bach?ch?[eo]n?)"
        r"(?: (?:ji|log|logo|logon|wa+le|wa+lo|wa+lon|bhai|guard|uncle|aur|bai))?")
_KIN_HI = (r"(?:(?:मेर[ाेी]|हमार[ाेी]|अपन[ाेी]) )?(?:गार्ड|सिक्योरिटी|सिक्यूरिटी|वॉचमैन|वाचमैन|चौकीदार|पड़ोसि?यो?ं?|पड़ोसी|भाई|भैया|भाभी|पापा|पिताजी|मम्मी|माँ|मां|माताजी|पति|पत्नी|बीवी|वाइफ|हस्बैंड|बेट[ाेी]|बहन|दीदी|दोस्त|रूममेट|नौकर|नौकरानी|"
           r"कामवाली|बाई|किसी|घरवालों|घर वालों|परिवार|उन्हों|उस|अंकल|आंटी|नानी|दादी|दादाजी|दादा|चाचा|मामा|सास|ससुर|बच्चों|बच्चे)(?: (?:जी|वाले|वालों|लोगों|और|भाई))?")
_KIN_TA = (rf"(?:அப்பா|அம்மா|அண்ணன்|அண்ணா|தம்பி|அக்கா|தங்கச்சி|தங்கை|கணவர்|மனைவி|வைஃப்|ஹஸ்பண்ட்|பையன்|பொண்ணு|மகன்|மகள்|தாத்தா|பாட்டி|மாமா|அத்தை|சித்தப்பா|சித்தி|ரூம்மேட்|வாட்ச்மேன்|வாட்ச்மென்|செக்யூரிட்டி|காவலாளி|யாரோ|பக்கத்து வீட்டு{_T}|வீட்ல){_T}")
_KIN_TL = r"(?:appa|amma|annan?|anna|thambi|akka|thangachi|husband|wife|paiyan|ponnu|magan|magal|thatha|paati|mama|athai|chithappa|chithi|friend|roommate|watch ?m[ae]n|security|guard|yaaro|pakkathu veet\w*|veetla)"
_SO = r"(?:aur|lekin|magar|par|isliye|to|toh|please|kal|parso|aaj|mujhe|main|maine|hum)"
_AND_THEN = rf"(?: (?!{_SO}(?![a-z]))\w+)"
_AND_THEN_HI = r"(?: (?!(?:और|लेकिन|मगर|पर|इसलिए|तो|कल|परसों|आज|मुझे|मैं|मैंने|हम)(?![\u0900-\u0963]))[^\s.,;:!?।]+)"
OTHERS_NO = rx(
    rf"(?:(?:the|my|our|his|her|a) )?(?:society |building |elder |younger |old )?{_FAMILY} (?:has |have |had |just |also |must have |might have |may have |wrongly |accidentally |mistakenly |by mistake )*"
    rf"(?:refused|cancell?ed|returned|rejected|declined|denied|sent {_HIM}(?: right)? (?:away|back)|turned {_HIM} (?:away|back|down)|told {_HIM} (?:to (?:go|leave|return|take it)(?: (?:away|back|home))?|no)|said no|"
    rf"stopped {_HIM}|kept {_HIM} waiting(?: \w+)?|chased {_HIM}(?: \w+)?|(?:did ?n'?t|did not|would ?n'?t|would not|never|refused to) (?:let|allow|permit|accept|take|open|collect|receive)(?! (?:it |that |this )?(?:is|because|as)(?![a-z]))(?: {_HIM})?"
    rf"(?: (?:to )?(?:in|inside|enter|up|go up|come up|come in|go in|pass|through|the (?:gate|door)))*)(?: (?:it|the (?:parcel|order|delivery|package|courier)|the delivery (?:boy|guy|man)|at the gate|from the gate|and (?:he|they) (?:left|went|returned)(?: (?:away|back))?))*{_BY_MISTAKE}|"
    r"cash (?:\w+ ){0,3}nah?i?n? chahiye|"  # "I do not want the trouble with cash"
    rf"{_KIN}(?: ne|ne){_AND_THEN}{{0,4}}? (?:mana|manaa|wa+pa+s|va+pa+s|return|cancel|reject|refuse|lau?ta|bhaga|rok|(?:nah?i?n?|nhi) (?:liya|aane|jaane|ghusne)|(?:aane|jaane|ghusne|andar|lene) (?:nah?i?n?|nhi)){_AND_THEN}{{0,4}}?"
    r" ?(?:di?ya|di|kiya|kia|diye|liya|dia|tha|bheja)(?![a-z])(?: (?:tha|thi|hai|h|(?:use|usko|usse|unhe)(?! (?:pata|maloom))))*(?:,? (?:galti se|unhe|usko|use|usse|unko)(?: (?:pata|maloom) (?:nah?i?n?|nhi) (?:tha|thi|hai))?)?(?: (?:kyu?n?ki )?(?:unhe|usko|use|unko) (?:pata|maloom) (?:nah?i?n?|nhi) (?:tha|thi|hai))?|"
    rf"{_KIN_TL}(?: \w+){{0,4}}? (?:(?:vendam|venam|venda|vena)(?: ?n+u)? (?:sol+i\w*|son+a\w*)|thiru?p+i ?anup+i\w*|return pan+i\w*|cancel pan+i\w*|maruth\w*|ulla vida(?:la|lai|ve ?illa)\w*|vida(?:la|lai|ve ?illa)\w*|vira?t+i\w*)(?: (?:avar|ava|avan|avanga)\w*)?(?: theriy(?:ama|a(?:th|dh)u|ala)\w*)?",
    rf"{_KIN_HI} ?ने{_AND_THEN_HI}{{0,4}}? (?:मना|वापस|वापिस|रिटर्न|कैंसिल|कैंसल|रिजेक्ट|लौटा|भगा|रोक|नहीं (?:लिया|आने|जाने|घुसने)|(?:आने|जाने|घुसने|अंदर|लेने) नहीं){_AND_THEN_HI}{{0,4}}?"
    r" ?(?:दिया|दी|किया|की|लिया|था|भेजा)(?![\u0900-\u0963])(?: (?:था|थी|है|उसे|उसको|उन्हें))*(?:,? (?:उन्हें|उसे|उसको|उनको) (?:पता|मालूम) नहीं (?:था|थी|है))?(?: गलती से)?|"
    rf"{_KIN_TA}(?: [^\s.,;:!?]+){{0,4}}? (?:வே(?:ண்டா|ணா)ம்(?:னு|ன்னு| என்று)? ?(?:சொல்லி|சொன்ன){_T}|திருப்பி ?அனுப்பி{_T}|ரிட்டர்ன் (?:பண்ணி|செஞ்சி|செய்து){_T}|மறுத்து{_T}|(?:உள்ள |உள்ளே )?விட(?:ல|லை|வில்லை|வே ?இல்ல|மாட்){_T}|விரட்டி{_T})(?: (?:அவ(?:ரு|ங்களு|ளு|னு)க்கு )?தெரியா{_T})?")

# "He took it back with him": the courier did, and it is no wish for a return.
_PARCEL = r"(?:it|them|this|that|(?:the|my|this|that|our) (?:\w+ )?(?:parcel|order|package|packet|product|item|box|delivery|stuff))"
TOOK_BACK = rx(
    rf"(?<!i )(?<!we )(?<!i've )(?:(?:(?:the|your|ur|that|a) )?(?:(?:courier|delivery) (?:boy|guy|man|person|agent|partner)|he|she|they|courier|boy|guy|man|rider|driver|agent|you(?: guys| people)?) (?:(?:just|then|also|has|had|have|simply|already) )*)?"
    rf"(?:(?:took|taken|carried|brought) (?:{_PARCEL} (?:back|away|along|with (?:him|her|them|you))|back {_PARCEL})|(?:went|gone|left|walked|ran|returned)(?: (?:back|away|off))? with {_PARCEL})(?: (?:with (?:him|her|them|you)|to (?:the |your )?(?:hub|office|warehouse|branch)|"
    r"again|then|that day|without (?:calling|asking|ringing|telling|informing|waiting|even \w+|knocking)(?: (?:me|us|the bell|anyone))?))*|"
    r"(?:(?:delivery|courier) (?:boy|wa+la|guy|man) |boy |wo |woh |vo |ladka |banda |bhaiya )?(?:(?:parcel|order|packet|sa+ma+n|usko|use|ise|isko|mera \w+) )?(?:wa+p[ai]+s (?:le|leke|lekar|le ke|le kar)|(?:leke|lekar|le ke|le kar)(?: wa+p[ai]+s)?) (?:chal[ae] )?(?:ga?y[ae]|gya|ga?ye)(?: (?:tha|the|hai|wo|woh))?|"
    r"(?:(?:delivery|courier) (?:boy|wa+la|guy|man) |courier |boy |wo |woh |vo |ladka |banda )?wa+p[ai]+s (?:chal[ae]|lau?t) (?:ga?y[ae]|gya|ga?ye)(?: (?:tha|the|hai))?|"
    r"(?:(?:delivery|courier) (?:boy|wa+la|guy|man) |boy |wo |woh |vo )?(?:(?:parcel|order|packet|sa+ma+n) )?le (?:ga?y[ae]|gya|ga?ye) wa+p[ai]+s(?: (?:tha|the))?|"
    r"(?:(?:delivery|courier) (?:boy|guy|man|aal) |avar |avaru |boy )?(?:(?:parcel|order|packet|porul)\w* )?(?:thiru?p+i )?(?:eduth+u?t+u|eduthuki?t+u|eduthuk?kit+u|kondu) (?:po+i?y?it+\w+|po+n[aeu]\w*)",
    r"(?:(?:वो|वह|लड़का|बंदा|कूरियर वाला|डिलीवरी बॉय|डिलीवरी वाला) )?(?:(?:पार्सल|ऑर्डर|आर्डर|पैकेट|सामान|उसे|उसको|इसे) )?(?:(?:वापस|वापिस) (?:चल[ाे]|लौट)|(?:(?:वापस|वापिस) (?:ले|लेकर|लेके|ले कर|ले के)|(?:लेकर|लेके|ले कर|ले के)(?: (?:वापस|वापिस))?)(?: चल[ाे])?) (?:गया|गए|गये)(?: (?:था|थे|है))?|(?:(?:वो|वह) )?(?:(?:पार्सल|सामान) )?ले (?:गया|गए|गये) (?:वापस|वापिस)|"
    rf"(?:(?:பார்சல்|பார்சலை|ஆர்டர்|பொருள்|பொருளை){_T} )?(?:திருப்பி )?(?:எடுத்துட்டு|எடுத்துட்டே|எடுத்துக்கிட்டு|எடுத்துகிட்டு|கொண்டு) ?(?:போயிட்ட|போய்ட்ட|போய்விட்ட|போனா|போனார்|போயிருக்){_T}")

# -- "nobody called me" ------------------------------------------------------------------

_COURIER = (r"(?:(?:he|she|they|you(?: guys| people)?|nobody|no one|no body|noone|none of you|(?:the|your|ur|this|that) (?:courier|delivery|rider|boy|guy|man|agent|driver|person|partner|executive|fellow|people)(?: (?:boy|guy|man|person|agent|partner|executive))?|"
            r"(?:courier|delivery) (?:boy|guy|man|person|agent|partner|executive)|rider)(?: (?:from (?:your side|dellivery|there)|here|at all))?)")
_NEVER = r"(?:never|did ?n'?t|did not|has ?n'?t|has not|have ?n'?t|have not|does ?n'?t|failed to|forgot to|without)(?: (?:even|ever|actually|really|bother(?:ed)? to|try to|have|get|got|once))*"
_CAME = (r"(?:call(?:ed|ing)?|phoned?|r[iau]ng|knock(?:ed|ing)?|c[oa]m(?:e|ing)|show(?:ed|n)?(?: up)?|turn(?:ed)?(?: up)?|reach(?:ed)?|visit(?:ed)?|contact(?:ed)?|inform(?:ed)?|arrived?|wait(?:ed)?|messaged?|text(?:ed)?|tr(?:y|ied)|press(?:ed)?|buzz(?:ed)?|attempt(?:ed)?)")
_AND_WHAT = r"(?> (?:me|us|up|here|over|to|at|on|in|my|our|the|a|any|once|even|house|home|place|door|bell|doorbell|gate|flat|address|phone|number|building|society|it|till now|yet|so far|yesterday|all day|before(?: (?:coming|delivering|reaching|attempting|(?:the |my )?delivery|(?:you|he|they) came))?|that day|or \w+(?:ed|ang|ame)?|single time|time|for me|by)(?![a-z]))*"
_NOT_TO_THE_DOOR = (  # "he does not deliver to my door"
    rf"{_COURIER} (?:{_NEVER}|(?:does|do|will) not|(?:do|wo) ?n'?t|refuse[sd]? to) (?:com(?:e|ing)|deliver(?:ed|ing)?|climb|bring|reach)(?: {_PARCEL})?(?: up)? (?:to|at|till) (?:my|our|the) "
    r"(?:own )?(?:(?:front|main|second|third|fourth|fifth|top|\d+(?:st|nd|rd|th)) )?(?:door(?: ?step)?|house|flat|home|floor|apartment|place|building|gate)")
_UNTOLD = (r"(?:(?:(?:he|she|they|you|somebody|someone|(?:the |your )?(?:courier|delivery|rider|boy|guy|man)(?: (?:boy|guy|man|person))?) (?:just |also |simply )?)?(?:came|come|comes|turned up|showed up|arrived)(?: (?!not|never)\w+){0,2}? without (?:even )?(?:calling|informing|telling|(?:any |a |prior )*(?:call|notice|message|information|intimation))(?: (?:me|us|first|before))*|"
           r"(?:(?:i|we) )?(?:was ?n'?t|were ?n'?t|was not|were not|was never|were never)(?: (?:even|ever))* (?:called|informed|contacted|notified|intimated|phoned)(?: (?:about (?:it|this|the delivery)|by (?:anyone|anybody|the courier|you|him|them)|at all|yet))*|"
           r"bina (?:bata\w*|call|phone|fone|inform|poo?chh?e|puchh?e|message)(?: (?:kiye|kare|kie|kiya|kar|ke))? (?:hi )?(?:(?:aa|chal[ae]) (?:ga?y[aei]|gy[ae]|jaat[ae])|(?:chal[ae] )?(?:aaya|aaye|aye|aya))(?: (?:tha|the|thi|hai))?|"
           r"(?:sol+ama(?:l|le|laye)?|(?:call|phone) pan+ama(?:l|le)?) vandh?\w*)")  # "he came without calling"
_UNTOLD_HI = ("बिना (?:बताए|बताये|फ\u093c?ोन|कॉल|काल|पूछे|सूचना|मैसेज)(?: (?:किए|किये|के))? (?:ही )?(?:आ ग\\S+|आया|आए|आये|चले (?:आए|आये|गए|गये)|चला (?:आया|गया))(?: (?:था|थे|थी|है))?|"
              "(?:சொல்லாம|(?:கால்|போன்|ஃபோன்) பண்ணாம)(?:ல்|லே|லேயே)? வந்த[\u0B80-\u0BFF]*")
DENIES = rx(
    rf"{_NOT_TO_THE_DOOR}|{_UNTOLD}|"
    rf"(?:(?:the |our |my )?{_FAMILY} (?:said|says|told me|tells me)(?: that)? )?(?:nobody|no one|no body|noone|none of you|(?:not (?:a single|one) (?:person|call)))(?: (?:from \w+(?: (?!(?:{_CAME}|has|had|have|did|even|ever|actually|really)(?![a-z]))\w+)?|has|had|have|did|even|ever|actually|really)(?![a-z]))* {_CAME}{_AND_WHAT}|{_COURIER}(?: (?:just|also|simply|has|had))* {_NEVER} {_CAME}{_AND_WHAT}|"
    rf"(?:(?:i|we) )?(?:did ?n'?t|did not|never|have ?n'?t|have not|had ?n'?t)(?: (?:even|ever|actually))* (?:(?:get|got|gotten|receive[d]?|have|had)(?: (?:a|any|your|the|even|one|single|missed))*|(?:see|seen)(?: (?:a|any|even|one|single|missed))+) (?:calls?|phone(?: calls?)?|messages?|msgs?|sms|ring|notifications?)(?: (?:from (?:him|her|them|you|anyone|anybody|your side|the \w+(?: (?:boy|guy|man))?)|at all|yet|till now|that day|yesterday|on my \w+))*|"
    rf"{_COURIER} (?:is |are |was |has |have )?(?:just |simply )?(?:lied|lying|lies|marked it(?: \w+){{0,2}} without (?:coming|calling|even \w+)|(?:is|are) (?:a )?liars?)(?: (?:to you|about it))?|(?:that'?s|this is|it'?s) (?:a )?(?:lie|false|fake|not true)|fake (?:attempt|delivery attempt|update|remark|status)s?|"
    r"no (?:missed )?(?:calls?|phone calls?|messages?|msgs?|sms|notifications?)(?: \w+){0,2}? (?:came|received|reached me|at all|from \w+(?: \w+)?)(?: (?:yesterday|today|that day|to me|at all|yet|till now))*|"
    r"(?:(?:kisi|us|un|aap|aapke? \w+|(?:delivery|courier)(?: ?(?:boy|wa+le|wa+la|guy|man|bande|partner))?|ladke|bande|aadmi|rider) ?(?:ne|logo?n? ne|ho+n?e? ne))(?: (?!mana|wapas|galti)\w+){0,3}? (?:call|phone|fone|bell|ghanti|contact|knock|msg|message|sms|darwaa?za|ring|door ?bell)(?: \w+){0,2}? (?:nah?i?n?|nhi)(?: (?:kiya|kia|ki|baja\w*|khat\w*|tha|thi|diya|di|kari|mujhse|mujhe))*(?: (?:mujhse|mujhe|hamein|humein))?|"
    r"(?:koi|(?:delivery|courier)(?: ?(?:boy|wa+la|guy|man|partner))?|(?:aapka|apka|tumhara) (?:\w+)|wo|woh|vo|banda|ladka|aadmi|rider)(?: (?!agar|jab)\w+){0,2}? (?:(?:a+ya|a+ye|pah?u?n?cha)(?: (?:hi|to|toh|bhi|hii))* (?:nah?i?n?|nhi)|(?:nah?i?n?|nhi) (?:a+ya|a+ye|pah?u?n?cha))(?: (?:tha|the|hai|h|mere|ghar|yahan|pe|par))*|"
    r"(?:(?:mujhe|mujhko|hame|hamein|humein|mere pa+s|mere ko)(?: \w+){0,2}? )?(?:koi |ek bhi |kabhi |kisi ka )*(?:missed )?(?:call|phone|fone|message|msg|sms)(?: (?:hi|to|bhi))? (?:nah?i?n?|nhi)(?: (?:a+ya|a+yi|mila|mili|kiya|tha|thi|hai))+(?: (?:kisi|courier|delivery|aap)(?: (?:boy|wa+le|wa+la))? k[aei])?|(?:(?:usne|unhone|(?:courier|delivery) (?:boy|wa+le) ne) )?(?:jh?oo?u?th?|jhut|jhutt?h?|jh+oot) (?:bol\w*|likh\w*|hai|keh\w*)(?: (?:raha|rahe|hai|diya))*|"
    r"(?:ya+rum(?:e)?|(?:delivery|courier) \w+|avaru?|unga \w+|aalu?)(?: \w+){0,3}? (?:vara(?:la|lai|vill?ai|ve+ ?illa)\w*|k[ou]+pp?ida(?:la|lai|vill?ai|ve+ ?illa)\w*|(?:call|phone) pan+a(?:la|lai|ve+ ?illa)\w*|bell adik+a(?:la|lai|ve+ ?illa)\w*)|"
    r"(?:enak+u )?(?:(?:endha|entha|oru) )?(?:call|phone|message|msg|missed call)\w*(?: \w+){0,2}? vara(?:la|lai|vill?ai|ve+ ?illa)\w*",
    rf"{_UNTOLD_HI}|" r"(?:किसी|उस|आप|(?:आपके|आपकी) \S+|(?:डिलीवरी|डिलिवरी|कूरियर)(?: (?:बॉय|वाले|वाला|मैन|पार्टनर))?|लड़के|बंदे|आदमी|राइडर) ?(?:ने|न)(?: [^\s.,;:!?।]+){0,3}? (?:कॉल|काल|फोन|फ़ोन|घंटी|बेल|संपर्क|मैसेज|दरवाज़ा|दरवाजा|कॉन्टैक्ट)(?: [^\s.,;:!?।]+){0,2}? नहीं(?: (?:किया|की|बजाई|बजायी|बजाया|खटखटाया|था|थी|दिया))*|"
    r"(?:कोई|(?:डिलीवरी|डिलिवरी|कूरियर)(?: (?:बॉय|वाला|मैन|पार्टनर))?|(?:आपका|तुम्हारा) \S+|वो|वह|बंदा|लड़का|राइडर)(?: [^\s.,;:!?।]+){0,2}? (?:(?:आया|आए|पहुँचा|पहुंचा)(?: (?:ही|तो|भी))* नहीं|नहीं (?:आया|आए|पहुँचा|पहुंचा))(?: (?:था|थे|है))*|"
    r"(?:(?:मुझे|हमें|मेरे पास)(?: [^\s.,;:!?।]+){0,2}? )?(?:कोई |एक भी |किसी का )*(?:मिस्ड )?(?:कॉल|काल|फोन|फ़ोन|मैसेज)(?: (?:ही|तो|भी))? नहीं(?: (?:आया|आई|मिला|मिली|किया|था|थी|है))+(?: (?:किसी|कूरियर|डिलीवरी|आप)(?: (?:बॉय|वाले|वाला))? क[ाेी])?|झूठ(?: (?:बोल|लिख|है|कह)\S*)?(?: (?:रहा|रहे|है|दिया))*|"
    rf"(?:யாரும்|யாருமே|டெலிவரி {_T}|கூரியர் {_T}|அவர்|அவரு|உங்க {_T}|ஆள்|ஆளு)(?: [^\s.,;:!?]+){{0,3}}? (?:வர(?:ல|லை|வில்லை|வே ?இல்ல)|கூப்பிட(?:ல|லை|வில்லை|வே ?இல்ல)|(?:போன்|கால்|ஃபோன்) பண்ண(?:ல|லை|வில்லை|வே ?இல்ல)|(?:பெல்|காலிங் பெல்) அடிக்க(?:ல|லை|வில்லை|வே ?இல்ல)){_T}|"
    rf"(?:எனக்கு )?(?:கால்|போன்|ஃபோன்) பண்ண(?:ல|லை|வில்லை|வே ?இல்ல){_T}|(?:எனக்கு )?(?:(?:எந்த|ஒரு) )?(?:கால்|காலும்|போன்|போனும்|ஃபோன்|ஃபோனும்|மெசேஜ்|மெசேஜும்|மிஸ்டு கால்){_T}(?: [^\s.,;:!?]+){{0,2}}? வர(?:ல|லை|வில்லை|வே ?இல்ல){_T}")

# -- "the courier was rude" -----------------------------------------------------------------

_ONE_OF_OURS = (r"(?:he|she|they|courier|boy|guy|man|rider|driver|person|agent|partner|executive|fellow|staff|people|someone|somebody|who came)(?: who came| from \w+)?(?: (?!(?:not|never|no|\w+n'?t)(?![a-z]))\w+){0,2}?")
COMPLAINS = rx(
    r"(?<!i )(?<!we )(?:was|were|is|are|being|became)(?: (?:so|very|too|really|extremely|quite|a bit|bit|a little|just|also|always|being|totally|completely))* (?:rude|abusive|arrogant|disrespectful|impolite|drunk|aggressive|unprofessional|ill mannered)|"
    r"rude (?:courier|boy|guy|man|person|staff|rider|driver|behaviou?r|to (?:me|us|my|the|her))|misbeha\w+|(?:bad|rude|poor|worst|terrible|awful|horrible|pathetic|filthy|dirty|foul|vulgar|abusive) (?:behaviou?r|attitude|language|manners|words|things)|"
    r"(?:scared|afraid|frightened) of (?:him|her|them|(?:the|your) (?:courier|boy|guy|man|rider|driver|delivery \w+))|(?:scared|frightened) my \w+|threw (?:it|the (?:box|parcel|packet|package)|my (?:parcel|order|package)|money)|"
    r"(?<!i )(?<!we )(?:spoke|speaks|speaking|talk(?:s|ed|ing)|behav(?:es|ed|ing)|answer(?:s|ed)|shouted)(?: (?:so|very|too|really|quite|to \w+|with \w+))* (?:rudely|badly|harshly|roughly|angrily)|"
    rf"{_ONE_OF_OURS} (?:abused|shouted|yelled|screamed|swore|cursed|insulted|threatened|pushed|hit|slapped|beat|fought|argued|quarrell?ed|harassed|scolded|cheated)|"
    rf"{_ONE_OF_OURS} (?:shouting|yelling|abusing|fighting|arguing|threatening|screaming|swearing|cursing|scolding|harassing)|"
    rf"{_ONE_OF_OURS} (?:ask(?:ed|ing)|demand(?:ed|ing)|want(?:ed|ing)?|took|charg(?:ed|ing))(?: (?:me|us|my \w+|for|a|an|some|to pay))* (?:(?:rs\.? ?|rupees )?\d+(?: ?(?:rs|rupees|bucks|/-))? )?(?:extra|more money|more cash|tips?|bribe|money extra)|"
    r"ga+li(?:ya+n?|yan|yon)? (?:\w+ )?(?:de|di|diya|dee|deke|dekar|dene|deta|dete|dera|bak\w*)|ga+li galo[uw]?[jc]h?|bad ?t[ae]+m[ie]+[zjs]i?\w*|batt?am[ie]+[zj]i?\w*|jhag[dr]\w*|la[dr]ai (?:ki|kar\w*|hui)|"
    r"dhamki (?:\w+ )?(?:di|de|diya|dee|dekar|deke)|dhamka\w*|(?<!bacche )(?<!bachche )(?<!bachhe )(?<!log )chil+a (?:raha|rahe|rahi|ke|kar|diya)|chil+a(?:ya|ye|yi)|be+h[ae]+s (?:ki|kar\w*|karne|hui)|"
    r"(?:nashe|nasha) (?:me+i?n?|kar\w*|kiya)|da+ru (?:\w+ )?(?:pi\w*|pee\w*|ke)|pi ?ke a+ya|pee ?ke a+ya|ta+me+[ze]z?(?: se)? (?:\w+ )?nah?i?n?|ulta+ ?si+dha+|ulta+ ?see+dha+|"
    r"(?:bad|bura|ganda|gandi|kharab|galat) (?:behaviou?r|behave|vy?avhar|vyavahar|bartaa?v|tarike? se)|"
    r"(?:behaviou?r|behave|vyavahar|bartaa?v|tarika) (?:\w+ ){0,2}?(?:kharab|bura|ganda|galat|bekar|sahi nah?i?n?|theek nah?i?n?|thik nah?i?n?|acch?a nah?i?n?)|"
    rf"{_ONE_OF_OURS} (?:ask(?:ed|ing)|demand(?:ed|ing)|want(?:ed|ing)?)(?: \w+){{0,3}}? (?:more|extra)(?: than| for|$)|"
    r"(?:extra|zyada|zyaada|jyada|upar se) (?:(?:rs )?\d{2,4} ?)?(?:(?:paise?|paisa|rupa?ye|rupa?y|rs|charge|money|cash) )?(?:bhi )?ma+n?g(?!ega|enge|oge)\w*|\d{2,4} (?:(?:rupa?y[ae]?|rs|rupees) )?(?:do|de do|dedo|doge|dena) (?:tabhi|tab hi|tab|warna|varna|nahi to) (?:parcel|order|sa+ma+n|packet)\w*|(?:paise?|paisa|rupa?y[ea]|rupa?y|rupaiya+|rs|charge|money|cash) (?:extra|zyada|zyaada|jyada|upar se) (?:bhi )?ma+n?g\w*|"
    r"thit+(?:in|un|it|ur|ar)\w*|sa+nd+ai (?:po|pud|pid|pan|van)\w*|mirat+[iu]\w*|mari?ya+d[ah]*i (?:\w+ )?(?:illa\w*|kod\w*|kud\w*|ke+t+u)|ket+a va+r?th[ae]\w*|k[ea]+vala\w* pes\w*|kudi(?:ch+i|chit+u|chut+u)\w*(?: van\w+)?|(?:extra|adhiga\w*|kooda) (?:kaasu|panam|cash|amount|money|\d+(?: ?(?:rs|rupees|ro+ba|ruba|ruva))?) (?:ke+t+|kudut+)\w*|(?:rs|rupees|rooba|ruba|kaasu) (?:extra|kooda|adhiga\w*) ke+t+\w*",
    r"गाली|गालि|बदतमीज|झगड|लड़ाई (?:की|कर)|धमकी|धमका|(?<!बच्चे )चिल्ला (?:रह|कर|के)|चिल्लाय|बहस (?:की|कर)|नशे में|दारू|तमीज़? से (?:[^\s.,;:!?।]+ )?नहीं|(?:बुरी|गंदी|गलत) तरह|उल्टा ?सीधा|"
    r"(?:बुरा|गंदा|गलत|खराब|ख़राब) (?:व्यवहार|बर्ताव|बिहेवियर)|(?:व्यवहार|बर्ताव|बिहेवियर)(?: [^\s.,;:!?।]+){0,2}? (?:खराब|ख़राब|बुरा|गंदा|गलत|ठीक नहीं|अच्छा नहीं)|"
    r"(?:एक्स्ट्रा|एक्सट्रा|ज़्यादा|ज्यादा|ऊपर से) (?:\d{2,4} )?(?:(?:पैसे|पैसा|रुपये|रुपए|चार्ज) )?(?:भी )?(?:माँग|मांग)(?!ेग|ेंग|ोग)|(?:पैसे|पैसा|रुपये|रुपए|रुपया) (?:एक्स्ट्रा|ज़्यादा|ज़्यादा|ज्यादा|ऊपर से) (?:भी )?(?:माँग|मांग)|"
    r"திட்டி|திட்டு(?:னா|றா)|சண்டை ?(?:போ|பிடி|புடி|பண்|வந்)|மிரட்ட|மரியாதை ?(?:இல்ல|யில்ல|குறை|கொடுக்க|குடுக்க)|கெட்ட வார்த்த|கத்தினா|கத்துனா|கேவலமா ?பேச|கேவலமா ?பேசு|குடிச்சிட்டு|குடிச்சுட்டு|குடிபோதை|(?:ரூபா|ரூபாய்|காசு) (?:எக்ஸ்ட்ரா|கூட|கூடுதலா|அதிகமா) ?கேட்|(?:எக்ஸ்ட்ரா|அதிகமா|அதிக|கூடுதல்|கூடுதலா) ?(?:காசு|பணம்|\d{2,4}(?: ?(?:ரூபாய்|ரூபா|ரூ))?) (?:கேட்ட|வாங்)")

# "The box was open", "packet phata hua tha": nobody should bring that one again before a person has looked at it.
_BOX = r"(?:box|parcel|packet|package|packing|packaging|pack|seal|carton|cover|dabb?a|dibb?a|item|items|product|saa?ma+n|order|contents?|bottle|courier bag)"
_BROKEN = (r"(?:torn|tampered|damaged?|crushed|leak(?:ing|ed|s)?|ripped|broken|wet|soaked|drenched|dented|bent|smashed|unsealed|resealed|missing|squashed|(?:been |already )?opened|holes?|"
           r"gaa?yab|chh?ed|phat[aie]|fat[ai]|toot[aie]|tut[aie]|khul[aie]|geel[aie]|gee?l[ai]|gil[ai]|bhee?g[aie]\w*|kat[ai] hu[ai]|dab[ai] hu[ai]|pichh?k[aie]|kharab)")
_NOT_BROKEN = r"(?!(?:not|never|no|if|nah?i?n?|mat|agar|my|phone|open|before|and i|will|to|can|should|must)(?![a-z]))"
DAMAGED = rx(
    rf"(?<!if the )(?<!if my )(?<!open the ){_BOX}(?:'s)?(?: {_NOT_BROKEN}[\w']+){{0,5}}? {_BROKEN}|"
    rf"{_BOX} (?:was|is|came|came in|had been|has been|looked|looks|were|seemed|he brought was|already|(?:was|is|came|looked) (?:already|half|partly|fully|totally))(?: already| half)* open(?! (?:delivery|till|at|from|for|on))|"
    r"(?:torn|tampered|damaged|crushed|leaking|ripped|opened|half open|open|broken|wet|dented|smashed|unsealed|phata|phati|toota|tuta|khula|geela|gila)(?: hu[ai])? (?:box|parcel|packet|package|packing|packaging|seal|carton|item|product|piece|dabb?a|saa?ma+n)(?! delivery)|"
    r"(?:it|that|this) (?:was|looked|came)(?: (?:already|all|totally|completely|badly|half|fully))* (?:torn|tampered|damaged|crushed|leaking|ripped|opened|dented|smashed)|"
    r"(?:it|that|this) (?:came|arrived|reached(?: me| us)?)(?: (?:already|all|half))* (?:broken|wet|open)(?! (?:till|at|from|for|on))|(?:tape|seal)(?: \w+){0,3}? (?:cut|removed|torn|broken|kat[ai]|khul[ai]|open(?:ed)?)|"
    r"(?:some(?:body|one)|they)(?: had| has| have)?(?: already)? used (?:it|this|that)|(?:ek|kuch|do|teen|kai|aadha|aadhe)(?: \w+)? (?:chee?z\w*|items?|saa?ma+n|product|piece) (?:gaa?yab|missing|kam) (?:tha|thi|the|hai|h)|"
    r"damaged? (?:tha|thi|hai|h|aa?gi\w*|irun\w*) (?:parcel|box|packet|order|product|item|saa?ma+n)|"
    r"(?:box|parcel|packet|package|packing|seal|carton|cover|item|product|porul)\w*(?: \w+){0,3}? (?:k[iy]+[zl]h?inj\w*|[ou]da[ni]+j\w*|pirinj\w*|nana[in]+j\w*|nasung\w*|open aa?g[iy]\w*|open pann[iy]\w* ?irun\w*|damage aa?g[iy]\w*|setham\w*|ottai)|tape(?: \w+)? (?:cut|kizh?inj\w*|open)",
    r"(?:डिब्बा|डब्बा|बॉक्स|बक्सा|पार्सल|पैकेट|पैकेज|पैकिंग|सील|सामान|प्रोडक्ट|कार्टन)(?: (?!नहीं|मत|अगर|न )\S+){0,3}? (?:फट|टूटा|टूटी|टूटे|टुटा|खुल|गील|भीग|कटा|कटी|दबा|पिचक|खराब|ख़राब|डैमेज|गायब|ग़ायब|छेद)|टेप(?: \S+){0,2}? (?:कट|फट|खुल)|(?:फटा|फटी|टूटा|टूटी|खुला|खुली|गीला|गीली)(?: हुआ| हुई)? (?:डिब्बा|डब्बा|बॉक्स|पार्सल|पैकेट|पैकेज|पैकिंग|सील|सामान)|"
    r"(?:பாக்ஸ்|பெட்டி|பார்சல்|பேக்கெட்|பாக்கெட்|பேக்கிங்|சீல்|பொருள்|கவர்)[\u0B80-\u0BFF]*(?: \S+){0,3}? (?:கிழிஞ்|கிழிந்|உடைஞ்|உடைந்|உடஞ்|பிரிஞ்|பிரிந்|நனைஞ்|நனைந்|நசுங்|ஓபன் ?ஆ|ஓபன் ?பண்ணி ?(?:இ|யி)ருந்|திறந்|டேமேஜ்|சேதம|ஓட்டை)|டேப்(?: \S+)? ?(?:கட்|கிழி|பிரி)")

# "... so I refused it": what they did then, and not what they want now.
TURNED_AWAY = rx(
    r"(?:(?:i|we|so|hence|therefore|isliye|is liye|tabhi|that'?s why|that is why|and)(?: (?:i|we|maine|humne|mene))? )(?:(?:had|have|just|to) )*(?:refused|rejected|returned|cancell?ed|declined|sent)(?> (?:it|this|that|the \w+|to take(?: it)?|back)(?![a-z]))*|"
    r"(?:refused|rejected) (?:it|this|the \w+)|(?:refuse|reject|return|cancel|mana|wapas)(?: (?:kar|kr))? (?:kiya|kia|diya|dia)(?: tha)?|vendam ?nu so\w*",
    r"(?:मना|रिफ्यूज|रिजेक्ट|कैंसिल|कैंसल|वापस|रिटर्न)(?: कर)? (?:किया|दिया)(?: था)?|வேண்டாம்[ \u0B80-\u0BFF]{0,3}னு \S+|வேண்டாம்ன\S* \S+")

# -- phones, bells, doors, the weather -----------------------------------------------------

_THINGS = (r"(?:phone|mobile|cell(?:phone)?|handset|door ?bells?|calling bell|bell|intercom|(?:main |front |back )?(?:gate|door)|lift|elevator|battery|network|signal|power|light|electricity|lock)")
_OUT_OF_ORDER = (r"(?:closed|locked|shut|off|dead|silent|mute|vibrate|vibration|broken|not working|working|work|order|reachable|unreachable|charging|charge|charged|died|dying|down|gone|dnd|mode|repair|stuck|jammed|spoilt|spoiled|damaged|lost|stolen|discharged|"
                 r"ring|ringing|switched off|busy|engaged|with (?:me|him|her|my \w+)|in (?:my|the|another) \w+|low|network|signal)")
THINGS = rx(
    rf"(?:(?:my|our|the|his|her) )?{_THINGS}(?:'s)?(?: (?!(?:and|but|so|or|please|number|is on|at)(?![a-z]))[\w']+){{0,5}}? {_OUT_OF_ORDER}(?> (?:in|on|at|for|due to|because of|that day|then|here|there|also|since|from|today|yesterday|the|my|our|another|room|building|society|area|time|days?|weeks?|completely|as well|tha|thi|hai|irun\w+|illa\w*|poch+u|\w+ing)(?![a-z]))*|"
    rf"(?:there (?:was|is|were|are)(?: also)? )?no (?:network|signal|power|light|electricity|current|charge|battery|bell|door ?bell|lift|intercom)(?: (?:in|on|at|here|there|then|my|the|our|phone|mobile|area|building|house|that|time|today))*|"
    r"(?:it (?:was|is|has been) |there (?:was|is|were) )(?:a |an |some |heavy |heavily )*(?:raining|rain|rains|traffic|strike|bandh|curfew|power ?cut|flood\w*|water ?logging|storm|festival|funeral|function|emergency|accident)(?> (?:heavily|a lot|here|there|in \w+(?: \w+)?|that day|then|at home|yesterday)(?![a-z]))*|"
    rf"(?:my|our|the) {_FAMILY} (?:did ?n'?t|did not|does ?n'?t|had no|was not|was ?n'?t) (?:know|idea|aware)(?: (?:about|of|that|what|i|it|the|this|my|a|parcel|order|delivery|was|were|is|coming|had|have|ordered|anything|for|me|paid))*|"
    rf"(?:my|our) {_FAMILY} (?:has |had |have |must have |might have |may have )?(?:picked(?: up)?|cut|answered|disconnected|attended|took) (?:the |my |your |his )?(?:phone|call|mobile)(?: (?:and|&) (?:\w+ ){{0,2}}(?:cut|disconnected|kept|hung)(?: (?:it|the call|up))?)?(?:{_BY_MISTAKE})|"
    rf"(?:i|we) (?:(?:had|have|just|also|must have|may have|might have) )*(?:missed|forgot|forgotten|overslept|slept|fell asleep|stepped (?:out|away)|dozed off|got (?:late|stuck|busy|delayed|held up)|came (?:back |home )?late)(?![a-z]){_UNTIL_A_WISH}|"
    r"(?:did ?n'?t|did not|could ?n'?t|could not|was ?n'?t able to|was not able to|unable to) (?:hear|see|pick(?: up)?|answer|attend|notice|open|reach)(?> (?:it|the|your|his|that|any|my|a|up|in time|on time|calls|call|phone|messages?|msgs?|text|sms|bell|door|doorbell|because of|due to|because|as|of|tv|noise|sound|music|meeting|work|traffic)(?![a-z]))*|"
    rf"(?:he|she|they|you(?: guys| people)?|(?:the|your) (?:courier|rider|boy|guy|man|agent|driver|person)|(?:the |your )?(?:delivery|courier) (?:boy|guy|man|person|agent|partner)) (?:(?:had|have|has|must have|may have|might have|just|also|only) )*"
    rf"(?:came|come|went|gone|reached|visited|arrived|turned up|showed up|left|waited|called|returned|go(?:ne)? back)(?![a-z])(?! (?:and|the parcel|it|with)(?![a-z]))(?: (?:once|only|just|back|away|too|very|so|early|late|when|while|before|after|to|the|a|wrong|house|flat|address|door|building|floor|gate|place|tower|block|wing|street|i|we|nobody|no one|was|were|not|home|in|out|at|work|office|sleeping|there|during|lunch|school|college|time|hours|my|our|had|gone|already|then|by|that|and cut(?: the)? call|and cut it|immediately|quickly))*|"
    rf"(?:(?:mera|mere|meri|hamara|hamari|hamare|us) )?(?:phone|fone|mobile|cell|bell|ghanti|door ?bell|gate|lift|intercom|network|battery|charg\w*|light|bijli|current|darwaa?[zj]a|taa?la|net|signal)(?: (?!{_SO}(?![a-z]))\w+){{0,6}}? (?:tha|thi|the|hai|hain|h|ga?y[ai]|gya|gyi|baj[ia]|bajt[ia]|kart[ia]|pad[ia]|hua|hui|raha|rahi|diya)(?![a-z])(?: (?:tha|thi|hai|h|kaafi|bahut|us (?:din|time|waqt)))*|"
    r"(?:(?:bahut|kaafi|tez|zor ki) )?(?:ba+rish|toofan|traffic|jam|bandh|hartal)(?: \w+){0,3}? (?:tha|thi|hai|h|rahi|raha)(?: (?:thi|tha|hai))?|"
    r"(?:(?:en|enga|engal|yen) )?(?:phone|mobile|bell|calling bell|gate|lift|kadhavu|veedu|network|battery|current|intercom|charge)\w*(?: \w+){0,4}? (?:irun(?:dh?|th)\w*|illa\w*|sei?y(?:a|ya)(?:la|lai|vill?ai|ve+ ?illa)\w*|poch+u|poyidu?chu|aayidu?chu|poot[ti]\w*|ke[tk]+a(?:la|lai)\w*)(?: irun\w+)?|(?:mazhai|traffic)(?: \w+){0,3}? (?:irun(?:dh?|th)\w*|pe[iy]\w*)",
    r"(?:(?:मेर[ाेी]|हमार[ाेी]) )?(?:फोन|फ़ोन|मोबाइल|घंटी|बेल|डोरबेल|गेट|लिफ्ट|लिफ़्ट|इंटरकॉम|नेटवर्क|बैटरी|चार्ज\S*|लाइट|बिजली|दरवाज़ा|दरवाजा|ताला)(?: (?!(?:और|लेकिन|मगर|पर|इसलिए|कल|परसों|आज|मुझे)(?![\u0900-\u0963]))[^\s.,;:!?।]+){0,6}? (?:था|थी|थे|है|हैं|गया|गई|गयी|बजी|बजती|बजा|करती|करता|पड़ी|पड़ा|हुआ|हुई)(?![\u0900-\u0963])(?: (?:था|थी|है))*|"
    r"(?:(?:बहुत|तेज़|तेज) )?(?:बारिश|तूफान|ट्रैफिक|जाम)(?: [^\s.,;:!?।]+){0,3}? (?:था|थी|है|रही|रहा)(?: (?:थी|था|है))?|"
    rf"(?:(?:என்|எங்க|எங்கள்) )?(?:போன்|ஃபோன்|மொபைல்|பெல்|காலிங் ?பெல்|கேட்|லிஃப்ட்|லிப்ட்|கதவு|வீடு|நெட்வொர்க்|சார்ஜ்|பேட்டரி|கரண்ட்|இன்டர்காம்){_T}(?: [^\s.,;:!?]+){{0,4}}? (?:இருந்(?:துச்சு|தது|துது)|இல்ல|இல்லை|செய்ய(?:ல|லை|வில்லை)|போச்சு|போயிடுச்சு|ஆயிடுச்சு|பூட்டி|கே(?:க்க|ட்க)(?:ல|லை)|ஆஃப்){_T}(?: இருந்{_T})?|"
    rf"(?:மழை|டிராஃபிக்)(?: [^\s.,;:!?]+){{0,3}}? (?:பெ{_T}|இருந்{_T})|(?:நான்|நாங்க|நாங்கள்)(?: [^\s.,;:!?]+){{0,4}}? (?:தூங்கிட்டேன்|தூங்கிட்டோம்|மறந்துட்டேன்|கவனிக்கல{_T}|பார்க்கல{_T}|போயிருந்தோம்|போயிருந்தேன்)")
# What people write around it without adding anything.
AND_SO = set("sorry actually oh but because since so as hey that thats why is was it its really isliye kyunki kyuki lekin par maaf sorry sorryy adhanala athanala aana सॉरी इसलिए क्योंकि लेकिन पर अतः मैं माफ அதனால அதனால் ஆனா சாரி".split())


_MISSED = rx(r"(?:i|we) (?:(?:just|had|have|also) )*(?:missed|(?:did ?n'?t|did not|could ?n'?t|could not) (?:see|hear|pick(?: up)?|attend|answer|notice|take)) (?:your|the|his|that|ur) (?:calls?|phone(?: calls?)?|messages?|bell)"
             rf"(?: (?:because|cause|coz|cuz|bcoz|bcz|since|as|due to) {_UNTIL_A_WISH})?")
# "I got your message", "message abhi dekha": it says nothing about the parcel.
_SEEN = rx(
    r"(?:(?:i|we) )?(?:(?:have|had|just|only|also|now) )*(?:got|get|saw|seen|read|received|noticed) (?:your|the|ur|this|these|all your|all the) (?:messages?|msgs?|texts?|sms|whatsapp)(?: (?:late|now|just now|only now|today|yesterday|very|too|a bit|bit))*|"
    r"(?:(?:aap(?:ka|ke)|tumhara|ye|yeh) )?(?:messages?|msgs?|sms)(?: (?:maine|mene|abhi|ab|aaj|hi|toh?|bhi|der se|late|ko))*(?: (?:nah?i?n?|nhi))? (?:dekh[aei]|padh[aei]|pada tha)(?: (?:hai|tha|the|nah?i?n? tha))*|"
    r"(?:(?:aap(?:ka|ke)|tumhara) )(?:messages?|msgs?|sms) (?:mil[ae]|aa+y[ae])(?: (?:hai|tha|the))*|(?:(?:unga|ungal) )?(?:messages?|msgs?|sms)(?: (?:ippo|ippa|dhaan|than|thaan|late|ah))* (?:pa+(?:r?th|t+h?)\w*|vandhuchu|vanthuchu|kidaichidhu|kidachuchu)",
    r"(?:(?:आपका|आपके|ये|यह) )?(?:मैसेज|संदेश)(?: (?:मैंने|अभी|अब|आज|ही|तो|भी|देर से))*(?: नहीं)? (?:देखा|देखे|पढ़ा|पढ़े)(?: (?:है|था|थे|नहीं था))*|आप(?:का|के) (?:मैसेज|संदेश) (?:मिल|आ)(?:ा|े|या|ये|ए)(?: (?:है|था|थे))*|"
    r"(?:(?:உங்க|உங்கள்) )?(?:மெசேஜ்|மெசேஜை|மெசேஜ|செய்தி|செய்தியை)(?: (?:இப்ப|இப்போ|இப்பதான்|இப்போதான்|இப்போதுதான்|லேட்டா|தான்))* (?:பார்த்தேன்|பாத்தேன்|படிச்சேன்|கிடைச்சுது|கிடைச்சுச்சு|கிடைத்தது|வந்துச்சு|வந்தது)")
_FIRST = (r"(?:before (?:coming|delivering|reaching|(?:the |my )?delivery|(?:he|you|they|the \w+) (?:came|come|reached))|beforehand|in advance|(?:aane|(?:deliver|delivery)(?: karne)?|pah?u?n?chne) (?:se|ke|ki) (?:pehle|pahle)|"
          r"var+a?(?:thuku|dhuku|thukku|dhukku) munn?(?:adi|adiye|a)|(?:आने|डिल[ीि]व(?:र|री)(?: करने)?|पहु(?:ँ|ं)?चने) (?:से|के) पहले|(?:வர்?ற|வரு?வ)(?:துக்கு|தற்கு) முன்(?:னாடி(?:யே)?|னாலயே|பு|னால்|(?![\u0B80-\u0BFF])))")  # "nobody called before coming"
_HAPPENED = [re.compile(rf"(?:(?:{THAT_DAY}|{_FIRST}),? )?(?:{pattern.pattern})(?:,? (?:{THAT_DAY}|{_FIRST})(?=\s*(?:[.,;:!?।\n]|$)))?") for pattern in (OTHERS_NO, TOOK_BACK, DENIES, _MISSED, _SEEN)]


def without_what_happened(text: str) -> str:
    """The message without what somebody else said to the courier, and without "nobody came today"."""
    for pattern in _HAPPENED:
        text = pattern.sub(" ", text)
    return text


def without_explanation(text: str) -> str:
    """The message without why nobody opened, and without how long and how often they waited for nothing."""
    text = without_what_happened(plainly(without_the_wait(normalise(text).lower())[0]))
    return how_often(THINGS.sub(" ", text if NOT_ABOUT_THEM.search(text) else EXPLAINS.sub(" ", text)))
