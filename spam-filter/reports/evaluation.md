# Spam filter evaluation: spam-20261209-ebfe262

Generated 2026-12-09T09:40:28+00:00. Preprocess version 1. Mode: full.

## 1. Leakage audit (after normalization)

Fingerprints: exact normalized text; sorted unique content-token set; first 30 content tokens (url/email/number placeholders removed). A validation row is leaked if any fingerprint matches train; a test row if it matches train or validation.

| pair | rows | exact | token-set | head-30 | any | any % | label conflicts (exact) |
|---|---|---|---|---|---|---|---|
| validation_in_train | 24625 | 1434 | 1544 | 1957 | 2574 | 10.45% | 0 |
| test_in_train | 24703 | 1478 | 1581 | 2013 | 2671 | 10.81% | 0 |
| test_in_validation | 24703 | 1089 | 1151 | 1199 | 1598 | 6.47% | 0 |

Leaked rows per source (validation):

| source | rows | leaked | % |
|---|---|---|---|
| CEAS_08.csv | 5821 | 1344 | 23.09% |
| Enron.csv | 4480 | 409 | 9.13% |
| Ling.csv | 443 | 5 | 1.13% |
| Nazario.csv | 214 | 15 | 7.01% |
| Nigerian_Fraud.csv | 502 | 36 | 7.17% |
| SpamAssasin.csv | 874 | 76 | 8.70% |
| phishing_email.csv | 12291 | 689 | 5.61% |

Leaked rows per source (test):

| source | rows | leaked | % |
|---|---|---|---|
| CEAS_08.csv | 5799 | 1456 | 25.11% |
| Enron.csv | 4561 | 494 | 10.83% |
| Ling.csv | 436 | 10 | 2.29% |
| Nazario.csv | 218 | 13 | 5.96% |
| Nigerian_Fraud.csv | 517 | 66 | 12.77% |
| SpamAssasin.csv | 904 | 85 | 9.40% |
| phishing_email.csv | 12268 | 762 | 6.21% |

Rows before -> after dedup: train 115137 -> 115137, validation 24625 -> 22051, test 24703 -> 21817.

All threshold selection and final metrics below use the CLEAN (deduplicated) sets.

## 2. Candidate models (clean validation)

| model | fit s | ROC-AUC | PR-AUC | recall @ FPR<=0.1% | recall @ FPR<=1% |
|---|---|---|---|---|---|
| intern_baseline_word_lr | 51 | 0.99922 | 0.99926 | 91.064% | 98.813% |
| word_char_lr **(selected)** | 276 | 0.99978 | 0.99977 | 97.618% | 99.838% |
| word_char_sgd | 195 | 0.99974 | 0.99973 | 97.213% | 99.757% |

## 3. Thresholds (selected on clean validation)

spam >= 0.893535 (max FPR 0.001), suspicious >= 0.341597 (max FPR 0.01).

## 4. Final evaluation on clean test

21817 rows. ROC-AUC 0.99985, PR-AUC 0.99986.

| tier | threshold | FP | FN | TP | TN | FPR | recall | precision |
|---|---|---|---|---|---|---|---|---|
| spam | 0.893535 | 4 | 235 | 10802 | 10776 | 0.037% | 97.871% | 99.963% |
| suspicious | 0.341597 | 87 | 19 | 11018 | 10693 | 0.807% | 99.828% | 99.217% |

Validation at the same thresholds (optimistic: thresholds were tuned here):

| tier | FPR | recall |
|---|---|---|
| spam | 0.092% | 97.618% |
| suspicious | 0.979% | 99.838% |

For reference, the same model on the UNcleaned test set (leaked rows kept) looks better than it is: spam tier FPR 0.042%, recall 98.081%; suspicious tier FPR 0.757%, recall 99.844%.

## 5. Intern baseline vs new model (same clean test set)

Intern config (word 1-2gram TF-IDF, 200k feats, LogisticRegression liblinear balanced) retrained on normalized text; its thresholds are chosen on clean validation at the same FPR policy. Also shown: the intern's original recipe of a single 0.5% FPR threshold.

(For orientation, the intern's own notebook reported FPR 0.4965% / recall 98.42% on the uncleaned test set using raw text; that figure was not re-run here.)

| model / operating point | test FPR | test recall | FP | FN |
|---|---|---|---|---|
| intern recipe (normalized text), 0.5% FPR threshold | 0.529% | 97.844% | 57 | 238 |
| intern recipe, spam tier (0.1% FPR) | 0.102% | 91.882% | 11 | 896 |
| intern recipe, suspicious tier (1% FPR) | 1.002% | 98.858% | 108 | 126 |
| word_char_lr, 0.5% FPR threshold | 0.353% | 99.574% | 38 | 47 |
| word_char_lr, spam tier (0.1% FPR) | 0.037% | 97.871% | 4 | 235 |
| word_char_lr, suspicious tier (1% FPR) | 0.807% | 99.828% | 87 | 19 |

## 6. Per-source breakdown (clean test)

| source | ham | spam | ROC-AUC | spam-tier FPR | spam-tier recall | suspicious-tier FPR | suspicious-tier recall |
|---|---|---|---|---|---|---|---|
| CEAS_08.csv | 2262 | 2081 | 0.99997 | 0.088% | 99.135% | 0.928% | 100.000% |
| Enron.csv | 2209 | 1858 | 0.99987 | 0.000% | 96.448% | 0.905% | 99.623% |
| Ling.csv | 363 | 63 | 0.99843 | 0.275% | 93.651% | 0.826% | 100.000% |
| Nazario.csv | 0 | 205 | n/a | n/a | 91.707% | n/a | 98.537% |
| Nigerian_Fraud.csv | 0 | 451 | n/a | n/a | 99.113% | n/a | 99.778% |
| SpamAssasin.csv | 640 | 179 | 0.99990 | 0.000% | 94.413% | 0.938% | 100.000% |
| phishing_email.csv | 5306 | 6200 | 0.99991 | 0.019% | 98.129% | 0.697% | 99.871% |

## 7. Leave-one-source-out generalization

Train on all other sources (train split), choose the spam threshold on validation of the other sources at the spam FPR cap, then evaluate on the held-out source's validation+test rows after removing near-duplicates of the reduced training set (phishing_email.csv re-contains other corpora, so this removal matters). Single-class sources have no ROC-AUC/FPR.

| held-out | rows (ham/spam) | ROC-AUC | recall @ spam thr | FPR @ spam thr | recall @ susp thr | FPR @ susp thr | dropped as dupes |
|---|---|---|---|---|---|---|---|
| CEAS_08.csv | 5200/6420 | 0.99835 | 90.125% | 0.308% | 99.688% | 2.654% | 0 |
| Enron.csv | 4787/4047 | 0.99952 | 92.439% | 0.104% | 99.432% | 1.024% | 207 |
| SpamAssasin.csv | 1283/397 | 0.99781 | 89.421% | 0.000% | 98.741% | 3.585% | 98 |
| Ling.csv | 740/137 | 0.99870 | 85.401% | 0.270% | 99.270% | 0.946% | 2 |
| phishing_email.csv | 11611/12833 | 0.99972 | 91.218% | 0.034% | 99.813% | 1.507% | 115 |

## 8. Latency and size

Single-message predict_proba (normalized text, 500 calls, 1 thread): p50 3.31 ms, p99 16.91 ms, mean 4.35 ms. Artifact model.joblib: 8.3 MB.


## Phase 2: modern-data robustness (v1 `spam-20261209-ebfe262` vs candidate v2 `spam-20261209-050401e`)

v2 = same word+char LogisticRegression, plus 552 real modern training rows (`data/extra/intern_train.jsonl`,
source "intern": 511 spam, 41 ham), unweighted, pooled cutoffs, short-message policy
`{max_tokens 8, no urltoken, spam 0.99, suspicious 0.60}`. **v2 did not pass the gate; models/LATEST stays on v1.**
Counts are shown as k/n; real dev/holdout have only ~30 ham, so 1 email is about 3 points. marketing_legit is graymail
(excluded from headline rows and the gate; owner decision: unsolicited bulk marketing = spam).

### Experiments (approximate LOSO on cached full-train features; modern pooled, validation-based thresholds)
| config | clean-test spam FPR / recall | modern-dev ham->spam | LOSO worst FPR / mean recall |
|---|---|---|---|
| none + pooled (v1 recipe) | 0.04% / 97.9% | 25.9% | 0.29% / 89.7% |
| none + worst-source cutoff | 0.02% / 97.2% | 25.2% | 0.21% / 87.3% |
| source weights + pooled | 0.06% / 96.0% | 28.0% | 0.50% / 83.3% |
| source weights + worst-source | 0.02% / 91.6% | 17.5% | 0.31% / 74.3% |
| (source,label) weights + pooled | 0.06% / 96.4% | 28.0% | 0.62% / 84.2% |
| (source,label) weights + worst-source | 0.02% / 93.0% | 18.2% | 0.33% / 75.5% |
Worst-source cutoff = lowest threshold with pooled FP <= floor(cap*n_ham) AND per-source FP <= floor(cap*n) for
sources with >= 1000 ham, <= ceil(cap*n) for smaller ones (0.1% is not measurable on ~400 ham), threshold midway to the
next score. It trims worst-source FPR but costs 2-3 pts of in-distribution and LOSO recall; sample weights made LOSO
worse. Neither is adopted. With extra data (full retrains, no LOSO): unweighted = best trade-off; (source,label)
weighting lowered synthetic ham FPs (22/112) but cut synthetic spam recall to 73% and clean-test recall to 94.9%.

### Modern dev (decisions), v1 -> v2
| set | ham -> spam tier | ham banner | spam recall spam tier | spam recall any flag |
|---|---|---|---|---|
| synthetic dev (ex-graymail) | 28/112 -> 25/112 | 65/112 -> 64/112 | 63/78 (80.8%) -> 60/78 (76.9%) | 73/78 -> 72/78 |
| real dev | 9/31 -> 4/31 | 23/31 -> 21/31 | 106/383 (27.7%) -> 247/383 (64.5%) | 217/383 -> 334/383 |

### Modern holdout (run once), v1 -> v2
| set | ham -> spam tier | ham banner | spam recall spam tier | spam recall any flag |
|---|---|---|---|---|
| synthetic holdout (ex-graymail) | 25/108 -> 21/108 | 72/108 -> 69/108 | 60/72 (83.3%) -> 57/72 (79.2%) | 67/72 -> 67/72 |
| real holdout | 10/30 -> 5/30 | 20/30 -> 20/30 | 111/385 (28.8%) -> 254/385 (66.0%) | 216/385 -> 343/385 |
Per category (holdout): intern_spam spam-tier recall 14.2% -> 62.7%; transactional ham->spam 6/17 -> 6/17;
account_security 5/15 -> 5/15; finance_travel 5/15 -> 5/15 (unchanged: modern ham categories without training analogues stay flagged).

### Short-message policy trade-off (pool = validation short rows + modern dev, graymail excluded; v2 scores)
| max_tokens | short ham (val+dev) | short spam | susp/spam thr | ham banner | ham->spam tier | spam any-flag | spam spam-tier |
|---|---|---|---|---|---|---|---|
| 4 | 16 | 8 | 0.80/0.99 | 43.8% -> 12.5% | 6.2% -> 0% | 87.5% -> 87.5% | 75% -> 25% |
| 6 | 37 | 26 | 0.70/0.99 | 43.2% -> 21.6% | 13.5% -> 2.7% | 92.3% -> 92.3% | 76.9% -> 50% |
| 8 (chosen) | 61 | 66 | 0.60/0.99 | 34.4% -> 19.7% | 13.1% -> 4.9% | 97.0% -> 97.0% | 80.3% -> 51.5% |
Short ham is scarce (13-61 messages), so no FPR cap was estimated; rule: spam >= 0.99, suspicious raised as far as keeps
pooled short-spam any-flag recall within 3 pts. Cost: short spam moves from the spam folder to the banner tier.

### Gate (dev/validation only)
(i) clean-test spam-tier FPR <= 0.1%: PASS (0.056%, 6 FP).
(ii) modern-dev ham spam-tier and banner lower than v1: PASS on real (9->4, 23->21 of 31), marginal on synthetic (28->25, 65->64 of 112; within noise for banner).
(iii) spam recall (spam tier) within 3 pts: real PASS (+37 pts); synthetic FAIL (-3.9 pts, 3 emails of 78).
(iv) LOSO: FAIL. Three folds completed for the v2 config before a memory failure (CEAS 0.46% FPR vs v1 0.31%; Enron 0.15% vs 0.10%; SpamAssassin 0.08% vs 0.00%; recall +0.7/+1.2/+1.8 pts). Ling and phishing_email folds not completed.
Verdict: v2 not promoted. It is a clear gain on real modern spam and does not hurt synthetic ham, but it fails (iii) synthetic and (iv).

### Promotion decision (owner, 2026-12-10)
v2 (`spam-20261209-050401e`) was made LATEST for the shadow-mode period, overriding the failed gate (synthetic spam-tier recall -3.9 pts = 3/78 emails; LOSO incomplete, 3/5 folds, FPR worse in those). Reason: real modern mail improved substantially (holdout ham to spam 10/30 -> 5/30; real spam recall 28.8% -> 66.0%). v1 (`spam-20261209-ebfe262`) is kept for rollback. Before v2 or a successor may move mail automatically: retrain with modern legitimate mail and complete the LOSO run.
