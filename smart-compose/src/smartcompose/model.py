"""The phrase model: word n-grams (orders 1..5) with backoff, loaded from a verified artifact.

Artifact layout (``models/<version>/``): ``vocab.json``, ``ngrams.npz`` (plain NumPy arrays, loaded with
``allow_pickle=False``) and ``metadata.json`` holding the sha256 of every data file.  Nothing in the
artifact can execute code.
"""
from __future__ import annotations

import bisect
import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import textproc as tp

MASK = (1 << 64) - 1
MULTS = [0x9E3779B97F4A7C15, 0xC2B2AE3D27D4EB4F, 0x165667B19E3779F9, 0xD6E8FEB86659FD93, 0xFF51AFD7ED558CCD,
         0xC4CEB9FE1A85EC53]
MAX_ORDER = 5  # n-gram order; context length is at most MAX_ORDER - 1
MIN_DOCS_FLOOR = 10
SYN_FLOOR = 3  # synthetic-only n-grams (fictional text) need at least this many e-mails
DATA_FILES = ("vocab.json", "ngrams.npz")


class ModelLoadError(RuntimeError):
    pass


def ctx_key(ids) -> int:
    h = 0
    for i, t in enumerate(ids):
        h = (h + (int(t) + 1) * MULTS[i]) & MASK
    return h


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def resolve_model_dir(root: str | Path) -> Path:
    """Follow ``models/LATEST``. If ``root`` is itself a version dir, return it."""
    root = Path(root)
    latest = root / "LATEST"
    if latest.is_file():
        name = latest.read_text(encoding="utf-8").strip()
        if not re.fullmatch(r"[A-Za-z0-9._-]+", name):
            raise ModelLoadError("LATEST contains an invalid version name")
        return root / name
    if (root / "metadata.json").is_file():
        return root
    raise ModelLoadError(f"no LATEST file or metadata.json under {root}")


@dataclass
class Table:
    keys: np.ndarray    # sorted uint64 context hashes
    off: np.ndarray     # CSR offsets, len(keys)+1
    nxt: np.ndarray     # next-token ids, sorted by count desc within each context
    cnt: np.ndarray     # total occurrences of (context, next)
    df: np.ndarray      # distinct documents containing (context, next)
    tot: np.ndarray     # total occurrences of the context (incl. continuations pruned from the model)
    rel: np.ndarray | None = None  # 1 = entry admitted only by the relaxed common-word rule (df < min_docs)


def _filter_min_docs(t: Table, min_docs: int) -> Table:
    keep = t.df >= min_docs
    if keep.all():
        return t
    ctx_of = np.repeat(np.arange(len(t.keys)), np.diff(t.off))
    kept_per_ctx = np.bincount(ctx_of[keep], minlength=len(t.keys))
    nonempty = kept_per_ctx > 0
    off = np.concatenate([[0], np.cumsum(kept_per_ctx[nonempty])]).astype(np.int64)
    return Table(t.keys[nonempty], off, t.nxt[keep], t.cnt[keep], t.df[keep], t.tot[nonempty],
                 None if t.rel is None else t.rel[keep])


@dataclass
class Step:
    text: str       # text emitted by this step (leading space included when needed)
    conf: float
    is_word: bool
    ends_sentence: bool = False
    completes_partial: bool = False


@dataclass
class Trace:
    steps: list[Step] = field(default_factory=list)
    kind: str = "next"   # "next" (after a space), "complete" (finishing a typed partial word), "exact" (typed word is whole)
    cum_mode: str = "prod"  # "prod": cumulative = product of step confidences; "geo": geometric mean per word (length-aware)

    def apply(self, tau_first: float, tau_cont: float, max_words: int = 6,
              tau_cum: float = 0.0) -> tuple[str, float] | None:
        """Cut the greedy path with confidence thresholds and tidy its tail."""
        if not self.steps or self.steps[0].conf < tau_first:
            return None
        kept: list[Step] = []
        words = 0
        prod = 1.0
        geo = self.cum_mode == "geo"
        for i, s in enumerate(self.steps):
            prod *= s.conf
            score = prod ** (1.0 / (i + 1)) if geo else prod
            if i > 0 and (s.conf < tau_cont or score < tau_cum):
                break
            if s.is_word and not s.completes_partial:
                if words >= max_words:
                    break
                words += 1
            kept.append(s)
        # never end on punctuation that wants more text, or on a dangling function word
        while kept and not kept[-1].is_word and not kept[-1].ends_sentence:
            kept.pop()
        while len(kept) > 1 and kept[-1].is_word and kept[-1].text.strip().lower() in tp.DANGLING:
            kept.pop()
            while kept and not kept[-1].is_word and not kept[-1].ends_sentence:
                kept.pop()
        if not kept:
            return None
        if (len(kept) == 1 and kept[0].is_word and not kept[0].completes_partial
                and kept[0].text.strip().lower() in tp.DANGLING):
            return None
        text = "".join(s.text for s in kept)
        if not text.strip() or "\n" in text:
            return None
        return text, min(s.conf for s in kept)


class ComposeModel:
    """Loaded, read-only phrase model. Thread-safe (no mutable state after load)."""

    def __init__(self, vocab: list[str], tables: list[Table], metadata: dict, *, delta: float = 2.0,
                 min_ctx: int = 20, min_ctx_partial: int = 25) -> None:
        self.vocab = vocab
        self.word2id = {w: i for i, w in enumerate(vocab)}
        self.tables = tables
        self.metadata = metadata
        self.model_version: str = metadata.get("model_version", "unknown")
        th = metadata.get("thresholds", {})
        self.thresholds: dict[str, tuple[float, float]] = {
            k: (float(th.get(k, th.get("complete", {})).get("first", 0.5)),
                float(th.get(k, th.get("complete", {})).get("cont", 0.5)),
                float(th.get(k, th.get("complete", {})).get("cum", 0.0)))
            for k in ("next", "complete", "complete_long", "extend", "exact")}
        params = metadata.get("params", {})
        self.scoring: str = params.get("scoring", "greedy")
        self.beta: float = float(params.get("beta", 1.0))
        self.cum_mode: str = params.get("cum_mode", "prod")
        self.beam: int = int(params.get("beam", 1))
        self.beam_lock_first: int = int(params.get("beam_lock_first", 0))  # 1: first word is the greedy best
        self.beam_horizon: int = int(params.get("beam_horizon", 0))  # 0: whole path; k: first k steps pick the path
        self.delta, self.min_ctx, self.min_ctx_partial = delta, min_ctx, min_ctx_partial
        blocked, names = tp.blocklist(), tp.name_list()
        n = len(vocab)
        self.is_word = np.zeros(n, dtype=bool)
        for i, w in enumerate(vocab):
            if i >= tp.N_SPECIAL and re.fullmatch(r"[a-z]+(?:'[a-z]+)*", w) and len(w) <= tp.MAX_WORD_LEN:
                self.is_word[i] = True
        # words never offered as a suggestion (defence in depth: also excluded at training time)
        self.bad = np.array([vocab[i] in blocked or vocab[i] in names for i in range(n)], dtype=bool)
        self.bad_list = self.bad.tolist()
        self.is_word_list = self.is_word.tolist()
        self.order = sorted((w, i) for i, w in enumerate(vocab) if self.is_word[i])
        self.order_words = [w for w, _ in self.order]
        self.order_ids = np.array([i for _, i in self.order], dtype=np.int64)
        self.uni = tables[0]
        self.uni_cnt = np.zeros(n, dtype=np.int64)
        self.uni_cnt[self.uni.nxt] = self.uni.cnt
        self.uni_tot = int(self.uni.tot[0]) if len(self.uni.tot) else 1

    # ------------------------------------------------------------------ loading
    @classmethod
    def load(cls, model_dir: str | Path, *, min_docs: int | None = None) -> "ComposeModel":
        d = Path(model_dir)
        meta_path = d / "metadata.json"
        if not meta_path.is_file():
            raise ModelLoadError(f"missing metadata.json in {d}")
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except ValueError as e:
            raise ModelLoadError("metadata.json is not valid JSON") from e
        for key in ("model_version", "sha256", "min_docs", "thresholds"):
            if key not in meta:
                raise ModelLoadError(f"metadata.json lacks {key!r}")
        shas = meta["sha256"]
        blobs: dict[str, Path] = {}
        for name in DATA_FILES:
            p = d / name
            if not p.is_file():
                raise ModelLoadError(f"missing model file {name}")
            if name not in shas:
                raise ModelLoadError(f"metadata.json has no sha256 for {name}")
            actual = sha256_file(p)
            if actual != shas[name]:
                raise ModelLoadError(f"{name} sha256 mismatch (expected {shas[name]}, got {actual}); refusing to load")
            blobs[name] = p
        trained_min = int(meta["min_docs"])
        if trained_min < MIN_DOCS_FLOOR:
            raise ModelLoadError(f"artifact min_docs={trained_min} is below the floor of {MIN_DOCS_FLOOR}")
        eff_min = trained_min if min_docs is None else max(int(min_docs), trained_min, MIN_DOCS_FLOOR)
        vocab = json.loads(blobs["vocab.json"].read_text(encoding="utf-8"))
        with np.load(blobs["ngrams.npz"], allow_pickle=False) as z:
            tables = []
            for k in range(MAX_ORDER):
                t = Table(z[f"keys{k}"], z[f"off{k}"].astype(np.int64), z[f"nxt{k}"], z[f"cnt{k}"],
                          z[f"df{k}"], z[f"tot{k}"], z[f"rel{k}"] if f"rel{k}" in z.files else None)
                cls._check_min_docs(t, trained_min, meta)
                tables.append(_filter_min_docs(t, eff_min) if (eff_min > trained_min or (min_docs is not None and t.rel is not None)) else t)
        meta = dict(meta)
        meta["effective_min_docs"] = eff_min
        params = meta.get("params", {})
        return cls(vocab, tables, meta, delta=params.get("delta", 2.0), min_ctx=params.get("min_ctx", 20),
                   min_ctx_partial=params.get("min_ctx_partial", 25))

    @staticmethod
    def _check_min_docs(t: Table, trained_min: int, meta: dict) -> None:
        """Every stored n-gram must satisfy the document-count rule (strict, or the relaxed common-word one)."""
        relaxed = meta.get("relaxed")
        syn = meta.get("synthetic")
        if t.rel is not None and (t.rel == 2).any():
            if not syn or int(syn.get("min_docs", 0)) < SYN_FLOOR or int(syn.get("min_slices", 0)) < 2:
                raise ModelLoadError("synthetic-only n-grams without a valid synthetic rule in metadata")
            if (t.df[t.rel == 2] < int(syn["min_docs"])).any():
                raise ModelLoadError("artifact contains synthetic n-grams below the synthetic min_docs")
        mask = np.ones(len(t.df), dtype=bool) if t.rel is None else (t.rel != 2)
        if t.rel is None or not relaxed:
            if (t.df[mask] < trained_min).any():
                raise ModelLoadError("artifact contains n-grams below its min_docs")
            return
        rmin = int(relaxed["min_docs"])
        if rmin < MIN_DOCS_FLOOR:
            raise ModelLoadError(f"relaxed min_docs={rmin} is below the floor of {MIN_DOCS_FLOOR}")
        if ((t.df < trained_min) & (t.rel == 0)).any() or (t.df[mask] < rmin).any():
            raise ModelLoadError("artifact contains n-grams below its document-count rule")

    # ------------------------------------------------------------------ lookups
    def _find(self, k: int, ctx: list[int]):
        t = self.tables[k]
        key = ctx_key(ctx[len(ctx) - k:]) if k else 0
        i = int(np.searchsorted(t.keys, np.uint64(key)))
        if i < len(t.keys) and int(t.keys[i]) == key:
            return t, i
        return None

    def _best_next(self, ctx: list[int]):
        if self.scoring == "interp":
            return self._best_next_i(ctx)
        return self._best_next_g(ctx)

    def _best_next_g(self, ctx: list[int]):
        """Best next token (no partial word). Returns (token_id, prob) or None."""
        for k in range(min(len(ctx), MAX_ORDER - 1), -1, -1):
            f = self._find(k, ctx)
            if f is None:
                continue
            t, i = f
            tot = int(t.tot[i])
            if k > 0 and tot < self.min_ctx:
                continue
            lo, hi = int(t.off[i]), int(t.off[i + 1])
            ids = t.nxt[lo:min(hi, lo + 24)].tolist()
            cnts = t.cnt[lo:min(hi, lo + 24)].tolist()
            for tok, c in zip(ids, cnts):
                if tok < 2 and tok != tp.EOL or self.bad_list[tok]:
                    continue
                if tok > tp.EOL and tok >= tp.N_SPECIAL and not self.is_word_list[tok]:
                    continue
                return tok, c / (tot + self.delta)
            return None
        return None

    def _prefix_range(self, partial: str):
        lo = bisect.bisect_left(self.order_words, partial)
        hi = bisect.bisect_left(self.order_words, partial + "￿")
        return lo, hi

    def _best_partial(self, ctx: list[int], partial: str):
        if self.scoring == "interp":
            return self._best_partial_i(ctx, partial)
        return self._best_partial_g(ctx, partial)

    def _best_partial_g(self, ctx: list[int], partial: str):
        """Best completion for a typed partial word. Returns (token_id, q, exact_q) or None."""
        lo_w, hi_w = self._prefix_range(partial)
        if hi_w <= lo_w:
            return None
        exact_id = self.word2id.get(partial)
        for k in range(min(len(ctx), MAX_ORDER - 1), -1, -1):
            if k == 0:
                ids = self.order_ids[lo_w:hi_w]
                cnts = self.uni_cnt[ids]
                total = int(cnts.sum())
                if total < self.min_ctx_partial:
                    return None
                cand = list(zip(ids.tolist(), cnts.tolist()))
            else:
                f = self._find(k, ctx)
                if f is None:
                    continue
                t, i = f
                lo, hi = int(t.off[i]), int(t.off[i + 1])
                cand = []
                for tok, c in zip(t.nxt[lo:hi].tolist(), t.cnt[lo:hi].tolist()):
                    if tok >= tp.N_SPECIAL and self.is_word_list[tok] and self.vocab[tok].startswith(partial):
                        cand.append((tok, c))
                total = sum(c for _, c in cand)
                if total < self.min_ctx_partial:
                    continue
            allowed = [(tok, c) for tok, c in cand if not self.bad_list[tok]]
            if not allowed:
                return None
            tok, c = max(allowed, key=lambda x: x[1])
            ex = 0.0
            if exact_id is not None:
                ex = next((c2 for t2, c2 in cand if t2 == exact_id), 0) / (total + self.delta)
            return tok, c / (total + self.delta), ex
        return None

    # ------------------------------------------------------------------ interpolated scoring
    _SLICE_CAP = 3000

    def _orders(self, ctx: list[int]):
        """Context slices for k = 1.. (ascending): (next ids, counts, context total, distinct continuations)."""
        out = []
        for k in range(1, min(len(ctx), MAX_ORDER - 1) + 1):
            f = self._find(k, ctx)
            if f is None:
                break
            t, i = f
            lo, hi = int(t.off[i]), int(t.off[i + 1])
            hi2 = min(hi, lo + self._SLICE_CAP)
            out.append((t.nxt[lo:hi2].tolist(), t.cnt[lo:hi2].tolist(), int(t.tot[i]), hi - lo))
        return out

    def _probs(self, orders, cands) -> dict[int, float]:
        """Witten-Bell style interpolation of the orders found (unigram base)."""
        uc, ut = self.uni_cnt, max(self.uni_tot, 1)
        P = {w: float(uc[w]) / ut for w in cands}
        for nx, cn, tot, U in orders:
            d = dict(zip(nx, cn))
            lam = tot / (tot + self.beta * U)
            for w in P:
                P[w] = lam * d.get(w, 0) / tot + (1.0 - lam) * P[w]
        return P

    def _best_next_i(self, ctx: list[int]):
        orders = self._orders(ctx)
        cands: set[int] = set()
        for nx, _, _, _ in orders:
            cands.update(nx[:12])
        if not orders:
            cands.update(self.tables[0].nxt[:12].tolist())
        cands = {c for c in cands if c >= 2 and not self.bad_list[c]
                 and (c == tp.EOL or c < tp.N_SPECIAL or self.is_word_list[c])}
        if not cands:
            return None
        P = self._probs(orders, cands)
        tok = max(P, key=P.get)
        return tok, P[tok]

    def _topk_next(self, ctx: list[int], k: int):
        """The k most probable next tokens as [(token, prob)] (interpolated scoring)."""
        orders = self._orders(ctx)
        cands: set[int] = set()
        for nx, _, _, _ in orders:
            cands.update(nx[:12])
        if not orders:
            cands.update(self.tables[0].nxt[:12].tolist())
        cands = {c for c in cands if c >= 2 and not self.bad_list[c]
                 and (c == tp.EOL or c < tp.N_SPECIAL or self.is_word_list[c])}
        if not cands:
            return []
        P = self._probs(orders, cands)
        return sorted(P.items(), key=lambda kv: -kv[1])[:k]

    def _beam_steps(self, ctx, steps, conf_first, first_leading_space, ends_space, just_ended, sentence_start,
                    max_words):
        """Beam search over whole phrases; returns the steps of the best path (best geometric-mean confidence)."""
        B = self.beam
        live = [(0.0, ctx, [], sentence_start)]
        done = []
        for _ in range(max_words + 1):
            nxt = []
            for lj, c, st, ss in live:
                first = not steps and not st
                for tok, p in self._topk_next(c, 1 if (first and self.beam_lock_first) else B):
                    if tok == tp.EOL:
                        if st:
                            done.append((lj, c, st, ss))
                        continue
                    conf = p * conf_first if first else p
                    w = self.vocab[tok]
                    if tok >= tp.N_SPECIAL:
                        sp = " " if (not first or first_leading_space) else ""
                        stp = Step(sp + tp.case_word(w, ss and first), conf, True)
                        nxt.append((lj + math.log(max(conf, 1e-9)), (c + [tok])[-(MAX_ORDER - 1):], st + [stp], False))
                    else:
                        if first and ends_space and not just_ended:
                            continue
                        stp = Step(w, conf, False, ends_sentence=w in tp.SENT_END)
                        item = (lj + math.log(max(conf, 1e-9)), (c + [tok])[-(MAX_ORDER - 1):], st + [stp], False)
                        if w in tp.SENT_END:
                            done.append(item)
                        else:
                            nxt.append(item)
            nxt.sort(key=lambda x: -x[0])
            live = nxt[:B]
            if not live:
                break
        cand = done + live
        if not cand:
            return []
        H = self.beam_horizon

        def score(x):
            n = len(x[2])
            if H:
                h = min(n, H)
                return (sum(math.log(max(t.conf, 1e-9)) for t in x[2][:h]) / h, n)
            return (x[0] / n, n)
        return max(cand, key=score)[2]

    def _best_partial_i(self, ctx: list[int], partial: str):
        lo_w, hi_w = self._prefix_range(partial)
        if hi_w <= lo_w:
            return None
        orders = self._orders(ctx)
        cands: set[int] = set()
        for nx, _, _, _ in orders:
            cands.update(c for c in nx if c >= tp.N_SPECIAL and self.is_word_list[c]
                         and self.vocab[c].startswith(partial))
        ids = self.order_ids[lo_w:hi_w]
        cnts = self.uni_cnt[ids]
        top = np.argsort(-cnts)[:40]
        cands.update(ids[top].tolist())
        exact_id = self.word2id.get(partial)
        if exact_id is not None and self.is_word_list[exact_id]:
            cands.add(exact_id)
        P = self._probs(orders, cands)
        total = sum(P.values())
        if total <= 0:
            return None
        allowed = {w: p for w, p in P.items() if not self.bad_list[w]}
        if not allowed:
            return None
        tok = max(allowed, key=allowed.get)
        ex = P.get(exact_id, 0.0) / total if exact_id is not None else 0.0
        return tok, allowed[tok] / total, ex

    # ------------------------------------------------------------------ prediction
    def parse_prefix(self, prefix: str):
        """-> (ctx_ids, partial, ends_space, last_is_punct) or None when no suggestion makes sense."""
        tail = prefix[-1000:]
        line = tail.split("\n")[-1]
        if not line.strip():
            return None
        ends_space = line[-1].isspace()
        toks = tp.tokenize_line(line)
        if not toks:
            return None
        sent_toks: list[tp.Tok] = []
        for t in toks:
            if t.kind == "p" and t.text in tp.SENT_END:
                sent_toks = []
            else:
                sent_toks.append(t)
        sentence_just_ended = toks[-1].kind == "p" and toks[-1].text in tp.SENT_END
        partial = None
        if not ends_space and not sentence_just_ended:
            last = toks[-1]
            if last.kind == "w":
                partial = last.text
                sent_toks = sent_toks[:-1]
                if len(partial) < 2:
                    return None
            elif last.kind == "u":
                return None
        # context ids: since the last unknown / out-of-vocabulary token
        ids: list[int] = []
        broke = False
        for t in reversed(sent_toks):
            if t.kind == "w" and t.text in self.word2id and self.is_word_list[self.word2id[t.text]]:
                ids.append(self.word2id[t.text])
            elif t.kind == "p" and t.text in self.word2id:
                ids.append(self.word2id[t.text])
            else:
                broke = True
                break
        ids.reverse()
        if not broke:
            ids.insert(0, tp.BOS)
        if not ids:
            return None
        return ids[-(MAX_ORDER - 1):], partial, ends_space, sentence_just_ended

    def trace(self, prefix: str, max_words: int = 6) -> Trace:
        """Greedy continuation of ``prefix`` with per-step confidences (no thresholds applied)."""
        out = Trace(cum_mode=self.cum_mode)
        parsed = self.parse_prefix(prefix)
        if parsed is None:
            return out
        ctx, partial, ends_space, just_ended = parsed
        # sentence-initial casing applies when the new word is the first of its sentence
        first_leading_space = not ends_space
        conf_first = 1.0
        if partial is not None:
            bp = self._best_partial(ctx, partial)
            if bp is None:
                return out
            tok, q, exact_q = bp
            if self.vocab[tok] != partial and exact_q <= q:
                w = self.vocab[tok]
                if partial in self.word2id and self.is_word_list[self.word2id[partial]]:
                    out.kind = "extend"
                else:
                    out.kind = "complete_long" if len(partial) >= 6 else "complete"
                out.steps.append(Step(w[len(partial):], q, True, completes_partial=True))
                ctx = (ctx + [tok])[-(MAX_ORDER - 1):]
                first_leading_space = True
            else:
                # the typed text is already a complete word: continue after it
                pid = self.word2id.get(partial)
                if pid is None or exact_q <= 0:
                    return out
                ctx = (ctx + [pid])[-(MAX_ORDER - 1):]
                conf_first = exact_q
                out.kind = "exact"
                first_leading_space = True
        elif just_ended:
            ctx = [tp.BOS]
        sentence_start = len(ctx) == 1 and ctx[0] == tp.BOS and partial is None
        n_words = 0
        if self.beam > 1 and self.scoring == "interp":
            out.steps.extend(self._beam_steps(ctx, out.steps, conf_first, first_leading_space, ends_space, just_ended,
                                              sentence_start, max_words))
            return out
        while n_words < max_words + 1:  # +1 so thresholds can still trim a trailing dangling word
            nb = self._best_next(ctx)
            if nb is None:
                break
            tok, p = nb
            if tok == tp.EOL:
                break
            first = not out.steps
            conf = p * (conf_first if first else 1.0) if first else p
            w = self.vocab[tok]
            if tok >= tp.N_SPECIAL:
                sp = " " if (not first or first_leading_space) else ""
                text = sp + tp.case_word(w, sentence_start and first)
                out.steps.append(Step(text, conf, True))
                n_words += 1
                ctx = (ctx + [tok])[-(MAX_ORDER - 1):]
            else:  # punctuation
                if first and ends_space and not just_ended:
                    break  # "word ," is not something we offer
                out.steps.append(Step(w, conf, False, ends_sentence=w in tp.SENT_END))
                if w in tp.SENT_END:
                    break
                ctx = (ctx + [tok])[-(MAX_ORDER - 1):]
            sentence_start = False
        return out

    def suggest_unfiltered(self, prefix: str, max_words: int = 6, *, thresholds=None):
        """Suggestion before the final privacy check -> (text, score, starts_sentence, glue) or None."""
        tr = self.trace(prefix, max_words)
        tf, tc, *rest = (thresholds or self.thresholds)[tr.kind]
        res = tr.apply(tf, tc, max_words, rest[0] if rest else 0.0)
        if res is None:
            return None
        parsed = self.parse_prefix(prefix)
        start = bool(parsed and len(parsed[0]) == 1 and parsed[0][0] == tp.BOS and parsed[1] is None)
        glue = (parsed[1] or "") if parsed and tr.steps and tr.steps[0].completes_partial else ""
        return res[0], res[1], start, glue

    def suggest(self, prefix: str, max_words: int = 6, *, thresholds=None) -> tuple[str, float] | None:
        res = self.suggest_unfiltered(prefix, max_words, thresholds=thresholds)
        if res is None or tp.has_blocked_token(res[3] + res[0], sentence_start=res[2] and not res[3]):
            return None
        return res[0], round(float(res[1]), 4)
