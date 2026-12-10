# Modern golden-set evaluation: spam-20261209-050401e (split=holdout)

Thresholds: spam >= 0.8956, suspicious >= 0.3936. Short-message policy: {"max_tokens": 8, "require_no_url": true, "thresholds": {"spam": 0.99, "suspicious": 0.6}}.

## Overall (graymail excluded)

| group | n ham | n spam | ham -> spam tier | ham banner (susp+spam) | spam recall (spam tier) | spam recall (any flag) |
|---|---|---|---|---|---|---|
| all | 138 | 457 | 26/138 (18.8%) | 89/138 (64.5%) | 311/457 (68.1%) | 410/457 (89.7%) |

## By origin (graymail excluded)

| group | n ham | n spam | ham -> spam tier | ham banner (susp+spam) | spam recall (spam tier) | spam recall (any flag) |
|---|---|---|---|---|---|---|
| real | 30 | 385 | 5/30 (16.7%) | 20/30 (66.7%) | 254/385 (66.0%) | 343/385 (89.1%) |
| synthetic | 108 | 72 | 21/108 (19.4%) | 69/108 (63.9%) | 57/72 (79.2%) | 67/72 (93.1%) |

## Graymail (marketing_legit; excluded from headline and gate)

| group | n ham | n spam | ham -> spam tier | ham banner (susp+spam) | spam recall (spam tier) | spam recall (any flag) |
|---|---|---|---|---|---|---|
| graymail | 15 | 0 | 1/15 (6.7%) | 7/15 (46.7%) | - | - |

## By category

| group | n ham | n spam | ham -> spam tier | ham banner (susp+spam) | spam recall (spam tier) | spam recall (any flag) |
|---|---|---|---|---|---|---|
| account_security | 15 | 0 | 5/15 (33.3%) | 13/15 (86.7%) | - | - |
| advance_fee_lottery | 0 | 7 | - | - | 7/7 (100.0%) | 7/7 (100.0%) |
| bec_invoice | 0 | 10 | - | - | 4/10 (40.0%) | 7/10 (70.0%) |
| credential_phishing | 0 | 15 | - | - | 11/15 (73.3%) | 14/15 (93.3%) |
| extortion_techsupport | 0 | 7 | - | - | 4/7 (57.1%) | 7/7 (100.0%) |
| finance_travel | 15 | 0 | 5/15 (33.3%) | 13/15 (86.7%) | - | - |
| intern_phishing | 0 | 90 | - | - | 69/90 (76.7%) | 86/90 (95.6%) |
| intern_spam | 0 | 295 | - | - | 185/295 (62.7%) | 257/295 (87.1%) |
| intern_valid | 30 | 0 | 5/30 (16.7%) | 20/30 (66.7%) | - | - |
| job_task_scam | 0 | 7 | - | - | 7/7 (100.0%) | 7/7 (100.0%) |
| kyc_tax_loan_india | 0 | 7 | - | - | 5/7 (71.4%) | 6/7 (85.7%) |
| marketing_legit | 15 | 0 | 1/15 (6.7%) | 7/15 (46.7%) | - | - |
| notifications | 17 | 0 | 3/17 (17.6%) | 9/17 (52.9%) | - | - |
| other | 7 | 0 | 1/7 (14.3%) | 4/7 (57.1%) | - | - |
| personal | 20 | 0 | 1/20 (5.0%) | 10/20 (50.0%) | - | - |
| promo_junk | 0 | 7 | - | - | 7/7 (100.0%) | 7/7 (100.0%) |
| scam_investment_crypto | 0 | 7 | - | - | 7/7 (100.0%) | 7/7 (100.0%) |
| short_spam | 0 | 5 | - | - | 5/5 (100.0%) | 5/5 (100.0%) |
| transactional | 17 | 0 | 6/17 (35.3%) | 15/17 (88.2%) | - | - |
| work | 17 | 0 | 0/17 (0.0%) | 5/17 (29.4%) | - | - |

