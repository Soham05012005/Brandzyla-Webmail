"""Modern golden-set evaluation of a model artifact.

    python -m spamfilter.golden --model-dir models [--split dev|holdout|all]

Scores come from the serving class (`SpamModel`). Labels are decided here with the same rule
as serving, including the optional `short_message_policy` from metadata.json, so the result
is correct whether or not the loaded inference.py applies the policy itself.
Never use this set for training. `holdout` is for final reporting only.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import preprocess
from .evaluate import decide_with_policy
from .inference import MailInput, SpamModel, resolve_model_dir

DEFAULT_DIR = Path("eval/modern")
# Opted-in marketing: labelled ham in the synthetic set but spam by the intern labels, so text alone
# cannot decide. Reported on its own row and excluded from headline ham metrics and the gate.
GRAYMAIL_CATEGORIES = {"marketing_legit"}


def load_items(eval_dir: str | Path = DEFAULT_DIR, split: str = "all") -> list[dict]:
    eval_dir = Path(eval_dir)
    files = [eval_dir / "ham.jsonl", eval_dir / "spam.jsonl"]
    files += sorted((eval_dir / "real").glob("*.jsonl")) if (eval_dir / "real").is_dir() else []
    items = []
    for f in files:
        if not f.exists():
            continue
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                d = json.loads(line)
                d.setdefault("origin", "real" if f.parent.name == "real" else "synthetic")
                items.append(d)
    if split != "all":
        items = [d for d in items if d.get("split") == split]
    return items


def score_items(model: SpamModel, items: list[dict]) -> list[dict]:
    mails = [MailInput(d.get("subject"), d.get("body"), d.get("body_format") == "html") for d in items]
    preds = model.classify_batch(mails)
    policy = model.metadata.get("short_message_policy")
    out = []
    for d, m, p in zip(items, mails, preds):
        text = preprocess.build_model_input(m.subject, m.body, m.is_html)
        label = decide_with_policy(p.spam_score, text, model.thresholds, policy) if text else "ham"
        out.append({"id": d["id"], "label": int(d["label"]), "category": d.get("category", "?"),
                    "origin": d.get("origin", "synthetic"), "split": d.get("split"),
                    "score": p.spam_score, "decision": label, "tokens": len(text.split())})
    return out


def _agg(rows: list[dict]) -> dict:
    n = len(rows)
    ham = [r for r in rows if r["label"] == 0]
    spam = [r for r in rows if r["label"] == 1]
    out = {"n": n, "n_ham": len(ham), "n_spam": len(spam)}
    if ham:
        out["ham_spam_tier_fp_rate"] = sum(r["decision"] == "spam" for r in ham) / len(ham)
        out["ham_banner_rate"] = sum(r["decision"] != "ham" for r in ham) / len(ham)
        out["ham_spam_tier_fp"] = sum(r["decision"] == "spam" for r in ham)
        out["ham_banner"] = sum(r["decision"] != "ham" for r in ham)
    if spam:
        out["spam_spam_tier"] = sum(r["decision"] == "spam" for r in spam)
        out["spam_flag"] = sum(r["decision"] != "ham" for r in spam)
        out["spam_recall_spam_tier"] = sum(r["decision"] == "spam" for r in spam) / len(spam)
        out["spam_recall_any_flag"] = sum(r["decision"] != "ham" for r in spam) / len(spam)
    return out


def summarize(rows: list[dict]) -> dict:
    main = [r for r in rows if r["category"] not in GRAYMAIL_CATEGORIES]
    gray = [r for r in rows if r["category"] in GRAYMAIL_CATEGORIES]
    res = {"overall": _agg(main), "by_origin": {}, "by_category": {}, "graymail": _agg(gray) if gray else None}
    for o in sorted({r["origin"] for r in main}):
        res["by_origin"][o] = _agg([r for r in main if r["origin"] == o])
    for c in sorted({r["category"] for r in rows}):
        res["by_category"][c] = _agg([r for r in rows if r["category"] == c])
    return res


def _c(a, num, den, rate):
    r = a.get(rate)
    return "-" if r is None else f"{a[num]}/{a[den]} ({100 * r:.1f}%)"


def _p(x):
    return "-" if x is None else f"{100 * x:.1f}%"


def render(version: str, split: str, summ: dict, thresholds: dict, policy) -> str:
    L = [f"# Modern golden-set evaluation: {version} (split={split})\n",
         f"Thresholds: spam >= {thresholds['spam']:.4f}, suspicious >= {thresholds['suspicious']:.4f}. "
         f"Short-message policy: {json.dumps(policy) if policy else 'none'}.\n"]

    def table(title, d):
        L.append(f"## {title}\n")
        L.append("| group | n ham | n spam | ham -> spam tier | ham banner (susp+spam) | spam recall (spam tier) | spam recall (any flag) |")
        L.append("|---|---|---|---|---|---|---|")
        for k, a in d.items():
            L.append(f"| {k} | {a['n_ham']} | {a['n_spam']} | {_c(a, 'ham_spam_tier_fp', 'n_ham', 'ham_spam_tier_fp_rate')} | "
                     f"{_c(a, 'ham_banner', 'n_ham', 'ham_banner_rate')} | "
                     f"{_c(a, 'spam_spam_tier', 'n_spam', 'spam_recall_spam_tier')} | "
                     f"{_c(a, 'spam_flag', 'n_spam', 'spam_recall_any_flag')} |")
        L.append("")

    table("Overall (graymail excluded)", {"all": summ["overall"]})
    table("By origin (graymail excluded)", summ["by_origin"])
    if summ.get("graymail"):
        table("Graymail (marketing_legit; excluded from headline and gate)", {"graymail": summ["graymail"]})
    table("By category", summ["by_category"])
    return "\n".join(L) + "\n"


def evaluate_model_dir(model_dir, split="all", eval_dir=DEFAULT_DIR, reports_dir="reports", write=True) -> dict:
    model = SpamModel.load(resolve_model_dir(model_dir))
    items = load_items(eval_dir, split)
    if not items:
        raise SystemExit(f"no items found under {eval_dir} for split={split}")
    rows = score_items(model, items)
    summ = summarize(rows)
    result = {"model_version": model.model_version, "split": split, "thresholds": model.thresholds,
              "short_message_policy": model.metadata.get("short_message_policy"),
              "summary": summ, "rows": [{k: v for k, v in r.items()} for r in rows]}
    if write:
        rd = Path(reports_dir)
        rd.mkdir(parents=True, exist_ok=True)
        suffix = "" if split == "all" else f"_{split}"
        stem = rd / f"modern_eval_{model.model_version}{suffix}"
        Path(f"{stem}.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
        Path(f"{stem}.md").write_text(
            render(model.model_version, split, summ, model.thresholds, result["short_message_policy"]),
            encoding="utf-8")
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="spamfilter.golden", description=__doc__)
    ap.add_argument("--model-dir", default="models")
    ap.add_argument("--split", choices=["dev", "holdout", "all"], default="all")
    ap.add_argument("--eval-dir", default=str(DEFAULT_DIR))
    ap.add_argument("--reports-dir", default="reports")
    a = ap.parse_args(argv)
    r = evaluate_model_dir(a.model_dir, a.split, a.eval_dir, a.reports_dir)
    print(render(r["model_version"], a.split, r["summary"], r["thresholds"], r["short_message_policy"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
