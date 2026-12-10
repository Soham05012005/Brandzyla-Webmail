# Spam filter — build contract (orchestrator-owned)

Production rewrite of an intern's Colab notebook (TF-IDF word 1-2 grams + LogisticRegression,
threshold hand-picked at 0.5% FPR on validation, nothing persisted). Consumer: a mail web app
built by another team, which will call this as an HTTP microservice.

## Layout
```
spam-filter/
  pyproject.toml            (orchestrator)   pip install -e ".[dev]"  — venv at .venv/
  CONTRACT.md               (orchestrator)
  src/spamfilter/
    __init__.py             (orchestrator)
    preprocess.py           (orchestrator)   DO NOT CHANGE without asking the orchestrator
    data.py, train.py, evaluate.py           (ML worker)
    inference.py            (Service worker)
    service/                (Service worker)  app.py, config.py, schemas.py, security.py, feedback.py, ...
  tests/test_preprocess.py, test_data.py, test_train.py      (ML worker)
  tests/test_inference.py, test_api.py, conftest.py           (Service worker)
  models/<version>/         (ML worker output)  model.joblib + metadata.json
  reports/                  (ML worker output)  evaluation report
  MODEL_CARD.md             (ML worker)
  README.md, Dockerfile, .dockerignore, requirements.txt, docs/INTEGRATION.md  (Service worker)
```
Data CSVs live one level up (`../spam_train.csv`, `../spam_validation.csv`, `../spam_test.csv`;
columns `_exact_key,text,label,source_dataset,source_row,duplicate_count,duplicate_group`;
label 1 = spam). Train ~115k rows, val ~24.6k, test ~24.7k. Some texts are up to 4.6M chars.

## Preprocessing (src/spamfilter/preprocess.py — exists)
- `build_model_input(subject, body, is_html=None) -> str` — the ONLY way to make model input.
  Training rows have no separate subject: use `build_model_input(None, text)`.
- `normalize_text(text, is_html=None)`, `parse_raw_email(raw) -> ParsedEmail(subject, sender, body, is_html)`.
- `PREPROCESS_VERSION` (str). Artifacts record it; loading a mismatched artifact must fail.

## Model artifact (ML worker produces, Service worker consumes)
Directory `models/<model_version>/` where model_version = `spam-<YYYYMMDD>-<shortsha>`.
- `model.joblib`: a fitted sklearn estimator/Pipeline. `predict_proba(list[str])[:, 1]` = P(spam).
  Input is ALREADY-normalized text (output of build_model_input). No custom classes inside the
  pickle beyond sklearn/numpy, so it loads without importing training code.
- `metadata.json`:
```json
{
  "model_version": "spam-20261209-ab12cd3",
  "created_at": "ISO-8601 UTC",
  "preprocess_version": "1",
  "python_version": "3.13.x", "sklearn_version": "1.9.1", "numpy_version": "...",
  "artifact_sha256": "<sha256 of model.joblib>",
  "thresholds": {"spam": 0.93, "suspicious": 0.70},
  "threshold_policy": {"spam_max_fpr": 0.001, "suspicious_max_fpr": 0.01, "selected_on": "validation"},
  "metrics": {"validation": {...}, "test": {...}},
  "training_data": {"files": {"spam_train.csv": "<sha256>", ...}, "rows": {...}},
  "config": {...hyperparameters...}
}
```
- `models/LATEST` — text file containing the current model_version (written by train.py).

## Decision policy
`spam_score >= thresholds.spam` → `"spam"` (move to spam folder);
`>= thresholds.suspicious` → `"suspicious"` (deliver to inbox with a warning banner);
else `"ham"`. Thresholds chosen on validation for a max false-positive rate (legit mail flagged),
default spam ≤ 0.1% FPR, suspicious ≤ 1% FPR; reported on test. Service may override thresholds
via env vars.

## Phase 2 addendum: fixes 1–3

### Fix 1 — modern evaluation set (`eval/modern/`)
JSONL, one email per line:
`{"id": "ham-0001", "subject": str, "body": str, "body_format": "text"|"html", "label": 0|1,
  "category": str, "split": "dev"|"holdout", "origin": "synthetic"|"real"}`
- `eval/modern/ham.jsonl`, `eval/modern/spam.jsonl` (synthetic, committed).
- `eval/modern/real/*.jsonl` (real emails the team adds; gitignored, same schema, origin "real").
- `split` is stratified 50/50 per category. **`dev` may be used for decisions; `holdout` is
  reported once at the end and never tuned on.** Never use this set for training.
- `spamfilter/golden.py` (ML worker): `python -m spamfilter.golden --model-dir models [--split dev|holdout|all]`
  → per-category table + overall: ham flagged as spam (spam-tier FP rate), ham banner rate
  (suspicious or spam), spam recall at each tier. Writes `reports/modern_eval_<version>.md/.json`.

### Fix 2 — short-message policy (optional `metadata.json` key)
```json
"short_message_policy": {"max_tokens": 8, "require_no_url": true,
                          "thresholds": {"spam": 0.99, "suspicious": 0.95}}
```
Applies when the model input text (output of `build_model_input`) has `<= max_tokens`
space-separated tokens AND (if `require_no_url`) contains no `urltoken`. Then these thresholds
replace the normal ones. ML worker chooses the values (on validation short-message rows and the
modern dev split); Service worker applies them in `inference.py`. **Artifacts without the key
must keep working exactly as before.** Env overrides of the normal thresholds do not touch the
short-message thresholds.

### Fix 3 — dataset robustness (ML worker, train.py)
- Per-dataset sample weights so the large datasets don't dominate.
- Cutoffs chosen for the worst dataset, not only the pooled average.
- Accept a change only if it helps on the modern dev split + leave-one-source-out without
  breaking clean-test FPR at the spam tier (≤ 0.1%).

### Labelling decision (owner, 2026-12-09)
Unsolicited bulk marketing counts as **spam** (label 1). Newsletters and promotions the user
signed up for are protected **app-side** (subscription list, contacts, replied-to senders skip
the filter), not by the model, because text alone cannot tell opted-in mail from unsolicited mail. In evaluation,
`marketing_legit` (opted-in) is reported as "graymail", outside the gate.

## Non-negotiables
- Never log email content (subject/body/sender) — only message_id, label, score, latency, model_version.
- Deterministic (random_state=42), reproducible from CLI, no notebooks required.
- Windows dev box (Python 3.13, run via `.venv/Scripts/python.exe`); service must also run in Linux Docker.
