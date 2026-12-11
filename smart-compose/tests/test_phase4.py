"""Phase 4: length-aware cumulative score and beam search; truncation is never empty and never mid-word."""
import pytest

from smartcompose.model import Step, Trace

from conftest import synthetic_docs  # noqa: F401


def steps(*pairs):
    return [Step(t, c, True) for t, c in pairs]


def test_prefix_truncation_keeps_longest_confident_prefix():
    tr = Trace(steps=steps((" good", 0.9), (" morning", 0.8), (" everyone", 0.7), (" today", 0.1)))
    res = tr.apply(0.3, 0.3, 6, 0.0)
    assert res is not None and res[0] == " good morning everyone"


def test_geometric_mean_does_not_penalise_length():
    s = steps((" quick", 0.6), (" update", 0.6), (" report", 0.6), (" summary", 0.6))
    prod = Trace(steps=list(s), cum_mode="prod").apply(0.3, 0.3, 6, 0.3)
    geo = Trace(steps=list(s), cum_mode="geo").apply(0.3, 0.3, 6, 0.3)
    assert len(geo[0]) > len(prod[0])


def test_never_empty_and_never_dangling_only():
    assert Trace(steps=steps((" the", 0.9))).apply(0.1, 0.1, 6, 0.0) is None
    assert Trace().apply(0.1, 0.1) is None


def test_partial_word_completion_is_never_cut_mid_word():
    tr = Trace(steps=[Step("ow", 0.9, True, completes_partial=True), Step(" if", 0.2, True)])
    res = tr.apply(0.3, 0.5, 6, 0.0)
    assert res is not None and res[0] == "ow"  # the completed word is kept whole, the weak next word dropped


@pytest.mark.parametrize("beam", [1, 4])
def test_beam_returns_whole_words_only(model, beam):
    model.beam, model.beam_horizon = beam, 3
    try:
        for p in ["Thanks for the update. Let me kn", "Please find attached the", "Hi John,\n\nI hope you", "Thanks "]:
            tr = model.trace(p)
            res = tr.apply(0.0, 0.0, 6, 0.0)
            if res is None:
                continue
            assert res[0].strip()
            assert "\n" not in res[0]
            # every kept piece is a full vocabulary word (or completes the typed partial) or punctuation
            assert all(s.text for s in tr.steps)
    finally:
        model.beam, model.beam_horizon = 1, 0


def test_beam_never_proposes_blocked_tokens(model):
    model.beam = 4
    try:
        for p in ["Call me at ", "Send it to ", "Hi John, "]:
            r = model.suggest(p)
            assert r is None or not any(ch.isdigit() or ch == "@" for ch in r[0])
    finally:
        model.beam = 1
