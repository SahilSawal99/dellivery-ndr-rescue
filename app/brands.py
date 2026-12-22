"""
What each brand has chosen: how the agent sounds, which languages it answers in,
and what it may do without a person. A brand that chose nothing gets STANDARD.

Not a choice, for any brand: STOP, no promises about money, and asking for a yes
before writing to the TMS.
"""
from dataclasses import dataclass

from .replies import LANGUAGES, TONES

ACTIONS = ("prepaid", "address", "rto")  # booking a new day is the service itself, so it is always on
NEXT_BEST = {"hinglish": "hi", "hi": "hinglish"}  # the same language in the other script


@dataclass(frozen=True)
class Rules:
    tone: str = TONES[0]
    languages: tuple[str, ...] = LANGUAGES
    actions: tuple[str, ...] = ACTIONS

    def language(self, wanted: str) -> str:
        """The language to answer in. Every language is still understood."""
        for language in (wanted, NEXT_BEST.get(wanted), "en"):
            if language in self.languages:
                return language
        return self.languages[0]


STANDARD = Rules()
