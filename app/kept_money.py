"""
"He took my 500 and never gave the change back": the courier has money that is theirs.

Only a person can look into that, and nobody here promises it back. The parcel did not come, or nobody would write to these customers. So
"he took my 500" says it all, unless they write that they got the parcel or their change. `kept_money()` hears it as well in "he did not
give it back", "he kept it", "he cheated me", "where is my change?", "he gave me 50 less" and "he went to get change and never came back".
It is not the wish for change ("he had no change", "will he give the change back?"), nor the wish for a refund ("I want my money back"),
nor what they still have to pay ("payment baki hai"), and "my wife kept the money ready" is about nobody of ours.
"""
import re

from .small_change import COINS, COINS_HI, COINS_TA, SUM
from .words import normalise, rx

_T, _T_END, _H_END = r"[\u0B80-\u0BFF]*", r"(?![\u0B80-\u0BFF])", r"(?![\u0900-\u0963])"
_HW, _TW = r"[^\s.,;:!?।]+", r"[^\s.,;:!?]+"  # a word in Hindi, and one in Tamil

# -- the money ---------------------------------------------------------------------------

# "He got 10 calls", "flat 302": a number alone may be anything.
_SUM = rf"{SUM}(?! ?(?:min|hour|hr|sec|day|din|call|time|step|floor|flat|parcel|order|item|people|km|photo|more|baar|bar|ghant|ஆர்டர்|நாள்|நிமிஷ|दिन|मिनट|घंट|बार)\w*)"
_CASH = r"(?:money|cash|amount|amt|payment|sum|rupees?|rs)"
_REST = rf"(?:(?:balance|balence|remaining|left ?over|rest of (?:the|my)|rest|extra|excess|due)(?: (?:of|the|my))?(?: {_SUM})?(?: (?:{_CASH}|change))?)"
_DUE = rf"(?:{_REST}|change|{COINS}|{_SUM})"  # what he has to give back
_MY = r"(?: (?:me|us|back|my|the|our|his|that|this|all|any|of|whole|full|entire|own|exact|even|single|a|an|to|for|in|cash|remaining|extra)){0,5}"

_PAISA = rf"(?:pais[aeo]n?|paisey|paisay|pese|rupa?i?y[aeo]\w?|rupa?y|{_CASH}|rakam|(?:{_SUM} )?(?:ka |ke )?note|change|{COINS}|{_SUM})"
_BAKI = r"(?:ba+q?k+[iy]|ba+k+e|bach[aei](?: hu[aei]y?e?| huwe| hua)?|balance|balence|remaining|rest|shesh|left ?over)"
_LINK = r"(?: (?:ke|ka|ki|k|hue|huye|wale|wala|jo|mere|mera|wo|vo|woh|sare|sab|pure|poore|bhi|hi|apne|the)){0,4}"
_MERA = r"(?:mer[aei]|hama+r[aei]|hamr[aei]|huma+r[aei]|apn[aei])"
_THEIRS = rf"(?:{_BAKI}{_LINK} {_PAISA}|balance|balence|{_MERA}{_LINK} (?:{COINS}|change|{_SUM}|{_BAKI}))"  # "baki paise", "mera chutta"

_PAISA_HI = rf"(?:पैस[ाेों]+|रुपय[ाेों]+|रुपए|रकम|कैश|(?:{_SUM} )?(?:का |के )?नोट|{COINS_HI}|{_SUM})"
_BAKI_HI = r"(?:बाकी|बाक\u093c?ी|बच[ाेी](?: हु[एआई])?|बैल[ेैंन्]*स|शेष)"
_LINK_HI = r"(?: (?:के|का|की|हुए|वाले|वाला|जो|मेरे|मेरा|वो|सारे|सब|पूरे|भी|ही|अपने)){0,4}"
_MERA_HI = r"(?:मेर[ाेी]|हमार[ाेी]|अपन[ाेी])"
_THEIRS_HI = rf"(?:{_BAKI_HI}{_LINK_HI} {_PAISA_HI}|बैल[ेैंन्]*स|{_MERA_HI}{_LINK_HI} (?:{COINS_HI}|{_SUM}|{_BAKI_HI}))"

_MEETHI = r"(?:mee?th?[iy]|mee?dh?[iy]|mith[iy]|midh[iy]|mich+[ae]?[mn]?|miche?am|ba+k+[iy]|pa+k+[iy]|balance|balence|remaining)"
_KAASU = rf"(?:ka+s[ua]i?|pana(?:m|tha|thai)|{_CASH}|ru+b[ae]+i?|roo?ba+i?|{COINS}|change|note|{_SUM})"
_MEETHI_TA = r"(?:மீதி|மீதம்?|மீத|மிச்சம்?|மிச்ச|பாக்கி|பாலன்ஸ்|பேலன்ஸ்|மிஞ்சின)"
_KAASU_TA = rf"(?:காசு?|பணம்|பணத்த[ைே]?|தொகை|அமௌ?ண்ட்|நோட்ட?[ுை]?|{COINS_TA}|{_SUM})"

# -- who ----------------------------------------------------------------------------------

_HE = rx(r"he|she|they|you|courier|delivery|boy|guy|man|rider|driver|agent|person|fellow|someone|usne|us ne|unho?ne|un ne|isne|inhone|a+pne|tumne|ladk[ae]|band[ae]|a+dmi|wo|woh|vo|voh|avan|avaru?|avanga|neenga|a+lu?",
         r"उसने|उस ने|उन्होंने|इसने|इन्होंने|आपने|तुमने|वो|वह|लड़क[ाे]|बंद[ाे]|आदमी|कूरियर|डिलीवरी|राइडर|அவர்|அவரு|அவன்|அவங்க|நீங்க|ஆள்|ஆளு|டெலிவரி|கூரியர்")
_THEIR_PEOPLE = (r"(?:my|our|the) (?:wife|husband|mother|father|mom|mum|dad|brother|sister|son|daughter|family|parents|friend|neighbou?r|guard|security|watchman|maid|cousin|uncle|aunty?|roommate|flatmate|(?:mother|father)[ -]in[ -]law|grand(?:mother|father|ma|pa))|"
                 r"papa|mummy|mammy|maa|bhai|bhabhi|behe?n|didi|biwi|wife|husband|pati|patni|beta|beti|saas|sasur|dadi|nani|guard|watchman|padosi|dost|chacha|amma|appa|anna|akka|thambi|thangachi|ma+miya+r|pa+t+i|tha+th+a|security",
                 rf"पापा|मम्मी|भाई|बहन|दीदी|पत्नी|पति|बेट[ाेी]|(?<![\u0900-\u0963])(?:माँ|मां|सास|ससुर|दादी|नानी){_H_END}|गार्ड|चौकीदार|पड़ोसी|दोस्त|(?<![\u0B80-\u0BFF])(?:அம்மா|அப்பா|அண்ணன்|அக்கா|தம்பி|மனைவி|கணவர்|மாமியார்|மாமனார்|பாட்டி|தாத்தா|செக்யூரிட்டி|வாட்ச்மேன்){_T}")
_NOT_HIM = rx(rf"i|we|i'?ve|we'?ve|i'?m|i'?ll|maine|mene|mai ne|humne|hamne|hum ne|main|hum|na+n|na+nga|{_THEIR_PEOPLE[0]}",
              rf"मैंने|मैने|हमने|मैं|हम|(?<![\u0B80-\u0BFF])(?:நான்|நாங்க){_T}|{_THEIR_PEOPLE[1]}")
_TO_THEIR_PEOPLE = rx(*_THEIR_PEOPLE)
_TO_THEM = rx(rf"(?:to|with|for) (?:{_THEIR_PEOPLE[0]})|(?:{_THEIR_PEOPLE[0]}) ?(?:ko|ke paa?s|kit+a|kita)", rf"(?:{_THEIR_PEOPLE[1]}) ?(?:को|के पास|கிட்ட)")
# "He took it from my father": then it is not my father who has it.
_FROM_THEM = rx(rf"from (?:{_THEIR_PEOPLE[0]})|(?:{_THEIR_PEOPLE[0]})(?: ji)? ?(?:se|kit+a|kita)", rf"(?:{_THEIR_PEOPLE[1]})(?: जी)? ?(?:से{_H_END}|கிட்ட|இடம்)")
_TOOK_AWAY = rx(r"took|taken|snatched|stole|le (?:ga?y[ae]|gya|gye)|(?:t|n)a+(?:ru?|n|nga)", rf"ले गय[ाे]|ले गए|\S*(?:ட்டா|னா|கா|ந்தா)(?:ர்|ரு|ன்|ங்க){_T_END}")
# They will pay with a large note, so "return my balance" is the wish for change.
_WILL_PAY = rx(r"(?:i|we)(?:'ll| will| can| shall| would| am going to| only)*(?: only)? (?:give|pay|hand|have|keep|bring)(?! (?:already|paid|given))|(?:i am|i'm|we are) (?:giving|paying)|if (?:i|we|he|you)|agar|will (?:he|you|they|the \w+)|make sure|"
               r"d(?:u|oo|un)n?g[ai]|de (?:raha|rahi|rha|rhi) h\w*|(?:ka|ke) note (?:hai|hain|h|he)|(?:thar|kudu[pk]+|kodu[pk]+)(?:uv|ir|ar|r)?e+n(?![a-z])|note iruk+u|(?:kudu|kodu)t+h?a+l?",
               rf"दूँगा|दूंगा|दूँगी|दूंगी|अगर|(?:का|के) नोट (?:है|हैं)|(?:தர்?|தரு|குடுப்|கொடுப்|குடுக்கி?|கொடுக்கி?)(?:றேன்|வேன்|பேன்|ரேன்|ேன்){_T_END}|நோட்ட?ு? ?(?:தான் )?இருக்கு|(?:குடு|கொடு)த்தா(?:ல்)?{_T_END}")

# -- "he never gave it back" ---------------------------------------------------------------

_NOT = (r"(?:(?:never|not|without|nobody|no one|(?:did|do|does|has|have|had|is|are|was|were|will|wo)(?: ?n['o]?t)|did'nt|din'?t|dint|didn|(?:refus(?:ed|es|ing)|den(?:ied|ies)|forgot|fail(?:ed|s)|declined|yet|still)(?: to)?)"
        r"(?: (?:even|ever|yet|still|actually|really|bother(?:ed)? to|want(?:ed)? to|been|just|also|to|at all|be|has|have|had)){0,3})")
_GIVEN = r"(?:give|gave|given|giving|gives|hand(?:ed|ing)?(?: over)?|pay|paid|paying|send|sent|sending|bring|brought|provide|provided|leave|settled?)"
_RETURNED = rf"(?:return|returned|returning|returns|refund|refunded|refunding|repaid|repay|{_GIVEN}(?: (?:me|us))? back)"
_GOT = r"(?:get|got|gotten|getting|receive|received|recieved|receiving|collect|collected)"
_BACK_LATER = r"(?: \w+){0,2}? back(?! (?:to|at|in|on|home|door)(?![a-z]))"
_NAHI, _NAHI_HI = r"(?:nah?i+n?|nhi+n?|nai|na|nehi|not)", "(?:नहीं|नही|ना)"
_WAPAS = r"(?:(?:w|v|b)a+p[aieu]s(?:i)?|wps|return|refund|back|lauta(?: ?kar| ?ke)?)"
_WAPAS_HI = "(?:वापस|वापिस|वापसी|रिटर्न|रिफंड|बैक|लौटा(?: ?कर| ?के)?)"
_DIYA = r"(?:diy[ae]y?|diye|di|dee|dia|die|mil[aei]|mily?e|lauta\w*|de (?:rah|rh)\w+|det[aei]|deg[ai]|denge|aay[aei]|aa?y[aei])"
_KIYA = rf"(?:{_DIYA}|kiy[ae]|kiye|kia|kie|ki|kar (?:rah|rh)\w+|kart[aei]|kareg[ai]|hu[aei]|hue)"
_DIYA_HI = r"(?:दि[याए]+|दी|मिल[ाेी]|लौटा\S*|दे रह[ाेी]|देत[ाेी]|देग[ाी]|देंगे|आ[याएई]+)"
_KIYA_HI = rf"(?:{_DIYA_HI}|कि[याए]+|की|कर रह[ाेी]|करत[ाेी]|करेग[ाी]|हु[आएई])"
_NO_OTHER = rf"(?!(?:{_NAHI}|parcel|order|packet|sa+ma+n|call|phone|message|address|delivery|maine|mene|humne|hamne|the|tha|to|toh|chahiye|chaiye)(?![a-z]))"
_FILL = rf"(?: {_NO_OTHER}[\w']+){{0,5}}?"
_FILL_HI = rf"(?: (?!(?:{_NAHI_HI}|पार्सल|ऑर्डर|आर्डर|पैकेट|सामान|कॉल|फोन|फ़ोन|मैसेज|मैंने|मैने|हमने|थे|था|तो|चाहिए){_H_END}){_HW}){{0,5}}?"
_THIRUPI, _THIRUPI_TA = r"(?:th?h?iru+p+[iu]|th?h?irumb?p?[aiu]\w?|return|refund|back)", r"(?:திருப்பி|திரும்ப|திரும்பி|ரிட்டர்ன்|ரீஃபண்ட்)"
_ILLA = r"(?:la(?!m)|lai|le|ve+ ?illa\w*|vill?ai|vilai| ?ma+t\w*)(?!n[ae])(?:nga)?"
_THARALA = rf"(?:th?ara{_ILLA}|th?arla|k[ou]d+[uh]*k+a{_ILLA}|k[ou]d+[uh]*kl?a|(?:th?ar|k[ou]d+uk+)a+ma(?:l|le|leye|ye)?|vara{_ILLA}|varla|k[ie]da?ik+a{_ILLA}|pan+a{_ILLA}|koduk+ala|kudukala)"
_ILLA_TA = r"(?:லை?|வில்லை|வே ?இல்லை?|வே ?யில்லை?| ?மாட்ட\S*| ?மாட்டே\S*)(?!ன்னா|னா)"
_THARALA_TA = rf"(?:(?:தர|தரு|குடுக்க|கொடுக்க|கிடைக்க|வர|பண்ண){_ILLA_TA}|(?:தர|குடுக்க|கொடுக்க)ாம(?:ல்?|லே)?(?:யே)?)"
_FILL_TL = r"(?: (?!(?:parcel|order|call|phone|na+n|na+nga|illa|vendam|venam)(?![a-z]))\w+){0,4}?"
_FILL_TA = rf"(?: (?!பார்சல்|ஆர்டர்|பொருள்|கால்|போன்|ஃபோன்|நான்|நாங்க|இல்ல|வேண்டாம்|வேணாம்){_TW}){{0,4}}?"

_NOT_RETURNED = [
    (rx(rf"{_NOT} {_RETURNED}{_MY} (?:{_DUE}|{_CASH})|{_NOT} {_GIVEN}{_MY} (?:{_REST}|{_SUM})|{_NOT} {_GIVEN}(?: (?:me|us|back)){{0,2}} (?:my|the|our)(?: \w+)? change(?! (?:in|of|to|for) )|"
        rf"{_NOT} {_GIVEN}{_MY} (?:{_DUE}|{_CASH}){_BACK_LATER}|no (?:change|balance|money|cash) (?:was |is |has been )?(?:returned|given back|came back)|{_NOT} {_GIVEN} back(?: my| the| any)* {_DUE}"), "his"),
    (rx(rf"{_NOT} {_GOT}(?: (?:back|my|our)){{1,3}}(?: \w+)?? (?:{_DUE}|{_CASH})(?! (?:ready|from the (?:bank|atm|shop)))|{_NOT} {_GOT}{_MY} (?:{_DUE}|{_CASH}){_BACK_LATER}|{_NOT} rec\w+ (?:the |any )?(?:{_REST}|{_SUM}|change)|"
        rf"(?:did ?n'?t|did not|never) get (?:the |any )?{_REST}|"
        rf"(?:{_REST}|(?:my|the|our) (?:\w+ )?change|change|(?:my )?{_SUM}|(?:my|our) (?:money|cash))(?: (?:is|was|were|are|has|have|had|been|still|yet|also|just|even|ever|of|{_SUM})){{0,4}} ?(?:not|never|n'?t)(?: (?:been|yet|even|ever|being|still)){{0,2}} "
        r"(?:returned|refunded|given|handed|received|recieved|recd|credited|paid back|got|sent|settled|c[ao]me(?: back)?(?= to (?:me|us)|$| back))|"
        rf"(?:my|our) (?:\w+ )?(?:{_DUE})(?: (?:is|are|was|were|still|also|yet|amount)){{0,4}} (?:pending|missing|stuck|not (?:yet )?(?:come|settled|returned))"), ""),
    (rx(rf"{_THEIRS}{_FILL} (?:{_WAPAS} )?{_NAHI} (?:(?:hi|bhi|to|abhi|tak|{_WAPAS}) ){{0,2}}{_DIYA}|{_THEIRS}{_FILL} (?:diy[ae]|diye|mil[ae]|lauta\w+) (?:hi |bhi |to )?{_NAHI}|"
        rf"{_PAISA}{_FILL} {_WAPAS} (?:(?:hi|bhi|to|abhi|tak) ){{0,2}}{_NAHI} {_KIYA}|{_PAISA}{_FILL} {_NAHI} {_WAPAS} {_KIYA}|{_PAISA}{_FILL} {_WAPAS} (?:kiy[ae]|kiye|diy[ae]|diye|mil[ae]) (?:hi |bhi )?{_NAHI}|"
        rf"{_PAISA}{_FILL} {_NAHI} lauta\w+|{_PAISA}{_FILL} lauta\w+ (?:hi |bhi )?{_NAHI}|{_WAPAS} {_NAHI} {_KIYA}(?: (?:usne|unhone|mere|mera|baki|ke|hai)){{0,3}} {_PAISA}|{_NAHI} (?:{_WAPAS} )?{_KIYA}(?: (?:usne|unhone|mujhe|hai|abhi tak)){{0,2}} {_THEIRS}|"
        rf"{_BAKI} (?:bhi |to )?{_NAHI} (?:diy[ae]|diye|lauta\w+)|{_MERA} (?:pais[ae]|pese){_FILL} {_NAHI} (?:diy[ae]|diye|lauta\w*)",
        rf"{_THEIRS_HI}{_FILL_HI} (?:{_WAPAS_HI} )?{_NAHI_HI} (?:(?:ही|भी|तो|{_WAPAS_HI}) ){{0,2}}{_DIYA_HI}|{_THEIRS_HI}{_FILL_HI} (?:दि[याए]+|मिल[ाे]|लौटा\S+) (?:ही |भी )?{_NAHI_HI}|"
        rf"{_PAISA_HI}{_FILL_HI} {_WAPAS_HI} (?:(?:ही|भी|तो) ){{0,2}}{_NAHI_HI} {_KIYA_HI}|{_PAISA_HI}{_FILL_HI} {_NAHI_HI} (?:{_WAPAS_HI} {_KIYA_HI}|लौटा\S+)|{_PAISA_HI}{_FILL_HI} (?:{_WAPAS_HI} (?:कि[याए]+|दि[याए]+|मिल[ाे])|लौटा\S+) (?:ही |भी )?{_NAHI_HI}|"
        rf"{_WAPAS_HI} {_NAHI_HI} {_KIYA_HI}(?: (?:उसने|उन्होंने|मेरे|मेरा|बाकी|के|हैं|है)){{0,3}} {_PAISA_HI}|{_NAHI_HI} (?:{_WAPAS_HI} )?{_KIYA_HI}(?: (?:उसने|उन्होंने|मुझे|हैं|है)){{0,2}} {_THEIRS_HI}|"
        rf"बाकी (?:भी |तो )?{_NAHI_HI} (?:दि[याए]+|लौटा\S+)|{_MERA_HI} पैस[ाे]{_FILL_HI} {_NAHI_HI} (?:दि[याए]+|लौटा\S+)|"
        rf"{_MEETHI_TA}{_T}{_FILL_TA} {_THARALA_TA}|{_KAASU_TA}{_T}{_FILL_TA} {_THIRUPI_TA} ?{_THARALA_TA}|{_THARALA_TA}(?: {_TW}){{0,2}}? {_MEETHI_TA}"), "his"),
    (rx(rf"{_MEETHI}{_FILL_TL} {_THARALA}|{_KAASU}{_FILL_TL} {_THIRUPI} {_THARALA}|{_THARALA}(?: \w+){{0,2}}? {_MEETHI} {_KAASU}|"
        rf"(?:{COINS}|change){_FILL} abhi ?tak(?: \w+)?? {_NAHI} (?:diy[ae]|diye|mil[ae]|lauta\w*)|(?:{_THEIRS}|{_PAISA}){_FILL} (?:dena|den[ae]|lauta\w+|{_WAPAS} karna) (?:hi |to )?bh?(?:u|oo)+l\w*|{_KAASU}{_FILL_TL} (?:th?ara|k[ou]d+uk+a|kudukka) mara\w+",
        rf"{COINS_HI}{_FILL_HI} अभी ?तक {_NAHI_HI} (?:दि[याए]+|मिल[ाे]|लौटा\S*)|(?:{_THEIRS_HI}|{_PAISA_HI}){_FILL_HI} (?:देन[ाे]|लौटा\S+|{_WAPAS_HI} करना) (?:ही |तो )?भूल|{_KAASU_TA}{_T}{_FILL_TA} (?:தர|குடுக்க|கொடுக்க) ?மற(?:ந்|க்)\S*"), "his"),
]

# -- "he kept it", "he ran away with it" ---------------------------------------------------

_KEPT = r"(?:kept|pocketed|stole|stolen|snatched|grabbed|withheld|swallowed|robbed|retained|held back|keeping|keeps)"
_NOT_READY = r"(?! (?:ready|aside|with me|at home|at the|for (?:him|her|them|you|the|delivery|this)|here|in (?:an?|the|my)|safe|separate\w*|exact|prepared|near|on the))"
_RAN = r"(?:(?:ran|run|running|went|gone|walked|disappeared|vanished|fled|escaped|made|took|left|drove)(?: (?:away|off|out))?)"
_NE = r"(?:(?:us|un|is|in)(?:ne|hone| ne|ho ne)|unhon?e|a+p ?ne|tum ?ne|(?:courier|delivery|a+pke|tumha+re|us|is|uss)(?: \w+){0,2} ne|(?:ladke|bande|a+dmi|bha?iya|rider|driver) ne)"
_NE_HI = r"(?:उसने|उस ने|उन्होंने|इसने|इन्होंने|आपने|तुमने|(?:कूरियर|डिलीवरी|आपके|तुम्हारे|उस|इस)(?: \S+){0,2} ने|(?:लड़के|बंदे|आदमी|राइडर) ने)"
_RAKH = r"(?:rakh|dab+a|hadap|kha|ma+r|chura|jeb me\w* (?:rakh|da+l)|gol kar|dak+a+r|ha[zj]a+m(?: kar)?|gatak|nigal|ud+a|aint?h) ?(?:li[yae]+|liya|liye|lie|lia|ga?y[ae]|gya|ke|kar|raha|rahe)"
_RAKH_HI = r"(?:रख|दबा|हड़प|खा|मार|चुरा|जेब में (?:रख|डाल)|डकार|ह[जज़]म(?: कर)?|गटक|निगल|उड़ा|ऐंठ) ?(?:लि[याए]+|गय[ाे]|गए|कर|के|रहा)"
_LE_GAYA = r"(?:(?:le ?ka?r|le ?ke|leker|lekr|leke) (?:(?:ch[ae]l[ae]|bha+g|nikal|ud|ga+yab ho|fara+r ho) ?(?:ga?y[ae]|gya|gye)|ga?y[ae]|gya|gye|ga+yab|fara+r)|le (?:ga?y[ae]|gya|gye|uda|bha+g\w*))"
_LE_GAYA_HI = r"(?:(?:लेकर|ले कर|लेके|ले के) (?:(?:चल[ाे]|भाग|निकल|उड़|गायब हो|फरार हो) ?(?:गय[ाे]|गए)|गय[ाे]|गए|गायब|फरार)|ले (?:गय[ाे]|गए|भाग\S*))"
_POITAAN = r"(?:(?:va+n?g(?!a+m)\w*|edu[tc]h?\w*)(?: \w+)?? ?(?:po+[iyn]\w*|po+na+\w*|o+d\w+|ka+n[ou]m|escape))"
_POITAAN_TA = r"(?:(?:வாங்கி|எடுத்து|புடுங்கி)\S*(?: \S+)?? ?(?:போ(?:ய்|யி|ன|ய)\S*|ஓடி\S*|காணோம்|காணாம\S*|எஸ்கேப்\S*))"

_KEPT_IT = [
    (rx(rf"{_KEPT}(?: (?:with him(?:self)?|away))?{_MY} (?:{_DUE}|{_CASH}){_NOT_READY}|{_RAN} with{_MY}(?: \w+)?? (?:{_DUE}|{_CASH})|(?:took|taken|takes) (?:the |my )?(?:whole|full|entire|all)(?: (?:the|of|my)){{0,2}} (?:{_SUM}|{_CASH})|"
        rf"(?:took|taken|takes|stole|snatched){_MY} (?:{_SUM}|{_CASH}) from (?:me|us|my \w+)|(?:took|taken) my (?:{_SUM}|{_CASH})|{_NE}(?: \w+){{0,2}}? (?:{_SUM}|{_MERA} pais[ae]) (?:le )?li[yae]+|"
        rf"{_NE}(?: \w+){{0,3}}? {_PAISA}(?: (?:bhi|hi|apne paa?s|khud|pure|sab|to)){{0,2}} {_RAKH}|(?:{_THEIRS}|{_MERA}{_LINK} (?:pais[ae]|pese|{_CASH}))(?: {_NE})?(?: (?:bhi|hi|apne paa?s|khud|to)){{0,2}} {_RAKH}|{_RAKH}(?: hai)?(?: usne| unhone)? {_THEIRS}|"
        rf"{_PAISA}(?: (?:ka|ke) note)?(?: (?:bhi|to|hi|wo|vo|sab|pure)){{0,2}} {_LE_GAYA}|(?:(?:bha+g|ch[ae]l[ae]|nikal) )?(?:ga?y[ae]|gya)(?: \w+){{0,2}}? {_PAISA} (?:le ?ka?r|le ?ke|leke)|{_MERA}{_LINK} {_PAISA}(?: \w+)?? (?:doo?b|dub|atak|ph?a[ns]+|ga+yab ho|chori|loot) ?(?:ga?y[ae]|gya|gye|ho|kar|li[yae]+)|"
        rf"{_KAASU}{_FILL_TL} {_POITAAN}|(?:{_KAASU}|{_MEETHI}){_FILL_TL} v[ae]ch\w*(?:k|t)it+a+\w*",
        rf"{_NE_HI}(?: {_HW}){{0,3}}? {_PAISA_HI}(?: (?:भी|ही|अपने पास|खुद|पूरे|सब|तो)){{0,2}} {_RAKH_HI}|(?:{_THEIRS_HI}|{_MERA_HI}{_LINK_HI} पैस[ाे])(?: {_NE_HI})?(?: (?:भी|ही|अपने पास|खुद|तो)){{0,2}} {_RAKH_HI}|"
        rf"{_PAISA_HI}(?: (?:का|के) नोट)?(?: (?:भी|तो|ही|वो|सब|पूरे)){{0,2}} {_LE_GAYA_HI}|(?:(?:भाग|चल[ाे]|निकल) )?(?:गय[ाे]|गए)(?: {_HW}){{0,2}}? {_PAISA_HI} (?:लेकर|ले कर|लेके|ले के)|{_MERA_HI}{_LINK_HI} {_PAISA_HI}(?: {_HW})?? (?:डूब|अटक|फ[ंँ]?स|गायब हो|चोरी|लूट) ?(?:गय[ाे]|गए|हो|कर|लि[याए]+)|"
        rf"{_NE_HI}(?: {_HW}){{0,2}}? (?:{_SUM}|{_MERA_HI} पैस[ाे]) (?:ले )?लि[याए]+|"
        rf"{_KAASU_TA}{_T}{_FILL_TA} {_POITAAN_TA}|(?:{_KAASU_TA}|{_MEETHI_TA}){_T}{_FILL_TA} (?:வ[ெ]?ச்சு|வைத்து)(?:க்கிட்ட|கிட்ட|ட்ட|க்கொண்ட)\S*"), "his"),
    (rx(rf"ow(?:es|ed|ing|e)(?: (?:me|us|to me|to us))(?! (?:an?|one|some|the) (?:apolog|expla|answer|reply|call|favou?r|sorry|treat))|"
        rf"(?:he|she|they|you|courier|boy|guy|man|rider|driver|agent|person)(?: (?:still|also|already|guys|people)){{0,2}} (?:has|have|had|got|holds|holding|is having)(?: (?:still|got)){{0,2}} my (?:\w+ )??(?:{_DUE}|{_CASH})|"
        rf"(?:has|have|had|with|took|kept|holds)(?: (?:the|some|about|around)){{0,2}} (?:{_DUE}|{_CASH}) of (?:mine|ours)|(?:supposed|had|have|ought|was|were) to (?:get|receive){_MY} (?:{_DUE}|{_CASH}){_BACK_LATER}|"
        rf"(?:usi|us|un|unhi|uske|unke|(?:courier|delivery)(?: \w+)?|ladk[ae]|band[ae])(?: ?k[eiy])?(?: hi)?(?: ke)? ?pa+s(?: \w+)?? {_MERA}{_LINK} {_PAISA}|(?:avar|avan|avanga|avaru|unga|courier|delivery)(?: ?\w+)?? ?(?:kit+a|kita|kitte|idam) (?:en|ennoda|enga) {_KAASU}|"
        rf"my (?:\w+ )??(?:{_DUE})(?: (?:is|are|was|were|still|also|lying|left|stuck|remain\w*)){{1,4}} with (?:him|her|them|you|your|the (?:courier|delivery|boy|rider|driver|guy|man|agent))|my (?:{_CASH})(?: (?:is|are|was|were|still|also|lying|left|stuck|remain\w*)){{1,4}} with (?:you|your|the (?:courier|delivery|boy|rider|driver|guy|man|agent))|"
        rf"{_MERA}{_LINK} {_PAISA}{_FILL} (?:usi|us|un|unhi|unki|uske|unke|a+p|a+pke|tumha+re?|(?:courier|delivery)(?: \w+)?|ladk[ae]|band[ae])(?: ?k[eiy])?(?: hi)?(?: ke)? ?pa+s|"
        rf"{_MERA}{_LINK} {_PAISA}(?: (?:abhi|bhi|to|us ?pe|uspar|unpe|usse|a+pse|a+p pe|courier pe|tak)){{0,3}} (?:ba+q?ki|due|pending|atke|phase|fase|phanse|fanse)(?: (?:hai|hain|h|he|hue|hi|pade)){{1,2}}(?! den[aei])|{_SUM} (?:wapas |vapas )?(?:lene|lena|milne|milna|a+ne|a+na)(?: \w+)?? ba+ki|"
        rf"(?:{_MEETHI}|en(?:noda|oda)? {_KAASU}|{_KAASU}){_FILL_TL} (?:avar|avan|avanga|avaru|unga|ungal|courier|delivery)(?: ?\w+)?? ?(?:kit+a|kita|kitte|idam)",
        rf"(?:उसी|उस|उसके|उनके|(?:कूरियर|डिलीवरी)(?: \S+)?)(?: के)?(?: ही)?(?: के)? पास(?: {_HW})?? {_MERA_HI}{_LINK_HI} {_PAISA_HI}|(?:அவர்|அவரு|அவன்|அவங்க|டெலிவரி|கூரியர்){_T}(?: {_T})?? ?(?:கிட்ட|இடம்|ிடம்) (?:என்|என்னோட|எங்க) {_KAASU_TA}|"
        rf"{_MERA_HI}{_LINK_HI} {_PAISA_HI}{_FILL_HI} (?:उसी|उस|उसके|उनके|उन|आप|आपके|तुम्हारे|(?:कूरियर|डिलीवरी)(?: \S+)?)(?: के)?(?: ही)?(?: के)? पास|"
        rf"{_MERA_HI}{_LINK_HI} {_PAISA_HI}(?: (?:अभी|भी|तो|उस पर|उससे|आपसे|तक)){{0,3}} (?:बाकी|बाक\u093c?ी|अटके|फंसे|फँसे)(?: (?:हैं|है|हुए|ही|पड़े)){{1,2}}(?! देन[ाे])|"
        rf"(?:{_MEETHI_TA}|{_KAASU_TA}){_T}{_FILL_TA} (?:அவர்|அவரு|அவன்|அவங்க|உங்க|டெலிவரி|கூரியர்){_T}(?: {_T})?? ?(?:கிட்ட|இடம்|ிடம்)|{_KAASU_TA}{_FILL_TA} {_MEETHI_TA}{_T}(?: {_TW})?? வரணும்|{_MEETHI_TA}{_T}{_FILL_TA} வரணும்"), ""),
]

# -- "where is my change?" ----------------------------------------------------------------

_WHEN = r"(?:where(?:'s| is| are| did| has)?|when(?: will| can| do| shall| would| are| is|'ll)?|what about|how about|how (?:do|can|will|to)|why)"
_WANT = r"(?:return|refund|give|pay|send|want|need|get|asking for|waiting for|expect\w*|demand\w*|claim\w*)"
_DEDO = rf"(?:(?:(?:{_WAPAS}|mujhe|mujhko|hame|jaldi|please|pls|plz|aaj|abhi|to|ab|hi|sir|bhai|bhaiya) ){{0,3}}(?:de do|dedo|do|dein|dijiye|dijiyega|de dijiye|lauta\w*|chah?iy?e|cha?iye|dila\w*|dilwa\w*|bhej\w*|karo|kijiye|karwa\w*|kar do|kardo|kab|kaha+n?|kidhar|kaun (?:deg[ai]|denge)))"
_DEDO_HI = rf"(?:(?:(?:{_WAPAS_HI}|मुझे|मुझको|हमें|जल्दी|प्लीज़?|आज|अभी|तो|अब|ही|सर|भाई|भैया) ){{0,3}}(?:दे दो|दो|दें|दीजिए|दीजिये|दे दीजिए|लौटा\S*|चाहिए|दिला\S*|दिलवा\S*|भेज\S*|करो|कीजिए|करवा\S*|कर दो|कब|कहाँ|कहां|किधर|कौन (?:देग[ाी]|देंगे)))"
_THAANGA = r"(?:eng[ae]|epp?[ao]|epp[ou]dhu|epp[ou]thu|ve[nh]?[ndu]+m|venu|tha+n?ga|kudu(?:nga|ngo)|kod[ua](?:nga|ngo)|th?arun?[uo]m|tharuv\w+|kidaik+u\w*|varum|thirup+i \w+)"
_THAANGA_TA = r"(?:எங்க|எங்கே|எப்போ|எப்ப|எப்போது|வேணும்|வேண்டும்|தாங்க|குடுங்க|கொடுங்க|தரணும்|தருவீங்க|தருவாங்க|கிடைக்கும்|வரும்|வரணும்|திருப்பி (?:தா|கு|கொ)\S*)"

_WANTS_IT = [
    (rx(rf"{_WHEN}(?: (?:i|we|you|he|they|get|give|giving|return|returning|going to|receive|pay|send|be|back|collect|the courier)){{0,5}}(?: (?:my|our)(?: \w+)?? (?:{_DUE})| (?:the|my) (?:balance|remaining|rest|change)(?! (?:of|in|to|for)(?! {_SUM})))|where(?:'s| is| has| did) my (?:{_CASH})|"
        rf"{_WANT}(?: (?:back|me|us|please|only|just|him|to)){{0,3}} (?:my|our)(?: own)?(?: {_BAKI})?(?: (?:of|{_CASH}))? ?(?:{_REST}|{_SUM}|change)(?! (?:ready|note|in|of|to|request)(?![a-z]))|(?:my|our) (?:\w+ )?(?:{_DUE})(?: (?:rupees|rs|money|amount))? back(?! (?:to|at|in|on|home)(?![a-z]))|"
        rf"{_THEIRS}{_FILL} (?:{_DEDO}|{_WAPAS} mil\w+)|(?:{COINS}|change|{_SUM}) {_WAPAS} (?:karo|kar do|kardo|kijiye|do|dedo|de do|dijiye)|"
        rf"(?:{_THEIRS}|{_PAISA})(?: \w+)?? (?:{_WAPAS} (?:kar ?ne|den?e|dil\w+)|lauta ?ne|dil(?:a|wa)\w*)(?: (?:ko|ke liye))?(?: \w+)?? (?:bol\w*|kah\w*|keh\w*|do|dijiye|dena)|{_PAISA} {_WAPAS} dil(?:a|wa)\w*|"
        rf"(?:{_MEETHI}(?: {_KAASU})?|en(?:noda|oda|akku|aku)? {_KAASU}){_FILL_TL} {_THAANGA}",
        rf"{_THEIRS_HI}{_FILL_HI} (?:{_DEDO_HI}|{_WAPAS_HI} मिल\S+)|(?:{COINS_HI}|{_SUM}) {_WAPAS_HI} (?:करो|कर दो|कीजिए|दो|दे दो|दीजिए)|"
        rf"(?:{_THEIRS_HI}|{_PAISA_HI})(?: {_HW})?? (?:{_WAPAS_HI} (?:करने|देने)|लौटाने)(?: (?:को|के लिए))?(?: {_HW})?? (?:बोल\S*|कह\S*)|{_PAISA_HI} {_WAPAS_HI} दिल(?:ा|वा)\S*|"
        rf"(?:{_MEETHI_TA}{_T}(?: {_KAASU_TA}{_T})?|(?:என்|என்னோட|எங்க|எனக்கு) {_KAASU_TA}{_T}){_FILL_TA} {_THAANGA_TA}"), "now"),
]

# -- "he gave me 50 less", "he will bring it later" -----------------------------------------

_ONLY = r"(?:only|just|sirf|bas|keval|kewal|khali|mat+um)"
_ANY_SUM = rf"(?:{_SUM}|\d{{1,3}} ?(?:rs|rupees?|rupa?ye?|rupiya+|/-))"
_BAD, _BAD_HI, _BAD_TA = r"(?:fake|torn|wrong|cut|old|dirty|damaged|nakli|jali|jaali|phat[aei]|fat[aei]|kat[aei]|kizh?inj\w*)", "(?:नकली|जाली|फटा|फटे|कटा|कटे|गलत|ग़लत)", "(?:கள்ள|கிழிஞ்ச|கிழிந்த|செல்லாத)"
_SAID, _LATER = r"(?:said|says|told|promised|promises|saying|bol[aei]\w*|kaha|keh\w*|sonna\w*|solli\w*)", r"(?:later|tomorrow|next time|afterwards|after some time|ba+d m[aei]i?n?|ba+d|kal|parso|agli ba+r|ap+u?ram|ap+u?ro\w*|naal?aik+u|piragu)"
_LESS = [
    (rx(rf"(?:gave|returned|paid|refunded|handed)(?: (?:me|us|back)){{0,2}} {_ONLY}(?: back)? {_ANY_SUM}|only (?:gave|returned|paid|refunded)(?: (?:me|us|back)){{0,2}} {_ANY_SUM}|(?:gave|given|returned|handed)(?: (?:me|us|back)){{0,2}}(?: an?| some)? {_BAD}(?: \w+)?? (?:notes?|change|money|currency|{COINS}|{_SUM})|{_BAD}(?: (?:hua|hue|purana|purane))? (?:notes?|pais[ae]|{COINS}|{_SUM})(?: \w+){{0,2}}? (?:de ?ga?y[ae]|de diy[ae]|diy[ae]|diye|pakda\w*|thama\w*|kudu[tc]\w*|kodu[tc]\w*)|got(?: back)? {_ONLY} {_SUM} back|got back {_ONLY} {_SUM}|"
        rf"(?:gave|returned|given|paid)(?: (?:me|us|back|the|change|balance)){{0,3}} {_SUM} (?:less|short|instead of)|(?:gave|returned|given)(?: (?:me|us|back)){{0,2}} (?:less|wrong|short|incomplete) (?:change|money|balance|amount|cash)|short ?chang\w+|"
        rf"(?:the |my )?change (?:was|is) (?:less|short|wrong|incomplete|not (?:full|correct|enough|complete))|(?:took|charged|collected)(?: (?:me|from me|us))? {_SUM} (?:instead of|for an?|for {_SUM}|against)|over ?charged|"
        rf"{_ONLY} {_SUM}(?: \w+)?? (?:{_WAPAS}|diy[ae]|diye|mil[ae]|lauta\w*)|(?:{_SUM}|pais[ae]) kam (?:diy[ae]|diye|lauta\w*|{_WAPAS}|mil[ae]|de)|kam (?:pais[ae]|{_SUM}) (?:diy[ae]|diye|lauta\w*|{_WAPAS}|mil[ae])|"
        rf"(?:(?:{_SUM}|pais[ae]) (?:zya+da|jya+da|jada|extra|faltu)|(?:zya+da|jya+da|jada|extra|faltu) (?:pais[ae]|{_SUM}))(?: \w+)?? (?:le|liy[ae]|liye)|ki jagah {_SUM}(?: \w+)?? (?:le|liy[ae]|liye)|"
        rf"{_SUM} (?:mat+um|mattum) (?:th?irup+i|k[ou]du\w*|than\w*)",
        rf"{_BAD_HI}(?: (?:हुआ|हुए|पुराना))? (?:नोट|पैस[ाे]|{COINS_HI}|{_SUM})(?: {_HW}){{0,2}}? (?:दे ?गय[ाे]|दे दि[याए]+|दि[याए]+|पकड़ा\S*|थमा\S*)|{_BAD_TA} (?:நோட்டு?|{_KAASU_TA}){_T}(?: {_TW})?? (?:குடு|கொடு|தந்)\S*|"
        rf"(?:सिर्फ़|सिर्फ|केवल|बस) {_SUM}(?: {_HW})?? (?:{_WAPAS_HI}|दि[याए]+|मिल[ाे]|लौटा\S*)|(?:{_SUM}|पैस[ाे]) कम (?:दि[याए]+|लौटा\S*|{_WAPAS_HI}|मिल[ाे])|(?:{_SUM}|पैस[ाे]) (?:ज़्यादा|ज़्यादा|ज्यादा|एक्स्ट्रा|फालतू)(?: {_HW})?? (?:ले|लि[याए]+)|(?:ज़्यादा|ज़्यादा|ज्यादा) पैसे (?:ले|लि[याए]+)|की जगह {_SUM}(?: {_HW})?? (?:ले|लि[याए]+)|"
        rf"{_SUM} (?:மட்டும்|தான்) (?:திருப்பி|குடு|கொடு|தந்)\S*|{_SUM}{_FILL_TA} (?:குறைவா|கம்மியா) ?(?:குடு|கொடு|தந்)\S*"), "his"),
    (rx(rf"{_SAID}(?: (?:that|he|she|they|will|would|'ll|he'll|to|me|us|i|i'll|ki|ke)){{0,5}} (?:bring|give|return|send|pay|get|hand|drop|come (?:back )?with)(?: (?:me|us|back|over)){{0,2}} (?:the |my |our )?(?:{_REST}|my change|{_SUM})|"
        rf"{_SAID}(?: (?:that|he|she|they|will|would|he'll|to|me|us|i|i'll)){{0,5}} (?:bring|give|return|send)(?: (?:me|us|back)){{0,2}} (?:the |my )?change (?:back|{_LATER})|"
        rf"(?:{_THEIRS}|{_BAKI}){_FILL} {_LATER}(?: \w+){{0,2}}? (?:deg[ai]|denge|de ?deg[ai]|de denge|det[aei]|lauta\w*|la+y?eg[ai]|bol[aei]|kaha)|{_SAID}(?: \w+){{0,2}}? (?:{_THEIRS}|{_BAKI}){_FILL} (?:d(?:u|oo|un)n?g[ai]|deg[ai]|denge|det[aei]|lauta\w*|la(?:u|oo|un)n?g[ai]|la+y?eg[ai]|la (?:deg[ai]|du\w+)|de d\w+)|(?:{_THEIRS}|{_BAKI}|{COINS}|{_PAISA}){_FILL} {_LATER}(?: \w+){{0,2}}? (?:d(?:u|oo|un)n?g[ai]|deg[ai]) (?:bol|keh|kah)\w*|{_THEIRS}{_FILL} (?:(?:den[ei]|lauta ?ne|la+ne) wal[ae]|de ja(?:y?enge|y?eg[ai]|ung[ai]))|{_NE}(?: \w+){{0,2}}? {_PAISA} (?:den[aei]|lauta\w+) th[aei]|"
        rf"{_MEETHI}{_FILL_TL} {_LATER}(?: \w+){{0,2}}? (?:thar|kudu|kodu)\w*",
        rf"(?:{_THEIRS_HI}|बाकी){_FILL_HI} (?:बाद में|बाद मे|कल|परसों|अगली बार)(?: {_HW}){{0,2}}? (?:देग[ाी]|देंगे|दे देग[ाी]|देत[ाे]|लौटा\S*|लाएगा|बोल\S*|कह\S*)|(?:बोल[ाे]|कहा|कह\S*)(?: {_HW}){{0,2}}? (?:{_THEIRS_HI}|बाकी){_FILL_HI} (?:दूँगा|दूंगा|देग[ाी]|देंगे|देत[ाे]|लौटा\S*|लाऊ[ँं]गा|लाएगा)|{_THEIRS_HI}{_FILL_HI} (?:(?:देने|लौटाने|लाने) वाल[ाे]|दे जाए[ँं]?ग[ाेी]|दे जायेंगे)|{_NE_HI}(?: {_HW}){{0,2}}? {_PAISA_HI} (?:देन[ाेी]|लौटा\S+) थ[ाेी]|"
        rf"{_MEETHI_TA}{_T}{_FILL_TA} (?:அப்புறம்|பிறகு|நாளைக்கு|நாளை|அடுத்த தடவை?)(?: {_TW}){{0,2}}? (?:தர|தரு|குடு|கொடு)\S*"), ""),
]

# -- "he cheated me", "money gone, parcel gone", "get my money back from him" -----------------

_US = r"(?:me|us|my (?:wife|husband|mother|father|mom|mum|dad|brother|sister|son|daughter|parents))"
_MUJHE = r"(?:mujhe|mujhko|mujse|mujhse|mere ?ko|mereko|hame?|hamko|humko|hume)"
_CHEATED = r"(?:cheated|scammed|fooled|robbed|looted|conned|duped|tricked|swindled|ripped)"
_GONE, _GONE_HI = r"(?:chal[ae] |doob |dub )?(?:ga?y[ae]|gya|gye)", "(?:चल[ाे] |डूब )?(?:गय[ाे]|गए)"
_WITHOUT_IT = [
    (rx(rf"(?<!be )(?<!being )(?<!get )(?<!not ){_CHEATED} (?:{_US}(?: off)?|of (?:my |rs\.? ?)?(?:{_SUM}|{_CASH}))|"
        rf"{_MUJHE}(?: \w+){{0,3}}? (?:loot|lut|thag|ullu bana|bewa[kq]oo?f bana|bevkoof bana) ?(?:li[yae]+|diy[ae]|ga?y[ae]|gya|ke|kar)|(?:thag|loot|lut) li[yae]+(?! (?:to|toh)(?![a-z]))|(?:chu+na|choona) laga ?(?:ya|ye|diy[ae]|ga?y[ae]|gya|ke|kar)|dhokh?a (?:de )?(?:diy[ae]|kiy[ae]|hua)(?! (?:to|toh)(?![a-z]))|"
        rf"e+ma+t(?:h|r|hr)?i(?:t+[aeiu]|n+[aeiu]|t+u)\w*",
        rf"(?:ठग|लूट) ?(?:लि[याए]+|गय[ाे]|के|कर)|चूना लगा\S*|धोखा (?:दे )?(?:दि[याए]+|कि[याए]+|हुआ)|(?:बेवकूफ|बेवकूफ़|उल्लू) बना ?(?:दि[याए]+|गय[ाे]|के|कर)|ஏமா(?:த்தி|ற்றி)(?:ட்ட|ட்டு|ன|னா){_T}"), "his"),
    (rx(rf"(?:money|cash|{_SUM})(?: (?:is|are|has|have|all|also|too|both))* (?:gone|lost)(?! (?:from|up|out))|lost (?:my |the |both (?:my |the )?)(?:money|cash|{_SUM})|(?:pais[ae]|pese|rupa?y[ae]|cash|{_SUM})(?: (?:bhi|hi|to|mere|sab|pure)){{1,2}} {_GONE}|"
        r"(?:ka+s|pana|pan)(?:um|u|am|mum|amum)? po+(?:chu|chi|yid\w*|id\w*|yir\w*)",
        rf"(?:पैस[ाे]|रुपय[ाे]|रुपए|कैश|{_SUM})(?: (?:भी|ही|तो|मेरे|सब|पूरे)){{1,2}} {_GONE_HI}|(?:காசு|காசும்|பணம்|பணமும்) போ(?:ச்சு|யிடுச்சு|யிருச்சு|ய்டுச்சு|யிட்டது)"), "gone"),
    (rx(rf"made (?:me|us) pay|{_PAISA} (?:apn[iey] )?(?:jeb|pocket) me?i?n? (?:rakh|da+l) ?(?:ke|kar|li[yae]+|diy[ae]) (?:wo |vo |woh )?(?:nik|chal|bha+g|ga?y)\w*|{_PAISA} (?:dak+a+r|hadap|kha|ha[zj]a+m(?: kar)?|gatak|nigal|ud+a) ?(?:ga?y[ae]|gya|gye)|(?:pur[aei]|poor[aei]|sab|sar[aei])(?: hi)? (?:le (?:ga?y[ae]|gya|liy[ae])|rakh liy[ae])|short (?:of|by) {_SUM} (?:because of|due to|thanks to)|(?:put|puts|kept|stuffed|slipped)(?: \w+){{0,4}}? in(?:to)? (?:his|their|her|own) (?:own )?(?:pocket|bag|wallet)|{_SUM}(?: (?:to|wapas|vapas|hi|bhi|abhi|jaldi)){{0,3}} (?:do|de do|dedo|dijiye|chah?iy?e|lautao|dilwao)(?: (?:na|to))? mere|"
        rf"hold(?:s|ing)? (?:on ?to |back )?(?:my|our) (?:\w+ )??(?:{_DUE}|{_CASH})|(?:{_BAKI}{_LINK} {_PAISA}){_FILL} (?:usi|us|uske|un|unke|unhi|a+p|a+pke|(?:courier|delivery)(?: \w+)?|ladk[ae]|band[ae])(?: ?k[eiy])?(?: hi)?(?: ke)? ?pa+s|"
        rf"na(?: to)? (?:parcel|order|sa+ma+n|packet)(?: (?!chah)\w+)?? (?:aur )?na(?: hi)? (?:pais\w+|cash|chh?utta|refund)|na(?: to)? pais\w+(?: \w+){{0,2}}? na(?: hi)? (?:parcel|order|sa+ma+n|packet)|"
        rf"(?:ka+sum|panamum|panamu+m)(?: \w+)?? {_THARALA}|hisa+b(?: (?:bhi|to|hi|abhi))? (?:{_NAHI} (?:kiy[ae]|diy[ae]|hua)|ba+ki)",
        rf"{_PAISA_HI} (?:अपनी )?(?:जेब|पॉकेट) (?:में|मे) (?:रख|डाल) ?(?:के|कर|लि[याए]+|दि[याए]+) (?:वो )?(?:निक|चल|भाग|गय)\S*|{_PAISA_HI} (?:डकार|हड़प|खा|ह[जज़]म(?: कर)?|गटक|निगल|उड़ा) ?(?:गय[ाे]|गए)|(?:पूर[ाेी]|सारे|सब)(?: ही)? (?:ले (?:गय[ाे]|गए|लि[याए]+)|रख लि[याए]+)(?! हैं)|(?<![\u0900-\u0963])ना?(?: तो)? (?:पार्सल|ऑर्डर|सामान)(?: {_HW})?? (?:और )?ना?(?: ही)? (?:पैस[ाे]|कैश|छुट्ट)|(?<![\u0900-\u0963])ना?(?: तो)? पैस[ाे](?: {_HW}){{0,2}}? ना?(?: ही)? (?:पार्सल|ऑर्डर|सामान)|हिसाब(?: (?:भी|तो|ही|अभी))? (?:{_NAHI_HI} (?:कि[याए]+|दि[याए]+|हुआ)|बाकी)|"
        rf"(?:காசும்|பணமும்)(?: {_TW})?? {_THARALA_TA}"), "his"),
    (rx(rf"(?:get|recover|take|collect|claim)(?: (?:me|us|back)){{0,2}} (?:my|our) (?:own )?(?:{_CASH}|{_SUM}|{_REST}|change)(?: back)? from (?:him|her|them|that|(?:the|your) (?:courier|delivery|boy|rider|driver|guy|man|agent))|"
        rf"{_MERA} (?:pais[ae]|pese|rupa?y[ae]|cash|{_SUM})(?: (?:usse|unse|courier se|{_WAPAS})){{0,2}} (?:dil(?:a|wa)\w*|mangwa\w*|nikalwa\w*)|"
        rf"(?:usse|us se|bill se|amount se|mrp se|{_SUM} se) (?:zya+da|jya+da|jada)(?: (?:paise?|paisa|rupa?ye|{_SUM}))? (?:le )?(?:li[yae]+|vasool\w*|wasool\w*)|{_SUM} ?(?:k?ku|ukku)(?: \w+)?? {_SUM} va+n?gi(?:t+|n)\w*|"
        rf"(?:took|charged|collected|taken)(?: (?:me|us|from me|money|cash|{_SUM})){{0,3}} more than (?:the|my|it|what|{_SUM})|"
        rf"(?:no|(?:did|does|do|had) ?n'?t have|did not have|had not|without)(?: (?:any|the))? change(?: \w+){{0,4}}? kept (?:it|all|everything|the (?:rest|full|whole|entire|note|money|cash))(?! (?:ready|aside|with me))",
        rf"{_MERA_HI} (?:पैस[ाे]|रुपय[ाे]|रुपए|{_SUM})(?: (?:उससे|उनसे|{_WAPAS_HI})){{0,2}} (?:दिल(?:ा|वा)\S*|मंगवा\S*|मँगवा\S*)|(?:उससे|बिल से|{_SUM} से) (?:ज\u093c?्यादा)(?: (?:पैसे|रुपये|रुपए))? (?:ले )?(?:लि[याए]+|वसूल\S*)|(?:पूरे|सारे|सब)(?: के सब)? पैसे रख लि[याए]+(?! हैं)|"
        rf"{_SUM} ?க்கு(?: {_TW})?? {_SUM} வாங்கி(?:ட்ட|ன|னா){_T}|(?:என்|என்னோட|எங்க) (?:காச|காசை|பணத்த|பணத்தை){_T} (?:வாங்கி|திருப்பி) (?:குடு|கொடு|தா|தர){_T}"), ""),
    (rx(r"(?:paid|sent|transferred|scanned|gpayed|did)(?: \w+){0,5}? (?:to |on |in |into )?(?:his|her|(?:the )?(?:courier|delivery|rider|driver|boy|guy|man)(?: \w+)?'s) (?:own |personal |private )*(?:qr|upi|g ?pay|google pay|phone ?pe|paytm|account|number|scanner)(?: code)?|"
        r"(?:uske|unke|(?:courier|delivery|rider)(?: \w+)? ke) (?:apne |khud ke |personal |private )*(?:qr|upi|g ?pay|google pay|phone ?pe|paytm|account|number|scanner)(?: code)? (?:pe|par|me|mein|ko)(?: \w+){0,4}? (?:kar ?di?y[ae]|kardi[yae]+|kiy[ae]|kiye|bhej ?diy[ae]|bhej[ae]|bheje|da+l ?diy[ae]|da+l[ae]|diy[ae]|diye)",
        r"(?:उसके|उनके|(?:कूरियर|डिलीवरी)(?: \S+)? के) (?:अपने |खुद के |पर्सनल )*(?:क्यूआर|यूपीआई|नंबर|खाते|अकाउंट|फोन ?पे|गूगल पे|जीपे)(?: कोड)? (?:पर|पे|में|को)(?: \S+){0,4}? (?:कर दि[याए]+|कि[याए]+|भेज\S*|डाल\S*|दि[याए]+)"), ""),
    (rx(rf"(?:bina|bagair|bagher)(?: (?:mere|mera|hamare|mujhe))?? (?:(?:{_THEIRS}|{_BAKI}|{COINS}|change)(?: \w+)?? (?:diy[ae]|diye|lauta\w*|kiye)|{_PAISA} (?:{_WAPAS} (?:diye|kiye)|lauta\w*)|{_PAISA} diye (?:hi )?(?:wo |vo |woh )?(?:chal|bha+g|nik|ga?y))|"
        rf"(?:{COINS}|change|{_MEETHI}|{_KAASU}){_FILL_TL} (?:th?ar|k[ou]d+uk+)a+ma\w*(?: \w+)?? (?:po|kel|kil|o+d|esc)\w+",
        rf"(?:बिना|बगैर)(?: (?:मेरे|मेरा|हमारे|मुझे))?? (?:(?:{_THEIRS_HI}|{_BAKI_HI}|{COINS_HI})(?: {_HW})?? (?:दि[याए]+|लौटा\S*|कि[याए]+)|{_PAISA_HI} (?:{_WAPAS_HI} (?:दि[याए]+|कि[याए]+)|लौटा\S*)|{_PAISA_HI} दि[याए]+ (?:ही )?(?:वो |वह )?(?:चल|भाग|निक|गय))|"
        rf"(?:{COINS_TA}|{_MEETHI_TA}|{_KAASU_TA}){_T}{_FILL_TA} (?:தர|குடுக்க|கொடுக்க)ாம\S*(?: {_TW})?? (?:போ|கிளம்|கெளம்|ஓடி|எஸ்){_T}"), "his"),
]

# -- "he took the money, and no parcel" -----------------------------------------------------

_BOX, _BOX_HI, _BOX_TA = r"(?:parcel|order|package|packet|product|item|delivery|goods|stuff|sa+ma+n|ma+l)", "(?:पार्सल|सामान|ऑर्डर|आर्डर|पैकेट|डिलीवरी)", "(?:பார்சல்|ஆர்டர்|பொருள்)"
_HIM = r"(?:him|her|them|(?:(?:the|your|that|this|ur) )?(?:courier|delivery|rider|driver|agent|boy|guy|fellow|bhaiya)(?: (?:boy|guy|man|person|partner|agent|fellow|wal[ae]))?)"
_USKO = r"(?:usko|use|unko|unhe|isko|inko|a+pko|(?:courier|delivery|rider|driver|bande|ladke|bhaiya|a+dmi|uske|a+pke)(?: \w+){0,2}? ko)"
_USKO_HI = r"(?:उसको|उसे|उनको|उन्हें|इसको|आपको|(?:कूरियर|डिलीवरी|राइडर|बंदे|लड़के|भैया|आदमी|आपके)(?: \S+){0,2}? को)"
_KITTA = r"(?:avar|avaru|avan|avanga|unga|courier|delivery)(?: ?\w+)?? ?(?:kit+a|kita|kitte|idam)"
_KITTA_TA = rf"(?:அவர்|அவரு|அவன்|அவங்க|உங்க|டெலிவரி|கூரியர்){_T}(?: {_T})?? ?(?:கிட்ட|இடம்|ிடம்)"
_GAVE_HI, _GAVE_TL, _GAVE_TA = r"(?:दे दि[याए]+|दि[याए]+|दी|पकड़ा\S*|थमा\S*)", r"(?:kudu[tc]\w+|kodu[tc]\w+|than[dt]h?\w+)", r"(?:குடுத்|கொடுத்|தந்)[\u0B80-\u0BFF]*"
_MYSELF = "".join(f"(?<!{verb} )" for verb in ("nikal", "nikaal", "nikl", "karwa", "karva", "kara", "kar", "mangwa", "manga", "mang", "bana", "gin", "jod", "udhaar", "udhar", "jama", "dekh", "rakh"))
_MYSELF_HI = "".join(f"(?<!{verb} )" for verb in ("निकाल", "निकलवा", "करवा", "करा", "कर", "मंगवा", "मँगवा", "मंगा", "बना", "गिन", "जोड़", "जमा", "उधार", "देख", "रख"))  # "I have withdrawn the money", "I got change"
_LIYA = rf"(?:{_MYSELF}(?:liy[ae]|liye)|(?<!udhaar )(?<!udhar )le li[yae]+|le ga?y[ae]|le gy[ae]|rakh li[yae]+|vasool\w*|wasool\w*|collect kar\w* li[yae]+|collect ki[yae]+)"
# The parcel did not come, or nobody would write to them. So whoever took the money has it still, and no more has to be said.
_TOOK = rx(rf"with (?:my|our)(?: \w+)?? (?:{_SUM}|{_CASH})|(?:took|(?<!have )(?<!'ve )(?<!to )(?:collected|grabbed|snatched|accepted)|(?:has|had|'s|he|she|(?:they|you|guys|people)(?: have)?|guy|boy|man) (?:taken|got|received)){_MY}(?: from me)? (?:{_SUM}|{_CASH})|"
           rf"(?<!no )(?<!any )(?<!the )(?:the )?(?:{_CASH}|{_SUM})(?: (?:was|were|has been|have been|had been|got|already|all|fully|also|just|once|twice)){{0,3}} (?:collected|taken)(?! (?:care|at|on|when|if|out|from (?:my|the|atm)))|"
           rf"{_PAISA}{_FILL} {_LIYA}(?! nah)|{_KAASU}{_FILL_TL} (?:va+n?gi|eduth?u?k?i?|p[ui]d[ui]n?gi)(?:t+a+|n+a+|k+it+a+)\w*|{_KAASU}{_FILL_TL} (?:vasool|wasool|collect) pan+i\w*(?: po\w+)?",
           rf"{_PAISA_HI}{_FILL_HI} (?:(?<!उधार )ले लि[याए]+|{_MYSELF_HI}लि[याए]+|ले गय[ाे]|रख लि[याए]+|वसूल\S*)(?! नहीं)|{_KAASU_TA}{_T}{_FILL_TA} (?:(?:வாங்கி|எடுத்து|புடுங்கி|பிடுங்கி)(?:ட்டா|னா|க்கிட்டா|கிட்டா){_T}|(?:வசூல்|கலெக்ட்) (?:பண்ணி|செஞ்சு|செய்து)(?!ட்டே){_T}(?: போ{_T})?)")
_GAVE_HIM = rx(rf"(?:gave|given|paid|handed)(?: (?:over|back))? {_HIM}(?:{_MY}(?: \w+)?? (?:{_SUM}|{_CASH}))?|(?:gave|given|paid|handed)(?: over)?{_MY} (?:{_SUM}|{_CASH})(?: (?:in cash|cash|over|already))? to {_HIM}|"
               rf"{_USKO}{_FILL} {_PAISA}{_FILL} (?:de diy[ae]|de diye|diy[ae]|diye|di|pakda\w*|thama\w*)|{_PAISA}{_FILL} (?:de diy[ae]|de diye|diy[ae]|diye|pakda diy[ae]|thama diy[ae])(?: (?:tha|the|hai|hain|h|maine|bhi))* {_USKO}|{_PAISA} {_USKO} (?:de diy[ae]|de diye|diy[ae]|diye|pakda\w*|thama\w*)|"
               rf"{_KITTA}{_FILL_TL} {_KAASU}{_FILL_TL} {_GAVE_TL}|{_KAASU}{_FILL_TL} {_KITTA}(?: \w+)?? {_GAVE_TL}",
               rf"{_USKO_HI}{_FILL_HI} {_PAISA_HI}{_FILL_HI} {_GAVE_HI}|{_PAISA_HI} {_USKO_HI} {_GAVE_HI}|{_KITTA_TA}{_FILL_TA} {_KAASU_TA}{_T}{_FILL_TA} {_GAVE_TA}|{_KAASU_TA}{_T}{_FILL_TA} {_KITTA_TA}(?: {_TW})?? {_GAVE_TA}")
# These can also be what he shall do ("take the money and give me the parcel"), or be paid to somebody else: they need more beside them.
_PAID = rx(rf"(?:taking|taken|got|received|gave|given|paid|handed)(?: (?:you|your \w+|the \w+|to|over|in|by)){{0,4}}{_MY} (?:{_SUM}|{_CASH})|"
           rf"{_PAISA}{_FILL} (?:le ?ke|leke|le ?ka?r|len[ae] ke ba+d|de diy[ae]|de diye|diy[ae]|diye)(?! nah)|{_KAASU}{_FILL_TL} (?:va+n?g(?!a+m|ala|ave|anu|a (?:po|va|ma)|ik+)\w+|edu[tc]h?\w+|kudu[tc](?!h?a+l?(?![a-z]))\w+|kodu[tc](?!h?a+l?(?![a-z]))\w+|kat+i(?:t+e|n+e|y)\w*)",
           rf"{_PAISA_HI}{_FILL_HI} (?:लेकर|लेके|ले के|ले कर|लेने के बाद|दे दि[याए]+|दि[याए]+)(?! नहीं)|{_KAASU_TA}{_T}{_FILL_TA} (?:வாங்கி(?!க்)|எடுத்து(?!க்கோ)|குடுத்|கொடுத்|கட்டி){_T}")
_HAVE_IT = re.compile(r" (?:hai|hain|hu|hun|hoon|h|he)(?![a-z])| (?:हैं|है|हूँ|हूं)")
_I_PAID = re.compile(r"gave|given|paid|handed|di[yae]|दि|दी|(?:குடு|கொடு)த்|கட்டி|k[ou]dut|kat+i")
_ALL_WELL = rx(rf"(?<!not )(?<!n't )(?<!nt )(?<!never )(?:got|received|have|has|took|collected|gave(?: me| us)?|given(?: me| us)?|handed(?: me| us)?(?: over)?|delivered)(?: (?:the|my|our|me|us|it|also|already)){{0,3}} {_BOX}|(?<!no ){_BOX}(?: (?:was|is|has been|got|already)){{0,2}} (?:received|delivered|given|reached)(?! (?:but|to someone))|"
               rf"{_BOX}(?: \w+)?? (?:mil ga?y\w|mil gya|mila hai|aa ga?y\w|le li\w+|de diya|de ga?y\w)|{_BOX}(?: \w+)?? (?:va+n?git+e\w*|vandh?[iu]\w*|kid[ae]i[cs]h?\w*|kudut+\w*)|(?:chh?utta|change|balance|baki\w*(?: pais\w)?)(?: (?:bhi|to))? (?:de diy[ae]|mil ga?y[ae]|diya tha)|"
               rf"(?<!not )(?<!n't )(?<!never )(?:gave|given|returned)(?: (?:me|back|the|my|full|exact|correct|us)){{0,4}} (?:change|balance|{COINS})(?! (?:less|short|{_SUM}))",
               rf"{_BOX_HI}(?: {_HW})?? (?:मिल गय[ाी]|मिला है|आ गय[ाी]|ले लिया|दे दिया|दे गय[ाे])|(?:{COINS_HI}|बाकी(?: पैसे)?)(?: भी)? (?:दे दि[याए]+|मिल गए|मिल गया)|{_BOX_TA}{_T}(?: {_TW})?? (?:வாங்கிட்டே|வந்துடு|வந்துரு|வந்திடு|கிடைச்ச|கிடைத்த|குடுத்துட்ட|கொடுத்துட்ட){_T}")
_NO_PARCEL = rx(rf"{_NOT} (?:{_GIVEN}|{_GOT}|deliver(?:ed|ing)?|left|leaving){_MY} (?:{_BOX}|anything)|no (?:parcel|order|delivery|product|package)|"
                rf"{_BOX}(?: (?:was|is|were|are|has|have|had|also|still|even|itself|yet)){{0,3}} ?(?:not|never|n'?t)(?: (?:been|yet|even|ever|being|actually)){{0,2}} (?:{_GIVEN}|{_GOT}|delivered|c[ao]me|with me|here)|"
                rf"{_BOX}{_FILL} {_NAHI} (?:diy?[ae]?\w?|mil[ai]|kiy[ae]|a+y[aei]|de\w*|pah?u?n?ch\w*)|{_BOX}{_FILL_TL} {_THARALA}",
                rf"{_BOX_HI}{_FILL_HI} {_NAHI_HI} (?:दि[याए]+|मिल[ाी]|कि[याए]+|आ[याई]+|दे\S*|पहु\S*)|{_BOX_TA}{_T}{_FILL_TA} {_THARALA_TA}")
_NO_CHANGE = rx(rf"{_NOT} {_GIVEN}{_MY} change(?! (?:in|of|to) )|nothing (?:came|c[ao]me|was given|given|returned)(?: back)?|(?:{COINS}|change|{_SUM}){_FILL} {_NAHI} (?:diy[ae]|diye|mil[ae]|lauta\w*)|(?:{COINS}|change|{_SUM}){_FILL_TL} {_THARALA}",
                rf"(?:{COINS_HI}|{_SUM}){_FILL_HI} {_NAHI_HI} (?:दि[याए]+|मिल[ाे]|लौटा\S*)|(?:{COINS_TA}{_T}|{_SUM}){_FILL_TA} {_THARALA_TA}")
_PHONE_OFF = (rf"(?:switched|turned|switch) (?:it |his phone |the phone |phone |mobile )?off|phone (?:is |was )?off|not (?:picking|answering|attending|responding|reachable|taking)|no (?:sign|trace|news) of|block(?:ed)? me|"
              rf"(?:phone|call|mobile|number)(?: (?:bhi|hi|to|bh?i))? (?:band|off|{_NAHI} (?:uth|le|lag)\w*)")
_AND_LEFT = rx(r"(?:said (?:he|she|they|that he)(?:'ll| will| would|'d) (?:come|return|be|bring|give|get)|left|went (?:away|off|back|missing)|went|ran(?: away| off)?|disappeared|vanished|gone|escaped|fled|walked (?:away|off)|drove (?:away|off)|never (?:came|returned|turned|showed)|(?:did ?n'?t|did not|has ?n'?t|has not) (?:come|return|turn)\w*|not (?:come|returned)|"
               rf"{_PHONE_OFF}|(?:bha+g|ch[ae]l[ae]|nikal|ga+yab|fara+r)(?: ho)? ?(?:ga?y[ae]|gya|gye)?|(?:wapas |vapas |laut ?kar |phir |fir )?(?:a+ya|a+ye) (?:hi |bhi )?{_NAHI}|(?:wapas |vapas |phir |fir )?{_NAHI} (?:a+ya|a+ye|lauta)|po+i?t+a+\w*|po+na+\w*|(?:thirumb?i |thirup+i )?vara{_ILLA}|\w{{2,}}(?:t|n|th|k|r)a+(?:ru?|n|nga))",
               rf"(?:भाग|चल[ाे]|निकल|गायब|फरार)(?: हो)? ?(?:गय[ाे]|गए)|फ\u093c?ोन(?: भी)? (?:बंद|ऑफ|{_NAHI_HI} उठा)|(?:आया|आए) (?:ही |भी )?{_NAHI_HI}|{_NAHI_HI} (?:आया|आए|लौटा)|போ(?:ய்|யி)ட்டா\S*|போனா\S*|வர{_ILLA_TA}|\S+(?:ட்ட|ன்ன|ன|த்த|க்க|ந்த|ற|க)(?:ார்|ாரு|ான்|ாங்க){_T_END}|(?:போன்|ஃபோன்) (?:ஆஃப்|எடுக்க{_ILLA_TA})")
_ASKS = rx(r"(?:is|are|will|can|should|shall|do|does|would|could)(?: (?:the|my|it|he|she|they|you|cash|money|payment|amount)){1,2}(?: be)?(?: already)? (?:taken|collected|accepted|paid|given)|to be (?:taken|paid|collected|given)")  # "is cash collected at the door?"
_NOT_TAKEN = rx(r"(?:bina|bagair|without)(?: \w+){0,3}? (?:liy?e|taking|collecting|accepting)", rf"(?:बिना|बगैर)(?: {_HW}){{0,3}}? लिए")  # "he left without taking the money"
_ONLINE = rx(r"online|upi|g ?pay|google ?pay|phone ?pe|pay ?tm|net ?banking|card|account|bank|debited|deducted", "ऑनलाइन|यूपीआई|गूगल पे|फोन ?पे|पेटीएम|बैंक|खाते|ஆன்லைன்|யுபிஐ|ஜிபே|கூகுள் ?பே|போன் ?பே|பேங்க்|வங்கி")  # nobody of ours has that money

# -- "he went to get change, and never came back" --------------------------------------------

_FOR_CHANGE = rx(rf"(?:went|gone|left|stepped)(?: (?:out|off|away|back|down|somewhere|outside)){{0,2}} (?:to (?:get|bring|fetch|find|arrange|collect|take|break|look for)|for|saying)(?: (?:some|the|my|a|me|him|for|he|he'?ll|he'?d|will|would|get|bring|give|return|be back with|come back with)){{0,5}} (?:{COINS}|change)|"
                 rf"{_SAID}(?: (?:that|he|she|they|will|would|he'?ll|he'?d|to|me|us|i|i'?ll)){{0,5}} (?:be |come |get )?back (?:in \w+ \w+ )?with(?: (?:the|my|some))? (?:{_REST}|{COINS}|change)|"
                 rf"(?:{COINS}|change)(?: \w+){{0,2}}? (?:len[aei]|la+n[aei]|den[aei]|karwan[aei]|karan[aei]|tudwan[aei])(?: \w+){{0,3}}? (?:ga?y[ae]|gya|gye|nik[ae]?l\w*|bol\w*|keh\w*|kah\w*)|{_SAID}(?: \w+){{0,3}}? (?:{COINS}|change) (?:deg[ai]|denge|d(?:u|oo|un)n?g[ai])|"
                 rf"(?:{COINS}|change)(?: \w+){{0,2}}? (?:va+n?ga|edu[kt]+a|kond+u|ko+ndu|ma+th?a|mat+ha|th?ar\w+|kudu\w+)(?: \w+){{0,2}}? (?:po+n\w*|po+i\w*|son+\w*|sol+i\w*)",
                 rf"{COINS_HI}(?: {_HW}){{0,2}}? (?:लेन[ाेी]|लान[ाेी]|देन[ाेी]|करवाने|कराने|तुड़वाने)(?: {_HW}){{0,3}}? (?:गय[ाे]|गए|निकल\S*|बोल\S*|कह\S*)|(?:बोल[ाे]|कहा)(?: {_HW}){{0,3}}? {COINS_HI} (?:देग[ाी]|देंगे|दूँगा|दूंगा)|"
                 rf"{COINS_TA}{_T}(?: {_TW}){{0,2}}? (?:வாங்க|எடுக்க|எடுத்து|கொண்டு|மாத்த|மாற்ற|தர|தரே|குடுக்க|கொடுக்க){_T}(?: {_TW}){{0,2}}? (?:போன|போயி|போய்|சொன்ன|சொல்லி){_T}")
_NEVER_BACK = rx(rf"never (?:came|c[ao]me|returned|turned|showed|got back)|(?:did ?n'?t|did not|has ?n'?t|has not|hasnt|didnt) (?:come|return|turn|show)\w*|not (?:come|returned|back)|no (?:sign|trace|news) of|(?:still|been) (?:waiting|not)|(?:it'?s|its|it is|it has) been|(?:hours?|days?|week) (?:ago|now|already|over|passed)|vanished|disappeared|"
                 rf"ga+yab|fara+r|(?:a+ya|a+ye|lauta|laute)(?: (?:hi|bhi))? {_NAHI}|{_NAHI} (?:a+ya|a+ye|lauta|laute)|vara(?:ve|vum)? ?{_ILLA}|varala|varla|a+l(?:e|ey|ye)? (?:illa|ka+n\w*)|ka+n(?:om|ala|um)",
                 rf"(?:आया|आए|लौटा|लौटे)(?: (?:ही|भी))? {_NAHI_HI}|{_NAHI_HI} (?:आया|आए|लौटा|लौटे)|गायब|फरार|வர(?:வே|வும்)? ?{_ILLA_TA}|வரவே ?இல்ல|ஆளே ?(?:இல்ல|காண)|காணோம்|காணல")

# -- "I asked for the balance, and he left" ----------------------------------------------------

_ASKED_BACK = rx(rf"(?:asked|asking)(?: (?:him|her|them|the \w+))?(?: (?:for|about))(?: \w+){{0,2}}? (?:{_REST}|change)|(?:{_THEIRS}|{_BAKI}){_FILL} (?:ma+n?g[aei]|ma+n?gne|ma+n?gi)(?: (?:pe|par|to|toh))?|{_MEETHI}{_FILL_TL} ket+(?:a|en|adhu\w*|athu\w*)",
                 rf"(?:{_THEIRS_HI}|बाकी){_FILL_HI} (?:मा[ंँ]ग[ाेी]|मा[ंँ]गने)(?: (?:पर|पे|तो))?|{_MEETHI_TA}{_T}{_FILL_TA} கேட்ட(?:ா|ால்|ாலும்|ேன்|துக்கு|தும்|துக்கும்){_T_END}")

# A quick look first: there is money in it, and one of the words that these messages turn on.
_MONEY = re.compile(r"change|balance|balence|remaining|rest|money|cash|amount|amt|payment|pais|pese|rup|(?<![a-z])rs|₹|\d\d|chh?ut|khul|chill|sill|note|rakam|ba+q?k|bach|mee?[td]|mi[tdc]|pa+k+[iy]|ka+s[ua]|pana|hundred|thousand|sau|hazar|no+ru|ow[ei]|paid|loot|lut li|robbed|cheat|scam|fooled|conned|duped|tricked|swindl|ripped|thag|chu+na|choona|dhok|ullu|bewa|bevk|ema+t|hisa|made me pay|(?:z|j)ya+da l|"
                    r"ठग|लूट|चूना|धोखा|बेवकू|उल्लू|हिसाब|ஏமா|पैस|रुप|रु|रकम|कैश|नोट|छुट्ट|खुल|चिल्लर|चेंज|बाक|बच|बैल|सौ|हज|காச|பண|ரூ|தொகை|நோட்|சில்|சேஞ்|மீத|மிச்ச|மிஞ்ச|பாக்கி|பாலன்|பேலன்|நூ")
_NE_SAID = re.compile(rf"(?<![a-z]){_NE}(?![a-z])|{_NE_HI}")
_PART = re.compile(r"[.!?।\n;:]+|,(?!\d)|(?<![a-z])(?:and|but|aur|lekin|magar|phir|fir|because|since|kyunki|kyuki)(?![a-z])|और|लेकिन|मगर|फिर|क्योंकि|ஆனா(?:ல்)?(?![\u0B80-\u0BFF])")
_WITHOUT_DOT = re.compile(r"(?<![a-z])(rs|inr|no|rupees?)\. ?(?=\d)")


def kept_money(text: str) -> bool:
    """Do they say that the courier has money of theirs?"""
    text = _WITHOUT_DOT.sub(r"\1 ", normalise(text).lower())
    if not _MONEY.search(text):
        return False
    text = _NOT_TAKEN.sub(" ", text)
    will_pay, online, asks = bool(_WILL_PAY.search(text)), bool(_ONLINE.search(text)), bool(_ASKS.search(text))
    took, fetches, asked, parts = False, False, False, _PART.split(text)
    empty = any(_NO_PARCEL.search(part) or _NO_CHANGE.search(part) for part in parts)
    well = not empty and bool(_ALL_WELL.search(text))
    for part in parts:
        for pattern, about in _CLAIMS:
            for m in pattern.finditer(part):
                if about == "his" and not _his(part[:m.start()], m.group()):
                    continue  # "my wife kept the money ready"
                if not (will_pay if about == "now" else online if about == "gone" else False):
                    return True
        at = 0
        if (m := _TOOK.search(part) or _GAVE_HIM.search(part)) and _went_to_him(part, m) and (empty or not (will_pay or asks or well)):
            return True
        if not took and (m := _PAID.search(part)):
            took, at = _went_to_him(part, m), m.end()
        if took and (empty or (not well and _AND_LEFT.search(part, at))):
            return True
        at = 0
        if not fetches and (m := _FOR_CHANGE.search(part)):
            fetches, at = _his(part[:m.start()], m.group()), m.end()
        if fetches and _NEVER_BACK.search(part, at):
            return True
        at = 0
        if not asked and (m := _ASKED_BACK.search(part)):
            before = part[:m.start()]
            he_asks = m.group().startswith("ask") and _HE.search(before) and not _NOT_HIM.search(before)  # "he asked for 50 extra, and left"
            asked, at = not (_NE_SAID.search(before) or he_asks), m.end()
        if asked and not well and _AND_LEFT.search(part, at):
            return True
    return False


def _went_to_him(part: str, m: re.Match) -> bool:
    """The money: did the courier get it, and not the guard or the neighbour?"""
    if _HAVE_IT.match(part, m.end()) and not _HE.search(part):
        return False  # "paise le liye hai, aa jao": they have it ready
    if _I_PAID.search(m.group()):
        return not (_ONLINE.search(part) or _TO_THEIR_PEOPLE.search(m.group()) or _TO_THEM.search(part))
    return _his(part[:m.start()], m.group())


def without_the_money(text: str) -> str:
    """The rest of a message that says so. In "STOP. He never returned my change", the "return" is about no parcel."""
    return ". ".join(part for part in _PART.split(_WITHOUT_DOT.sub(r"\1 ", text)) if not kept_money(part))


def _his(before: str, words: str) -> bool:
    """Is it the courier who did it, and not the customer, their family or the guard?"""
    said = _FROM_THEM.sub(" ", all_of_it := f"{before} {words}")
    who = [(m.end(), ours) for pattern, ours in ((_HE, False), (_NOT_HIM, True)) for m in pattern.finditer(said)]
    if not who:
        return said == all_of_it or bool(_TOOK_AWAY.search(said))  # "papa se paise le liye": they got them from their father
    return not max(who)[1]


_CLAIMS = [*_NOT_RETURNED, *_KEPT_IT, *_WANTS_IT, *_LESS, *_WITHOUT_IT]
