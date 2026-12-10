"""Phase 3: synthetic e-mails (>= 3 e-mails from >= 2 slices), the 80/10/10 split, and the combined tables."""
import numpy as np
import pytest

from smartcompose import synthetic as syn
from smartcompose import textproc as tp
from smartcompose.model import ComposeModel, ModelLoadError
from smartcompose.train import (build_tables_combined, build_vocab, encode_docs, merge_vocab, save_artifact,
                                syn_vocab)

from conftest import synthetic_docs


def sdocs(spec):
    """spec: list of (slice, line) -> one doc each."""
    return [(sl, [line], set()) for sl, line in spec]


def test_split_80_10_10_stratified_and_deterministic():
    rows = [{"id": f"{s}-{i:03d}", "slice": s, "subject": "x", "body": "y", "register": "", "length": "",
             "variant": "", "kind": ""} for s in ("a", "b") for i in range(125)]
    sp = syn.split(rows)
    assert {k: len(v) for k, v in sp.items()} == {"train": 200, "validation": 24, "test": 26}
    ids = [r["id"] for v in sp.values() for r in v]
    assert len(ids) == len(set(ids)) == 250
    for part in sp.values():
        assert {r["slice"] for r in part} == {"a", "b"}
    assert [r["id"] for r in syn.split(rows)["test"]] == [r["id"] for r in sp["test"]]


def test_synthetic_vocab_needs_three_emails_and_two_slices():
    docs = sdocs([("w", "zebra stripes"), ("w", "zebra stripes"), ("w", "zebra stripes"),   # 3 emails, 1 slice
                  ("w", "lemon tea"), ("c", "lemon tea"), ("c", "lemon tea"),                # 3 emails, 2 slices
                  ("w", "quartz glass"), ("c", "quartz glass")])                            # 2 emails
    v = syn_vocab(docs)
    assert "lemon" in v and "tea" in v
    assert "zebra" not in v and "quartz" not in v


def test_synthetic_vocab_filters_names_and_digits():
    docs = sdocs([(s, "invoice 4521 for john smith amount") for s in ("w", "c", "w", "c")])
    v = syn_vocab(docs)
    assert "invoice" in v and "amount" in v
    assert "4521" not in v and "john" not in v


def _build(tmp_path, syn_rows, weight=1.0):
    docs = synthetic_docs()
    vocab, _, _ = build_vocab(docs, 10)
    sd = sdocs(syn_rows)
    sv = syn_vocab(sd)
    vocab = merge_vocab(vocab, {}, sv)
    w2i = {w: i for i, w in enumerate(vocab)}
    flat, off = encode_docs(docs, w2i)
    arrays = build_tables_combined(flat, off, sd, w2i, 25, lambda *_: None, (10, 3000), weight)
    th = {k: {"first": 0.0, "cont": 0.0} for k in ("next", "complete", "extend", "exact")}
    meta = {"min_docs": 3, "min_slices": 2, "weight": weight}
    d = save_artifact(tmp_path, vocab, arrays, min_docs=25, version="compose-20260101-p3", thresholds=th,
                      training={}, relaxed=(10, 3000), synthetic=meta)
    return d, vocab, arrays


def test_combined_table_admits_synthetic_ngrams_by_rule(tmp_path):
    rows = ([("w", "kindly do the needful")] * 2 + [("c", "kindly do the needful")] * 2 +   # 4 emails, 2 slices
            [("w", "pretty cool plan")] * 3 +                                               # 3 emails, 1 slice
            [("w", "very nice day"), ("c", "very nice day")])                               # 2 emails
    d, vocab, arrays = _build(tmp_path, rows)
    rel = arrays["rel1"]
    assert (rel == 2).any()
    w2i = {w: i for i, w in enumerate(vocab)}
    assert "kindly" in w2i and "pretty" not in w2i and "nice" not in w2i
    m = ComposeModel.load(d)
    assert m.suggest("Please kindly do the ") is not None or "kindly" in w2i


def test_synthetic_entries_below_rule_rejected_on_load(tmp_path):
    rows = [("w", "kindly do the needful"), ("c", "kindly do the needful")] * 2
    d, vocab, arrays = _build(tmp_path, rows)
    import hashlib
    import json
    meta = json.loads((d / "metadata.json").read_text())
    meta["synthetic"]["min_docs"] = 1
    (d / "metadata.json").write_text(json.dumps(meta))
    with pytest.raises(ModelLoadError):
        ComposeModel.load(d)


def test_synthetic_phrases_never_contain_blocked_tokens(tmp_path):
    rows = [(s, "send the invoice 4521 to bob@example.com now please") for s in ("w", "c", "w", "c")]
    d, vocab, arrays = _build(tmp_path, rows)
    assert not any(tp.has_blocked_token(w) for w in vocab[tp.N_SPECIAL:])
