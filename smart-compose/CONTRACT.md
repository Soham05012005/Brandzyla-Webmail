# Smart Compose — build contract

Gmail-style Smart Compose for Brandzyla Webmail. While the user writes the message body, grey "ghost" text
suggests how the sentence continues. **Tab** (or **→** at the end of the text) accepts it, **Esc** dismisses it,
and typing carries on as normal.

Two parts, built in parallel. This file is the shared agreement; only the orchestrator edits it.

| Part | Owner | Location |
|---|---|---|
| Suggestion service (model + API) | `compose-ml` worker | `smart-compose/**` (except this file) |
| Frontend (ghost text, proxy route, setting) | `compose-ui` worker | `src/**` files listed below, `.env.example` |

The repo root is `C:\Users\Jason Dsouza\Desktop\brandzyla new sites\Brandzyla-Webmail`, on branch `smart-compose`.
Do not commit, push or switch branches; the orchestrator does that. Do not touch `spam-filter/`.

---

## 1. HTTP API (the only coupling between the two parts)

Service base URL in local dev: `http://127.0.0.1:8790`. Every `/v1/*` route requires header `X-API-Key`.

### `POST /v1/suggest`

Request (JSON, ≤ 8 KB):

```json
{ "prefix": "Thanks for the update. Let me kn", "subject": "Q3 report", "max_words": 6 }
```

- `prefix` (string, required, ≤ 1000 chars; the server uses only its tail): the plain text of the body **before the
  caret**. The client sends at most the last 1000 characters.
- `subject` (string or null, optional, ≤ 200 chars): may be ignored by the model.
- `max_words` (int 1–10, default 6).

Response `200`:

```json
{ "suggestion": "ow if you have any questions.", "score": 0.71, "model_version": "compose-20261210-ab12cd3" }
```

- `suggestion` is the exact text to insert **after** `prefix` with nothing else added. It may continue a partial
  word ("ow if…"), start with a space ("… for" + " your help"), or be `null` when the model is not confident.
  Never an empty string; never only whitespace; never contains a newline.
- `score` is the model's confidence in `[0,1]`, or `null` when `suggestion` is null.

Errors use the spam-filter shape `{"error": {"code": "...", "message": "..."}}`: 400 invalid input, 401 bad or
missing key, 413 too large, 503 model not loaded. Also: `GET /healthz`, `GET /readyz`, `GET /v1/model`,
`GET /metrics` (Prometheus).

### Frontend proxy: `POST /api/compose/suggest` (Next.js route handler)

The browser never sees the service URL or API key. The route reads server-only env vars `COMPOSE_ASSIST_URL` and
`COMPOSE_ASSIST_API_KEY`, forwards `{prefix, subject, max_words}`, and returns the service response body.

- Not configured, service down, timeout (400 ms) or any service error → `200 {"suggestion": null}`. Smart Compose
  must fail silently; the compose window must never show an error because of it.
- Validates and trims input the same way (prefix tail ≤ 1000 chars, subject ≤ 200). No caching headers
  (`Cache-Control: no-store`).
- The backend team may later replace this route with their own API at the same path and shape.

## 2. Privacy rules (both parts — non-negotiable)

- Never log, store, cache to disk or send anywhere else the prefix, subject or suggestion. Logs and metrics carry
  counts, latencies and status codes only.
- The model must not leak training data. A suggestion may only be built from n-grams that occur in at least
  **25 distinct training emails** (configurable, never below 10), and it must never contain: digits, `@`, URLs or
  domain-like tokens, capitalised words that are not sentence-initial and not in a common-word list (to exclude
  names), or words on a profanity/slur blocklist checked into the repo.
- Suggestions are plain text; the frontend inserts them as text, never as HTML.

## 3. Suggestion service (`smart-compose/`)

- Python 3.13, own src-layout package `smartcompose`, own `pyproject.toml`, `.venv`, tests, `Dockerfile`
  (non-root, HEALTHCHECK), `README.md`, `MODEL_CARD.md`, `reports/`. Mirror `spam-filter/` conventions (FastAPI,
  `hmac.compare_digest` key check, production refuses to start without keys, size-limit middleware, JSON logs,
  lazy app). Copy small pieces from `spam-filter/` if useful; do not import from it.
- **Data:** `C:\Users\Jason Dsouza\Desktop\brandzyla new sites\spam_{train,validation,test}.csv` (columns include
  `text,label,source_dataset`). Use **ham only** (`label == 0`). Train on train, tune on validation, report once on
  test. These are leakage-cleaned splits from the spam project.
- **Model:** a word n-gram phrase model (e.g. up to 5-grams with backoff) that extends the prefix greedily or with a
  small beam while confidence stays above a threshold, stopping at sentence-ending punctuation or `max_words`.
  Lower-case matching; output casing follows the context (capitalise at sentence start). Partial-word completion
  only when the partial word has ≥ 2 characters. (Phase 2 below allows a small neural model under strict limits.)
- **Artifact:** `models/<version>/` with model data plus `metadata.json` (version, created_at, sha256 of every data
  file, thresholds, min_docs, metrics), and `models/LATEST`. Verify sha256 before loading. **Do not use pickle**
  (use JSON/NumPy/SQLite or similar that cannot execute code). Total artifact ≤ 50 MB so it can be committed.
- **Limits on this machine:** about 3 GB of RAM free; training peak must stay under 2.5 GB. Serving: p99 latency
  ≤ 30 ms for one request on one core, model RAM ≤ 500 MB.
- **Offline evaluation** (validation for tuning, test reported once): sample caret positions at word boundaries
  and mid-word in held-out ham emails; the true continuation is the following text. Report trigger rate (share of
  positions with a suggestion), precision (suggestion is an exact prefix of the true continuation), first-word
  accuracy, and average characters saved per suggestion shown. **Choose the confidence threshold on validation so
  precision ≥ 60%**, then maximise characters saved. Also run a leakage check: no suggestion on the test run may
  contain a blocked token type from §2.
- Tests (pytest) for: tokenisation/casing, filters (digits, emails, names, profanity), min-docs rule, threshold
  logic, API auth/validation/errors, sha check, "never logs content".

## 4. Frontend (`compose-ui`)

Next.js 16 / React 19 — **read the relevant guides in `node_modules/next/dist/docs/` before writing code** (see
`AGENTS.md`), especially route handlers.

Files you own or may edit:

- new `src/features/compose-assist/**` — provider interface (`suggest(request, signal) → Promise<string|null>`), the
  HTTP provider calling `/api/compose/suggest`, the `useSmartCompose` hook, ghost-text DOM helpers, unit tests if a
  test runner is cheap to add (otherwise keep logic in pure functions and say so).
- new `src/app/api/compose/suggest/route.ts` — the proxy in §1.
- `src/components/mail/ComposeWindow.tsx` — wire it into the body editor (`.compose-editor`, a `contentEditable`).
- `src/features/preferences/model.ts` + `src/features/preferences/SettingsScreen.tsx` — a **Smart Compose** on/off
  setting (`smartCompose: boolean`, default `true`).
- CSS for the ghost text in the existing stylesheets (respect light/dark themes; muted colour).
- `.env.example` with the two env vars (no real values).

Behaviour:

- Request a suggestion ~120 ms after the user stops typing, only when the selection is collapsed at the **end of
  the current line/text node**, not during IME composition, online, the setting is on, and the prefix has at least
  one word. Abort the in-flight request on every keystroke; ignore stale responses.
- Show the ghost inline after the caret, visibly distinct, `aria-hidden`, not selectable, and **never part of the
  draft**: autosave, send and `innerText` reads must not include it (remove it before any read of the editor's
  content, and add a guard). This is the most important correctness rule.
- **Tab** accepts (insert as plain text, caret moves to the end, an undo step if practical) and must not move focus;
  when no ghost is shown, Tab keeps its current focus-trap behaviour. **→** at the end accepts. **Esc** dismisses the
  ghost and must **not** close the compose window (the dialog currently closes on Esc; stop propagation only when a
  ghost was dismissed). Typing a character that matches the ghost's next character consumes it instead of
  refetching. Clicking elsewhere, blur, paste, formatting commands or moving the caret removes the ghost.
- Touch devices: tapping the ghost accepts it.
- Accessibility: the editor gets an `aria-describedby` hint ("Suggestions appear as you type. Press Tab to
  accept.") only while a suggestion is visible; no live-region announcements on every keystroke.
- Must pass `npm run lint` and `npm run build`. Works with the service off (feature silently does nothing).

## 5. Done means

- `compose-ml`: tests pass; a trained artifact under `smart-compose/models/` with `LATEST`; evaluation report; the
  service runs on port 8790 with `SMARTCOMPOSE_ENV=development` and answers the example above sensibly.
- `compose-ui`: lint and build pass; with the service running and `.env.local` set, ghost text appears in the
  compose window, Tab/→/Esc behave as above, and drafts never contain ghost text.
- Each worker sends a final report under 400 words: what was built, measured numbers, anything not done.

---

## 6. Phase 2: improve suggestion quality (2026-12-10)

Baseline is `compose-20261210-1edbada` (v1). On test: trigger 25.8%, precision 62.5%, 0.88 chars saved per caret
position; after a space only 5.5% trigger; right after a finished word 40% precision.

**Primary metric:** characters saved per caret position (this is what the user feels), at precision ≥ 60%
overall **and** ≥ 60% in every position type (after space, mid-word, after finished word).

**Targets (on validation, then test run once for the final model):**
- chars saved per position ≥ 1.3 (about +50%);
- after-space trigger rate ≥ 12%;
- after-finished-word precision ≥ 60% (or never trigger there);
- no regression on the privacy leakage check (0 violations), latency p99 ≤ 30 ms, artifact ≤ 50 MB, training peak
  ≤ 2.5 GB RAM, serving must not need PyTorch/TensorFlow (NumPy or ONNX Runtime only).

**Add a modern-style evaluation:** also report all metrics on the 250 synthetic modern legitimate emails in
`spam-filter/eval/modern/ham.jsonl` (read-only; never train on it). Old corpora are 2000s corporate mail, so this
shows how well suggestions carry to today's email. It is reported, not gated.

**Allowed levers** (try the cheap ones first; keep what helps on validation):
1. Smoothing and scoring: Kneser-Ney / interpolated estimates, scoring a whole candidate phrase (beam) instead of
   greedy per-word confidence, length-aware acceptance.
2. Position-specific logic: after a finished word, decide between "word continues" and "space + next words" from
   data, instead of trying to extend the word.
3. Context: sentence position (greeting, opening line, closing), so "Hi John,\n\nI hope you" and sign-offs work.
4. Privacy-safe coverage: the 25-document rule may be relaxed to a floor of **10** only for n-grams made entirely
   of the most common words (e.g. the top 3,000 by document frequency, excluding names). Everything else keeps 25.
5. Better text cleaning (quoted replies, signatures, list footers, legal disclaimers) so phrases reflect real
   writing.
6. Optional, only if 1–5 fall short: a small neural next-word model (e.g. a tiny GRU/LSTM or transformer) as a
   **reranker or proposer**, exported to NumPy weights or ONNX. Every phrase it outputs must still pass the n-gram
   document-count rule and all §2 filters, so it cannot leak text the n-gram table would reject. Adopt it only if it
   beats the best n-gram version by ≥ 15% on chars saved per position at equal precision.

The new artifact gets a new version; keep v1 in `models/` and switch `LATEST` only if the targets (or most of them,
with clear reasons) are met. The API in §1 does not change.

---

## 7. Phase 3: synthetic modern training emails (owner decision, 2026-12-10)

Speed is the priority, so the n-gram model stays; the data is fixed instead. About 1,000 modern legitimate emails (first batch; up to 3,000 if it helps) are
written by eight writer agents and added to training. No real people's data is involved.

### Files and format

`smart-compose/data/synthetic/<slice>-NN.jsonl`, 25 emails per file, UTF-8, one JSON object per line:

```json
{"id": "work-001", "slice": "work", "subject": "Moving our sync to Thursday",
 "body": "Hi Priya,\n\nCould we push tomorrow's sync to Thursday at 11? ...\n\nThanks,\nArjun",
 "register": "neutral", "length": "medium", "variant": "global", "kind": "new"}
```

- `register`: `formal` | `neutral` | `casual`. Mix per slice about 30 / 45 / 25.
- `length`: `short` (1–3 sentences, may skip greeting) | `medium` (4–8 sentences) | `long` (9–18 sentences).
  Mix about 30 / 50 / 20.
- `variant`: `global` (plain international English) | `indian` (Indian English business usage such as "Kindly",
  "PFA", "do the needful", "revert", "Regards" — natural, not a caricature). Mix about 75 / 25.
- `kind`: `new` | `reply` (a reply with **no quoted text**, subject starting "Re:") | `forward_note` (a short note
  above a forward, without the forwarded content). Mix about 60 / 30 / 10.
- `body` is plain text with `\n` line breaks: greeting (unless short/casual), body, sign-off and a first name only.

### Writing rules (all writers)

- Every email is a different situation. No templates, no filler sentences, no repeating a sentence across emails,
  no padding to reach a count. Vary openings ("Hi", "Hello", "Hey", "Dear", "Good morning", none) and sign-offs
  ("Thanks", "Best", "Regards", "Cheers", "Warm regards", "Thank you", none).
- Natural modern email: contractions, today's tools (Zoom/Teams/Slack/Google Docs/UPI/WhatsApp mentions are fine),
  realistic lengths. Some small imperfections are fine; no spam, marketing blasts or phishing.
- Fictional people and companies only; vary names across cultures. Never use real people, real companies' private
  details, real addresses, real phone numbers or real email addresses (use none, or `example.com`).
- **Do not read** `spam-filter/eval/modern/` or any existing synthetic file of another slice: the modern evaluation
  set must stay independent of training data.
- Validate every file parses (one JSON object per line, all fields present) before moving on.

### Slices (one writer each, 125 emails each in the first batch, ids `<slice>-001` … `<slice>-125`, files `-01` … `-05`)

| slice | situations |
|---|---|
| `work` | meetings, scheduling, status updates, handoffs, deadlines, approvals, team announcements by a person |
| `clients` | proposals, quotes, follow-ups, contracts, onboarding, invoices and payment reminders between businesses |
| `support` | customers asking for help, complaints, refunds, delivery issues; and agents' human replies |
| `hr` | job applications, interview scheduling, offers, leave requests, onboarding, references, resignations |
| `personal` | friends and family: plans, invitations, thanks, congratulations, condolences, catching up, favours |
| `education` | students and teachers/professors, parents and schools, group projects, admissions, admin offices |
| `life_admin` | landlords and tenants, doctors' appointments, contractors, insurance/bank queries written by individuals, clubs, volunteering, events |
| `tech` | bug reports, code review notes, feature requests, product feedback, freelancers, investor updates, release notes written by a person |

### Training and evaluation rules (compose-ml)

- Split synthetic emails **by email** 80 / 10 / 10 into train / validation / test, stratified by slice (seed 42).
- Synthetic text contains no real people, so its n-grams need only **3 distinct synthetic emails from at least 2
  slices**. Names, digits, emails, URLs and profanity stay filtered exactly as in §2. Real-corpus n-grams keep §2 /
  §6 rules.
- Tune thresholds on old validation + synthetic validation combined (≥ 60% precision overall and per position type).
  Report test (old and synthetic) once, and the 250-email modern set (`spam-filter/eval/modern/ham.jsonl`), which is
  the main outcome measure because no writer has seen it.
- Speed limits stay: p99 ≤ 30 ms, artifact ≤ 50 MB.

---

## 8. Phase 3b: rewrite the synthetic emails with real-world phrasing (owner decision, 2026-12-10)

The first batch (now in `data/synthetic_varied/`, kept but not used for training) avoided repetition, so it
lacked the stock phrases autocomplete learns from: "I hope you're doing well" appeared in 0 of 1,000 emails,
"Looking forward to" in 7. Real email is formulaic, and that is what users want completed. The new batch goes in
`data/synthetic/` with the same format, slices, ids, file names and mixes as §7, which still apply **except** these
writing rules, which replace the §7 "Writing rules":

- **Write the way people actually write**, including the stock phrases they reuse every day. Most medium and long
  emails should contain at least two common formulas, chosen naturally for the situation, for example:
  - openings: "I hope you're doing well", "Hope you're well", "I hope this email finds you well", "Thanks for
    getting back to me", "Thank you for your email", "Following up on", "Just checking in on", "As discussed",
    "I wanted to", "I'm writing to", "Hope you had a great weekend";
  - middles: "Please find attached", "Please let me know if you have any questions", "Let me know if you need
    anything else", "Could you please", "Would you be able to", "I would appreciate it if", "Just a quick
    reminder", "Sorry for the delay", "I'll get back to you", "at your earliest convenience", "Does that work for
    you?", "Let me know what works for you";
  - closings: "Looking forward to hearing from you", "Looking forward to it", "Thanks in advance", "Thanks again",
    "Have a great day", "Have a good weekend", "Talk soon", "Let me know your thoughts";
  - Indian English (in `indian` emails): "Kindly", "PFA", "Please do the needful", "Kindly revert", "at the
    earliest", "Thanks and regards", "Request you to", "Hope you are doing well".
- Use the formulas with their usual wording and their usual natural variations ("let me know if you have any
  questions / concerns / need anything"). Don't force all of them into one email, and don't let one email be only
  formulas: each email still has a concrete situation with its own details.
- Repeating these common phrases across emails is expected and good. What must not repeat is the situation-specific
  content: never copy a whole email, a whole paragraph, or a sentence that carries specific details.
- Openings and sign-offs: use the common ones most of the time ("Hi", "Hello", "Dear", "Hey"; "Thanks", "Best",
  "Best regards", "Regards", "Thanks and regards", "Cheers"), in proportions close to real mail.
- Unchanged from §7: fictional people only, no real addresses/phones/emails, no spam or marketing blasts, do not
  read `spam-filter/eval/modern/` or other slices' files, validate every file.
