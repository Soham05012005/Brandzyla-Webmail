# Spam filter evaluation: spam-20261209-050401e

Generated 2026-12-09T12:14:50+00:00. Preprocess version 1. Mode: full.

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
| word_char_lr **(selected)** | 514 | 0.99979 | 0.99978 | 97.600% | 99.793% |

## 3. Thresholds (selected on clean validation)

spam >= 0.895625 (max FPR 0.001), suspicious >= 0.393600 (max FPR 0.01).

## 4. Final evaluation on clean test

21817 rows. ROC-AUC 0.99985, PR-AUC 0.99985.

| tier | threshold | FP | FN | TP | TN | FPR | recall | precision |
|---|---|---|---|---|---|---|---|---|
| spam | 0.895625 | 6 | 239 | 10798 | 10774 | 0.056% | 97.835% | 99.944% |
| suspicious | 0.393600 | 80 | 19 | 11018 | 10700 | 0.742% | 99.828% | 99.279% |

Validation at the same thresholds (optimistic: thresholds were tuned here):

| tier | FPR | recall |
|---|---|---|
| spam | 0.092% | 97.600% |
| suspicious | 0.906% | 99.793% |

For reference, the same model on the UNcleaned test set (leaked rows kept) looks better than it is: spam tier FPR 0.050%, recall 98.081%; suspicious tier FPR 0.699%, recall 99.844%.

## 5. Intern baseline vs new model (same clean test set)

Intern config (word 1-2gram TF-IDF, 200k feats, LogisticRegression liblinear balanced) retrained on normalized text; its thresholds are chosen on clean validation at the same FPR policy. Also shown: the intern's original recipe of a single 0.5% FPR threshold.

(For orientation, the intern's own notebook reported FPR 0.4965% / recall 98.42% on the uncleaned test set using raw text; that figure was not re-run here.)

| model / operating point | test FPR | test recall | FP | FN |
|---|---|---|---|---|

## 6. Per-source breakdown (clean test)

| source | ham | spam | ROC-AUC | spam-tier FPR | spam-tier recall | suspicious-tier FPR | suspicious-tier recall |
|---|---|---|---|---|---|---|---|
| CEAS_08.csv | 2262 | 2081 | 0.99997 | 0.088% | 98.991% | 0.884% | 100.000% |
| Enron.csv | 2209 | 1858 | 0.99989 | 0.000% | 96.717% | 0.905% | 99.677% |
| Ling.csv | 363 | 63 | 0.99838 | 0.275% | 92.063% | 0.551% | 100.000% |
| Nazario.csv | 0 | 205 | n/a | n/a | 91.707% | n/a | 98.537% |
| Nigerian_Fraud.csv | 0 | 451 | n/a | n/a | 99.113% | n/a | 99.778% |
| SpamAssasin.csv | 640 | 179 | 0.99990 | 0.000% | 94.413% | 1.250% | 100.000% |
| phishing_email.csv | 5306 | 6200 | 0.99991 | 0.057% | 98.048% | 0.565% | 99.855% |

## 8. Latency and size

Single-message predict_proba (normalized text, 50 calls, 1 thread): p50 3.27 ms, p99 22.11 ms, mean 4.30 ms. Artifact model.joblib: 8.2 MB.

