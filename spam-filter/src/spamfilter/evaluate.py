"""Metrics, threshold selection, latency measurement and report rendering."""
from __future__ import annotations

import time

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score, roc_curve


def threshold_for_max_fpr(y_true, scores, max_fpr: float) -> float:
    """Lowest threshold (=> highest recall) whose FPR (predict spam if score >= thr) <= max_fpr.

    Uses the exact ROC curve, so thresholds near 1.0 are reachable. If no non-trivial
    threshold satisfies the cap the result is nextafter(max score, inf) (flags nothing).
    """
    y = np.asarray(y_true)
    s = np.asarray(scores, dtype=np.float64)
    fpr, _, thr = roc_curve(y, s)
    ok = np.where(fpr <= max_fpr)[0]
    t = float(thr[ok[-1]]) if len(ok) else float("inf")
    if not np.isfinite(t):  # roc_curve's leading sentinel
        t = float(np.nextafter(s.max(), np.inf))
    return min(max(t, 0.0), 1.0)


def confusion_at(y_true, scores, thr: float) -> dict:
    y = np.asarray(y_true)
    pred = np.asarray(scores) >= thr
    tp = int(((pred) & (y == 1)).sum())
    fp = int(((pred) & (y == 0)).sum())
    fn = int(((~pred) & (y == 1)).sum())
    tn = int(((~pred) & (y == 0)).sum())
    P, N = tp + fn, fp + tn
    return {
        "threshold": float(thr), "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "n_spam": P, "n_ham": N,
        "fpr": fp / N if N else None,
        "recall": tp / P if P else None,
        "precision": tp / (tp + fp) if (tp + fp) else None,
    }


def ranking_metrics(y_true, scores) -> dict:
    y = np.asarray(y_true)
    if len(np.unique(y)) < 2:
        return {"roc_auc": None, "pr_auc": None}
    return {"roc_auc": float(roc_auc_score(y, scores)),
            "pr_auc": float(average_precision_score(y, scores))}


def recall_at_fpr(y_true, scores, max_fpr: float) -> float:
    y = np.asarray(y_true)
    fpr, tpr, _ = roc_curve(y, scores)
    ok = np.where(fpr <= max_fpr)[0]
    return float(tpr[ok[-1]]) if len(ok) else 0.0


def evaluate_split(df, scores, thresholds: dict) -> dict:
    """Full metric block for one split at the given tier thresholds."""
    y = df["label"].to_numpy()
    out = {"rows": int(len(df)), **ranking_metrics(y, scores), "tiers": {}, "per_source": {}}
    for tier, thr in thresholds.items():
        out["tiers"][tier] = confusion_at(y, scores, thr)
    src = df["source_dataset"].to_numpy()
    for name in sorted(set(src)):
        m = src == name
        out["per_source"][name] = {
            "rows": int(m.sum()),
            "n_ham": int((y[m] == 0).sum()), "n_spam": int((y[m] == 1).sum()),
            "roc_auc": ranking_metrics(y[m], scores[m])["roc_auc"],
            **{t: {k: c[k] for k in ("fp", "fn", "fpr", "recall")}
               for t, c in ((t, confusion_at(y[m], scores[m], thr)) for t, thr in thresholds.items())},
        }
    return out


def measure_latency(model, texts: list[str], n: int = 500) -> dict:
    """Single-message predict_proba latency in ms."""
    texts = [texts[i % len(texts)] for i in range(n)]
    for t in texts[:10]:
        model.predict_proba([t])
    lat = []
    for t in texts:
        t0 = time.perf_counter()
        model.predict_proba([t])
        lat.append((time.perf_counter() - t0) * 1000)
    a = np.array(lat)
    return {"calls": n, "p50_ms": float(np.percentile(a, 50)), "p99_ms": float(np.percentile(a, 99)),
            "mean_ms": float(a.mean())}


# ----------------------------------------------------------------------------- rendering
def _pct(x, d=3):
    return "n/a" if x is None else f"{100 * x:.{d}f}%"


def _f(x, d=5):
    return "n/a" if x is None else f"{x:.{d}f}"


def render_markdown(r: dict) -> str:
    L: list[str] = []
    L.append(f"# Spam filter evaluation: {r['model_version']}\n")
    L.append(f"Generated {r['created_at']}. Preprocess version {r['preprocess_version']}. "
             f"Mode: {'QUICK (subsampled, not for production)' if r.get('quick') else 'full'}.\n")
    a = r["leakage_audit"]
    L.append("## 1. Leakage audit (after normalization)\n")
    L.append("Fingerprints: exact normalized text; sorted unique content-token set; first 30 content "
             "tokens (url/email/number placeholders removed). A validation row is leaked if any "
             "fingerprint matches train; a test row if it matches train or validation.\n")
    L.append("| pair | rows | exact | token-set | head-30 | any | any % | label conflicts (exact) |")
    L.append("|---|---|---|---|---|---|---|---|")
    for k, v in a["pairs"].items():
        L.append(f"| {k} | {v['rows']} | {v['exact']} | {v['set']} | {v['head']} | {v['any']} | "
                 f"{v['any_pct']:.2f}% | {v['label_conflicts']} |")
    L.append("")
    for name in ("validation", "test"):
        L.append(f"Leaked rows per source ({name}):\n")
        L.append("| source | rows | leaked | % |\n|---|---|---|---|")
        for row in a["per_source"][name]:
            L.append(f"| {row['source']} | {row['rows']} | {row['leaked']} | {row['pct']:.2f}% |")
        L.append("")
    L.append("Rows before -> after dedup: " + ", ".join(
        f"{k} {v['before']} -> {v['after']}" for k, v in a["rows"].items()) + ".\n")
    L.append("All threshold selection and final metrics below use the CLEAN (deduplicated) sets.\n")

    L.append("## 2. Candidate models (clean validation)\n")
    L.append("| model | fit s | ROC-AUC | PR-AUC | recall @ FPR<=0.1% | recall @ FPR<=1% |\n|---|---|---|---|---|---|")
    for c in r["candidates"]:
        flag = " **(selected)**" if c["name"] == r["selected_model"] else ""
        L.append(f"| {c['name']}{flag} | {c['fit_seconds']:.0f} | {_f(c['roc_auc'])} | {_f(c['pr_auc'])} | "
                 f"{_pct(c['recall_at_fpr_0.001'])} | {_pct(c['recall_at_fpr_0.01'])} |")
    L.append("")

    th = r["thresholds"]
    L.append("## 3. Thresholds (selected on clean validation)\n")
    L.append(f"spam >= {th['spam']:.6f} (max FPR {r['threshold_policy']['spam_max_fpr']}), "
             f"suspicious >= {th['suspicious']:.6f} (max FPR {r['threshold_policy']['suspicious_max_fpr']}).\n")

    L.append("## 4. Final evaluation on clean test\n")
    t = r["metrics"]["test"]
    L.append(f"{t['rows']} rows. ROC-AUC {_f(t['roc_auc'])}, PR-AUC {_f(t['pr_auc'])}.\n")
    L.append("| tier | threshold | FP | FN | TP | TN | FPR | recall | precision |\n|---|---|---|---|---|---|---|---|---|")
    for tier, c in t["tiers"].items():
        L.append(f"| {tier} | {c['threshold']:.6f} | {c['fp']} | {c['fn']} | {c['tp']} | {c['tn']} | "
                 f"{_pct(c['fpr'])} | {_pct(c['recall'])} | {_pct(c['precision'])} |")
    L.append("")
    v = r["metrics"]["validation"]
    L.append("Validation at the same thresholds (optimistic: thresholds were tuned here):\n")
    L.append("| tier | FPR | recall |\n|---|---|---|")
    for tier, c in v["tiers"].items():
        L.append(f"| {tier} | {_pct(c['fpr'])} | {_pct(c['recall'])} |")
    L.append("")

    if r.get("test_without_dedup_selected_model"):
        w = r["test_without_dedup_selected_model"]
        L.append("For reference, the same model on the UNcleaned test set (leaked rows kept) looks better than "
                 "it is: " + "; ".join(f"{k} tier FPR {_pct(c['fpr'])}, recall {_pct(c['recall'])}"
                                       for k, c in w.items()) + ".\n")

    if r.get("intern_baseline"):
        b = r["intern_baseline"]
        L.append("## 5. Intern baseline vs new model (same clean test set)\n")
        L.append(f"Intern config (word 1-2gram TF-IDF, 200k feats, LogisticRegression liblinear balanced) "
                 f"retrained on normalized text; its thresholds are chosen on clean validation at the same "
                 f"FPR policy. Also shown: the intern's original recipe of a single 0.5% FPR threshold.\n")
        L.append("(For orientation, the intern's own notebook reported FPR 0.4965% / recall 98.42% on the "
                 "uncleaned test set using raw text; that figure was not re-run here.)\n")
        L.append("| model / operating point | test FPR | test recall | FP | FN |\n|---|---|---|---|---|")
        for row in b["rows"]:
            L.append(f"| {row['label']} | {_pct(row['fpr'])} | {_pct(row['recall'])} | {row['fp']} | {row['fn']} |")
        L.append("")

    L.append("## 6. Per-source breakdown (clean test)\n")
    L.append("| source | ham | spam | ROC-AUC | spam-tier FPR | spam-tier recall | suspicious-tier FPR | suspicious-tier recall |\n|---|---|---|---|---|---|---|---|")
    for s, d in t["per_source"].items():
        L.append(f"| {s} | {d['n_ham']} | {d['n_spam']} | {_f(d['roc_auc'])} | {_pct(d['spam']['fpr'])} | "
                 f"{_pct(d['spam']['recall'])} | {_pct(d['suspicious']['fpr'])} | {_pct(d['suspicious']['recall'])} |")
    L.append("")

    if r.get("loso"):
        L.append("## 7. Leave-one-source-out generalization\n")
        L.append("Train on all other sources (train split), choose the spam threshold on validation of the "
                 "other sources at the spam FPR cap, then evaluate on the held-out source's validation+test "
                 "rows after removing near-duplicates of the reduced training set (phishing_email.csv "
                 "re-contains other corpora, so this removal matters). Single-class sources have no ROC-AUC/FPR.\n")
        L.append("| held-out | rows (ham/spam) | ROC-AUC | recall @ spam thr | FPR @ spam thr | recall @ susp thr | FPR @ susp thr | dropped as dupes |\n|---|---|---|---|---|---|---|---|")
        for row in r["loso"]:
            if row.get("skipped"):
                L.append(f"| {row['held_out']} | skipped | | | | | | |")
                continue
            L.append(f"| {row['held_out']} | {row['n_ham']}/{row['n_spam']} | {_f(row['roc_auc'])} | "
                     f"{_pct(row['spam']['recall'])} | {_pct(row['spam']['fpr'])} | "
                     f"{_pct(row['suspicious']['recall'])} | {_pct(row['suspicious']['fpr'])} | {row['dropped_dupes']} |")
        L.append("")

    lat = r["latency"]
    L.append("## 8. Latency and size\n")
    L.append(f"Single-message predict_proba (normalized text, {lat['calls']} calls, 1 thread): "
             f"p50 {lat['p50_ms']:.2f} ms, p99 {lat['p99_ms']:.2f} ms, mean {lat['mean_ms']:.2f} ms. "
             f"Artifact model.joblib: {r['artifact_size_mb']:.1f} MB.\n")
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------ short-message policy
def short_policy_applies(text: str, policy: dict | None) -> bool:
    """True if the short-message thresholds replace the normal ones for this model input."""
    if not policy:
        return False
    toks = text.split()
    if len(toks) > int(policy["max_tokens"]):
        return False
    if policy.get("require_no_url", True) and "urltoken" in toks:
        return False
    return True


def decide_with_policy(score: float, text: str, thresholds: dict, policy: dict | None) -> str:
    th = policy["thresholds"] if short_policy_applies(text, policy) else thresholds
    if score >= th["spam"]:
        return "spam"
    if score >= th["suspicious"]:
        return "suspicious"
    return "ham"


# ------------------------------------------------------------------ worst-source cutoffs
def threshold_worst_source(y_true, scores, sources, max_fpr: float, min_ham: int = 1000) -> dict:
    """Lowest threshold meeting the FPR target pooled AND per source.

    - pooled: FP <= floor(max_fpr * n_ham)
    - source with >= min_ham ham: FP <= floor(max_fpr * n_ham_source)  (FPR <= target)
    - smaller source: FP <= ceil(max_fpr * n_ham_source) (a 0.1% FPR is not measurable on a few
      hundred ham; this allows at most one FP per 1/max_fpr ham, rounded up)
    The threshold is placed midway between the binding ham score and the next distinct score so it is
    not glued to a single validation message. Returns {"threshold", "binding": group name, "pooled_only"}.
    """
    y = np.asarray(y_true)
    s = np.asarray(scores, dtype=np.float64)
    src = np.asarray(sources)
    ham = y == 0

    def need(hs, k):  # score that must be strictly exceeded so at most k ham are >= t
        hs = np.sort(hs)[::-1]
        return float(hs[k]) if len(hs) > k else -np.inf

    n = int(ham.sum())
    best, binding = need(s[ham], int(np.floor(max_fpr * n))), "pooled"
    pooled_t = best
    for g in np.unique(src[ham]):
        hs = s[ham & (src == g)]
        ng = len(hs)
        k = int(np.floor(max_fpr * ng)) if ng >= min_ham else int(np.ceil(max_fpr * ng))
        t = need(hs, k)
        if t > best:
            best, binding = t, str(g)
    if not np.isfinite(best):
        return {"threshold": 0.0, "binding": binding, "pooled_threshold": 0.0}
    uniq = np.unique(s)
    nxt = uniq[np.searchsorted(uniq, best, side="right")] if (uniq > best).any() else min(1.0, best + 1e-6)
    thr = (best + nxt) / 2.0
    # no ham exactly at best+ may satisfy; midpoint is > best so <= k ham score >= thr
    return {"threshold": float(min(max(thr, 0.0), 1.0)), "binding": binding,
            "pooled_threshold": float(pooled_t)}
