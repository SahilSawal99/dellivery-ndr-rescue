"""
No message may keep one of our patterns busy for minutes: "its its its its its" once did.

A repeated group, "( ... )*", is dangerous if it can read the same words in two ways, because then the work doubles
with every word. So we take each of these groups out of every pattern in the app, let it read its own words again and
again, and look at the clock.
"""
import importlib
import itertools
import pkgutil
import random
import re
import re._constants as op
import re._parser as parser
import time

import pytest

import app

MANY = 5  # a group that may come more often than this counts as repeated
QUANTIFIER = re.compile(r"[*+]|\{(\d*)(,?)(\d*)\}")


def _patterns(module: str) -> dict[str, re.Pattern]:
    found: dict[str, re.Pattern] = {}

    def look(name, value, depth=0):
        if isinstance(value, re.Pattern):
            found[name] = value
        elif depth < 4 and isinstance(value, dict):
            for key, one in value.items():
                look(f"{name}[{key!r}]", one, depth + 1)
        elif depth < 4 and isinstance(value, (list, tuple, set, frozenset)):
            for n, one in enumerate(value):
                look(f"{name}[{n}]", one, depth + 1)
    for name, value in list(vars(importlib.import_module(f"app.{module}")).items()):
        look(name, value)
    return found


def _repeated_groups(source: str):
    """Every group of this pattern that may come many times, as it is written."""
    opened, n, end_of_class = [], 0, 0
    while n < len(source):
        char = source[n]
        if char == "\\":
            n += 1
        elif char == "[":
            end_of_class = n + 2 + (source[n + 1] == "^")  # the first "]" may be one of the characters
            while source[end_of_class] != "]":
                end_of_class += 1 + (source[end_of_class] == "\\")
            n = end_of_class
        elif char == "(":
            opened.append(n)
        elif char == ")":
            start, times = opened.pop(), QUANTIFIER.match(source, n + 1)
            if times and (times[0] in "*+" or (times[2] and not times[3]) or int(times[3] or times[1]) > MANY):
                yield source[start:n + 1]
        n += 1


def _some(tree, limit: int = 3000) -> list[str]:
    """Texts that this part of a pattern can read: all of them if they are few, and never many for a "\\w"."""
    texts = [""]
    for kind, what in tree:
        if kind is op.LITERAL:
            parts = [chr(what)]
        elif kind in (op.NOT_LITERAL, op.ANY):
            parts = ["x"]
        elif kind is op.IN:
            parts = _characters(what)
        elif kind is op.BRANCH:
            parts = [text for branch in what[1] for text in _some(branch, limit)]
        elif kind is op.SUBPATTERN:
            parts = _some(what[3], limit)
        elif kind is op.ATOMIC_GROUP:
            parts = _some(what, limit)
        elif kind in (op.MAX_REPEAT, op.MIN_REPEAT, op.POSSESSIVE_REPEAT):
            low, high, again = what[0], what[1], _some(what[2], limit)
            parts = [text for times in range(low, min(high, low + 2) + 1)
                     for text in map("".join, itertools.islice(itertools.product(again[:40] if times > 1 else again, repeat=times), limit))]
        else:
            parts = [""]  # it only looks around
        parts = dict.fromkeys(parts)
        texts = list(dict.fromkeys(map("".join, itertools.islice(itertools.product(texts, parts), 4 * limit))))
        texts = texts[::len(texts) // limit + 1]
    return texts


def _characters(items) -> list[str]:
    if items[0][0] is op.NEGATE:
        return ["x"]
    out = []
    for kind, what in items:
        if kind is op.LITERAL:
            out.append(chr(what))
        elif kind is op.RANGE:
            out += [chr(what[0]), chr(what[1])]
        else:
            out.append({op.CATEGORY_DIGIT: "1", op.CATEGORY_SPACE: " "}.get(what, "x"))
    return out[:12]


def _explodes(pattern: re.Pattern, text: str) -> bool:
    """Is it slow after a few words already? A sound group needs some millionths of a second for these."""
    def took(times: int) -> float:
        start = time.perf_counter()
        pattern.match(text * times + "~")
        return time.perf_counter() - start
    return any(took(times) > 0.01 and min(took(times) for _ in range(3)) > 0.01 for times in (4, 8, 12, 16, 20))


def _read_in_two_ways(pattern: re.Pattern) -> list[tuple[str, str]]:
    found, flags, chance = [], pattern.flags & (re.I | re.S | re.M | re.X), random.Random(7)
    for group in dict.fromkeys(_repeated_groups(pattern.pattern)):
        alone = re.compile(f"(?:{group})*!!", flags)
        texts = [text for text in _some(parser.parse(group, flags)) if text]
        pairs = [chance.choice(texts) + chance.choice(texts) for _ in range(300)] if texts else []
        if text := next((text for text in texts + pairs if _explodes(alone, text)), None):
            found.append((text, group))
    return found


MODULES = sorted(module.name for module in pkgutil.iter_modules(app.__path__) if module.name != "migrate")


@pytest.mark.parametrize("module", MODULES)
def test_no_group_reads_the_same_words_in_two_ways(module):
    found = {name: ways for name, pattern in _patterns(module).items() if (ways := _read_in_two_ways(pattern))}
    assert not found


@pytest.mark.parametrize("pattern, dangerous", [
    (r"(?:(?:it'?s|its|is) )*\d", True), (r"(?:(?:it'?s|is) )*\d", False),
    (r"(?: (?:ka|din|ka din))+ hai", True), (r"(?> (?:ka din|ka|din))+ hai", False),
    (r"(?:[A-Z]\w*\s*){2,6}", True), (r"(?:[A-Z]\w*\s+){2,6}", False), (r"(?:a|a){1,5}", False)])
def test_the_check_itself(pattern, dangerous):
    assert bool(_read_in_two_ways(re.compile(pattern))) == dangerous
