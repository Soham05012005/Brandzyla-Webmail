# Spam filter: integration guide for the web app

The filter is an internal HTTP service. Your **backend** calls it when a message arrives; the
API key must never reach the browser.

Base URL: whatever the service is deployed at (examples use `https://spam.internal`).
Auth: header `X-API-Key: <key>` on every `/v1/*` call. Bodies are JSON unless noted.
Errors always look like `{"error": {"code": "...", "message": "..."}}`. Every response carries
`X-Request-Id` (send your own `X-Request-Id` to correlate logs).

## Decision policy

`spam_score` in [0, 1]. The response `label` is:

| label | meaning | what to do |
|---|---|---|
| `spam` | score >= `thresholds.spam` (tuned for ~0.1% of legit mail flagged) | deliver to the **Spam folder** |
| `suspicious` | score >= `thresholds.suspicious` (~1% FPR) | deliver to the **Inbox** with a warning banner |
| `ham` | below both | Inbox |

Do not hardcode thresholds; use `label`. Empty messages are always `ham` with score 0.

## Endpoints

### `POST /v1/classify`
```json
{"message_id": "abc123", "subject": "You won!", "body": "<p>Click here</p>",
 "body_format": "auto", "sender": "x@example.com"}
```
`body` required (max 1,000,000 chars); `subject` max 5,000; `body_format` is `text`, `html` or
`auto` (default). `sender` is accepted but currently unused by the model.
```json
{"message_id": "abc123", "label": "spam", "spam_score": 0.9871,
 "model_version": "spam-20261209-ab12cd3", "thresholds": {"spam": 0.93, "suspicious": 0.7},
 "applied_policy": "default"}
```
`applied_policy` is `default` or `short_message`. Very short messages (a few words, no link) carry
little evidence and are easy to misjudge, so the model may require a higher score before
flagging them; `thresholds` always shows the normal ones, `label` already reflects the policy used.

### `POST /v1/classify/batch`
`{"messages": [<same objects as above>, ...]}`, 1 to 100 messages (else 422
`batch_too_large`). Returns `{"results": [...]}` in the same order. Use it for backfills and
re-scans; it is far cheaper per message than single calls.

### `POST /v1/classify/raw`
Send the raw RFC 822 message as the body with `Content-Type: message/rfc822` and optionally
`X-Message-Id`. Response is the same as `/v1/classify`. Handy when your MTA hands you the raw
message (prefers text/plain, falls back to HTML). Max body 1,000,000 bytes by default.

### `POST /v1/feedback` (returns 202)
```json
{"message_id": "abc123", "user_label": "ham", "predicted_label": "spam",
 "spam_score": 0.9871, "model_version": "spam-20261209-ab12cd3"}
```
`user_label` is `spam` or `ham`. `subject`/`body` are optional and stored **only if you send
them**: do that only with user consent / privacy sign-off. Otherwise send ids and keep the
content in your own store for retraining.

### Other
`GET /v1/model` (auth): version, thresholds, created_at, test metrics.
`GET /healthz`, `GET /readyz` (no auth; readiness is 503 until the model is loaded).
`GET /metrics` (Prometheus; internal network only).

Status codes: 401 bad/missing key, 413 body too large, 415 wrong content type on `/raw`,
422 validation, 503 model not loaded.

## Wiring it into the mail flow

1. **Classify server-side, on receipt**, in the code path that stores an incoming message.
   Never call the filter from the browser (the key would leak and clients could skip it).
2. **Route by label**: `spam` into the Spam folder, `suspicious` into the Inbox with a banner,
   `ham` into the Inbox. Store `label`, `spam_score` and `model_version` with the message: you
   need them for feedback and for analysis after a model change.
3. **Fail open.** Use a short timeout (about 300 ms). On timeout, network error or 5xx, deliver
   to the Inbox and enqueue an async re-classification job (with retries and backoff); move
   the message later if the retry says `spam`. Never drop or delay mail because the filter is
   down. Don't retry 4xx (fix the request or key).
4. **Allowlist before the filter.** Skip classification (deliver to Inbox) when the sender is
   in the user's contacts, the user has previously replied to them, the user marked the
   sender "not spam", **or the user subscribed to the sender** (newsletter sign-up, account
   with the shop). This lives in your app; the service has no per-user state.
   This matters because the model treats unsolicited bulk marketing as **spam** (product decision).
   Newsletters the user signed up for are protected only by this allowlist, since the model can't
   tell opted-in marketing from unsolicited marketing by its text.
5. **Feedback buttons.** "Report spam" sends `user_label: "spam"`, "Not spam" sends
   `user_label: "ham"` (include `predicted_label`, `spam_score`, `model_version` you stored).
   "Not spam" should also move the message to the Inbox and add the sender to the allowlist
   app-side. Fire-and-forget with retries; it must not block the UI.
6. **Backfills / re-scans**: use `/v1/classify/batch` with chunks of up to 100 and modest
   concurrency; don't re-label mail the user has already moved manually.

## Client snippets

TypeScript (server-side Node 18+):
```ts
const BASE = process.env.SPAM_URL!, KEY = process.env.SPAM_API_KEY!;

export async function classify(m: {id: string; subject?: string; body: string}) {
  try {
    const r = await fetch(`${BASE}/v1/classify`, {
      method: "POST",
      headers: {"content-type": "application/json", "x-api-key": KEY},
      body: JSON.stringify({message_id: m.id, subject: m.subject, body: m.body}),
      signal: AbortSignal.timeout(300),
    });
    if (!r.ok) throw new Error(`spam filter ${r.status}`);
    return (await r.json()) as {label: "spam" | "suspicious" | "ham"; spam_score: number; model_version: string};
  } catch {
    return null; // fail open: deliver to inbox, queue a retry
  }
}

export const reportFeedback = (id: string, userLabel: "spam" | "ham") =>
  fetch(`${BASE}/v1/feedback`, {
    method: "POST",
    headers: {"content-type": "application/json", "x-api-key": KEY},
    body: JSON.stringify({message_id: id, user_label: userLabel}),
  });
```

Python (httpx):
```python
import httpx

client = httpx.Client(base_url=SPAM_URL, headers={"X-API-Key": SPAM_API_KEY}, timeout=0.3)

def classify(message_id: str, subject: str | None, body: str) -> dict | None:
    try:
        r = client.post("/v1/classify", json={"message_id": message_id, "subject": subject, "body": body})
        r.raise_for_status()
        return r.json()  # {"label": "spam" | "suspicious" | "ham", "spam_score": ...}
    except httpx.HTTPError:
        return None  # fail open: deliver to inbox, queue a retry

def classify_many(messages: list[dict]) -> list[dict]:
    r = client.post("/v1/classify/batch", json={"messages": messages[:100]}, timeout=10)
    r.raise_for_status()
    return r.json()["results"]
```

## Operational notes for your team
- Log `message_id`, `label`, `spam_score`, `model_version` on your side; never log bodies.
- Model updates change `model_version` (and possibly thresholds) without an API change; the
  JSON schema is stable under `/v1`.
- Expect the key to rotate: the service accepts several keys at once.

## Thresholds & tiers
The trained thresholds come from the model's `metadata.json`: `spam` is chosen for at most 0.1% false positives and `suspicious` for at most 1% on validation. Treat `label` as the source of truth; do not re-threshold `spam_score` in your app. Thresholds can change with a new model or an ops override, and the response's `thresholds` field is informational.

## Recommended rollout
The model was trained on public corpora from 2000–2008. In a pre-launch probe, a modern shipping
receipt scored 0.60 and "free for lunch at 1?" scored 0.39, so both came back `suspicious`
(threshold 0.34). Clear spam and phishing scored 0.99 or higher, and a normal work email scored 0.0001.
On email sources it never saw in training, the model catches about 85–92% of spam
(see `reports/evaluation.md`, leave-one-source-out), not the 97.9% seen on the in-distribution test set.

1. **Week 1–2, shadow mode:** call `/v1/classify` on every inbound message and store `label`,
   `spam_score` and `model_version`. Do not move mail or show banners yet. Ship the
   "Report spam" / "Not spam" buttons → `/v1/feedback`.
2. **Enable the `spam` tier** (move to the Spam folder). Its false-positive rate was 0.04% on test.
   Keep `suspicious` silent.
3. **Enable the `suspicious` banner** only after shadow data shows an acceptable banner rate on
   real mail, or after a retrain on your own mail and feedback. To trade recall for fewer banners,
   ops can raise `SPAMFILTER_SUSPICIOUS_THRESHOLD`; no code change is needed.
4. **Retrain on your own traffic** as soon as there is labelled volume. This is the biggest
   accuracy lever (see `MODEL_CARD.md`).
