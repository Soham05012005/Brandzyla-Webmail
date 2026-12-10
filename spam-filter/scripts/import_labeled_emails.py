"""Import a labelled email collection (e.g. the intern's emails_base.json) for training + evaluation.

Usage:
  python scripts/import_labeled_emails.py ../emails_base.json --name intern --min-year 2015

Steps:
  1. Map labels: Type "Valid" -> 0 (ham); "Spam"/"Phishing" -> 1.
  2. Keep rows with Year >= --min-year (old mail is already well covered by the base corpora).
  3. Normalize with the serving preprocessor, then drop:
       - near-duplicates of the base training corpora (train/val/test CSVs), and
       - near-duplicates within the collection itself (keep the first),
     using the same exact / token-set / head fingerprints as the leakage audit.
  4. Stratified split per (label, category): 40% train / 30% dev / 30% holdout (seed 42).

Outputs (both gitignored -- real mail is private):
  eval/modern/real/<name>.jsonl   dev + holdout rows (contract schema, origin "real")
  data/extra/<name>_train.jsonl   train rows (same schema, split "train")
Prints a summary; never prints email content.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from spamfilter.data import fingerprints, load_splits  # noqa: E402
from spamfilter.preprocess import build_model_input, looks_like_html  # noqa: E402

LABELS = {"valid": 0, "spam": 1, "phishing": 1}
FRACTIONS = (("train", 0.4), ("dev", 0.3), ("holdout", 0.3))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("source", type=Path)
    ap.add_argument("--name", default="intern")
    ap.add_argument("--min-year", type=int, default=2015)
    ap.add_argument("--data-dir", type=Path, default=ROOT.parent)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args(argv)

    rows = json.loads(a.source.read_text(encoding="utf-8"))
    stats = Counter(total=len(rows))

    frames, _ = load_splits(a.data_dir, cache_dir=ROOT / ".cache")
    base = set()
    for df in frames.values():
        for norm in df["norm"].tolist():
            base.update(f for f in fingerprints(norm) if f)

    seen: set[str] = set()
    kept = []
    for i, r in enumerate(rows):
        typ = str(r.get("Type") or "").strip().lower()
        if typ not in LABELS:
            stats["bad_label"] += 1
            continue
        year = r.get("Year")
        if not isinstance(year, int) or year < a.min_year:
            stats["too_old"] += 1
            continue
        subject = str(r.get("Subject") or "").strip()
        body = str(r.get("Body") or "")
        norm = build_model_input(subject, body)
        if not norm:
            stats["empty"] += 1
            continue
        fps = [f for f in fingerprints(norm) if f]
        if any(f in base for f in fps):
            stats["dup_of_base_corpora"] += 1
            continue
        if any(f in seen for f in fps):
            stats["dup_within_collection"] += 1
            continue
        seen.update(fps)
        kept.append({
            "id": f"{a.name}-{i + 1:05d}",
            "subject": subject,
            "body": body,
            "body_format": "html" if looks_like_html(body) else "text",
            "label": LABELS[typ],
            "category": f"{a.name}_{typ}",
            "split": None,
            "origin": "real",
        })

    rng = random.Random(a.seed)
    groups = defaultdict(list)
    for item in kept:
        groups[(item["label"], item["category"])].append(item)
    for items in groups.values():
        rng.shuffle(items)
        n, start = len(items), 0
        for j, (split, frac) in enumerate(FRACTIONS):
            end = n if j == len(FRACTIONS) - 1 else start + round(frac * n)
            for item in items[start:end]:
                item["split"] = split
            start = end

    eval_path = ROOT / "eval" / "modern" / "real" / f"{a.name}.jsonl"
    train_path = ROOT / "data" / "extra" / f"{a.name}_train.jsonl"
    for p in (eval_path, train_path):
        p.parent.mkdir(parents=True, exist_ok=True)
    with eval_path.open("w", encoding="utf-8") as fe, train_path.open("w", encoding="utf-8") as ft:
        for item in kept:
            (ft if item["split"] == "train" else fe).write(json.dumps(item, ensure_ascii=False) + "\n")

    stats["kept"] = len(kept)
    print("import summary:", dict(stats))
    table = Counter((it["split"], it["category"]) for it in kept)
    for split, _ in FRACTIONS:
        print(f"  {split:8s}", {c: n for (s, c), n in sorted(table.items()) if s == split})
    print("wrote", eval_path.relative_to(ROOT), "and", train_path.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
