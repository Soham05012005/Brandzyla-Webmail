"""Synthetic modern e-mails (data/synthetic/*.jsonl): loading and the 80/10/10 split by e-mail, stratified by slice."""
from __future__ import annotations

import json
import random
from pathlib import Path

SPLIT_SEED = 42
FIELDS = ("id", "slice", "subject", "body", "register", "length", "variant", "kind")


def default_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "data" / "synthetic"


def load_all(directory: Path | None = None) -> list[dict]:
    rows = []
    for f in sorted((directory or default_dir()).glob("*.jsonl")):
        for n, line in enumerate(open(f, encoding="utf-8"), 1):
            if not line.strip():
                continue
            r = json.loads(line)
            missing = [k for k in FIELDS if k not in r]
            if missing:
                raise ValueError(f"{f.name}:{n} lacks {missing}")
            rows.append(r)
    return rows


def split(rows: list[dict], seed: int = SPLIT_SEED) -> dict[str, list[dict]]:
    """80 / 10 / 10 by e-mail, stratified by slice; deterministic for a given seed."""
    out = {"train": [], "validation": [], "test": []}
    by_slice: dict[str, list[dict]] = {}
    for r in rows:
        by_slice.setdefault(r["slice"], []).append(r)
    rng = random.Random(seed)
    for sl in sorted(by_slice):
        items = sorted(by_slice[sl], key=lambda r: r["id"])
        rng.shuffle(items)
        n = len(items)
        n_val = n // 10
        n_test = n - n * 8 // 10 - n_val
        out["validation"] += items[:n_val]
        out["test"] += items[n_val:n_val + n_test]
        out["train"] += items[n_val + n_test:]
    return out


def as_text(r: dict) -> str:
    """Same 'subject newline body' layout as the old corpora (the cleaner drops the first line)."""
    return (r["subject"] or "") + chr(10) + r["body"]
