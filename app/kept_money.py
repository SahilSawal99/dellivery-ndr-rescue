"""
"He took my 500 and never gave the change back": the courier has money that is theirs.

Only a person can look into that, and nobody here promises it back. `kept_money()` hears it as "he did not give it back", "he kept it",
"he took it and left", "where is my change?" and "he gave me 50 less". It is not the wish for change ("he had no change", "will he give
the change back?"), nor the wish for a refund ("I want my money back"), nor what they still have to pay ("payment baki hai"), and
"my wife kept the money ready" is about nobody of ours.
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
_NOT_HIM = rx(r"i|we|i'?ve|we'?ve|i'?m|i'?ll|(?:my|our|the) (?:wife|husband|mother|father|mom|mum|dad|brother|sister|son|daughter|family|parents|friend|neighbou?r|guard|security|maid|cousin|uncle|aunty?|roommate|flatmate)|"
              r"maine|mene|mai ne|humne|hamne|hum ne|main|hum|papa|mummy|mammy|bhai|bhabhi|behe?n|didi|biwi|wife|husband|pati|patni|beta|beti|guard|padosi|dost|chacha|na+n|na+nga|amma|appa|anna|akka|thambi|thangachi",
              rf"मैंने|मैने|हमने|मैं|हम|पापा|मम्मी|भाई|बहन|दीदी|पत्नी|पति|बेट[ाेी]|गार्ड|पड़ोसी|दोस्त|(?<![\u0B80-\u0BFF])(?:நான்|நாங்க|அம்மா|அப்பா|அண்ணன்|அக்கா|தம்பி|மனைவி|கணவர்){_T}")
# They will pay with a large note, so "return my balance" is the wish for change.
_WILL_PAY = rx(r"(?:i|we)(?:'ll| will| can| shall| would| am going to| only)*(?: only)? (?:give|pay|hand|have|keep|bring)(?! (?:already|paid|given))|(?:i am|i'm|we are) (?:giving|paying)|if (?:i|we|he|you)|agar|will (?:he|you|they|the \w+)|make sure|"
               r"d(?:u|oo|un)n?g[ai]|de (?:raha|rahi|rha|rhi) h\w*|(?:ka|ke) note (?:hai|hain|h|he)|(?:thar|kudu[pk]+|kodu[pk]+)(?:uv|ir|ar|r)?e+n(?![a-z])|note iruk+u",
               rf"दूँगा|दूंगा|दूँगी|दूंगी|अगर|(?:का|के) नोट (?:है|हैं)|(?:தர்?|தரு|குடுப்|கொடுப்|குடுக்கி?|கொடுக்கி?)(?:றேன்|வேன்|பேன்|ரேன்|ேன்){_T_END}|நோட்ட?ு? ?(?:தான் )?இருக்கு")

# -- "he never gave it back" ---------------------------------------------------------------

_NOT = (r"(?:(?:never|not|without|nobody|no one|(?:did|do|does|has|have|had|is|are|was|were|will|wo)(?: ?n['o]?t)|did'nt|din'?t|dint|didn|(?:refus(?:ed|es|ing)|den(?:ied|ies)|forgot|fail(?:ed|s)|declined|yet|still)(?: to)?)"
        r"(?: (?:even|ever|yet|still|actually|really|bother(?:ed)? to|want(?:ed)? to|been|just|also|to|at all|be|has|have|had)){0,3})")
_GIVEN = r"(?:give|gave|given|giving|gives|hand(?:ed|ing)?(?: over)?|pay|paid|paying|send|sent|sending|bring|brought|provide|provided|leave)"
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
_RAKH = r"(?:rakh|dab+a|hadap|kha|ma+r|chura|jeb me\w* (?:rakh|da+l)|gol kar) ?(?:li[yae]+|liya|liye|lie|lia|ga?y[ae]|gya|ke|kar|raha|rahe)"
_RAKH_HI = r"(?:रख|दबा|हड़प|खा|मार|चुरा|जेब में (?:रख|डाल)) ?(?:लि[याए]+|गय[ाे]|गए|कर|के|रहा)"
_LE_GAYA = r"(?:(?:le ?ka?r|le ?ke|leker|lekr|leke) (?:(?:ch[ae]l[ae]|bha+g|nikal|ud|ga+yab ho|fara+r ho) ?(?:ga?y[ae]|gya|gye)|ga?y[ae]|gya|gye|ga+yab|fara+r)|le (?:ga?y[ae]|gya|gye|uda|bha+g\w*))"
_LE_GAYA_HI = r"(?:(?:लेकर|ले कर|लेके|ले के) (?:(?:चल[ाे]|भाग|निकल|उड़|गायब हो|फरार हो) ?(?:गय[ाे]|गए)|गय[ाे]|गए|गायब|फरार)|ले (?:गय[ाे]|गए|भाग\S*))"
_POITAAN = r"(?:(?:va+n?g\w*|edu[tc]h?\w*)(?: \w+)?? ?(?:po+[iyn]\w*|po+na+\w*|o+d\w+|ka+n[ou]m|escape))"
_POITAAN_TA = r"(?:(?:வாங்கி|எடுத்து|புடுங்கி)\S*(?: \S+)?? ?(?:போ(?:ய்|யி|ன|ய)\S*|ஓடி\S*|காணோம்|காணாம\S*|எஸ்கேப்\S*))"

_KEPT_IT = [
    (rx(rf"{_KEPT}(?: (?:with him(?:self)?|away))?{_MY} (?:{_DUE}|{_CASH}){_NOT_READY}|{_RAN} with{_MY}(?: \w+)?? (?:{_DUE}|{_CASH})|(?:took|taken|takes) (?:the |my )?(?:whole|full|entire|all)(?: (?:the|of|my)){{0,2}} (?:{_SUM}|{_CASH})|"
        rf"(?:took|taken|takes|stole|snatched){_MY} (?:{_SUM}|{_CASH}) from (?:me|us|my \w+)|(?:took|taken) my (?:{_SUM}|{_CASH})|{_NE}(?: \w+){{0,2}}? (?:{_SUM}|{_MERA} pais[ae]) (?:le )?li[yae]+|"
        rf"{_NE}(?: \w+){{0,3}}? {_PAISA}(?: (?:bhi|hi|apne paa?s|khud|pure|sab|to)){{0,2}} {_RAKH}|(?:{_THEIRS}|{_MERA}{_LINK} (?:pais[ae]|pese|{_CASH}))(?: {_NE})?(?: (?:bhi|hi|apne paa?s|khud|to)){{0,2}} {_RAKH}|{_RAKH}(?: hai)?(?: usne| unhone)? {_THEIRS}|"
        rf"{_PAISA}(?: (?:ka|ke) note)?(?: (?:bhi|to|hi|wo|vo|sab|pure)){{0,2}} {_LE_GAYA}|(?:(?:bha+g|ch[ae]l[ae]|nikal) )?(?:ga?y[ae]|gya)(?: \w+){{0,2}}? {_PAISA} (?:le ?ka?r|le ?ke|leke)|{_MERA}{_LINK} {_PAISA}(?: \w+)?? (?:doo?b|dub|atak|ph?a[ns]+|ga+yab ho|chori|loot) ?(?:ga?y[ae]|gya|gye|ho|kar|li[yae]+)|"
        rf"{_KAASU}{_FILL_TL} {_POITAAN}|{_KAASU}{_FILL_TL} v[ae]ch\w*(?:k|t)it+a+\w*",
        rf"{_NE_HI}(?: {_HW}){{0,3}}? {_PAISA_HI}(?: (?:भी|ही|अपने पास|खुद|पूरे|सब|तो)){{0,2}} {_RAKH_HI}|(?:{_THEIRS_HI}|{_MERA_HI}{_LINK_HI} पैस[ाे])(?: {_NE_HI})?(?: (?:भी|ही|अपने पास|खुद|तो)){{0,2}} {_RAKH_HI}|"
        rf"{_PAISA_HI}(?: (?:का|के) नोट)?(?: (?:भी|तो|ही|वो|सब|पूरे)){{0,2}} {_LE_GAYA_HI}|(?:(?:भाग|चल[ाे]|निकल) )?(?:गय[ाे]|गए)(?: {_HW}){{0,2}}? {_PAISA_HI} (?:लेकर|ले कर|लेके|ले के)|{_MERA_HI}{_LINK_HI} {_PAISA_HI}(?: {_HW})?? (?:डूब|अटक|फ[ंँ]?स|गायब हो|चोरी|लूट) ?(?:गय[ाे]|गए|हो|कर|लि[याए]+)|"
        rf"{_NE_HI}(?: {_HW}){{0,2}}? (?:{_SUM}|{_MERA_HI} पैस[ाे]) (?:ले )?लि[याए]+|"
        rf"{_KAASU_TA}{_T}{_FILL_TA} {_POITAAN_TA}|{_KAASU_TA}{_T}{_FILL_TA} (?:வ[ெ]?ச்சு|வைத்து)(?:க்கிட்ட|கிட்ட|ட்ட|க்கொண்ட)\S*"), "his"),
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
_SAID, _LATER = r"(?:said|says|told|promised|promises|saying|bol[aei]\w*|kaha|keh\w*|sonna\w*|solli\w*)", r"(?:later|tomorrow|next time|afterwards|after some time|ba+d m[aei]i?n?|ba+d|kal|parso|agli ba+r|ap+uram|naal?aik+u|piragu)"
_LESS = [
    (rx(rf"(?:gave|returned|paid|refunded|handed)(?: (?:me|us|back)){{0,2}} {_ONLY}(?: back)? {_SUM}|only (?:gave|returned|paid|refunded)(?: (?:me|us|back)){{0,2}} {_SUM}|got(?: back)? {_ONLY} {_SUM} back|got back {_ONLY} {_SUM}|"
        rf"(?:gave|returned|given|paid)(?: (?:me|us|back|the|change|balance)){{0,3}} {_SUM} (?:less|short|instead of)|(?:gave|returned|given)(?: (?:me|us|back)){{0,2}} (?:less|wrong|short|incomplete) (?:change|money|balance|amount|cash)|short ?chang\w+|"
        rf"(?:the |my )?change (?:was|is) (?:less|short|wrong|incomplete|not (?:full|correct|enough|complete))|(?:took|charged|collected)(?: (?:me|from me|us))? {_SUM} (?:instead of|for an?|for {_SUM}|against)|over ?charged|"
        rf"{_ONLY} {_SUM}(?: \w+)?? (?:{_WAPAS}|diy[ae]|diye|mil[ae]|lauta\w*)|(?:{_SUM}|pais[ae]) kam (?:diy[ae]|diye|lauta\w*|{_WAPAS}|mil[ae]|de)|kam (?:pais[ae]|{_SUM}) (?:diy[ae]|diye|lauta\w*|{_WAPAS}|mil[ae])|"
        rf"(?:(?:{_SUM}|pais[ae]) (?:zya+da|jya+da|jada|extra|faltu)|(?:zya+da|jya+da|jada|extra|faltu) (?:pais[ae]|{_SUM}))(?: \w+)?? (?:le|liy[ae]|liye)|ki jagah {_SUM}(?: \w+)?? (?:le|liy[ae]|liye)|"
        rf"{_SUM} (?:mat+um|mattum) (?:th?irup+i|k[ou]du\w*|than\w*)",
        rf"(?:सिर्फ़|सिर्फ|केवल|बस) {_SUM}(?: {_HW})?? (?:{_WAPAS_HI}|दि[याए]+|मिल[ाे]|लौटा\S*)|(?:{_SUM}|पैस[ाे]) कम (?:दि[याए]+|लौटा\S*|{_WAPAS_HI}|मिल[ाे])|(?:{_SUM}|पैस[ाे]) (?:ज़्यादा|ज़्यादा|ज्यादा|एक्स्ट्रा|फालतू)(?: {_HW})?? (?:ले|लि[याए]+)|(?:ज़्यादा|ज़्यादा|ज्यादा) पैसे (?:ले|लि[याए]+)|की जगह {_SUM}(?: {_HW})?? (?:ले|लि[याए]+)|"
        rf"{_SUM} (?:மட்டும்|தான்) (?:திருப்பி|குடு|கொடு|தந்)\S*|{_SUM}{_FILL_TA} (?:குறைவா|கம்மியா) ?(?:குடு|கொடு|தந்)\S*"), "his"),
    (rx(rf"{_SAID}(?: (?:that|he|she|they|will|would|'ll|he'll|to|me|us|i|i'll|ki|ke)){{0,5}} (?:bring|give|return|send|pay|get|hand|drop|come (?:back )?with)(?: (?:me|us|back|over)){{0,2}} (?:the |my |our )?(?:{_REST}|my change|{_SUM})|"
        rf"{_SAID}(?: (?:that|he|she|they|will|would|he'll|to|me|us|i|i'll)){{0,5}} (?:bring|give|return|send)(?: (?:me|us|back)){{0,2}} (?:the |my )?change (?:back|{_LATER})|"
        rf"(?:{_THEIRS}|{_BAKI}){_FILL} {_LATER}(?: \w+){{0,2}}? (?:deg[ai]|denge|de ?deg[ai]|de denge|det[aei]|lauta\w*|la+y?eg[ai]|bol[aei]|kaha)|{_SAID}(?: \w+){{0,2}}? (?:{_THEIRS}|{_BAKI}){_FILL} (?:d(?:u|oo|un)n?g[ai]|deg[ai]|denge|det[aei]|lauta\w*|la(?:u|oo|un)n?g[ai]|la+y?eg[ai]|la (?:deg[ai]|du\w+)|de d\w+)|{_THEIRS}{_FILL} (?:(?:den[ei]|lauta ?ne|la+ne) wal[ae]|de ja(?:y?enge|y?eg[ai]|ung[ai]))|{_NE}(?: \w+){{0,2}}? {_PAISA} (?:den[aei]|lauta\w+) th[aei]|"
        rf"{_MEETHI}{_FILL_TL} {_LATER}(?: \w+){{0,2}}? (?:thar|kudu|kodu)\w*",
        rf"(?:{_THEIRS_HI}|बाकी){_FILL_HI} (?:बाद में|बाद मे|कल|परसों|अगली बार)(?: {_HW}){{0,2}}? (?:देग[ाी]|देंगे|दे देग[ाी]|देत[ाे]|लौटा\S*|लाएगा|बोल\S*|कह\S*)|(?:बोल[ाे]|कहा|कह\S*)(?: {_HW}){{0,2}}? (?:{_THEIRS_HI}|बाकी){_FILL_HI} (?:दूँगा|दूंगा|देग[ाी]|देंगे|देत[ाे]|लौटा\S*|लाऊ[ँं]गा|लाएगा)|{_THEIRS_HI}{_FILL_HI} (?:(?:देने|लौटाने|लाने) वाल[ाे]|दे जाए[ँं]?ग[ाेी]|दे जायेंगे)|{_NE_HI}(?: {_HW}){{0,2}}? {_PAISA_HI} (?:देन[ाेी]|लौटा\S+) थ[ाेी]|"
        rf"{_MEETHI_TA}{_T}{_FILL_TA} (?:அப்புறம்|பிறகு|நாளைக்கு|நாளை|அடுத்த தடவை?)(?: {_TW}){{0,2}}? (?:தர|தரு|குடு|கொடு)\S*"), ""),
]

# -- "he took the money, and no parcel" -----------------------------------------------------

_TOOK = rx(rf"with (?:my|our)(?: \w+)?? (?:{_SUM}|{_CASH})|(?:took|taken|takes|collected|grabbed|snatched|accepted|got|received){_MY}(?: from me)? (?:{_SUM}|{_CASH})|(?:gave|given|paid|handed)(?: (?:him|her|them|you|your \w+|the \w+|courier|delivery|boy|guy|to|over)){{0,4}}{_MY} (?:{_SUM}|{_CASH})|"
           rf"{_PAISA}{_FILL} (?:le li[yae]+|liy[ae]|liye|le ga?y[ae]|rakh li[yae]+|len[ae] ke ba+d|de diy[ae]|de diye|diy[ae]|diye)(?! nah)|{_KAASU}{_FILL_TL} (?:va+n?g\w+|kudu[tc]\w+|kodu[tc]\w+)",
           rf"{_PAISA_HI}{_FILL_HI} (?:ले लि[याए]+|लि[याए]+|ले गय[ाे]|रख लि[याए]+|लेने के बाद|दे दि[याए]+|दि[याए]+)(?! नहीं)|{_KAASU_TA}{_T}{_FILL_TA} (?:வாங்கி|வாங்கின|குடுத்|கொடுத்){_T}")
_I_PAID = re.compile(r"gave|given|paid|handed|di[yae]|दि|दी|(?:குடு|கொடு)த்|k[ou]dut")
_NO_PARCEL = rx(rf"{_NOT} (?:{_GIVEN}|{_GOT}|deliver(?:ed|ing)?|left|leaving){_MY} (?:parcel|order|package|packet|product|item|delivery|goods|stuff|anything)|no (?:parcel|order|delivery|product|package)|"
                rf"(?:parcel|sa+ma+n|order|packet|item|product|delivery|ma+l){_FILL} {_NAHI} (?:diy?[ae]?\w?|mil[ai]|kiy[ae]|a+y[aei]|de\w*|pah?u?n?ch\w*)|parcel{_FILL_TL} {_THARALA}",
                rf"(?:पार्सल|सामान|ऑर्डर|आर्डर|पैकेट|डिलीवरी){_FILL_HI} {_NAHI_HI} (?:दि[याए]+|मिल[ाी]|कि[याए]+|आ[याई]+|दे\S*|पहु\S*)|(?:பார்சல்|ஆர்டர்|பொருள்){_T}{_FILL_TA} {_THARALA_TA}")
_NO_CHANGE = rx(rf"{_NOT} {_GIVEN}{_MY} change(?! (?:in|of|to) )|(?:{COINS}|change){_FILL} {_NAHI} (?:diy[ae]|diye|mil[ae]|lauta\w*)|(?:{COINS}|change){_FILL_TL} {_THARALA}",
                rf"{COINS_HI}{_FILL_HI} {_NAHI_HI} (?:दि[याए]+|मिल[ाे]|लौटा\S*)|{COINS_TA}{_T}{_FILL_TA} {_THARALA_TA}")
_AND_LEFT = rx(r"(?:said (?:he|she|they|that he)(?:'ll| will| would|'d) (?:come|return|be|bring|give|get)|left|went (?:away|off|back|missing)|went|ran(?: away| off)?|disappeared|vanished|gone|escaped|fled|walked (?:away|off)|drove (?:away|off)|never (?:came|returned|turned|showed)|(?:did ?n'?t|did not|has ?n'?t|has not) (?:come|return|turn)\w*|not (?:come|returned|picking)|"
               rf"(?:bha+g|ch[ae]l[ae]|nikal|ga+yab|fara+r)(?: ho)? ?(?:ga?y[ae]|gya|gye)?|(?:wapas |vapas |laut ?kar |phir |fir )?(?:a+ya|a+ye) (?:hi |bhi )?{_NAHI}|(?:wapas |vapas |phir |fir )?{_NAHI} (?:a+ya|a+ye|lauta)|po+i?t+a+\w*|po+na+\w*|(?:thirumb?i |thirup+i )?vara{_ILLA})",
               rf"(?:भाग|चल[ाे]|निकल|गायब|फरार)(?: हो)? ?(?:गय[ाे]|गए)|(?:आया|आए) (?:ही |भी )?{_NAHI_HI}|{_NAHI_HI} (?:आया|आए|लौटा)|போ(?:ய்|யி)ட்டா\S*|போனா\S*|வர{_ILLA_TA}")

# A quick look first: there is money in it, and one of the words that these messages turn on.
_MONEY = re.compile(r"change|balance|balence|remaining|rest|money|cash|amount|amt|payment|pais|pese|rup|(?<![a-z])rs|₹|\d\d|chh?ut|khul|chill|sill|note|rakam|ba+q?k|bach|mee?[td]|mi[tdc]|pa+k+[iy]|ka+s[ua]|pana|hundred|thousand|sau|hazar|no+ru|ow[ei]|"
                    r"पैस|रुप|रु|रकम|कैश|नोट|छुट्ट|खुल|चिल्लर|चेंज|बाक|बच|बैल|सौ|हज|காச|பண|ரூ|தொகை|நோட்|சில்|சேஞ்|மீத|மிச்ச|மிஞ்ச|பாக்கி|பாலன்|பேலன்|நூ")
_PART = re.compile(r"[.!?।\n;:]+|,(?!\d)|(?<![a-z])(?:and|but|aur|lekin|magar|phir|fir|because|since|kyunki|kyuki)(?![a-z])|और|लेकिन|मगर|फिर|क्योंकि|ஆனா(?:ல்)?(?![\u0B80-\u0BFF])")
_WITHOUT_DOT = re.compile(r"(?<![a-z])(rs|inr|no|rupees?)\. ?(?=\d)")


def kept_money(text: str) -> bool:
    """Do they say that the courier has money of theirs?"""
    text = _WITHOUT_DOT.sub(r"\1 ", normalise(text).lower())
    if not _MONEY.search(text):
        return False
    will_pay, took = bool(_WILL_PAY.search(text)), False
    for part in _PART.split(text):
        for pattern, about in _CLAIMS:
            for m in pattern.finditer(part):
                if about == "his" and not _his(part[:m.start()], m.group()):
                    continue  # "my wife kept the money ready"
                if about != "now" or not will_pay:
                    return True
        at = 0
        if not took and (m := _TOOK.search(part)):
            took, at = bool(_I_PAID.search(m.group())) or _his(part[:m.start()], m.group()), m.end()
        if took and any(after.search(part, at) for after in (_NO_PARCEL, _NO_CHANGE, _AND_LEFT)):
            return True
    return False


def without_the_money(text: str) -> str:
    """The rest of a message that says so. In "STOP. He never returned my change", the "return" is about no parcel."""
    return ". ".join(part for part in _PART.split(_WITHOUT_DOT.sub(r"\1 ", text)) if not kept_money(part))


def _his(before: str, words: str) -> bool:
    """Is it the courier who did it, and not the customer, their family or the guard?"""
    who = [(m.end(), ours) for pattern, ours in ((_HE, False), (_NOT_HIM, True)) for m in pattern.finditer(f"{before} {words}")]
    return not who or not max(who)[1]


_CLAIMS = [*_NOT_RETURNED, *_KEPT_IT, *_WANTS_IT, *_LESS]
