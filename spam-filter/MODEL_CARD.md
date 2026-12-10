# Model card: spam filter (`spam-20261209-ebfe262`, v1; live model is v2 `spam-20261209-050401e`, see Phase 2 update)

## Intended use
Score inbound email for a mail web app. `P(spam)` from the model is mapped to three outcomes:
`>= thresholds.spam` -> spam folder, `>= thresholds.suspicious` -> inbox with a warning banner, else ham.
Thresholds are chosen on validation for a maximum false-positive rate (legit mail flagged):
spam tier <= 0.1% FPR, suspicious tier <= 1% FPR. Not intended as the only defence: no sender
reputation, SPF/DKIM, attachment or link-reputation checks.

## Model
`Pipeline(FeatureUnion[word TF-IDF 1-2 grams (200k), char_wb TF-IDF 3-5 grams (<=250k)] -> LogisticRegression(liblinear, C=10, balanced))`,
float32 features, 8.3 MB compressed. Plain sklearn objects only. Input is the output of
`spamfilter.preprocess.build_model_input` (HTML stripping, lowercase, URL/e-mail/number tokens, 20k-char cap).
Character n-grams add robustness to obfuscation (e.g. `v1agra`). Selected over a word-only intern-style
baseline and a char+word SGD model by recall at FPR <= 0.1% on clean validation.

## Data
Combined public corpora (CEAS_08, Enron, SpamAssassin, Ling, Nazario, Nigerian_Fraud, phishing_email),
~115k train / 24.6k validation / 24.7k test rows, 52% spam. Mostly 2000-2008 era mail.
Near-duplicate leakage was found across splits: about 10.5% of validation and 10.8% of test rows
matched a train row after normalization (same email in different corpus formats or repeated templates).
These rows were removed from validation/test (validation 24,625 -> 22,051; test 24,703 -> 21,817).
All thresholds and quoted metrics use the cleaned sets. Full detail: `reports/evaluation.md`.

## Metrics (clean test, 21,817 rows, thresholds from clean validation)
| tier | threshold | FPR | spam recall | FP | FN |
|---|---|---|---|---|---|
| spam | 0.8935 | 0.037% | 97.87% | 4 | 235 |
| suspicious | 0.3416 | 0.807% | 99.83% | 87 | 19 |

ROC-AUC 0.99985, PR-AUC 0.99986. Same-test comparison with the intern recipe (word TF-IDF + LR, retrained on
normalized text): at the spam tier it catches 91.9% of spam at 0.10% FPR versus 97.9% at 0.04% for this model.

**Leave-one-source-out** (train without a source, test on it; threshold chosen on the other sources at the spam cap):
held-out spam recall at the spam threshold is 85-92% and ROC-AUC 0.998-0.9997, but FPR at the transferred threshold is
0.0-0.31% (CEAS_08 0.31%, Ling 0.27%, i.e. above the 0.1% target). Expect real-world recall below the in-distribution
97.9% and FPR possibly 2-3x the target on mail unlike the training corpora. The suspicious tier's FPR on unseen sources
ranged from 0.9% to 3.6%.

## Known limitations
- English-centric; no multilingual training data.
- Old corpora (2000-2008): modern spam (image-only, link-shortener, AI-written text, BEC) is under-represented.
- Body text only: no headers, sender, authentication results, attachments or images.
- Source confounding: Nazario and Nigerian_Fraud are 100% spam and corpora differ in era and style, so some
  signal is "which corpus is this". Preprocessing removes format artifacts, not style/era.
- Adversarial drift: spammers adapt; performance decays without retraining.
- Tail risk: 4 of ~10.8k legitimate test emails still crossed the spam threshold; users need a way to recover them.
- Metrics on the dedup-cleaned set are still from the same corpora; they are not a production estimate.

## Retraining guidance
- Retrain at least monthly, or when 2-5k new labelled feedback rows accumulate, or when the service's
  spam-rate/flag-rate or reported false-positive rate drifts.
- Use the service's feedback JSONL (user "not spam" / "report spam" labels; message_id + label) joined to
  stored normalized text, add to train, keep validation/test clean, rerun the leakage audit.
- Command: `python -m spamfilter.train --data-dir <dir> --out-dir models` (about 35 min on a 16-core laptop including
  leave-one-source-out; `--skip-loso` saves most of that; `--quick` for smoke tests only).
- If `PREPROCESS_VERSION` changes, retrain: the service refuses mismatched artifacts.
- Prefer recent real traffic for the validation split so thresholds reflect production.

## Threshold tuning
Lowering the allowed FPR (e.g. `--spam-max-fpr 0.0005`) raises the spam threshold and reduces recall; the suspicious
tier then absorbs borderline mail. Raise the suspicious cap to flag more at the cost of more banners on legit mail.
Thresholds are tuned on ~11k validation legit mails, so a 0.1% cap means about 11 allowed FPs: it is a noisy estimate.
The service may override thresholds by env var; re-measure FPR on fresh labelled traffic before doing so.

## Phase 2 update (modern data)
**Owner decision (2026-12-10): `spam-20261209-050401e` (v2) is LATEST for the shadow-mode period, despite failing the
gate, because it is clearly better on real modern mail. v1 is kept for rollback (set `models/LATEST` back to
`spam-20261209-ebfe262`). v2 must not move mail without user action until it is retrained with modern legitimate mail
and the LOSO check is rerun to completion.**

On modern emails the v1 model (`spam-20261209-ebfe262`) performs far worse than on the old corpora:
on the synthetic modern set 28/112 legitimate dev emails land in the spam tier (25%), on real dev 9/31 (29%),
and real "intern" spam is caught at the spam tier only 28% of the time. A candidate retrained with 552 real modern rows
(`spam-20261209-050401e`, promoted by owner decision above) raises real spam recall at the spam tier to 66% and halves real ham
false positives (10/30 -> 5/30 on holdout), but fails the promotion gate (synthetic spam recall -3.9 pts, LOSO FPR worse).
It includes a short-message policy (<= 8 tokens, no url: spam >= 0.99, suspicious >= 0.60). The modern ham categories
(account_security, transactional, finance_travel) stay heavily flagged by both models: the training data has almost no
modern legitimate mail (41 ham rows). Most valuable next step: collect real modern legitimate mail (tens of thousands) and
retrain. Opted-in marketing is treated as spam-like by the model; protect it app-side. Details: `reports/evaluation.md`
(Phase 2) and `reports/modern_eval_*.md`.
