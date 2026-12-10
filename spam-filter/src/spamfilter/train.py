"""Train, select, evaluate and package the spam model.

    python -m spamfilter.train --data-dir .. --out-dir models [--spam-max-fpr 0.001]
                               [--suspicious-max-fpr 0.01] [--quick]
"""
from __future__ import annotations

import argparse
import datetime as dt
import gc
import hashlib
import json
import platform
import shutil
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.base import clone
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression, SGDClassifier
from sklearn.pipeline import FeatureUnion, Pipeline

from .data import add_fingerprints, drop_matching, leakage_audit, load_splits, sha256_file
from .evaluate import (
    confusion_at,
    threshold_worst_source,
    evaluate_split,
    measure_latency,
    ranking_metrics,
    recall_at_fpr,
    render_markdown,
    threshold_for_max_fpr,
)
from .preprocess import PREPROCESS_VERSION

SEED = 42
BASELINE = "intern_baseline_word_lr"
LOSO_SOURCES = ["CEAS_08.csv", "Enron.csv", "SpamAssasin.csv", "Ling.csv", "phishing_email.csv"]


# ------------------------------------------------------------------------------ candidates
def _word_tfidf(max_features: int, min_df: int) -> TfidfVectorizer:
    return TfidfVectorizer(ngram_range=(1, 2), max_features=max_features, min_df=min_df,
                           sublinear_tf=True, dtype=np.float32, lowercase=False)


def _char_tfidf(max_features: int, min_df: int) -> TfidfVectorizer:
    return TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), max_features=max_features,
                           min_df=min_df, sublinear_tf=True, dtype=np.float32, lowercase=False)


def build_candidates(quick: bool = False) -> dict[str, Pipeline]:
    """name -> unfitted Pipeline of plain sklearn objects (text in, P(spam) out)."""
    wf, cf = (30_000, 40_000) if quick else (200_000, 250_000)
    min_df = 2
    cands = {
        # The intern's recipe, now on normalized text and float32.
        BASELINE: Pipeline([
            ("tfidf", _word_tfidf(wf, min_df)),
            ("clf", LogisticRegression(solver="liblinear", class_weight="balanced", random_state=SEED)),
        ]),
        "word_char_lr": Pipeline([
            ("features", FeatureUnion([("word", _word_tfidf(wf, min_df)),
                                       ("char", _char_tfidf(cf, 3))])),
            ("clf", LogisticRegression(solver="liblinear", C=10.0, class_weight="balanced",
                                       random_state=SEED)),
        ]),
        "word_char_sgd": Pipeline([
            ("features", FeatureUnion([("word", _word_tfidf(wf, min_df)),
                                       ("char", _char_tfidf(cf, 3))])),
            ("clf", SGDClassifier(loss="log_loss", alpha=2e-6, class_weight="balanced",
                                  max_iter=50, tol=1e-4, random_state=SEED)),
        ]),
    }
    return cands


def pipeline_config(p: Pipeline) -> dict:
    """JSON-safe description of hyperparameters."""
    def clean(v):
        if isinstance(v, (str, int, float, bool)) or v is None:
            return v
        return str(v)
    out = {}
    for k, v in p.get_params(deep=True).items():
        if k.endswith(("__dtype", "__tokenizer", "__preprocessor")) or hasattr(v, "fit"):
            continue
        out[k] = clean(v)
    return out


def _fit_kwargs(weights):
    return {"clf__sample_weight": weights} if weights is not None else {}


CHAR_FIT_DOCS = 40_000  # char n-gram vocabulary/IDF are learned on at most this many training docs


def fit_pipeline(pipe: Pipeline, texts, y, weights=None, char_fit_docs: int | None = CHAR_FIT_DOCS) -> Pipeline:
    """Fit `pipe` in place. Pipelines with a FeatureUnion are fitted stage-wise to bound memory:
    word vectorizers see all docs, char vectorizers learn their vocabulary on a deterministic
    subsample (all docs transformed in chunks). The result is an ordinary fitted sklearn Pipeline."""
    feats = pipe.named_steps.get("features")
    if feats is None or not char_fit_docs or len(texts) <= char_fit_docs:
        pipe.fit(texts, y, **_fit_kwargs(weights))
        return pipe
    import scipy.sparse as sp
    texts = pd.Series(list(texts))
    sub = texts.sample(n=char_fit_docs, random_state=SEED)
    for _, vec in feats.transformer_list:
        vec.fit(texts if getattr(vec, "analyzer", "word") == "word" else sub)
    chunks = []
    for i in range(0, len(texts), 4000):
        part = texts.iloc[i:i + 4000]
        chunks.append(sp.hstack([vec.transform(part) for _, vec in feats.transformer_list],
                                format="csr", dtype=np.float32))
    X = sp.vstack(chunks, format="csr")
    del chunks
    pipe.named_steps["clf"].fit(X, np.asarray(y), **({"sample_weight": weights} if weights is not None else {}))
    return pipe


def _fit_score(pipe: Pipeline, X_tr, y_tr, X_va, weights=None):
    t0 = time.time()
    fit_pipeline(pipe, X_tr, y_tr, weights)
    return time.time() - t0, pipe.predict_proba(X_va)[:, 1]


# ------------------------------------------------------------------------------ helpers
def _subsample(df: pd.DataFrame, n: int) -> pd.DataFrame:
    if n >= len(df):
        return df
    return df.sample(n=n, random_state=SEED).reset_index(drop=True)


def select_thresholds(y, scores, spam_max_fpr: float, suspicious_max_fpr: float,
                      sources=None, method: str = "pooled", min_ham: int = 1000) -> dict:
    """method "pooled": ROC-exact pooled FPR cap. "worst_source": pooled AND per-source caps."""
    if method == "worst_source" and sources is not None:
        spam = threshold_worst_source(y, scores, sources, spam_max_fpr, min_ham)["threshold"]
        susp = threshold_worst_source(y, scores, sources, suspicious_max_fpr, min_ham)["threshold"]
    else:
        spam = threshold_for_max_fpr(y, scores, spam_max_fpr)
        susp = threshold_for_max_fpr(y, scores, suspicious_max_fpr)
    return {"spam": spam, "suspicious": min(susp, spam)}  # guard suspicious <= spam


def compute_weights(df: pd.DataFrame, scheme: str = "none", clip=(0.25, 4.0)) -> np.ndarray | None:
    """Per-row sample weights. "source": equal total weight per source_dataset; "source_label":
    equal total weight per (source, label) group. Mean weight is normalised to 1, then clipped to
    `clip` so tiny groups cannot dominate. "none" returns None (unweighted)."""
    if scheme == "none":
        return None
    keys = df["source_dataset"] if scheme == "source" else (df["source_dataset"] + "|" + df["label"].astype(str))
    counts = keys.map(keys.value_counts()).to_numpy(dtype=float)
    k = keys.nunique()
    w = (len(df) / k) / counts
    return np.clip(w, clip[0], clip[1])


def _thr(df, scores, args):
    return select_thresholds(df["label"].to_numpy(), scores, args.spam_max_fpr, args.suspicious_max_fpr,
                             sources=df["source_dataset"].to_numpy(), method=args.threshold_method)


def run_loso(best_name, cands, clean, allf, args, sources, log) -> list[dict]:
    tr_all = clean["train"]
    rows = []
    for src in sources:
        held_tr = tr_all["source_dataset"].str.contains(src, regex=False)
        if int(held_tr.sum()) == 0:
            rows.append({"held_out": src, "skipped": True})
            continue
        sub = tr_all[~held_tr]
        pipe = clone(cands[best_name])
        t0 = time.time()
        try:
            fit_pipeline(pipe, sub["norm"], sub["label"], compute_weights(sub, args.weighting))
        except MemoryError:
            rows.append({"held_out": src, "skipped": True, "reason": "MemoryError"})
            log(f"  LOSO {src}: skipped (MemoryError)")
            gc.collect()
            continue
        va = clean["validation"]
        va_o = va[~va["source_dataset"].str.contains(src, regex=False)]
        th = _thr(va_o, pipe.predict_proba(va_o["norm"])[:, 1], args)
        held = pd.concat([allf["validation"], allf["test"]])
        held = held[held["source_dataset"].str.contains(src, regex=False)]
        n0 = len(held)
        held = drop_matching(held, sub)
        y = held["label"].to_numpy()
        s = pipe.predict_proba(held["norm"])[:, 1]
        row = {
            "held_out": src, "train_rows": int(len(sub)), "n_ham": int((y == 0).sum()),
            "n_spam": int((y == 1).sum()), "dropped_dupes": int(n0 - len(held)),
            "roc_auc": ranking_metrics(y, s)["roc_auc"], "thresholds": th,
            "spam": confusion_at(y, s, th["spam"]), "suspicious": confusion_at(y, s, th["suspicious"]),
        }
        rows.append(row)
        log(f"  LOSO {src}: n={len(held)} auc={row['roc_auc']} "
            f"recall@spam={row['spam']['recall']} fpr@spam={row['spam']['fpr']} ({time.time()-t0:.0f}s)")
    return rows


def load_extra_train(paths, source_name: str = "intern") -> pd.DataFrame:
    """Extra labelled training rows (JSONL, modern-eval schema) -> frame with normalized `norm`.
    Uses build_model_input(subject, body, is_html) and respects body_format. All rows share one
    source_dataset so per-source weighting treats them as a single source."""
    from .preprocess import build_model_input
    rows = []
    for p in paths:
        for line in Path(p).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            d = json.loads(line)
            norm = build_model_input(d.get("subject"), d.get("body"), d.get("body_format") == "html")
            if norm and int(d["label"]) in (0, 1):
                rows.append({"label": int(d["label"]), "source_dataset": source_name,
                             "duplicate_group": str(d.get("id", "")), "norm": norm})
    return add_fingerprints(pd.DataFrame(rows, columns=["label", "source_dataset", "duplicate_group", "norm"]))


# ------------------------------------------------------------------------------ short-message policy
def _short_mask(texts, max_tokens: int) -> np.ndarray:
    return np.array([len(t.split()) <= max_tokens and "urltoken" not in t.split() for t in texts])


def modern_dev_rows(model, eval_dir) -> list[dict]:
    """Score the modern dev split with a bare pipeline: [{norm, label, category, score}]."""
    from .golden import GRAYMAIL_CATEGORIES, load_items
    from .preprocess import build_model_input
    items = [d for d in load_items(eval_dir, "dev") if d.get("category") not in GRAYMAIL_CATEGORIES]
    if not items:
        return []
    norms = [build_model_input(d.get("subject"), d.get("body"), d.get("body_format") == "html") for d in items]
    keep = [i for i, n in enumerate(norms) if n]
    scores = model.predict_proba([norms[i] for i in keep])[:, 1]
    return [{"norm": norms[i], "label": int(items[i]["label"]), "category": items[i].get("category", "?"),
             "origin": items[i].get("origin", "synthetic"), "score": float(s)} for i, s in zip(keep, scores)]


def _above(scores, k: int) -> float:
    """Threshold just above the (k+1)-th highest score, i.e. at most k scores are >= it."""
    a = np.sort(np.asarray(scores, dtype=float))[::-1]
    if len(a) <= k:
        return 0.0
    return float(min(1.0, a[k] + 1e-6))


def choose_short_policy(val, val_scores, thresholds, modern, grid=(4, 6, 8), spam_floor=0.99,
                        susp_grid=(0.5, 0.6, 0.7, 0.8, 0.9), max_flag_loss=0.03, min_banner_cut=0.25):
    """Pick max_tokens and short-message thresholds from validation + modern dev short rows.

    Short ham is scarce, so no FPR cap is estimated from it. Instead, for each N in `grid`
    (short = <= N tokens, no urltoken; pool = validation + modern dev, graymail excluded):
      spam_s = max(normal spam threshold, spam_floor): short mail needs very high confidence for the spam folder;
      susp_s = highest value in `susp_grid` (>= normal suspicious) that keeps the pooled short-spam
               any-flag recall within `max_flag_loss` of the normal thresholds.
    N must also cut the pooled short-ham banner rate by >= `min_banner_cut` (relative). The largest N
    that qualifies is chosen; None if none does. Returns (policy or None, table)."""
    vt = val["norm"].tolist()
    vy = val["label"].to_numpy()
    mt = [m["norm"] for m in modern]
    my = np.array([m["label"] for m in modern])
    ms = np.array([m["score"] for m in modern])
    table = []
    for N in grid:
        vm = _short_mask(vt, N)
        mm = _short_mask(mt, N) if mt else np.zeros(0, bool)
        ham = np.r_[val_scores[vm & (vy == 0)], ms[mm & (my == 0)] if len(ms) else []]
        spam = np.r_[val_scores[vm & (vy == 1)], ms[mm & (my == 1)] if len(ms) else []]
        row = {"max_tokens": N, "val_short_ham": int((vm & (vy == 0)).sum()),
               "val_short_spam": int((vm & (vy == 1)).sum()),
               "modern_short_ham": int((mm & (my == 0)).sum()) if len(ms) else 0,
               "modern_short_spam": int((mm & (my == 1)).sum()) if len(ms) else 0}
        if len(ham) < 5 or len(spam) < 5:
            table.append({**row, "usable": False})
            continue
        spam_s = max(thresholds["spam"], spam_floor)
        base_flag = float((spam >= thresholds["suspicious"]).mean())
        susp_s = thresholds["suspicious"]
        for t in susp_grid:
            if t >= thresholds["suspicious"] and base_flag - float((spam >= t).mean()) <= max_flag_loss:
                susp_s = max(susp_s, t)
        susp_s = min(susp_s, spam_s)

        def rate(a, t):
            return float((a >= t).mean())
        row.update({
            "usable": True, "suspicious": susp_s, "spam": spam_s, "n_ham_pool": int(len(ham)),
            "n_spam_pool": int(len(spam)),
            "ham_banner_before": rate(ham, thresholds["suspicious"]), "ham_banner_after": rate(ham, susp_s),
            "ham_spam_before": rate(ham, thresholds["spam"]), "ham_spam_after": rate(ham, spam_s),
            "spam_flag_before": base_flag, "spam_flag_after": rate(spam, susp_s),
            "spam_spamtier_before": rate(spam, thresholds["spam"]), "spam_spamtier_after": rate(spam, spam_s),
        })
        table.append(row)
    ok = [r for r in table if r.get("usable") and r["ham_banner_before"] > 0
          and (r["ham_banner_before"] - r["ham_banner_after"]) / r["ham_banner_before"] >= min_banner_cut]
    if not ok:
        return None, table
    best = max(ok, key=lambda r: r["max_tokens"])
    pol = {"max_tokens": best["max_tokens"], "require_no_url": True,
           "thresholds": {"spam": round(best["spam"], 4), "suspicious": round(best["suspicious"], 4)}}
    return pol, table


# ------------------------------------------------------------------------------ main
def train_and_package(args, log=print) -> dict:
    t_start = time.time()
    out_dir = Path(args.out_dir)
    reports_dir = Path(args.reports_dir)
    frames, shas = load_splits(args.data_dir, cache_dir=args.cache_dir, n_jobs=args.n_jobs)
    if args.quick:
        frames = {"train": _subsample(frames["train"], args.quick_train),
                  "validation": _subsample(frames["validation"], args.quick_eval),
                  "test": _subsample(frames["test"], args.quick_eval)}
    log(f"loaded: { {k: len(v) for k, v in frames.items()} }")
    audit, clean, allf = leakage_audit(frames)
    del frames  # free memory; the fingerprinted copies live in allf/clean
    log(f"leakage audit: val {audit['pairs']['validation_in_train']['any_pct']}%, "
        f"test {audit['pairs']['test_in_train']['any_pct']}% match train; clean rows {audit['rows']}")
    extra_info = None
    if args.extra_train:
        extra = load_extra_train(args.extra_train)
        clean["train"] = pd.concat([clean["train"], extra], ignore_index=True)
        allf["train"] = pd.concat([allf["train"], extra], ignore_index=True)
        extra_info = {"files": {Path(p).name: sha256_file(p) for p in args.extra_train},
                      "rows": int(len(extra)), "spam": int(extra["label"].sum()),
                      "ham": int((extra["label"] == 0).sum())}
        log(f"extra training rows: {extra_info}")
    tr, va, te = clean["train"], clean["validation"], clean["test"]
    for name, d in (("train", tr), ("validation", va), ("test", te)):
        if d["label"].nunique() < 2:
            raise ValueError(f"{name} split has a single class after cleaning")

    cands = build_candidates(args.quick)
    if args.candidates:
        cands = {k: v for k, v in cands.items() if k in args.candidates}
        if not cands:
            raise SystemExit(f"no candidates left after --candidates {args.candidates}")
    weights = compute_weights(tr, args.weighting)
    results, fitted, val_scores = [], {}, {}
    for name, pipe in cands.items():
        log(f"fitting {name} (weighting={args.weighting}) ...")
        secs, s = _fit_score(pipe, tr["norm"], tr["label"], va["norm"], weights)
        yv = va["label"].to_numpy()
        res = {"name": name, "fit_seconds": secs, **ranking_metrics(yv, s),
               "recall_at_fpr_0.001": recall_at_fpr(yv, s, 0.001),
               "recall_at_fpr_0.01": recall_at_fpr(yv, s, 0.01),
               "recall_at_fpr_0.005": recall_at_fpr(yv, s, 0.005)}
        results.append(res)
        fitted[name], val_scores[name] = pipe, s
        log(f"  {name}: fit {secs:.0f}s auc={res['roc_auc']:.5f} pr={res['pr_auc']:.5f} "
            f"recall@0.1%={res['recall_at_fpr_0.001']:.4f} recall@1%={res['recall_at_fpr_0.01']:.4f}")
    key = "recall_at_fpr_0.001" if args.spam_max_fpr <= 0.0015 else "recall_at_fpr_0.01"
    contenders = [r for r in results if r["name"] != BASELINE] or results
    best = max(contenders, key=lambda r: (round(r[key], 6), r["pr_auc"]))
    best_name = best["name"]
    model = fitted[best_name]
    log(f"selected: {best_name}")

    yv = va["label"].to_numpy()
    thresholds = _thr(va, val_scores[best_name], args)
    test_scores = model.predict_proba(te["norm"])[:, 1]
    metrics = {
        "validation": evaluate_split(va, val_scores[best_name], thresholds),
        "test": evaluate_split(te, test_scores, thresholds),
    }
    yt = te["label"].to_numpy()

    def row(label, s, thr):
        c = confusion_at(yt, s, thr)
        return {"label": label, "fpr": c["fpr"], "recall": c["recall"], "fp": c["fp"], "fn": c["fn"],
                "threshold": thr}

    intern_rows = []
    if BASELINE in fitted:
        base_thr = _thr(va, val_scores[BASELINE], args)
        base_test = fitted[BASELINE].predict_proba(te["norm"])[:, 1]
        intern_thr_05 = threshold_for_max_fpr(yv, val_scores[BASELINE], 0.005)
        new_thr_05 = threshold_for_max_fpr(yv, val_scores[best_name], 0.005)
        intern_rows = [
            row("intern recipe (normalized text), 0.5% FPR threshold", base_test, intern_thr_05),
            row("intern recipe, spam tier (0.1% FPR)", base_test, base_thr["spam"]),
            row("intern recipe, suspicious tier (1% FPR)", base_test, base_thr["suspicious"]),
            row(f"{best_name}, 0.5% FPR threshold", test_scores, new_thr_05),
            row(f"{best_name}, spam tier (0.1% FPR)", test_scores, thresholds["spam"]),
            row(f"{best_name}, suspicious tier (1% FPR)", test_scores, thresholds["suspicious"]),
        ]

    raw_te = allf["test"]
    raw_scores = model.predict_proba(raw_te["norm"])[:, 1]
    raw_eval = {t: confusion_at(raw_te["label"].to_numpy(), raw_scores, thr) for t, thr in thresholds.items()}

    # short-message policy (validation short rows + modern dev)
    short_policy, short_table = None, []
    if args.short_policy == "auto":
        modern = modern_dev_rows(model, args.eval_dir) if Path(args.eval_dir).exists() else []
        short_policy, short_table = choose_short_policy(va, val_scores[best_name], thresholds, modern)
        log(f"short-message policy: {short_policy}")

    latency = measure_latency(model, te["norm"].tolist(), n=args.latency_calls)

    created = dt.datetime.now(dt.timezone.utc)
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = out_dir / "_model.joblib.tmp"
    joblib.dump(model, tmp, compress=3)
    sha = hashlib.sha256(tmp.read_bytes()).hexdigest()
    version = f"spam-{created:%Y%m%d}-{sha[:7]}"
    vdir = out_dir / version
    vdir.mkdir(parents=True, exist_ok=True)
    shutil.move(str(tmp), vdir / "model.joblib")
    size_mb = (vdir / "model.joblib").stat().st_size / 1e6

    cfg = {"selected_model": best_name, "seed": SEED, "weighting": args.weighting,
           "weight_clip": [0.25, 4.0], "threshold_method": args.threshold_method,
           "hyperparameters": pipeline_config(model)}
    meta = {
        "model_version": version,
        "created_at": created.isoformat(timespec="seconds"),
        "preprocess_version": PREPROCESS_VERSION,
        "python_version": platform.python_version(),
        "sklearn_version": sklearn.__version__,
        "numpy_version": np.__version__,
        "artifact_sha256": sha,
        "thresholds": {k: float(v) for k, v in thresholds.items()},
        "threshold_policy": {"spam_max_fpr": args.spam_max_fpr,
                             "suspicious_max_fpr": args.suspicious_max_fpr, "selected_on": "validation"},
        "metrics": {"validation": metrics["validation"], "test": metrics["test"]},
        "training_data": {"files": shas,
                         "rows": {"train": int(len(tr)), "validation": int(len(va)), "test": int(len(te)),
                                  "validation_before_dedup": audit["rows"]["validation"]["before"],
                                  "test_before_dedup": audit["rows"]["test"]["before"]},
                         "deduplicated_against_train": True, "quick": bool(args.quick),
                         **({"extra_train": extra_info} if extra_info else {})},
        "config": cfg,
    }
    if short_policy:
        meta["short_message_policy"] = short_policy
    (vdir / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    if not args.no_latest:
        (out_dir / "LATEST").write_text(version + "\n", encoding="utf-8")

    del fitted
    gc.collect()
    loso = []
    if not args.skip_loso:
        log("leave-one-source-out ...")
        loso = run_loso(best_name, cands, clean, allf, args, args.loso_sources, log)

    report = {
        "model_version": version, "created_at": meta["created_at"], "quick": bool(args.quick),
        "preprocess_version": PREPROCESS_VERSION, "selected_model": best_name, "config": cfg,
        "leakage_audit": audit, "candidates": results,
        "thresholds": meta["thresholds"], "threshold_policy": meta["threshold_policy"],
        "metrics": metrics, "intern_baseline": {"rows": intern_rows},
        "short_message_policy": short_policy, "short_policy_candidates": short_table,
        "test_without_dedup_selected_model": raw_eval,
        "loso": loso, "latency": latency, "artifact_size_mb": size_mb,
        "elapsed_seconds": time.time() - t_start,
    }
    reports_dir.mkdir(parents=True, exist_ok=True)
    md = render_markdown(report)
    (reports_dir / f"evaluation_{version}.json").write_text(json.dumps(report, indent=2, default=float), encoding="utf-8")
    (reports_dir / f"evaluation_{version}.md").write_text(md, encoding="utf-8")
    if args.update_main_report:
        (reports_dir / "evaluation.json").write_text(json.dumps(report, indent=2, default=float), encoding="utf-8")
        (reports_dir / "evaluation.md").write_text(md, encoding="utf-8")
    log(f"wrote {vdir} ({size_mb:.1f} MB), thresholds {meta['thresholds']}")
    return {"version": version, "dir": vdir, "metadata": meta, "report": report}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="spamfilter-train", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data-dir", default="..")
    p.add_argument("--out-dir", default="models")
    p.add_argument("--reports-dir", default="reports")
    p.add_argument("--cache-dir", default=".cache")
    p.add_argument("--eval-dir", default="eval/modern", help="modern golden set (dev split used for the short policy)")
    p.add_argument("--extra-train", nargs="*", default=None, help="extra training JSONL (source 'intern')")
    p.add_argument("--spam-max-fpr", type=float, default=0.001)
    p.add_argument("--suspicious-max-fpr", type=float, default=0.01)
    p.add_argument("--weighting", choices=["none", "source", "source_label"], default="none")
    p.add_argument("--threshold-method", choices=["pooled", "worst_source"], default="pooled")
    p.add_argument("--short-policy", choices=["auto", "off"], default="off")
    p.add_argument("--candidates", nargs="*", default=None, help="restrict to these candidate names")
    p.add_argument("--no-latest", action="store_true", help="do not update models/LATEST")
    p.add_argument("--update-main-report", action="store_true", help="also write reports/evaluation.{md,json}")
    p.add_argument("--quick", action="store_true", help="subsample + smaller features (fast iteration)")
    p.add_argument("--quick-train", type=int, default=15_000)
    p.add_argument("--quick-eval", type=int, default=6_000)
    p.add_argument("--skip-loso", action="store_true")
    p.add_argument("--loso-sources", nargs="*", default=LOSO_SOURCES)
    p.add_argument("--latency-calls", type=int, default=500)
    p.add_argument("--n-jobs", type=int, default=-1)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not 0 < args.spam_max_fpr <= 1 or not 0 < args.suspicious_max_fpr <= 1:
        raise SystemExit("max-fpr values must be in (0, 1]")
    train_and_package(args, log=lambda m: print(m, flush=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
