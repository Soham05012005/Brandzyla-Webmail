import json
import shutil

import numpy as np
import pytest

from smartcompose.model import MIN_DOCS_FLOOR, ComposeModel, ModelLoadError, Step, Trace, resolve_model_dir, sha256_file
from smartcompose import textproc as tp
from smartcompose.train import count_ngrams, encode_docs, build_vocab

from conftest import MIN_DOCS, build_test_artifact, synthetic_docs

OPEN = {k: (0.0, 0.0) for k in ("next", "complete", "exact")}


def test_completes_partial_word_and_continues(model):
    res = model.suggest("Thanks for the update. Let me kn", 6, thresholds=OPEN)
    assert res and res[0].startswith("ow if you have any")
    assert "\n" not in res[0] and res[0].strip() and 0 <= res[1] <= 1


def test_next_word_has_leading_space_only_when_needed(model):
    with_space = model.suggest("Let me know if you ", 6, thresholds=OPEN)
    without = model.suggest("Let me know if you", 6, thresholds=OPEN)
    assert with_space and not with_space[0].startswith(" ")
    assert without and without[0].startswith(" ")


def test_sentence_start_is_capitalised(model):
    res = model.suggest("Thanks for the update. ", 6, thresholds=OPEN)
    assert res and res[0][0].isupper()
    res = model.suggest("Thanks for the update.", 6, thresholds=OPEN)
    assert res and res[0].startswith(" ") and res[0][1].isupper()


def test_partial_word_needs_two_characters_and_text(model):
    assert model.suggest("Let me k", 6, thresholds=OPEN) is None
    assert model.suggest("", 6, thresholds=OPEN) is None
    assert model.suggest("Hello\n", 6, thresholds=OPEN) is None
    assert model.suggest("call me at 555 1234", 6, thresholds=OPEN) is None  # caret right after a number


def test_never_empty_whitespace_or_newline(model):
    for p in ["Thanks for the", "Let me kn", "Please find", "Hi John,\n\nThanks for", "I hope you are doing"]:
        res = model.suggest(p, 10, thresholds=OPEN)
        if res:
            assert res[0].strip() and "\n" not in res[0]


def test_stops_at_sentence_end_and_respects_max_words(model):
    res = model.suggest("Let me know if you have any", 10, thresholds=OPEN)
    assert res and res[0].rstrip().endswith(".") and res[0].count(".") == 1
    res = model.suggest("Please find ", 3, thresholds=OPEN)
    assert res and 1 <= len(res[0].split()) <= 3


def _trace(*steps, kind="next"):
    return Trace([Step(t, c, w, ends_sentence=e, completes_partial=cp) for t, c, w, e, cp in steps], kind)


def test_threshold_logic():
    tr = _trace((" let", 0.9, True, False, False), (" me", 0.8, True, False, False), (" know", 0.4, True, False, False),
                ("!", 0.9, False, True, False))
    assert tr.apply(0.5, 0.5) == (" let me", 0.8)         # stops before the low-confidence word
    assert tr.apply(0.95, 0.5) is None                    # first step below tau_first
    assert tr.apply(0.5, 0.3) == (" let me know!", 0.4)   # lower tau_cont keeps going
    assert tr.apply(0.5, 0.3, max_words=2) == (" let me", 0.8)


def test_trailing_function_words_and_commas_are_trimmed():
    tr = _trace((" thanks", 0.9, True, False, False), (" for", 0.9, True, False, False), (" the", 0.9, True, False, False))
    assert tr.apply(0.1, 0.1) == (" thanks", 0.9)
    tr = _trace((" the", 0.9, True, False, False))
    assert tr.apply(0.1, 0.1) is None
    tr = _trace((" thanks", 0.9, True, False, False), (",", 0.9, False, False, False))
    assert tr.apply(0.1, 0.1) == (" thanks", 0.9)


def test_min_docs_rule_in_counting():
    docs = [("A.csv", ["rare phrase here."], set())] * 9 + [("B.csv", ["common phrase here."], set())] * 10
    vocab = list(tp.SPECIALS) + ["rare", "common", "phrase", "here"]
    flat, off = encode_docs(docs, {w: i for i, w in enumerate(vocab)})
    h9, tot9, df9 = count_ngrams(flat, off, 3, 9, parts=2)
    h10, tot10, df10 = count_ngrams(flat, off, 3, 10, parts=2)
    assert len(h9) == 5 and (df9 >= 9).all()      # 3 + 3 trigrams, one shared
    assert len(h10) == 3 and (df10 >= 10).all()   # the 9-document phrase is gone


def test_every_stored_ngram_meets_min_docs(_artifact_root):
    m = ComposeModel.load(resolve_model_dir(_artifact_root))
    assert all((t.df >= MIN_DOCS).all() for t in m.tables)
    raised = ComposeModel.load(resolve_model_dir(_artifact_root), min_docs=40)
    assert raised.metadata["effective_min_docs"] == 40
    assert all((t.df >= 40).all() for t in raised.tables)
    assert sum(len(t.nxt) for t in raised.tables) < sum(len(t.nxt) for t in m.tables)
    # a runtime value below the artifact's (or the floor) can never lower the bar
    lowered = ComposeModel.load(resolve_model_dir(_artifact_root), min_docs=1)
    assert lowered.metadata["effective_min_docs"] == MIN_DOCS


def test_artifact_below_floor_is_refused(tmp_path):
    d = build_test_artifact(tmp_path)
    meta = json.loads((d / "metadata.json").read_text())
    meta["min_docs"] = MIN_DOCS_FLOOR - 1
    (d / "metadata.json").write_text(json.dumps(meta))
    with pytest.raises(ModelLoadError, match="floor"):
        ComposeModel.load(d)
    with pytest.raises(ValueError):
        build_test_artifact(tmp_path / "x", min_docs=MIN_DOCS_FLOOR - 1)


def test_metadata_has_hashes_and_latest(fresh_artifact):
    d, root = fresh_artifact
    meta = json.loads((d / "metadata.json").read_text())
    assert meta["sha256"]["vocab.json"] == sha256_file(d / "vocab.json")
    assert meta["sha256"]["ngrams.npz"] == sha256_file(d / "ngrams.npz")
    assert (root / "LATEST").read_text() == d.name
    assert meta["min_docs"] >= MIN_DOCS_FLOOR and "thresholds" in meta and "created_at" in meta


def test_sha_mismatch_refuses_to_load(fresh_artifact):
    d, _ = fresh_artifact
    with open(d / "ngrams.npz", "ab") as f:
        f.write(b"tamper")
    with pytest.raises(ModelLoadError, match="sha256 mismatch"):
        ComposeModel.load(d)


def test_tampered_vocab_and_missing_file_refused(fresh_artifact):
    d, _ = fresh_artifact
    (d / "vocab.json").write_text('["<unk>"]')
    with pytest.raises(ModelLoadError, match="sha256 mismatch"):
        ComposeModel.load(d)


def test_missing_file_refused(fresh_artifact):
    d, _ = fresh_artifact
    (d / "ngrams.npz").unlink()
    with pytest.raises(ModelLoadError, match="missing model file"):
        ComposeModel.load(d)


def test_artifact_arrays_are_plain_numpy_no_pickle(_artifact_root):
    d = resolve_model_dir(_artifact_root)
    with np.load(d / "ngrams.npz", allow_pickle=False) as z:
        assert all(z[k].dtype != object for k in z.files)
