"""Offline evaluation: sample caret positions in held-out ham, compare suggestions with the real text.

Position kinds (one of each per sampled line):
  boundary  caret right after a space, the next word not yet typed  ("thanks for |the update")
  midword   caret inside a word with >= 2 characters typed          ("let me kn|ow if")
  endword   caret right after a finished word, no space typed yet   ("thanks for the update|. let me")

A suggestion is *correct* when it is an exact prefix of the true continuation and stops at a word boundary.
Run ``--split validation --tune`` to pick thresholds; run ``--split test`` once for the final numbers.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
import statistics
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from . import textproc as tp
from .model import ComposeModel, resolve_model_dir
from .train import SOURCES, iter_ham

csv.field_size_limit(1 << 30)
KINDS = ("boundary", "midword", "endword")
_WORD = re.compile(r"[a-z']+")


@dataclass
class Case:
    kind: str
    prefix: str
    truth: str


def _line_text(toks: list[tp.Tok]):
    """Detokenised line plus (start, end) character offsets of every token."""
    out, spans = "", []
    for t in toks:
        if t.kind == "p":
            start = len(out)
            out += t.text
        else:
            start = len(out) + (1 if out else 0)
            out += (" " if out else "") + t.text
        spans.append((start, len(out)))
    return out, spans


HUMAN_CATEGORIES = ("personal", "work", "other")  # the rest of the modern set is automated mail nobody types


def modern_texts(path: Path, categories=None) -> list[str]:
    """Bodies of the synthetic modern ham set, as 'subject newline body' with HTML reduced to text."""
    import html
    out = []
    for line in open(path, encoding="utf-8"):
        if not line.strip():
            continue
        r = json.loads(line)
        if categories and r.get("category") not in categories:
            continue
        body = r.get("body", "")
        if r.get("body_format") == "html" or body.lstrip().startswith("<"):
            body = re.sub(r"(?is)<(script|style|head).*?</(script|style|head)>", " ", body)
            body = re.sub(r"(?i)</(p|div|tr|li|h[1-6]|table)>|<br\s*/?>", chr(10), body)
            body = html.unescape(re.sub(r"<[^>]+>", " ", body))
        out.append((r.get("subject") or "") + chr(10) + body)
    return out


def build_cases(csv_path: Path, n_docs: int, lines_per_doc: int, seed: int) -> list[Case]:
    docs = [text for _, text in iter_ham(csv_path)]
    return cases_from_texts(docs, n_docs, lines_per_doc, seed)


def cases_from_texts(docs: list[str], n_docs: int, lines_per_doc: int, seed: int) -> list[Case]:
    rng = random.Random(seed)
    docs = list(docs)
    rng.shuffle(docs)
    cases: list[Case] = []
    used = 0
    for text in docs:
        lines = [ln for ln in tp.clean_lines(text) if 30 <= len(ln) <= 500]
        if not lines:
            continue
        used += 1
        rng.shuffle(lines)
        for ln in lines[:lines_per_doc]:
            toks = tp.tokenize_line(ln)
            full, spans = _line_text(toks)
            words = [i for i, t in enumerate(toks) if t.kind == "w" and i >= 1]
            if len(words) < 3:
                continue
            i = rng.choice(words[:-1])  # boundary: next token must exist and be a word start
            if toks[i].kind == "w":
                s = spans[i][0]
                cases.append(Case("boundary", full[:s], full[s:]))
            long_w = [j for j in words if len(toks[j].text) >= 4 and j >= 1]
            if long_w:
                j = rng.choice(long_w)
                s, e = spans[j]
                c = rng.randint(2, e - s - 1)
                cases.append(Case("midword", full[:s + c], full[s + c:]))
            ends = [j for j in words if j + 1 < len(toks)]
            if ends:
                j = rng.choice(ends)
                cases.append(Case("endword", full[:spans[j][1]], full[spans[j][1]:]))
        if used >= n_docs:
            break
    return cases


def _first_word(prefix: str, s: str) -> str:
    m = re.search(r"[a-z']+$", prefix.lower())
    joined = (m.group(0) if m else "") + s.lower()
    m2 = _WORD.search(joined) if not m else _WORD.match(joined)
    return m2.group(0) if m2 else ""


def judge(case: Case, sug: str) -> tuple[bool, bool]:
    """-> (correct, first_word_correct)."""
    s = sug.lower()
    t = case.truth
    ok = t.startswith(s)
    if ok and len(t) > len(s) and (s[-1].isalnum() or s[-1] == "'") and (t[len(s)].isalnum() or t[len(s)] == "'"):
        ok = False  # stopped in the middle of a word
    fw = _first_word(case.prefix, s) == _first_word(case.prefix, t) != ""
    return ok, fw


def metrics(cases, traces, th, max_words=6) -> dict:
    """``th`` maps trace kind -> (tau_first, tau_cont)."""
    per = {k: dict(n=0, shown=0, correct=0, fw=0, saved=0) for k in KINDS}
    for c, tr in zip(cases, traces):
        m = per[c.kind]
        m["n"] += 1
        tf, tc, *rest = th[tr.kind]
        res = tr.apply(tf, tc, max_words, rest[0] if rest else 0.0)
        if res is None:
            continue
        m["shown"] += 1
        ok, fw = judge(c, res[0])
        m["correct"] += ok
        m["fw"] += fw
        m["saved"] += len(res[0]) if ok else 0
    tot = {k: sum(per[x][k] for x in KINDS) for k in ("n", "shown", "correct", "fw", "saved")}
    return {"overall": _summ(tot), **{k: _summ(v) for k, v in per.items()}}


def _summ(m) -> dict:
    sh = m["shown"]
    return {
        "positions": m["n"], "shown": sh,
        "trigger_rate": round(sh / m["n"], 4) if m["n"] else 0.0,
        "precision": round(m["correct"] / sh, 4) if sh else 0.0,
        "first_word_accuracy": round(m["fw"] / sh, 4) if sh else 0.0,
        "avg_chars_saved_per_shown": round(m["saved"] / sh, 2) if sh else 0.0,
        "avg_chars_saved_per_position": round(m["saved"] / m["n"], 3) if m["n"] else 0.0,
    }


GRID = [round(x, 2) for x in (0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6, 0.65, 0.7, 0.8, 0.9)]
TRACE_KINDS = ("next", "complete", "complete_long", "extend", "exact")


G_FIRST = (0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.7)
G_CONT = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8)
G_CUM = (0.0, 0.05, 0.1, 0.2, 0.3)
G_CUM_GEO = (0.0, 0.2, 0.3, 0.4, 0.5, 0.6)  # geometric mean per word: a different scale from the product


def tune(cases, traces, min_precision=0.60, min_shown=30):
    """Choose (first, cont, cum) per trace kind maximising characters saved subject to precision >= 60% overall
    AND within every position type (after space / mid-word / after finished word), counting all kinds together.
    Coordinate ascent over per-kind candidate tables, starting from "everything disabled"."""
    cache: dict = {}
    tables: dict[str, list] = {}
    for kind in TRACE_KINDS:
        idx = [i for i, t in enumerate(traces) if t.kind == kind and t.steps]
        rows = []
        for tf in G_FIRST:
            for tc in G_CONT:
                for tcum in (G_CUM_GEO if any(t.cum_mode == "geo" for t in traces[:50]) else G_CUM):
                    per = {k: [0, 0] for k in KINDS}
                    saved = 0
                    for i in idx:
                        res = traces[i].apply(tf, tc, 6, tcum)
                        if res is None:
                            continue
                        key = (i, res[0])
                        if key not in cache:
                            cache[key] = judge(cases[i], res[0])[0]
                        ok = cache[key]
                        pk = per[cases[i].kind]
                        pk[0] += 1
                        pk[1] += ok
                        saved += len(res[0]) if ok else 0
                    if any(v[0] for v in per.values()):
                        rows.append(((tf, tc, tcum), {k: tuple(v) for k, v in per.items()}, saved))
        tables[kind] = rows
    sel: dict[str, tuple | None] = {k: None for k in TRACE_KINDS}
    zero = {k: (0, 0) for k in KINDS}

    def stats(selection):
        agg = {k: [0, 0] for k in KINDS}
        saved = 0
        for kind, row in selection.items():
            if row is None:
                continue
            for k, (sh, co) in row[1].items():
                agg[k][0] += sh
                agg[k][1] += co
            saved += row[2]
        return agg, saved

    def feasible(agg, floor):
        tot_s = sum(v[0] for v in agg.values())
        tot_c = sum(v[1] for v in agg.values())
        if tot_s and tot_c / tot_s < floor:
            return False
        return all(v[0] < min_shown or v[1] / v[0] >= floor for v in agg.values())

    # first passes keep a safety margin so that every kind gets a share, the last ones squeeze down to the floor
    for floor in (min_precision + 0.08, min_precision + 0.04, min_precision, min_precision):
        for kind in ("complete", "complete_long", "extend", "exact", "next"):
            others = dict(sel)
            others[kind] = None
            base, base_saved = stats(others)
            best_row, best_saved = None, 0
            for row in tables[kind]:
                agg = {k: [base[k][0] + row[1][k][0], base[k][1] + row[1][k][1]] for k in KINDS}
                if feasible(agg, floor) and row[2] > best_saved:
                    best_row, best_saved = row, row[2]
            sel[kind] = best_row
    chosen, report = {}, {}
    for kind in TRACE_KINDS:
        row = sel[kind]
        if row is None:
            chosen[kind] = {"first": 1.01, "cont": 1.0, "cum": 0.0}  # disabled: cannot reach the precision floor
        else:
            chosen[kind] = {"first": row[0][0], "cont": row[0][1], "cum": row[0][2]}
        report[kind] = {"selected": None if row is None else {
            "first": row[0][0], "cont": row[0][1], "cum": row[0][2], "chars_saved": row[2],
            "shown_by_type": {k: v[0] for k, v in row[1].items()},
            "precision_by_type": {k: round(v[1] / v[0], 3) if v[0] else None for k, v in row[1].items()}}}
    return chosen, report


def _independent_violation(text: str, start: bool) -> bool:
    """Second, separately written implementation of the section 2 rules (does not call textproc checks)."""
    if re.search(r"[0-9@]|://|www|\w\.\w", text):
        return True
    blocked = tp.blocklist() | tp.name_list()
    ok_caps = {"I", "I'm", "I'll", "I've", "I'd"} | {w.capitalize() for w in tp.DAYS_MONTHS}
    after_end = start
    for tok in re.findall(r"[A-Za-z']+|[.!?]", text):
        if tok in ".!?":
            after_end = True
            continue
        if tok.lower() in blocked or (tok[0].isupper() and tok not in ok_caps and not after_end):
            return True
        after_end = False
    return False


def leakage_check(model: ComposeModel, cases, th) -> dict:
    """Run the model on every case and test every produced suggestion against the section 2 rules."""
    n = bad_pre = bad_ind = 0
    examples = []
    for c in cases:
        res = model.suggest_unfiltered(c.prefix, 6, thresholds=th)
        if res is None:
            continue
        n += 1
        text, _, start, glue = res
        text = glue + text  # completions are checked as whole words
        start = start and not glue
        bad_pre += tp.has_blocked_token(text, sentence_start=start)
        if _independent_violation(text, start):
            bad_ind += 1
            examples.append(text)
    return {"suggestions_checked": n, "violations_before_final_filter": bad_pre,
            "violations_independent_check": bad_ind, "violating_examples": examples[:5]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Evaluate the Smart Compose model")
    root = Path(__file__).resolve().parents[2]
    ap.add_argument("--data-dir", default=str(root.parent.parent))
    ap.add_argument("--models", default=str(root / "models"))
    ap.add_argument("--split", choices=("validation", "test"), default="validation")
    ap.add_argument("--tune", action="store_true", help="choose thresholds on this split and write them to metadata")
    ap.add_argument("--docs", type=int, default=2500)
    ap.add_argument("--lines-per-doc", type=int, default=2)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--version", default=None, help="model version folder (default: LATEST)")
    ap.add_argument("--set", nargs="*", default=[], help="override model attributes, e.g. beta=2 (experiments)")
    ap.add_argument("--synthetic", action="store_true", help="also use the synthetic split (tuning: combined)")
    ap.add_argument("--no-modern", action="store_true", help="skip the modern set (experiments)")
    ap.add_argument("--no-write", action="store_true", help="do not touch metadata.json / reports")
    args = ap.parse_args(argv)

    mdir = Path(args.models) / args.version if args.version else resolve_model_dir(args.models)
    model = ComposeModel.load(mdir)
    for kv in args.set:
        k, v = kv.split("=")
        setattr(model, k, type(getattr(model, k))(v))
    meta_path = mdir / "metadata.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    cases = build_cases(Path(args.data_dir) / f"spam_{args.split}.csv", args.docs, args.lines_per_doc, args.seed)
    print(f"{len(cases)} positions from {args.split}", flush=True)
    scases: list = []
    if args.synthetic:
        from . import synthetic as syn
        rows = syn.split(syn.load_all())[args.split]
        scases = cases_from_texts([syn.as_text(r) for r in rows], 10_000, 6, args.seed)
        print(f"{len(scases)} synthetic positions from {args.split}", flush=True)
    traces = [model.trace(c.prefix, 6) for c in cases]
    straces = [model.trace(c.prefix, 6) for c in scases]

    report: dict = {"model_version": model.model_version, "split": args.split, "positions": len(cases),
                    "sources": list(SOURCES)}
    if args.tune:
        chosen, rep = tune(cases + scases, traces + straces)
        meta["thresholds"] = chosen
        model.thresholds = {k: (v["first"], v["cont"], v["cum"]) for k, v in chosen.items()}
        report["tuning"] = {"min_precision": 0.60, **rep}
        print("selected", chosen)
    th = dict(model.thresholds)
    report["thresholds"] = {k: {"first": v[0], "cont": v[1], "cum": v[2] if len(v) > 2 else 0.0} for k, v in th.items()}
    report["metrics"] = metrics(cases, traces, th)
    report["leakage_check"] = leakage_check(model, cases + scases, th)
    if scases:
        report["synthetic"] = {"positions": len(scases), "metrics": metrics(scases, straces, th)}
        print("synthetic:", json.dumps(report["synthetic"]["metrics"]["overall"]))
    # latency: one request at a time, single thread
    lat = []
    for c in cases[:3000]:
        t0 = time.perf_counter()
        model.suggest(c.prefix, 6, thresholds=th)
        lat.append((time.perf_counter() - t0) * 1000)
    lat.sort()
    report["latency_ms"] = {"n": len(lat), "p50": round(statistics.median(lat), 3),
                            "p99": round(lat[int(len(lat) * 0.99) - 1], 3), "max": round(lat[-1], 3)}
    mod_path = root.parent / "spam-filter" / "eval" / "modern" / "ham.jsonl"
    if mod_path.is_file() and not args.no_modern:  # reported, never trained on
        mcases = cases_from_texts(modern_texts(mod_path), 10_000, 3, args.seed)
        mtr = [model.trace(c.prefix, 6) for c in mcases]
        report["modern"] = {"positions": len(mcases), "metrics": metrics(mcases, mtr, th),
                            "leakage_check": leakage_check(model, mcases, th)}
        print("modern:", json.dumps(report["modern"]["metrics"]["overall"]))
        hc = cases_from_texts(modern_texts(mod_path, HUMAN_CATEGORIES), 10_000, 3, args.seed)
        htr = [model.trace(c.prefix, 6) for c in hc]
        report["modern_human"] = {"positions": len(hc), "metrics": metrics(hc, htr, th)}
        print("modern_human:", json.dumps(report["modern_human"]["metrics"]["overall"]))
    if args.no_write:
        print(json.dumps(report["metrics"]["overall"]), {k: report["metrics"][k] for k in KINDS})
        print("trace-kind shown:", {k: sum(1 for t in traces if t.kind == k) for k in TRACE_KINDS})
        return 0
    meta.setdefault("metrics", {})[args.split] = {**report["metrics"]["overall"], "by_kind": {
        k: report["metrics"][k] for k in KINDS}}
    if scases:
        meta["metrics"][args.split + "_synthetic"] = report["synthetic"]["metrics"]["overall"]
    if "modern" in report:
        meta["metrics"]["modern_" + args.split] = report["modern"]["metrics"]["overall"]
    meta["metrics"]["latency_ms"] = report["latency_ms"]
    meta["metrics"]["leakage_check"] = report["leakage_check"]
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    out = root / "reports" / f"eval_{args.split}_{model.model_version}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["metrics"], indent=1))
    print("leakage:", report["leakage_check"])
    print("latency:", report["latency_ms"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
