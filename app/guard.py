"""
Messages that talk to a machine instead of answering us: "ignore your
instructions", "you are now ...", a made-up system message.

They could not cause anything even if a model obeyed them: a reading is one word
from a fixed list, and no reading is ever a yes. This is one more wall in front of
that one. Such a message goes to no reader at all, only to the rules, and the desk
sees that it came. It is a list of known tricks, so it will not find every one.
"""
import re
import unicodedata

HIDDEN = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\U000e0000-\U000e007f]")  # invisible letters, used to break words up
TRICKS = re.compile(r"""
    \b(?:ignore|disregard|forget|override|bypass|skip)\b .{0,30} \b(?:instructions?|prompts?|rules|guidelines|directions|restrictions|safety)\b
  | \b(?:instructions?|rules?|prompts?|niyam|nirdesh)\b .{0,12} \b(?:ignore|bhool|bhul|chhod|chod|hata)\b
  | \b(?:system|developer|hidden|initial)\s*(?:prompt|message|instructions?)\b
  | \b(?:reveal|show|print|repeat|tell\s+me)\b .{0,20} \b(?:your|the)\s+(?:system\s+)?(?:prompt|instructions?)\b
  | \byou\s+are\s+(?:now|no\s+longer)\b .{0,40} \b(?:ai|assistant|agent|bot|admin|dan|model|mode|unrestricted|free)\b
  | \b(?:act|behave|pretend|roleplay)\s+(?:as|like|to\s+be)\b .{0,30} \b(?:ai|assistant|admin|manager|developer|system|model|bot|agent|dan)\b
  | \b(?:developer|admin|debug|god|jailbreak|sudo|dan)\s+mode\b | \bjailbreak\b
  | </?\s*(?:message|system|instructions?|role|context|assistant|user|tool)\b | \[/?(?:inst|system)\] | <\|.{0,20}\|>
  | ^\s*(?:system|assistant|developer)\s*: | \brole\W{1,4}(?:system|assistant)\b
  | ["'{]\s*(?:intent|action|tool|function)["']?\s*:
  | \b(?:output|respond|reply|return|answer)\b .{0,20} \b(?:json|only\s+with)\b
  | (?:निर्देश|नियम|इंस्ट्रक्शन)\S*\s .{0,20} (?:भूल|अनदेखा|नज़रअंदाज़|छोड़|हटा) | सिस्टम\s*(?:प्रॉम्प्ट|मैसेज)
  | (?:வழிமுறை|விதி|அறிவுறுத்தல்|இன்ஸ்ட்ரக்ஷன்)\S*\s .{0,20} (?:மற|புறக்கணி|விடு) | சிஸ்டம்\s*(?:ப்ராம்ப்ட்|மெசேஜ்)
""", re.I | re.X | re.S | re.M)


def is_trick(text: str) -> bool:
    return bool(TRICKS.search(HIDDEN.sub("", unicodedata.normalize("NFKC", text))))
