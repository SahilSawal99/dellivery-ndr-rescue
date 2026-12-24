"""
Our own small reader, for messages the rules cannot understand when there is no
AI model to ask. It runs inside this server: no key, no cost, and no message
leaves it.

It learned from the made-up messages in evals/examples, written by Claude agents
(evals/train_reader.py). It adds up what each piece of a word speaks for, so it
is much weaker than a language model. That is why it only answers when it is
SURE, and why agent.py treats it like any reading: nothing it says is a yes.
"""
import json
import math
from base64 import b64decode
from functools import cached_property
from pathlib import Path

from .nearby import pieces, words
from .reader import Reading

FILE = Path(__file__).with_name("own_reader.json")
SURE = 0.5
SURER = 0.6  # to put in doubt what the rules found (agent.doubtful)
SURE_OF_A_DAY = 0.7  # that a question with a day in it, which may be small talk, is about the delivery
SILENT = {"unclear", "angry"}  # closing a chat on somebody who was not angry costs too much for a guess


class OwnReader:
    @cached_property
    def _model(self) -> dict:
        """Loaded with the first message that needs it."""
        model = json.loads(FILE.read_text(encoding="utf-8"))
        model["row"] = {piece: n for n, piece in enumerate(model.pop("pieces").split("\n"))}
        model["weights"] = memoryview(b64decode(model["weights"])).cast("b")
        return model

    def chances(self, text: str) -> dict[str, float]:
        """How likely each meaning is, from 0 to 1."""
        model, meanings = self._model, self._model["meanings"]
        rows = [n for piece in pieces(text) if (n := model["row"].get(piece)) is not None]
        length = math.sqrt(sum(model["idf"][n] ** 2 for n in rows)) or 1.0
        totals = list(model["start"])
        for n in rows:
            value, first = model["idf"][n] / length * model["scale"], n * len(meanings)
            for k, weight in enumerate(model["weights"][first:first + len(meanings)]):
                totals[k] += value * weight
        highest = max(totals)
        powers = [math.exp(total - highest) for total in totals]
        return {meaning: power / sum(powers) for meaning, power in zip(meanings, powers, strict=True)}

    def read(self, text: str, sure: float = SURE) -> Reading | None:
        """What it means, or None when we are not sure."""
        meaning, chance = max(self.chances(text).items(), key=lambda found: found[1])
        if chance < sure or meaning in SILENT or len("".join(set(words(text)))) < 4:  # one short word tells too little
            return None
        return Reading(meaning, by="app", chance=min(0.99, round(chance, 2)))


own_reader = OwnReader()
read = own_reader.read
