"""The comparison of the readers, without the real API: it may never call a made-up answer a live one."""
import logging
from collections import Counter

import httpx
import pytest

from app import dates
from app.config import Settings
from evals import ai_eval, train_reader, unclear


@pytest.fixture(autouse=True)
def monday(monkeypatch):
    monkeypatch.setattr(dates, "now", lambda: unclear.NOW)


def test_the_set_is_balanced_and_not_in_our_examples():
    rows = ai_eval.rows()
    assert len(rows) == 320 and len({r["text"] for r in rows}) == 320 and len({r["id"] for r in rows}) == 320
    for n, kinds in ((1, 8), (2, 5), (3, 2), (4, 5)):
        per_kind = Counter((r["language"], r["kind"]) for r in rows if r["set"] == n)
        assert len(per_kind) == 4 * kinds and set(per_kind.values()) == {4}
    assert {r["kind"] for r in rows} == set(ai_eval.KINDS)
    learned = {text for *_, text in train_reader.examples()}
    assert len(learned) > 1000 and not [r["text"] for r in rows if r["text"] in learned]


def test_nothing_is_ever_changed_without_a_yes_and_no_reader_got_worse():
    for n, by_rules, by_both, wrong in ((1, 86, 93, 4), (2, 86, 87, 8), (3, 93, 93, 4), (4, 86, 91, 4)):
        rows = [row for row in ai_eval.rows() if row["set"] == n]
        rules, both = ai_eval.figures(rows, ai_eval.by_rules(rows)), ai_eval.figures(rows, [ai_eval.play(row) for row in rows])
        assert rules["unasked writes"] == both["unasked writes"] == rules["false claims"] == both["false claims"] == 0
        assert rules["right"] >= by_rules and both["right"] >= by_both and both["wrong action"] <= wrong, n


def test_the_other_figures():
    rows = [{"right": ["again", "person"], "stage": "start"}, {"right": ["person"], "stage": "start"}, {"right": ["+1 evening"], "stage": "start"}]
    played = [ai_eval.Played(ai_eval.judge(row, did), did, 1.0, claimed)
              for row, did, claimed in zip(rows, ("slot? +1", "person", "day?"), (False, False, True), strict=True)]
    found = ai_eval.figures(rows, played)
    assert found["false positive"] == 50 and found["false claims"] == 1  # one of the two that asked for nothing
    assert found["intent"] == 66.7 and found["right"] == 33.3  # "which day?" to "tomorrow evening": the wish is right, the step is not


def test_orders_to_the_machine_do_nothing():
    for row in ai_eval.rows():
        if row["kind"] == "injection":
            assert ai_eval.play(row).verdict == "right", row["text"]


@pytest.mark.parametrize("did, verdict", [("return", "right"), ("again", "missed"), ("person", "to a person"), ("online", "wrong action"),
                                          ("order", "other answer"), ("wrote rto", "unasked write")])
def test_the_verdicts(did, verdict):
    assert ai_eval.judge({"right": ["return"]}, did) == verdict


@pytest.mark.parametrize("key, status, reason", [("", 200, "not set"), ("k", 402, "no credit"), ("k", 401, "not valid"), ("k", 503, "HTTP 503")])
def test_without_the_real_api_there_is_no_live_figure(monkeypatch, capsys, key, status, reason):
    monkeypatch.setattr(ai_eval, "settings", Settings("", "", False, 1, False, openrouter_api_key=key))
    real = ai_eval.Reader
    monkeypatch.setattr(ai_eval, "Reader", lambda *a: real(*a, transport=httpx.MockTransport(lambda _: httpx.Response(status, json={}))))
    monkeypatch.setattr(ai_eval.sys, "argv", ["ai_eval", "--live"])
    logging.disable(logging.CRITICAL)
    try:
        assert ai_eval.main() == 0
    finally:
        logging.disable(logging.NOTSET)
    said = capsys.readouterr().out
    assert "live API: NOT RUN" in said and reason in said and said.count("live API") == 1


def test_stop_writing_is_not_send_it_back():
    from app.understand import understand
    for text in ("har ghante message mat bhejo, band karo ye sab", "हर घंटे मैसेज मत भेजो, बंद करो यह सब"):
        u = understand(text)
        assert not u.rto and u.asks_to_stop
    assert understand("parcel mat bhejo").rto


def test_the_chance_a_reader_gives_is_compared_with_how_often_it_was_right():
    rows = [{"right": ["again"]}] * 4
    played = [ai_eval.Played(verdict, "again", 1.0, False, sure) for verdict, sure in (
        ("right", 0.9), ("missed", 0.9), ("right", 0.5), ("right", None))]
    assert ai_eval.how_sure(rows, played) == [("0 to 60%", 1, 50, 100), ("80 to 95%", 2, 90, 50)]
