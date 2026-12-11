# Smart Compose suggestion service

Gmail-style phrase suggestions for the Brandzyla Webmail compose window. Given the text before the caret, the
service returns the words that most likely come next ("ow if you have any questions." after "Let me kn").
A small word n-gram model (orders 1-5, backoff) trained on ham mail; no neural network, no pickle, no network
access at inference time. See `CONTRACT.md` for the agreement with the frontend, `MODEL_CARD.md` for the model
and `reports/EVALUATION.md` for the numbers.

## API

All `/v1/*` routes need `X-API-Key`. Errors: `{"error": {"code": "...", "message": "..."}}`
(400 invalid input, 401 bad/missing key, 413 body > 8 KB, 503 model not loaded).

```
POST /v1/suggest   {"prefix": "Thanks for the update. Let me kn", "subject": "Q3 report", "max_words": 6}
-> 200 {"suggestion": "ow if you have any questions", "score": 0.32, "model_version": "compose-20261210-1edbada"}
-> 200 {"suggestion": null, "score": null, "model_version": "..."}     # not confident enough
GET  /v1/model     artifact info (version, min_docs, thresholds, test metrics)
GET  /healthz  /readyz  /metrics   probes and Prometheus metrics (no auth; restrict at the network layer)
```

`suggestion` is the exact text to insert after `prefix`: it continues a partial word (typed word must have
2+ characters), starts with a space when the caret is directly after a word or punctuation, is never empty or
whitespace-only, never contains a newline, and ends at a sentence end or after `max_words` words.
`prefix` may be longer than 1000 characters (the tail is used); `subject` is accepted and ignored.

## Run

```powershell
python -m venv .venv; .venv\Scripts\python -m pip install -e ".[dev]"
$env:SMARTCOMPOSE_ENV = "development"          # no API keys needed in development
.venv\Scripts\python -m uvicorn smartcompose.service.app:app --port 8790
```

| Variable | Default | Meaning |
|---|---|---|
| `SMARTCOMPOSE_ENV` | `production` | `production` refuses to start without `SMARTCOMPOSE_API_KEYS`; `/docs` only in `development` |
| `SMARTCOMPOSE_API_KEYS` | - | comma-separated accepted keys (constant-time comparison) |
| `SMARTCOMPOSE_MODEL_DIR` | `models` | folder holding `LATEST` and the version folders |
| `SMARTCOMPOSE_MIN_DOCS` | artifact value | can only *raise* the minimum distinct-email count of n-grams used (never below 10) |
| `SMARTCOMPOSE_MAX_REQUEST_BYTES` | `8192` | larger bodies get 413 |
| `SMARTCOMPOSE_LOG_LEVEL` | `INFO` | JSON logs on stderr |

Docker: `docker build -t smart-compose .` (the artifact in `models/` is baked in), run with
`-e SMARTCOMPOSE_API_KEYS=... -p 8790:8790`. Non-root, `HEALTHCHECK` on `/readyz`. Model RAM is a few MB, so
scale `WEB_CONCURRENCY` freely.

## Privacy

The prefix, subject and suggestion are never logged, stored, cached or put in metrics; logs and metrics hold
counts, lengths, latencies and status codes only (there is a test that greps the logs and `/metrics`). Validation
errors never echo the input. Suggestions are built only from n-grams seen in >= 25 distinct training e-mails and
must pass `textproc.has_blocked_token` (no digits, `@`, URLs or domain-like tokens, names, profanity or
capitalised mid-sentence words). The check runs at training time (vocabulary), at serving time (candidates) and
as a final gate on every response.

## Train and evaluate

```powershell
$env:PYTHONPATH = "src"
python -m smartcompose.train --include-stripped --relaxed-min-docs 10   # (v2; omit the last flag for v1) reads ..\..\spam_train.csv (ham only); ~1 min, ~300 MB RAM
python -m smartcompose.evaluate --split validation --tune   # picks thresholds (precision >= 60%), writes metadata
python -m smartcompose.evaluate --split test                # report once
python -m pytest
```

Training writes `models/<version>/{vocab.json,ngrams.npz,metadata.json}` and `models/LATEST`. `metadata.json`
holds the sha256 of every data file; the service verifies them before loading and refuses a mismatch. Arrays are
plain NumPy (`allow_pickle=False`). Deploying a new model = commit the new folder and update `LATEST`.
