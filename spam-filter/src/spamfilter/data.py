"""Data loading, normalization cache and cross-split leakage audit."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pandas as pd
from joblib import Parallel, delayed

from .preprocess import PREPROCESS_VERSION, build_model_input

REQUIRED_COLUMNS = ("text", "label", "source_dataset", "duplicate_group")
SPLIT_FILES = {
    "train": "spam_train.csv",
    "validation": "spam_validation.csv",
    "test": "spam_test.csv",
}
DEFAULT_CACHE_DIR = Path(".cache")
_PLACEHOLDERS = {"urltoken", "emailtoken", "numtoken"}
HEAD_TOKENS = 30
MIN_FP_TOKENS = 8


def sha256_file(path: str | Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def _normalize_chunk(texts: list[str]) -> list[str]:
    return [build_model_input(None, t) for t in texts]


def normalize_many(texts: list[str], n_jobs: int = -1, chunk_size: int = 2000) -> list[str]:
    """Apply build_model_input(None, text) to every text (parallel for big inputs)."""
    if len(texts) <= chunk_size or n_jobs == 1:
        return _normalize_chunk(texts)
    chunks = [texts[i : i + chunk_size] for i in range(0, len(texts), chunk_size)]
    out = Parallel(n_jobs=n_jobs)(delayed(_normalize_chunk)(c) for c in chunks)
    return [t for c in out for t in c]


def validate_frame(df: pd.DataFrame, name: str = "data") -> pd.DataFrame:
    """Check schema + labels; drop rows with empty text. Returns a cleaned copy."""
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"{name}: missing required columns {missing}")
    df = df[list(REQUIRED_COLUMNS)].copy()
    df["text"] = df["text"].fillna("").astype(str)
    labels = pd.to_numeric(df["label"], errors="coerce")
    if labels.isna().any() or not labels.isin([0, 1]).all():
        raise ValueError(f"{name}: labels must all be in {{0, 1}}")
    df["label"] = labels.astype(int)
    df["source_dataset"] = df["source_dataset"].fillna("unknown").astype(str)
    df["duplicate_group"] = df["duplicate_group"].fillna("").astype(str)
    return df.reset_index(drop=True)


def load_split(
    path: str | Path,
    cache_dir: str | Path | None = DEFAULT_CACHE_DIR,
    n_jobs: int = -1,
    file_sha256: str | None = None,
) -> pd.DataFrame:
    """Load one CSV split with a `norm` column (normalized model input).

    Rows whose normalized text is empty are dropped. The normalized frame is cached under
    `cache_dir`, keyed by file sha256 + PREPROCESS_VERSION.
    """
    path = Path(path)
    sha = file_sha256 or sha256_file(path)
    cache_file = None
    if cache_dir is not None:
        cache_file = Path(cache_dir) / f"norm_{sha[:16]}_v{PREPROCESS_VERSION}.pkl"
        if cache_file.exists():
            try:
                return pd.read_pickle(cache_file)
            except Exception:
                cache_file.unlink(missing_ok=True)
    raw = pd.read_csv(path, usecols=lambda c: c in REQUIRED_COLUMNS, dtype={"text": "string"})
    df = validate_frame(raw, path.name)
    df["norm"] = normalize_many(df["text"].tolist(), n_jobs=n_jobs)
    df = df.drop(columns=["text"])
    df = df[df["norm"].str.len() > 0].reset_index(drop=True)
    if cache_file is not None:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        df.to_pickle(cache_file)
    return df


def load_splits(
    data_dir: str | Path,
    cache_dir: str | Path | None = DEFAULT_CACHE_DIR,
    n_jobs: int = -1,
    files: dict[str, str] | None = None,
) -> tuple[dict[str, pd.DataFrame], dict[str, str]]:
    """Return ({split: frame}, {filename: sha256})."""
    data_dir = Path(data_dir)
    files = files or SPLIT_FILES
    frames, shas = {}, {}
    for split, fname in files.items():
        p = data_dir / fname
        if not p.exists():
            raise FileNotFoundError(p)
        shas[fname] = sha256_file(p)
        frames[split] = load_split(p, cache_dir, n_jobs, file_sha256=shas[fname])
    return frames, shas


# --------------------------------------------------------------------------- leakage audit
def _h(s: str) -> str:
    return hashlib.blake2b(s.encode("utf-8"), digest_size=12).hexdigest()


def fingerprints(norm: str) -> tuple[str, str | None, str | None]:
    """(exact, token-set, head) fingerprints of a normalized text.

    token-set: sorted unique tokens minus url/email/number placeholders (order and
    repetition insensitive). head: first HEAD_TOKENS content tokens. Both are None for
    texts with < MIN_FP_TOKENS content tokens (too short to be a meaningful fingerprint;
    those are only compared by exact match).
    """
    exact = _h(norm)
    toks = [t for t in norm.split() if t not in _PLACEHOLDERS]
    if len(toks) < MIN_FP_TOKENS:
        return exact, None, None
    tokset = _h(" ".join(sorted(set(toks))))
    head = _h(" ".join(toks[:HEAD_TOKENS])) if len(toks) >= HEAD_TOKENS else None
    return exact, tokset, head


def add_fingerprints(df: pd.DataFrame) -> pd.DataFrame:
    fps = [fingerprints(t) for t in df["norm"].tolist()]
    df = df.copy()
    df["fp_exact"] = [f[0] for f in fps]
    df["fp_set"] = [f[1] for f in fps]
    df["fp_head"] = [f[2] for f in fps]
    return df


def match_mask(df: pd.DataFrame, ref: pd.DataFrame) -> pd.DataFrame:
    """Boolean frame (exact, set, head, any) saying which rows of df match a row in ref."""
    out = pd.DataFrame(index=df.index)
    for kind, col in (("exact", "fp_exact"), ("set", "fp_set"), ("head", "fp_head")):
        refset = set(ref[col].dropna())
        out[kind] = df[col].isin(refset) & df[col].notna()
    out["any"] = out[["exact", "set", "head"]].any(axis=1)
    return out


def leakage_audit(
    frames: dict[str, pd.DataFrame],
) -> tuple[dict, dict[str, pd.DataFrame], dict[str, pd.DataFrame]]:
    """Quantify near-duplicate leakage between splits.

    Returns (report, clean frames, all frames) -- the frames carry fingerprint columns.

    Rule: a validation row is leaked if any fingerprint matches train; a test row if any
    fingerprint matches train or validation. Clean frames drop leaked rows.
    """
    fp = {k: add_fingerprints(v) for k, v in frames.items()}
    train, val, test = fp["train"], fp["validation"], fp["test"]
    report: dict = {"rule": "drop val rows matching train; drop test rows matching train or val",
                    "fingerprints": {"exact": "normalized text", "set": "sorted unique content tokens",
                                     "head": f"first {HEAD_TOKENS} content tokens"},
                    "pairs": {}, "per_source": {}, "rows": {}}
    masks = {}
    pairs = {("validation", "train"): (val, train), ("test", "train"): (test, train),
             ("test", "validation"): (test, val)}
    for (a, b), (da, db) in pairs.items():
        m = match_mask(da, db)
        masks[(a, b)] = m
        report["pairs"][f"{a}_in_{b}"] = {
            "rows": int(len(da)),
            **{k: int(m[k].sum()) for k in ("exact", "set", "head", "any")},
            "any_pct": round(100 * float(m["any"].mean()), 3),
        }
        # label agreement among matches: matched via exact text only (strictest)
        exact_rows = da[m["exact"]]
        ref_label = db.groupby("fp_exact")["label"].agg(lambda s: int(s.mode().iloc[0]))
        agree = exact_rows["label"].to_numpy() == exact_rows["fp_exact"].map(ref_label).to_numpy()
        report["pairs"][f"{a}_in_{b}"]["label_conflicts"] = int((~agree).sum())
    leak_val = masks[("validation", "train")]["any"]
    leak_test = masks[("test", "train")]["any"] | masks[("test", "validation")]["any"]
    for name, df, leak in (("validation", val, leak_val), ("test", test, leak_test)):
        g = pd.DataFrame({"source": df["source_dataset"], "label": df["label"], "leak": leak})
        t = g.groupby("source").agg(rows=("leak", "size"), leaked=("leak", "sum"))
        t["pct"] = (100 * t["leaked"] / t["rows"]).round(2)
        report["per_source"][name] = t.reset_index().to_dict("records")
        by_label = g.groupby("label")["leak"].agg(["size", "sum"])
        report["per_source"][name + "_by_label"] = {
            ("spam" if k else "ham"): {"rows": int(r["size"]), "leaked": int(r["sum"])}
            for k, r in by_label.iterrows()
        }
    clean = {
        "train": train,
        "validation": val[~leak_val.to_numpy()].reset_index(drop=True),
        "test": test[~leak_test.to_numpy()].reset_index(drop=True),
    }
    report["rows"] = {
        k: {"before": int(len(fp[k])), "after": int(len(clean[k]))} for k in clean
    }
    report["substantial"] = bool(
        report["rows"]["validation"]["after"] < 0.995 * report["rows"]["validation"]["before"]
        or report["rows"]["test"]["after"] < 0.995 * report["rows"]["test"]["before"]
    )
    return report, clean, fp


def drop_matching(df: pd.DataFrame, ref: pd.DataFrame) -> pd.DataFrame:
    """Rows of df (with fingerprints) that match nothing in ref (with fingerprints)."""
    return df[~match_mask(df, ref)["any"].to_numpy()].reset_index(drop=True)
