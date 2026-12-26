"""Removes personal data from text before it reaches a log or an AI provider."""
import hashlib
import hmac
import os
import re
from collections.abc import Iterable

PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
EMAIL = re.compile(r"[\w.+-]+@[\w.-]+")  # or a UPI ID, such as asha@okaxis
KEY = re.compile(r"(?i)bearer\s+\S+")

# What no mask could hide safely, so that such a message is not sent to the AI at all.
DIGIT = ("zero|one|two|three|four|five|six|seven|eight|nine|double|triple|shunya|ek|do|teen|cha+r|pa+nch|che+|chhe+|sa+t|a+th|nau|"
         "शून्य|एक|दो|तीन|चार|पांच|पाँच|छह|छः|सात|आठ|नौ|பூஜ்ஜியம்|ஒன்று|இரண்டு|மூன்று|நான்கு|ஐந்து|ஆறு|ஏழு|எட்டு|ஒன்பது")
# "Ninety eight seventy six", "atthanve chhihattar", "தொண்ணூத்தெட்டு": many say their number in pairs. In Hindi each up to 99 has a word of its own.
TENS = (r"oh|ten|eleven|twelve|(?:thir|four|fif|six|seven|eigh|nine)teen|(?:twen|thir|for|four|fif|six|seven|eigh|nine)ty|hundred|thousand|"
        r"das|gya+rah|ba+rah|terah|chaudah|pandrah|solah|satrah|at+ha+rah|(?:un|be|ba|ik|ek|te|chau|pach|chab|chhab|sat|at|bat|tain|chaun|paint|chha|sain|ad|bay|tain?|pain|chhiy|chiy|unc|cha)[a-z]{0,5}(?:ees|is|a+lis|a+lees)|"
        r"[a-z]{2,7}(?:[vw]an|rpan|chpan|p+an|sath|hat+ar|at+ar|a+si|a+nve|a+nave|a+nbe)|pacha+s|sau|hazaa?r|"
        r"[\u0900-\u0963]*(?:दस|रह|दह|लह|ीस|ाईस|ेईस|बीस|ालिस|चास|ावन|रपन|चपन|प्पन|ौवन|साठ|सठ|त्तर|स्सी|ासी|ब्बे|नवे|नबे)|सौ|हज़ार|हजार|"
        r"onn?u|rend[ua]|mo+n[iu]|na+lu|anj[iu]|a+ru|e+zhu|et+u|ombadh?u|ombathu|path?u|iruvath?u|muppath?u|na+pp?ath?u|ambath?u|arubath?u|ezhubath?u|enbath?u|thonn?[ou]+r[iu]|"
        r"ஒன்னு|ஒண்ணு|ரெண்டு|மூணு|நாலு|அஞ்சு|ஒம்பது|பத்து|பதி[\u0B80-\u0BFF]+|(?:இருப|முப்ப|நாப்ப|நாற்ப|அம்ப|ஐம்ப|அறுப|எழுப|எண்ப)[\u0B80-\u0BFF]+|தொண்ணூ[\u0B80-\u0BFF]+|நூ[\u0B80-\u0BFF]+")
NUMBER_WORD = re.compile(rf"(?<!\w)(?:{DIGIT}|{TENS})(?!\w)", re.I)
SPOKEN_NUMBER = re.compile(rf"(?:(?<!\w)(?:{DIGIT})(?!\w)\W*){{4,}}", re.I)
SAYS_A_NAME = re.compile(r"(?<!\w)(?:(?:my|his|her) (?:\w+ )?name|name is|na+m|speaking|bol rah\w+|peru|perar|peyar|pesur\w+)(?!\w)"
                         r"|नाम|बोल रह|பெயர்|பேரு|பேசுற|பேசுகிற", re.I)
# "Give it to Ramesh", but not "give it to my neighbour".
ANYONE = (r"(?:(?:my|the|our|a|mere|meri|hamare|मेरे|मेरी|என்|எங்க) )*(?:me|us|them|him|her|someone|anyone|any|mujh\w*|hum\w*|unko|usko|kisi|"
          r"neighbou?rs?|guards?|security|watchman|reception|office|family|wife|husband|m[ou]m|mother|dad|father|brother|sister|son|daughter|friend|roommate|"
          r"flatmate|padosi|bhai|behen|mummy|papa|maa|ghar|office|मुझे|हमें|किसी|पड़ोसी|गार्ड|भाई|மக்கள்|பக்கத்து)(?!\w)")
GIVE_TO = re.compile(rf"(?<!\w)(?:(?:give|hand|leave)(?: (?:it|this|that|the \w+|my \w+|parcel|order))? (?:to|with)|ask for) (?!{ANYONE})", re.I)
TAKES_IT = re.compile(rf"(?<!\S)(?!{ANYONE})\S+ (?:ko de|ke pa+s|se le|को दे|के पास|से ले|கிட்ட|kitta)", re.I)
HEALTH = re.compile(r"(?<!\w)(?:hospital\w*|surg\w+|operation|cancer|pregnan\w+|deliver(?:ed|ing) a baby|disease|died|death|funeral|"
                    r"illness|a+spata+l|haspatal|bima+r\w*|b[iee]*ma+ri)(?!\w)|अस्पताल|बीमार|ऑपरेशन|देहांत|மருத்துவமனை|ஆஸ்பத்திரி|உடம்பு", re.I)
# A capital letter inside a sentence is a name, unless it is one of these.
CAPITAL = re.compile(r"(?<=[a-z,;] )[A-Z][a-z]+(?:[ .]+[A-Z][a-z]*)*")
NO_NAMES = set("""Monday Tuesday Wednesday Thursday Friday Saturday Sunday Mon Tue Wed Thu Thur Thurs Fri Sat Sun December January Dec Jan
                  Christmas New Year Diwali Pongal Holi Eid Upi Cod Otp Ok Okay Sir Madam Please Thanks Yes No""".split())


def mask(text: str, known: Iterable[str] = ()) -> str:
    """`known` is this customer's own data (name, street), which no pattern could spot."""
    text = KEY.sub("Bearer [KEY]", EMAIL.sub("[EMAIL]", PHONE.sub("[PHONE]", text)))
    for value in sorted(filter(None, known), key=len, reverse=True):
        whole = r"(?!\w)" if len(value) < 3 else ""  # "Om", but not the "om" in "tomorrow"
        text = re.sub((r"(?<!\w)" if whole else "") + re.escape(value) + whole, "[PERSONAL]", text, flags=re.I)
    return text


def mask_names(text: str) -> str:
    """Hide other people's names, as far as capital letters show them."""
    return CAPITAL.sub(lambda m: m[0] if set(re.findall(r"\w+", m[0])) <= NO_NAMES else "[NAME]", text)


def is_private(text: str) -> bool:
    """Does it seem to hold a spoken number, a name or someone's health? True when in doubt."""
    numbers = [word for word in NUMBER_WORD.findall(text) if word.lower() != "do"]  # also "give me two" in Hindi, and an English word
    return len(numbers) >= 4 or any(pattern.search(text) for pattern in (SPOKEN_NUMBER, SAYS_A_NAME, GIVE_TO, TAKES_IT, HEALTH))


def hash_user(user: str) -> str:
    """WhatsApp's id for a person, hidden in the same way. Empty stays empty."""
    return user and hmac.new(os.getenv("APP_SECRET", "local-development").encode(), f"user:{user}".encode(), hashlib.sha256).hexdigest()


def hash_phone(phone: str) -> str:
    """
    Recognise an opted-out number without storing it. Keyed, because there are
    few enough phone numbers to try them all against a plain hash.
    """
    digits = re.sub(r"\D", "", phone)[-10:]
    return hmac.new(os.getenv("APP_SECRET", "local-development").encode(), digits.encode(), hashlib.sha256).hexdigest()
