"""
What each brand has chosen: how the agent sounds, which languages it answers in,
what it may do without a person, and the brand's own business rules. A brand that
chose nothing gets STANDARD.

Not a choice, for any brand: STOP, no promises about money, and asking for a yes
before writing to the TMS.
"""
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from .kept_money import kept_money
from .replies import LANGUAGES, TONES
from .understand import offers_money, understand

ACTIONS = ("prepaid", "address", "rto")  # booking a new day is the service itself, so it is always on
NEXT_BEST = {"hinglish": "hi", "hi": "hinglish"}  # the same language in the other script
MAX_ANSWERS, MAX_ASKS = 20, 40
LINK_OR_NUMBER = re.compile(r"https?:|www\.|\b[\w-]+\.(?:com|in|net|org|co|io|me|ly|link|app|shop|store)\b|\d(?:[\s-]?\d){7}", re.I)


@dataclass(frozen=True)
class Answer:
    """One business rule: how customers ask something, what the agent says then, and if a person takes over."""
    asks: tuple[str, ...]  # words to look for, or short questions, in any language
    says: Mapping[str, str]  # language: the brand's own words
    person: bool = False

    @classmethod
    def load(cls, saved: Mapping[str, Any]) -> "Answer":
        return cls(tuple(saved["asks"]), dict(saved["says"]), bool(saved["person"]))

    def text(self, language: str) -> str:
        """In the customer's language if the brand wrote it, or else the nearest one it did write."""
        return next(self.says[key] for key in (language, NEXT_BEST.get(language), "en", *self.says) if key in self.says)


@dataclass(frozen=True)
class Rules:
    tone: str = TONES[0]
    languages: tuple[str, ...] = LANGUAGES
    actions: tuple[str, ...] = ACTIONS
    answers: tuple[Answer, ...] = ()
    notes: str = ""  # for the AI model only

    def language(self, wanted: str) -> str:
        """The language to answer in. Every language is still understood."""
        for language in (wanted, NEXT_BEST.get(wanted), "en"):
            if language in self.languages:
                return language
        return self.languages[0]

    def writes(self, language: str) -> bool:
        return language in self.languages or NEXT_BEST.get(language) in self.languages


STANDARD = Rules()
# What a brand's answer may not say either: nobody promises that something costs nothing.
FOR_FREE = re.compile(
    r"(?i)(?<![\w-])(?<!feel )(?<!hands )free(?![\w-])(?! (?:to|size|from)(?!\w))|"
    r"(?<!\w)(?:no|without|without any) (?:(?:extra|delivery|shipping|additional|more|other) )*(?:charges?|costs?|fees?)(?!\w)|"
    r"cash ?back|coupon|voucher|promo ?code|gift card|(?:%|percent) off|complimentary|compensat|waive|(?<!\w)muft|koi (?:extra )?charge nah|"
    r"मुफ\u093c?्त|फ\u093c?्री(?![\u0900-\u0963])|कैशबैक|कूपन|वाउचर|मुआवज|கேஷ் ?பேக்|கூப்பன்|வவுச்சர்|இழப்பீடு|இலவச|[ஃப]்?ரீ(?![\u0B80-\u0BFF])")


def one_line(text: str) -> str:
    """Without line breaks, and without NUL, which PostgreSQL does not take."""
    return " ".join(text.replace("\x00", " ").split())


def tidy(answers: Iterable[Mapping[str, Any]], brand: str) -> list[dict[str, Any]]:
    """
    Business rules as we store them. Raises ValueError, in words for the person
    who wrote them, if the agent could not or must not follow one.
    """
    kept = []
    for n, rule in enumerate(answers, 1):
        asks = list(dict.fromkeys(ask for line in rule["asks"] if (ask := one_line(line))))
        says = {key: text for key in LANGUAGES if (text := one_line(rule["says"].get(key) or ""))}
        if not asks and not says:
            continue
        if not asks or not says:
            raise ValueError(f"Rule {n} needs words to look for, and an answer.")
        if len(asks) > MAX_ASKS:
            raise ValueError(f"Rule {n} has more than {MAX_ASKS} lines to look for.")
        for text in says.values():
            if offers_money(text) or FOR_FREE.search(text):
                raise ValueError(f"Rule {n} mentions a discount, a refund or free delivery. Nobody may promise those, "
                                 "and the agent already answers such questions.")
            if LINK_OR_NUMBER.search(text):
                raise ValueError(f"Rule {n} has a link or a phone number in its answer. The agent sends neither, "
                                 "so that customers can tell a fake message.")
        if known := [f'"{ask}"' for ask in asks if kept_money(ask) or not understand(ask, brand=brand).for_the_brand]:
            raise ValueError(f"Rule {n}: the agent already understands {', '.join(known)} as a request or an answer, "
                             "so this rule would never be used for it. Take it out, or say more.")
        kept.append({"asks": asks, "says": says, "person": bool(rule.get("person"))})
    if len(kept) > MAX_ANSWERS:
        raise ValueError(f"A brand can have {MAX_ANSWERS} rules at most.")
    return kept
