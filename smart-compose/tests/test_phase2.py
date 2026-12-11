"""Phase 2: relaxed common-word min-docs rule, interpolated scoring, per-type threshold tuning."""
import json

import numpy as np
import pytest

from smartcompose import textproc as tp
from smartcompose.evaluate import Case, tune
from smartcompose.model import ComposeModel, ModelLoadError, Step, Table, Trace
from smartcompose.train import build_tables, build_vocab, encode_docs, save_artifact

from conftest import synthetic_docs

STRICT = 25


def build(tmp_path, relaxed, top_words=3000, params=None):
    docs = synthetic_docs()
    vocab, _, _ = build_vocab(docs, 10)
    flat, off = encode_docs(docs, {w: i for i, w in enumerate(vocab)})
    arrays = build_tables(flat, off, STRICT, lambda *_: None, (relaxed, top_words) if relaxed else None)
    th = {k: {"first": 0.0, "cont": 0.0} for k in ("next", "complete", "extend", "exact")}
    d = save_artifact(tmp_path, vocab, arrays, min_docs=STRICT, version="compose-20260101-p2", thresholds=th,
                      training={}, relaxed=(relaxed, top_words) if relaxed else None, params=params)
    return d, vocab, arrays


def ngram_count(arrays):
    return sum(len(arrays[f"nxt{k}"]) for k in range(5))


def test_relaxed_rule_admits_common_word_ngrams_between_10_and_25_docs(tmp_path):
    _, _, strict = build(tmp_path / "a", None)
    d, vocab, relaxed = build(tmp_path / "b", 10)
    assert ngram_count(relaxed) > ngram_count(strict)
    rel_df = np.concatenate([relaxed[f"df{k}"][relaxed[f"rel{k}"] == 1] for k in range(5)])
    assert len(rel_df) and rel_df.min() >= 10 and rel_df.max() < STRICT          # relaxed entries only in [10, 25)
    for k in range(5):
        assert (relaxed[f"df{k}"][relaxed[f"rel{k}"] == 0] >= STRICT).all()     # everything else keeps 25
    assert ComposeModel.load(d).metadata["relaxed"] == {"min_docs": 10, "top_words": 3000}


def test_relaxed_rule_only_for_n_grams_of_top_words(tmp_path):
    # top_words=2: the n-grams that make up "i hope you are doing well" (20 docs) use words outside the top 2
    d, vocab, arr = build(tmp_path, 10, top_words=2)
    assert not any(arr[f"rel{k}"].any() for k in range(1, 5))
    rel_ngrams = sum(int(arr[f"rel{k}"].sum()) for k in range(5))
    d2, _, arr_all = build(tmp_path / "all", 10, top_words=3000)
    assert sum(int(arr_all[f"rel{k}"].sum()) for k in range(5)) > rel_ngrams


def test_relaxed_floor_is_10(tmp_path):
    with pytest.raises(ValueError):
        build(tmp_path, 9)


def test_names_never_enter_through_relaxed_rule():
    docs = [("A.csv" if i % 2 else "B.csv", ["Please ask John about it today."], set()) for i in range(30)]
    vocab, _, _ = build_vocab(docs, 10)
    assert "john" not in vocab   # vocabulary (and so every n-gram, relaxed or not) excludes names


def test_loader_checks_relaxed_entries(tmp_path):
    d, _, _ = build(tmp_path, 10)
    m = ComposeModel.load(d)
    t = m.tables[2]
    bad = Table(t.keys, t.off, t.nxt, t.cnt, np.where(t.rel == 1, 5, t.df).astype(t.df.dtype), t.tot, t.rel)
    with pytest.raises(ModelLoadError):
        ComposeModel._check_min_docs(bad, STRICT, m.metadata)
    unflagged = Table(t.keys, t.off, t.nxt, t.cnt, t.df, t.tot, np.zeros_like(t.rel))
    with pytest.raises(ModelLoadError):
        ComposeModel._check_min_docs(unflagged, STRICT, m.metadata)
    meta = dict(m.metadata, relaxed={"min_docs": 9, "top_words": 3000})
    with pytest.raises(ModelLoadError, match="floor"):
        ComposeModel._check_min_docs(t, STRICT, meta)


def test_runtime_min_docs_drops_relaxed_entries(tmp_path):
    d, _, _ = build(tmp_path, 10)
    base = ComposeModel.load(d)
    strict = ComposeModel.load(d, min_docs=25)
    assert all((t.df >= 25).all() for t in strict.tables)
    assert sum(len(t.nxt) for t in strict.tables) < sum(len(t.nxt) for t in base.tables)


def test_interpolated_scoring_gives_valid_suggestions(tmp_path):
    d, _, _ = build(tmp_path, 10, params={"scoring": "interp", "beta": 1.0})
    m = ComposeModel.load(d)
    assert m.scoring == "interp"
    res = m.suggest("Thanks for the update. Let me kn", 6)
    assert res and res[0].startswith("ow ") and 0 < res[1] <= 1
    assert m.suggest("Hello\n") is None and m.suggest("call me at 555 1234") is None
    for p in ("Please find attached the", "I hope you are", "Thanks for the update.", "Let me know if you"):
        r = m.suggest(p, 8)
        if r:
            assert r[0].strip() and "\n" not in r[0] and not any(c.isdigit() for c in r[0])


def test_extra_kinds_fall_back_to_complete_thresholds(model):
    assert set(model.thresholds) == {"next", "complete", "complete_long", "extend", "exact"}
    assert model.thresholds["extend"] == model.thresholds["complete"]


def test_cumulative_threshold_cuts_long_phrases():
    tr = Trace([Step(" let", 0.9, True), Step(" me", 0.5, True), Step(" know", 0.5, True)])
    assert tr.apply(0.1, 0.1)[0] == " let me know"
    assert tr.apply(0.1, 0.1, tau_cum=0.3)[0] == " let me"
    assert tr.apply(0.1, 0.1, tau_cum=0.5)[0] == " let"


def _case(kind, truth):
    return Case(kind, "x", truth)


def test_tune_enforces_precision_in_every_position_type():
    cases, traces = [], []
    # "next" kind: always right; "exact" kind (after a finished word): always wrong, so it must be disabled
    for _ in range(60):
        cases.append(_case("boundary", " thanks"))
        traces.append(Trace([Step(" thanks", 0.9, True)], "next"))
        cases.append(_case("endword", " other"))
        traces.append(Trace([Step(" thanks", 0.9, True)], "exact"))
    chosen, report = tune(cases, traces)
    assert chosen["next"]["first"] <= 0.9
    assert chosen["exact"]["first"] > 1.0 and report["exact"]["selected"] is None
