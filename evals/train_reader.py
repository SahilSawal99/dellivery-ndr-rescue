"""
Trains the app's own small reader (app/own_reader.py) from the messages in evals/examples.

    pip install scikit-learn==1.10.0       # only for this script; the app does not need it
    python -m evals.train_reader           # writes app/own_reader.json and app/common_words.json
    python -m evals.train_reader --check   # only says how well it reads examples it has not seen

The examples are made up. Claude agents wrote them on 23 December 2026 from a
description of the 14 requests and 7 side questions. They saw no code, no test
and no real customer message. <language>.txt has `meaning|day|slot|message`, and
<language>_questions.txt has `question|message`.
"""
import hashlib
import json
import math
import sys
from base64 import b64encode
from collections import Counter
from pathlib import Path

from app.knowledge import ABOUT, COMMON
from app.nearby import pieces, words
from app.own_reader import FILE, SILENT
from app.reader import INTENTS
from app.replies import LANGUAGES
from app.understand import understand

EXAMPLES = Path(__file__).with_name("examples")
SEEN_IN = 2  # a piece that is in only one message teaches nothing
COMMON_FROM = 4  # messages


def examples() -> list[tuple[str, str, str]]:
    """(language, meaning, message)"""
    found = []
    for language in LANGUAGES:
        for name in (language, f"{language}_questions"):
            for line in (EXAMPLES / f"{name}.txt").read_text(encoding="utf-8").splitlines():
                meaning, *_, message = line.split("|")
                assert meaning in INTENTS or meaning in ABOUT, line
                found.append((language, meaning, message))
    return found


def fingerprint() -> str:
    """Changes with the examples, so that a test can tell when the model is out of date."""
    return hashlib.sha256("\n".join("|".join(row) for row in examples()).encode()).hexdigest()[:16]


def common_words(messages: list[str]) -> dict[str, float]:
    """How much each common word tells when a brand looks for it. "" is for every other word."""
    seen = Counter(word for message in messages for word in set(words(message)))
    tells = lambda times: round(math.log((1 + len(messages)) / (1 + times)), 2)
    return {"": tells(0)} | {word: tells(times) for word, times in sorted(seen.items()) if times >= COMMON_FROM}


def _learn(messages: list[str], meanings: list[str]):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    return make_pipeline(TfidfVectorizer(analyzer=lambda text: sorted(pieces(text)), min_df=SEEN_IN),
                         LogisticRegression(C=20, class_weight="balanced", max_iter=1000)).fit(messages, meanings)


def check() -> None:
    """Five times: learn from four fifths, read the rest. Only the messages that the rules do not understand count."""
    from sklearn.model_selection import StratifiedKFold
    rows, results = examples(), []
    for learn, rest in StratifiedKFold(5, shuffle=True, random_state=1).split(rows, [meaning for _, meaning, _ in rows]):
        model = _learn([rows[n][2] for n in learn], [rows[n][1] for n in learn])
        unread = [n for n in rest if understand(rows[n][2]).puzzling]
        for n, chances in zip(unread, model.predict_proba([rows[n][2] for n in unread]), strict=True):
            results.append((max(chances), model.classes_[chances.argmax()], *rows[n][:2]))
    print(f"{len(rows)} examples, {len(results)} of them not understood by the rules. Best guess right: "
          f"{sum(guess == meaning for _, guess, _, meaning in results) / len(results):.0%}")
    for sure in (0.3, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6, 0.7):
        said = [(guess == meaning, language) for chance, guess, language, meaning in results if chance >= sure and guess not in SILENT]
        right = lambda some: f"{sum(ok for ok, _ in some) / max(1, len(some)):.0%}"
        print(f"answers from {sure:.0%} sure: speaks in {len(said) / len(results):.0%} of them, right in {right(said)}   "
              + "  ".join(f"{name} {right([row for row in said if row[1] == name])}" for name in LANGUAGES))


def main() -> None:
    if "--check" in sys.argv:
        return check()
    rows = examples()
    vectorizer, model = (step for _, step in _learn([message for *_, message in rows], [meaning for _, meaning, _ in rows]).steps)
    scale = abs(model.coef_).max() / 127  # each weight fits in one byte
    weights = (model.coef_ / scale).round().astype("int8")
    names = vectorizer.get_feature_names_out()
    keep = [n for n in range(len(names)) if weights[:, n].any()]
    FILE.write_text(json.dumps({
        "examples": fingerprint(), "meanings": list(model.classes_), "start": [round(float(x), 5) for x in model.intercept_],
        "scale": float(scale), "idf": [round(float(vectorizer.idf_[n]), 4) for n in keep], "pieces": "\n".join(names[n] for n in keep),
        "weights": b64encode(weights[:, keep].T.tobytes()).decode()}, ensure_ascii=False), encoding="utf-8")
    COMMON.write_text(json.dumps(common_words([message for *_, message in rows]), ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(f"{len(rows)} examples, {len(keep)} pieces, {FILE.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
