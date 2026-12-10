import hashlib
import json

import joblib
import numpy as np
import pandas as pd
import pytest

from spamfilter import evaluate as E
from spamfilter import train as T
from spamfilter.preprocess import PREPROCESS_VERSION, build_model_input

SPAM_WORDS = "free winner prize cash viagra pills offer click now limited urgent bonus credit loan casino".split()
HAM_WORDS = "meeting schedule project report lunch review draft team budget call tomorrow notes agenda update".split()
COMMON = "the and for with please thanks regarding about this that from will have".split()


def _make(n, rng, sources=("A.csv", "B.csv")):
    rows = []
    for i in range(n):
        spam = i % 2
        words = list(rng.choice(SPAM_WORDS if spam else HAM_WORDS, 8)) + list(rng.choice(COMMON, 8))
        if rng.random() < 0.05:  # label noise-free confusers
            words += list(rng.choice(SPAM_WORDS if not spam else HAM_WORDS, 1))
        rng.shuffle(words)
        rows.append((" ".join(words) + f" uniq{rng.integers(10**6)}", spam, sources[(i // 2) % 2], f"g{i}"))
    return pd.DataFrame(rows, columns=["text", "label", "source_dataset", "duplicate_group"])


@pytest.fixture()
def data_dir(tmp_path):
    rng = np.random.default_rng(0)
    d = tmp_path / "data"
    d.mkdir()
    train = _make(600, rng)
    train.to_csv(d / "spam_train.csv", index=False)
    val = pd.concat([_make(240, rng), train.iloc[:12]])  # includes 12 leaked rows
    val.to_csv(d / "spam_validation.csv", index=False)
    _make(240, rng).to_csv(d / "spam_test.csv", index=False)
    return d


def run(data_dir, tmp_path, **kw):
    argv = ["--data-dir", str(data_dir), "--out-dir", str(tmp_path / "models"),
            "--reports-dir", str(tmp_path / "reports"), "--cache-dir", str(tmp_path / "cache"),
            "--quick", "--quick-train", "600", "--quick-eval", "400", "--latency-calls", "20",
            "--n-jobs", "1", "--loso-sources", "A.csv"]
    args = T.build_parser().parse_args(argv + kw.get("extra", []))
    return T.train_and_package(args, log=lambda m: None)


def test_end_to_end(data_dir, tmp_path):
    res = run(data_dir, tmp_path)
    models = tmp_path / "models"
    version = (models / "LATEST").read_text().strip()
    assert version == res["version"]
    vdir = models / version
    meta = json.loads((vdir / "metadata.json").read_text())
    for key in ["model_version", "created_at", "preprocess_version", "python_version", "sklearn_version",
                "numpy_version", "artifact_sha256", "thresholds", "threshold_policy", "metrics",
                "training_data", "config"]:
        assert key in meta
    assert meta["preprocess_version"] == PREPROCESS_VERSION
    sha = hashlib.sha256((vdir / "model.joblib").read_bytes()).hexdigest()
    assert meta["artifact_sha256"] == sha
    assert version.startswith("spam-") and version.endswith(sha[:7]) and len(version.split("-")) == 3
    th = meta["thresholds"]
    assert 0 <= th["suspicious"] <= th["spam"] <= 1
    assert meta["threshold_policy"] == {"spam_max_fpr": 0.001, "suspicious_max_fpr": 0.01,
                                        "selected_on": "validation"}
    assert set(meta["training_data"]["files"]) == {"spam_train.csv", "spam_validation.csv", "spam_test.csv"}
    assert meta["training_data"]["rows"]["validation"] < meta["training_data"]["rows"]["validation_before_dedup"]

    model = joblib.load(vdir / "model.joblib")
    probs = model.predict_proba([build_model_input(None, "free winner cash prize click now"),
                                 build_model_input("meeting", "project report lunch agenda")])[:, 1]
    assert probs.shape == (2,) and probs[0] > probs[1]

    assert (tmp_path / "reports" / f"evaluation_{version}.md").read_text().startswith("# Spam filter evaluation")
    rep = json.loads((tmp_path / "reports" / f"evaluation_{version}.json").read_text())
    assert rep["leakage_audit"]["pairs"]["validation_in_train"]["any"] >= 12
    assert rep["loso"][0]["held_out"] == "A.csv"
    assert rep["latency"]["p50_ms"] > 0


def test_pickle_has_only_sklearn_objects(data_dir, tmp_path):
    res = run(data_dir, tmp_path)
    model = joblib.load(res["dir"] / "model.joblib")
    mods = {type(o).__module__.split(".")[0] for _, o in model.steps}
    assert mods <= {"sklearn"}


def test_threshold_for_max_fpr_reaches_high_values():
    rng = np.random.default_rng(1)
    y = np.r_[np.zeros(5000), np.ones(5000)]
    s = np.r_[rng.uniform(0, 0.999999, 5000), rng.uniform(0.5, 1, 5000)]
    thr = E.threshold_for_max_fpr(y, s, 0.001)
    c = E.confusion_at(y, s, thr)
    assert c["fpr"] <= 0.001 and thr > 0.99
    # a looser cap yields a lower or equal threshold and higher or equal recall
    thr2 = E.threshold_for_max_fpr(y, s, 0.01)
    assert thr2 <= thr and E.confusion_at(y, s, thr2)["recall"] >= c["recall"]


def test_select_thresholds_guard():
    y = np.array([0, 0, 0, 1, 1, 1])
    s = np.array([0.1, 0.2, 0.9, 0.8, 0.95, 0.99])
    th = T.select_thresholds(y, s, 0.0, 0.5)  # nonsensical ordering of caps
    assert th["suspicious"] <= th["spam"]
    th = T.select_thresholds(y, s, 0.5, 0.0)
    assert th["suspicious"] <= th["spam"]


def test_confusion_at_counts():
    c = E.confusion_at([0, 0, 1, 1], [0.1, 0.6, 0.7, 0.4], 0.5)
    assert (c["tp"], c["fp"], c["fn"], c["tn"]) == (1, 1, 1, 1)


def test_candidates_are_plain_sklearn():
    for name, p in T.build_candidates(quick=True).items():
        assert type(p).__module__.startswith("sklearn")


# ---------------------------------------------------------------- phase 2
def test_compute_weights_schemes():
    df = pd.DataFrame({"source_dataset": ["big"] * 90 + ["small"] * 10, "label": [0] * 45 + [1] * 45 + [1] * 10})
    assert T.compute_weights(df, "none") is None
    w = T.compute_weights(df, "source")
    assert w[:90].sum() == pytest.approx(w[90:].sum(), rel=0.3) or w.max() <= 4.0
    assert w.min() >= 0.25 and w.max() <= 4.0
    wl = T.compute_weights(df, "source_label")
    assert wl[:45].mean() > 0 and wl.min() >= 0.25 and wl.max() <= 4.0


def test_threshold_worst_source_binds_on_bad_source():
    rng = np.random.default_rng(3)
    n = 4000
    y = np.r_[np.zeros(2 * n), np.ones(n)]
    src = np.r_[["good"] * n, ["bad"] * n, ["spam"] * n]
    s = np.r_[rng.uniform(0, 0.5, n), rng.uniform(0, 0.99, n), rng.uniform(0.6, 1, n)]
    r = E.threshold_worst_source(y, s, src, 0.001, min_ham=1000)
    assert r["binding"] == "bad"
    pooled = E.threshold_for_max_fpr(y, s, 0.001)
    assert r["threshold"] >= pooled - 1e-9
    # per-source FP counts respect floor(0.001 * 4000) = 4
    assert ((s >= r["threshold"]) & (src == "bad")).sum() <= 4


def test_threshold_worst_source_small_source_allows_one():
    y = np.r_[np.zeros(300), np.zeros(5000), np.ones(100)]
    src = np.r_[["tiny"] * 300, ["big"] * 5000, ["s"] * 100]
    s = np.r_[np.linspace(0, 0.8, 300), np.linspace(0, 0.5, 5000), np.linspace(0.6, 1, 100)]
    r = E.threshold_worst_source(y, s, src, 0.001, min_ham=1000)
    assert ((s >= r["threshold"]) & (src == "tiny")).sum() <= 1


def test_choose_short_policy():
    rng = np.random.default_rng(5)
    val = pd.DataFrame({"norm": ["hi there"] * 100 + ["win cash now"] * 100, "label": [0] * 100 + [1] * 100})
    vs = np.r_[rng.uniform(0.2, 0.6, 100), rng.uniform(0.97, 1.0, 100)]
    modern = [{"norm": "lunch at numtoken", "label": 0, "score": 0.4, "category": "p"} for _ in range(20)]
    pol, table = T.choose_short_policy(val, vs, {"spam": 0.9, "suspicious": 0.3}, modern, grid=(3, 5))
    assert pol is not None and pol["require_no_url"] is True
    assert pol["thresholds"]["suspicious"] > 0.3 and pol["thresholds"]["spam"] >= pol["thresholds"]["suspicious"]
    assert all("max_tokens" in r for r in table)


def test_golden_end_to_end_with_policy(data_dir, tmp_path):
    from spamfilter import golden
    res = run(data_dir, tmp_path, extra=["--short-policy", "off"])
    ev = tmp_path / "ev"
    ev.mkdir()
    rows = [{"id": "h", "subject": "meeting", "body": "project report lunch agenda", "body_format": "text",
             "label": 0, "category": "work", "split": "dev", "origin": "synthetic"},
            {"id": "s", "subject": "free winner", "body": "cash prize click now bonus", "body_format": "html",
             "label": 1, "category": "promo", "split": "dev", "origin": "synthetic"}]
    (ev / "ham.jsonl").write_text(json.dumps(rows[0]) + "\n")
    (ev / "spam.jsonl").write_text(json.dumps(rows[1]) + "\n")
    out = golden.evaluate_model_dir(res["dir"], "dev", ev, tmp_path / "rep")
    assert out["summary"]["overall"]["n"] == 2
    assert (tmp_path / "rep" / f"modern_eval_{res['version']}_dev.md").exists()


def test_fit_pipeline_staged_matches_interface():
    rng = np.random.default_rng(1)
    df = _make(300, rng)
    texts = [build_model_input(None, t) for t in df["text"]]
    pipe = T.build_candidates(quick=True)["word_char_lr"]
    T.fit_pipeline(pipe, texts, df["label"].to_numpy(), char_fit_docs=100)
    p = pipe.predict_proba(texts[:5])
    assert p.shape == (5, 2) and (pipe.score(texts, df["label"]) > 0.9)
    import pickle
    assert pickle.loads(pickle.dumps(pipe)).predict_proba(texts[:2]).shape == (2, 2)
