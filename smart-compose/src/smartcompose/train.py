"""Train the n-gram phrase model from the ham rows of the spam project's CSV splits.

Memory plan (about 3 GB free on the dev machine): the CSV is streamed with only the ``text``, ``label`` and
``source_dataset`` columns kept, spam rows are dropped immediately, and the cleaned lines are held once.
N-grams are counted as 64-bit hashes with NumPy, one hash partition at a time, keeping only those seen in
at least ``min_docs`` distinct documents.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import textproc as tp
from .model import MASK, MAX_ORDER, MIN_DOCS_FLOOR, MULTS, sha256_file

# Sources whose text keeps punctuation / line structure. phishing_email.csv is lower-cased and stripped of
# punctuation and newlines (and mixed with spam), so it cannot teach sentence structure: excluded.
SOURCES = ("CEAS_08.csv", "Enron.csv", "Ling.csv", "SpamAssasin.csv")
STRIPPED = "phishing_email.csv"  # optional extra ham: lower-cased, no punctuation, one line per e-mail
FAMILY = {STRIPPED: "Enron.csv"}  # same underlying corpus: counts as one source for the cross-source rule
_STRIP_CUT = re.compile(r"(forwarded by|original message|forwarded message|cc subject|to cc subject|"
                        r"please respond to|wrote|writes)")
_SIGN = re.compile(r"[a-z]+")
MAX_DOC_CHARS = 30_000
SEED = 20261210

csv.field_size_limit(1 << 30)


def iter_ham(path: Path, sources=SOURCES):
    """Yield (source, text) for ham rows only, reading just the needed columns."""
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row["label"] != "0" or row["source_dataset"] not in sources:
                continue
            yield row["source_dataset"], row["text"]


def load_docs(path: Path, with_names: bool = False, include_stripped: bool = False):
    docs = []
    sources = SOURCES + ((STRIPPED,) if include_stripped else ())
    seen_sig: set[tuple] = set()
    stripped_rows = []
    for src, text in iter_ham(path, sources):
        sig = tuple(_SIGN.findall(text[:400].lower())[:10])
        if src == STRIPPED:
            stripped_rows.append((sig, text))
            continue
        seen_sig.add(sig)
        names: set | None = set() if with_names else None
        lines = tp.clean_lines(text, collect_names=names)
        total, kept = 0, []
        for ln in lines:
            total += len(ln)
            if total > MAX_DOC_CHARS:
                break
            kept.append(ln)
        if kept:
            docs.append((src, kept, names))
    skipped = 0
    for sig, text in stripped_rows:  # drop e-mails already present in a punctuated source
        if sig in seen_sig:
            skipped += 1
            continue
        m = _STRIP_CUT.search(text)
        body = text[: m.start()] if m else text
        body = body[:MAX_DOC_CHARS]
        if len(body.split()) >= 5:
            docs.append((STRIPPED, [body], None))
    if skipped:
        print(f"skipped {skipped} stripped duplicates of punctuated e-mails", flush=True)
    return docs


# ------------------------------------------------------------------------------ vocabulary
def build_vocab(docs, min_docs: int, single_source_df: int = 0):
    df: Counter = Counter()
    src_df: dict[str, Counter] = defaultdict(Counter)
    hdr: Counter = Counter()
    cap_mid: Counter = Counter()
    low_mid: Counter = Counter()
    for src, lines, names in docs:
        words: set[str] = set()
        cased = any(c.isupper() for ln in lines for c in ln)
        for ln in lines:
            toks = tp.tokenize_line(ln)
            prev_start = True
            for t in toks:
                if t.kind == "w":
                    words.add(t.text)
                    if cased and not prev_start:
                        (cap_mid if t.cap else low_mid)[t.text] += 1
                    prev_start = False
                elif t.kind == "p" and t.text in tp.SENT_END:
                    prev_start = True
                else:
                    prev_start = False
        df.update(words)
        src_df[src].update(words)
        if names:
            hdr.update(names)
    blocked, names_list = tp.blocklist(), tp.name_list()
    keep, dropped = [], Counter()
    for w, d in df.items():
        if d < min_docs:
            continue
        if len(w) == 1 and w not in ("a", "i"):
            dropped["single_letter"] += 1
            continue
        if w in blocked:
            dropped["blocklist"] += 1
            continue
        if w in names_list:
            dropped["name_list"] += 1
            continue
        if len({FAMILY.get(k, k) for k, s in src_df.items() if s[w] >= 10}) < 2 and d < (single_source_df or 10**9):
            dropped["single_source"] += 1
            continue
        cm, lm = cap_mid[w], low_mid[w]
        if w not in tp.COMMON_CAPS and cm >= 5 and cm / (cm + lm) >= 0.6:
            dropped["capitalised_name"] += 1
            continue
        if hdr[w] >= 5 and hdr[w] / d >= 0.15:
            dropped["header_signature_name"] += 1
            continue
        keep.append(w)
    keep.sort(key=lambda w: (-df[w], w))
    vocab = list(tp.SPECIALS) + keep
    return vocab, dict(dropped), df


# ------------------------------------------------------------------------------ flat id stream
def encode_docs(docs, word2id: dict[str, int]):
    """Concatenate documents into one int32 stream; 0 separates sentences and marks unknown tokens."""
    from array import array
    flat = array("i")
    doc_off = [0]
    for src, lines, _ in docs:
        stripped = src == STRIPPED
        for ln in lines:
            for sent in tp.split_sentences(tp.tokenize_line(ln)):
                if stripped:  # no sentence structure known: plain word stream, no <s>/<eol>
                    flat.extend([0] + [word2id.get(t.text, 0) if t.kind == "w" else 0 for t in sent])
                    continue
                ids = [0, tp.BOS]
                for t in sent:
                    ids.append(word2id.get(t.text, 0) if t.kind in ("w", "p") else 0)
                if not (sent[-1].kind == "p" and sent[-1].text in tp.SENT_END):
                    ids.append(tp.EOL)
                flat.extend(ids)
        flat.append(0)
        doc_off.append(len(flat))
    return np.frombuffer(flat, dtype=np.int32).copy(), np.array(doc_off, dtype=np.int64)


def _window_hashes(seg: np.ndarray, n: int):
    """Hash of every window of n ids without a 0 (unknown/separator) inside. -> (positions, hashes)."""
    L = len(seg) - n + 1
    if L <= 0:
        return np.empty(0, np.int64), np.empty(0, np.uint64)
    z = np.concatenate([[0], np.cumsum(seg == 0, dtype=np.int64)])
    ok = (z[n:n + L] - z[:L]) == 0
    pos = np.nonzero(ok)[0]
    h = np.zeros(len(pos), dtype=np.uint64)
    for i in range(n):
        h += (seg[pos + i].astype(np.uint64) + np.uint64(1)) * np.uint64(MULTS[i])
    return pos, h


def _chunks(doc_off: np.ndarray, max_tokens: int):
    a = 0
    nd = len(doc_off) - 1
    while a < nd:
        b = a + 1
        while b < nd and doc_off[b + 1] - doc_off[a] <= max_tokens:
            b += 1
        yield a, b
        a = b


def count_ngrams(flat, doc_off, n: int, min_docs: int, parts: int, chunk_tokens: int = 2_500_000):
    """Return (hashes, total_count, doc_freq) of n-grams with doc_freq >= min_docs, sorted by hash."""
    old = np.seterr(over="ignore")
    out_h, out_t, out_d = [], [], []
    for p in range(parts):
        rh = np.empty(0, np.uint64)
        rt = np.empty(0, np.int64)
        rd = np.empty(0, np.int64)
        for a, b in _chunks(doc_off, chunk_tokens):
            base = doc_off[a]
            seg = flat[base:doc_off[b]]
            pos, h = _window_hashes(seg, n)
            if parts > 1:
                m = (h % np.uint64(parts)) == np.uint64(p)
                pos, h = pos[m], h[m]
            if not len(h):
                continue
            docid = np.searchsorted(doc_off[a:b + 1] - base, pos, side="right") - 1
            order = np.lexsort((docid, h))
            h, docid = h[order], docid[order]
            new_h = np.concatenate([[True], h[1:] != h[:-1]])
            new_pair = new_h | np.concatenate([[True], docid[1:] != docid[:-1]])
            starts = np.nonzero(new_h)[0]
            tot = np.diff(np.concatenate([starts, [len(h)]]))
            dfc = np.add.reduceat(new_pair.astype(np.int64), starts)
            uh = h[starts]
            allh = np.concatenate([rh, uh])
            allt = np.concatenate([rt, tot])
            alld = np.concatenate([rd, dfc])
            o = np.argsort(allh, kind="stable")
            allh, allt, alld = allh[o], allt[o], alld[o]
            ns = np.concatenate([[True], allh[1:] != allh[:-1]])
            st = np.nonzero(ns)[0]
            rh, rt, rd = allh[st], np.add.reduceat(allt, st), np.add.reduceat(alld, st)
        keep = rd >= min_docs
        out_h.append(rh[keep]); out_t.append(rt[keep]); out_d.append(rd[keep])
    np.seterr(**old)
    h = np.concatenate(out_h); t = np.concatenate(out_t); d = np.concatenate(out_d)
    o = np.argsort(h)
    return h[o], t[o], d[o]


def recover_ngrams(flat, doc_off, n: int, hashes: np.ndarray, chunk_tokens: int = 4_000_000):
    """Id tuples (rows) for the surviving hashes, aligned with ``hashes`` (sorted)."""
    old = np.seterr(over="ignore")
    rows = np.zeros((len(hashes), n), dtype=np.int32)
    found = np.zeros(len(hashes), dtype=bool)
    for a, b in _chunks(doc_off, chunk_tokens):
        base = doc_off[a]
        seg = flat[base:doc_off[b]]
        pos, h = _window_hashes(seg, n)
        idx = np.searchsorted(hashes, h)
        idx[idx >= len(hashes)] = 0
        m = hashes[idx] == h
        pos, idx = pos[m], idx[m]
        sel = ~found[idx]
        pos, idx = pos[sel], idx[sel]
        idx_u, first = np.unique(idx, return_index=True)
        pos = pos[first]
        for i in range(n):
            rows[idx_u, i] = seg[pos + i]
        found[idx_u] = True
        if found.all():
            break
    np.seterr(**old)
    assert found.all(), "hash recovery failed"
    return rows


def build_tables(flat, doc_off, min_docs: int, log, relaxed: tuple[int, int] | None = None):
    """``relaxed=(min_docs, top_words)``: n-grams made only of the ``top_words`` most frequent words (and
    specials) may be kept from ``min_docs`` down to the relaxed value (never below the floor)."""
    count_min = min_docs if relaxed is None else relaxed[0]
    if count_min < MIN_DOCS_FLOOR:
        raise ValueError(f"min_docs must be >= {MIN_DOCS_FLOOR}")
    top_id = tp.N_SPECIAL + (relaxed[1] if relaxed else 0)
    PARTS = {1: 1, 2: 1, 3: 2, 4: 4, 5: 6}
    counts = {}
    for n in range(1, MAX_ORDER + 1):
        t0 = time.time()
        h, t, d = count_ngrams(flat, doc_off, n, count_min, PARTS[n])
        rows = recover_ngrams(flat, doc_off, n, h)
        if relaxed:
            keep = (d >= min_docs) | ((d >= count_min) & (rows < top_id).all(axis=1))
            h, t, d, rows = h[keep], t[keep], d[keep], rows[keep]
        counts[n] = (h, t, d, rows)
        log(f"order {n}: {len(h):,} n-grams kept ({int((d < min_docs).sum()):,} via the relaxed rule) ({time.time() - t0:.0f}s)")
    old = np.seterr(over="ignore")
    total_unigram_windows = int((flat != 0).sum())
    arrays: dict[str, np.ndarray] = {}
    for n in range(1, MAX_ORDER + 1):
        h, t, d, rows = counts[n]
        k = n - 1
        mult = np.array(MULTS[:k], dtype=np.uint64)
        if k:
            ckey = ((rows[:, :k].astype(np.uint64) + np.uint64(1)) * mult).sum(axis=1, dtype=np.uint64)
            ph, pt = counts[n - 1][0], counts[n - 1][1]
            ctot = pt[np.searchsorted(ph, ckey)]
        else:
            ckey = np.zeros(len(rows), dtype=np.uint64)
            ctot = np.full(len(rows), total_unigram_windows, dtype=np.int64)
        nxt = rows[:, -1]
        order = np.lexsort((-t, ckey))
        ckey, nxt, t, d, ctot = ckey[order], nxt[order], t[order], d[order], ctot[order]
        newc = np.concatenate([[True], ckey[1:] != ckey[:-1]])
        starts = np.nonzero(newc)[0]
        arrays[f"keys{k}"] = ckey[starts]
        arrays[f"off{k}"] = np.concatenate([starts, [len(ckey)]]).astype(np.int32)
        arrays[f"nxt{k}"] = nxt.astype(np.int32)
        arrays[f"cnt{k}"] = t.astype(np.int32)
        arrays[f"df{k}"] = d.astype(np.int32)
        arrays[f"rel{k}"] = (d < min_docs).astype(np.uint8)
        arrays[f"tot{k}"] = np.minimum(ctot[starts], 2**31 - 1).astype(np.int32)
    np.seterr(**old)
    return arrays


def save_artifact(out_root: Path, vocab, arrays, *, min_docs: int, thresholds: dict, training: dict,
                  version: str | None = None, relaxed: tuple[int, int] | None = None,
                  params: dict | None = None) -> Path:
    """Write ``models/<version>/{vocab.json,ngrams.npz,metadata.json}`` and point ``LATEST`` at it."""
    if min_docs < MIN_DOCS_FLOOR:
        raise ValueError(f"min_docs must be >= {MIN_DOCS_FLOOR}")
    stamp = datetime.now(timezone.utc)
    h = hashlib.sha256()
    h.update(json.dumps(vocab).encode())
    for k in sorted(arrays):
        h.update(arrays[k].tobytes())
    version = version or f"compose-{stamp:%Y%m%d}-{h.hexdigest()[:7]}"
    out_dir = Path(out_root) / version
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "vocab.json").write_text(json.dumps(vocab, ensure_ascii=True), encoding="utf-8")
    np.savez_compressed(out_dir / "ngrams.npz", **arrays)
    meta = {
        "model_version": version,
        "created_at": stamp.isoformat(timespec="seconds"),
        "min_docs": min_docs,
        "max_order": MAX_ORDER,
        "thresholds": thresholds,
        "params": params or {"delta": 2.0, "min_ctx": 20, "min_ctx_partial": 25},
        "relaxed": ({"min_docs": relaxed[0], "top_words": relaxed[1]} if relaxed else None),
        "training": {**training, "ngrams_kept": {str(n + 1): int(len(arrays[f"nxt{n}"])) for n in range(MAX_ORDER)}},
        "sha256": {name: sha256_file(out_dir / name) for name in ("vocab.json", "ngrams.npz")},
        "metrics": {},
    }
    (out_dir / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    (Path(out_root) / "LATEST").write_text(version, encoding="utf-8")
    return out_dir


# ------------------------------------------------------------------------------ main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Train the Smart Compose phrase model")
    ap.add_argument("--data-dir", default=str(Path(__file__).resolve().parents[3].parent))
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[2] / "models"))
    ap.add_argument("--min-docs", type=int, default=25)
    ap.add_argument("--include-stripped", action="store_true", help="also use phishing_email.csv ham (no punctuation)")
    ap.add_argument("--limit-docs", type=int, default=0, help="debug: train on the first N ham docs")
    ap.add_argument("--tau-first", type=float, default=0.5)
    ap.add_argument("--tau-cont", type=float, default=0.5)
    ap.add_argument("--version", default=None)
    ap.add_argument("--relaxed-min-docs", type=int, default=0, help="common-word n-gram floor (>= 10); 0 = off")
    ap.add_argument("--relaxed-top-words", type=int, default=3000)
    ap.add_argument("--single-source-df", type=int, default=0, help="allow single-source words seen in this many e-mails")
    ap.add_argument("--scoring", choices=("greedy", "interp"), default="interp")
    ap.add_argument("--beta", type=float, default=1.0)
    args = ap.parse_args(argv)
    if args.min_docs < MIN_DOCS_FLOOR:
        ap.error(f"--min-docs must be >= {MIN_DOCS_FLOOR}")

    def log(msg):
        print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)

    t0 = time.time()
    train_csv = Path(args.data_dir) / "spam_train.csv"
    log(f"reading ham rows of {train_csv.name}")
    docs = load_docs(train_csv, with_names=True, include_stripped=args.include_stripped)
    if args.limit_docs:
        docs = docs[:: max(1, len(docs) // args.limit_docs)]
    src_counts = Counter(s for s, _, _ in docs)
    log(f"{len(docs):,} ham documents kept: {dict(src_counts)}")
    vocab, dropped, df = build_vocab(docs, args.min_docs, args.single_source_df)
    log(f"vocabulary: {len(vocab) - tp.N_SPECIAL:,} words; dropped by rule: {dropped}")
    word2id = {w: i for i, w in enumerate(vocab)}
    flat, doc_off = encode_docs(docs, word2id)
    n_docs = len(docs)
    del docs
    log(f"encoded {len(flat):,} ids")
    relaxed = (args.relaxed_min_docs, args.relaxed_top_words) if args.relaxed_min_docs else None
    arrays = build_tables(flat, doc_off, args.min_docs, log, relaxed)

    out_dir = save_artifact(
        Path(args.out), vocab, arrays, min_docs=args.min_docs, version=args.version,
        thresholds={k: {"first": args.tau_first, "cont": args.tau_cont} for k in ("next", "complete", "complete_long", "extend", "exact")},
        relaxed=relaxed, params={"scoring": args.scoring, "beta": args.beta, "delta": 2.0},
        training={
            "sources": list(SOURCES) + ([STRIPPED] if args.include_stripped else []),
            "train_ham_docs": n_docs, "sources_docs": dict(src_counts), "tokens": int(len(flat)),
            "vocab_words": len(vocab) - tp.N_SPECIAL, "vocab_dropped": dropped})
    size = sum(p.stat().st_size for p in out_dir.iterdir())
    log(f"wrote {out_dir} ({size / 1e6:.1f} MB) in {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
