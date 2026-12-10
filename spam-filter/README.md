# Spam filter service

TF-IDF + logistic-regression spam classifier served over HTTP for the mail web app.
Text is normalized by `spamfilter.preprocess` identically at training and serving time.
See `CONTRACT.md` (artifact + decision policy), `MODEL_CARD.md` (model quality) and
`docs/INTEGRATION.md` (for the web-app team).

## Run locally

```bash
python -m venv .venv && .venv/Scripts/python.exe -m pip install -e ".[dev]"   # Linux/mac: .venv/bin/python
export SPAMFILTER_ENV=development            # no API key needed in development
.venv/Scripts/python.exe -m uvicorn spamfilter.service.app:app --port 8000
curl -s localhost:8000/readyz
curl -s localhost:8000/v1/classify -H 'content-type: application/json' \
  -d '{"subject":"Win FREE money","body":"click here to claim your prize"}'
```
Interactive docs at `/docs` (development only; disabled in production).

## Train / test

```bash
.venv/Scripts/python.exe -m spamfilter.train          # writes models/<version>/ and models/LATEST
.venv/Scripts/python.exe -m pytest -q                 # whole suite
.venv/Scripts/python.exe -m pytest tests/test_inference.py tests/test_api.py -q   # service only
```
Service tests build their own tiny model; they do not need the trained artifact.

## Docker

```bash
# models/<version>/model.joblib is gitignored: it must exist in ./models at build time
docker build -t spamfilter .
docker run -p 8000:8000 -e SPAMFILTER_API_KEYS=key-one,key-two \
  -v spamfeedback:/data/feedback spamfilter
```
Runs as a non-root user; `HEALTHCHECK` hits `/readyz` (Docker has no separate readiness probe, so a failed model load shows as unhealthy). In Kubernetes use `/healthz` as the liveness probe and `/readyz` as the readiness probe. Production **refuses to start** without
`SPAMFILTER_API_KEYS`. Each uvicorn worker loads its own copy of the model
(`WEB_CONCURRENCY`, default 1).

## Environment variables

| Variable | Default | Meaning |
|---|---|---|
| `SPAMFILTER_ENV` | `production` | `production` or `development` (dev with no keys = unauthenticated + warning) |
| `SPAMFILTER_API_KEYS` | – | comma-separated keys accepted in `X-API-Key` (several allow rotation) |
| `SPAMFILTER_MODEL_DIR` | `models` | root holding `LATEST`, or a single version dir |
| `SPAMFILTER_SPAM_THRESHOLD` / `SPAMFILTER_SUSPICIOUS_THRESHOLD` | from `metadata.json` | override decision thresholds (0..1, suspicious <= spam) |
| `SPAMFILTER_FEEDBACK_PATH` | `feedback/feedback.jsonl` | JSONL file for `/v1/feedback` |
| `SPAMFILTER_MAX_BATCH` | `100` | max messages per batch call (else 422) |
| `SPAMFILTER_MAX_REQUEST_BYTES` | `1000000` | request body cap (else 413) |
| `SPAMFILTER_LOG_LEVEL` | `INFO` | JSON logs on stderr |

## Short-message policy

If the artifact's `metadata.json` has `short_message_policy`
(`{"max_tokens", "require_no_url", "thresholds": {"spam", "suspicious"}}`), messages whose
normalized text has at most `max_tokens` tokens (and, if `require_no_url`, no URL) are labelled
with those stricter thresholds instead of the normal ones, because very short text carries little
evidence. The invalid policy makes the model refuse to load. `SPAMFILTER_SPAM_THRESHOLD` /
`SPAMFILTER_SUSPICIOUS_THRESHOLD` override only the normal thresholds, never the policy's.
Artifacts without the key behave as before. The response field `applied_policy`
(`default` | `short_message`), the `policy` label on `spamfilter_predictions_total`, the request
log, and `GET /v1/model` (`short_message_policy`) all expose it.

## Operations

**Security.** `/healthz`, `/readyz`, `/metrics` are unauthenticated. Do not expose `/metrics`
publicly: restrict it at the network layer (internal network, ingress rule, or a sidecar).
The service itself should only be reachable from the web app's backend. Only run behind a
trusted proxy (the container passes `--forwarded-allow-ips='*'`; narrow it if the container
is reachable directly). Model artifacts are pickles: they are SHA-256 verified against
`metadata.json` before unpickling, but only deploy artifacts from your trusted build pipeline.

**Privacy.** Subject/body/sender are never logged. Request logs contain request_id,
path, status, latency, message_id, label, score, model_version. `/v1/feedback` stores content
only if the caller sends `subject`/`body`; that needs user consent / a privacy review and a
retention policy. Prefer sending just `message_id` and joining against the mail store when
retraining. Protect and rotate the feedback file like user data.

**Model rollout.** Train (or copy) a new `models/<version>/`, verify `metadata.json` metrics,
then update `models/LATEST` and restart/redeploy (the model is loaded at startup, so use a
rolling restart). A service that cannot load the model stays up but `/readyz` returns 503 and
classify endpoints return 503 `model_unavailable`: the orchestrator keeps it out of rotation.
**Rollback:** point `LATEST` back at the previous version dir (keep old versions) and restart.
Loading refuses a SHA-256 mismatch or a `preprocess_version` different from the code.

**Metrics** (`/metrics`, Prometheus; per-process: with `WEB_CONCURRENCY>1` each scrape hits one
worker, so prefer 1 worker per container and scale with replicas if you rely on exact counts):
`spamfilter_http_requests_total{endpoint,method,status}`,
`spamfilter_http_request_duration_seconds`, `spamfilter_predictions_total{label}`,
`spamfilter_spam_score` (histogram), `spamfilter_model_info{model_version}`.

**What to alert on**
- Spam-rate shift: share of `spam`+`suspicious` among predictions moving well away from the
  baseline (e.g. 2x for 30 min) means an attack wave, a bad deploy, or drift.
- Score-distribution drift: compare `spamfilter_spam_score` buckets week over week; a mass
  shifting toward the middle suggests the vocabulary has drifted: retrain.
- User-reported errors: ratio of "Not spam" feedback to `spam` predictions (false positives)
  and "Report spam" on inbox mail (misses), from the feedback file.
- Latency: p95/p99 of the classify endpoints (a typical single call is a few ms; clients
  time out at ~300 ms), 5xx rate, 401 spikes, 413/422 rates, `/readyz` failing.
- Retrain on a schedule using feedback + fresh data; compare metrics against the current model.
