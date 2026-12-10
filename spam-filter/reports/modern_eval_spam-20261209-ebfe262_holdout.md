# Modern golden-set evaluation: spam-20261209-ebfe262 (split=holdout)

Thresholds: spam >= 0.8935, suspicious >= 0.3416. Short-message policy: none.

## Overall (graymail excluded)

| group | n ham | n spam | ham -> spam tier | ham banner (susp+spam) | spam recall (spam tier) | spam recall (any flag) |
|---|---|---|---|---|---|---|
| all | 138 | 457 | 35/138 (25.4%) | 92/138 (66.7%) | 171/457 (37.4%) | 283/457 (61.9%) |

## By origin (graymail excluded)

| group | n ham | n spam | ham -> spam tier | ham banner (susp+spam) | spam recall (spam tier) | spam recall (any flag) |
|---|---|---|---|---|---|---|
| real | 30 | 385 | 10/30 (33.3%) | 20/30 (66.7%) | 111/385 (28.8%) | 216/385 (56.1%) |
| synthetic | 108 | 72 | 25/108 (23.1%) | 72/108 (66.7%) | 60/72 (83.3%) | 67/72 (93.1%) |

## Graymail (marketing_legit; excluded from headline and gate)

| group | n ham | n spam | ham -> spam tier | ham banner (susp+spam) | spam recall (spam tier) | spam recall (any flag) |
|---|---|---|---|---|---|---|
| graymail | 15 | 0 | 2/15 (13.3%) | 4/15 (26.7%) | - | - |

## By category

| group | n ham | n spam | ham -> spam tier | ham banner (susp+spam) | spam recall (spam tier) | spam recall (any flag) |
|---|---|---|---|---|---|---|
| account_security | 15 | 0 | 5/15 (33.3%) | 15/15 (100.0%) | - | - |
| advance_fee_lottery | 0 | 7 | - | - | 7/7 (100.0%) | 7/7 (100.0%) |
| bec_invoice | 0 | 10 | - | - | 4/10 (40.0%) | 7/10 (70.0%) |
| credential_phishing | 0 | 15 | - | - | 12/15 (80.0%) | 14/15 (93.3%) |
| extortion_techsupport | 0 | 7 | - | - | 6/7 (85.7%) | 7/7 (100.0%) |
| finance_travel | 15 | 0 | 5/15 (33.3%) | 14/15 (93.3%) | - | - |
| intern_phishing | 0 | 90 | - | - | 69/90 (76.7%) | 85/90 (94.4%) |
| intern_spam | 0 | 295 | - | - | 42/295 (14.2%) | 131/295 (44.4%) |
| intern_valid | 30 | 0 | 10/30 (33.3%) | 20/30 (66.7%) | - | - |
| job_task_scam | 0 | 7 | - | - | 7/7 (100.0%) | 7/7 (100.0%) |
| kyc_tax_loan_india | 0 | 7 | - | - | 5/7 (71.4%) | 6/7 (85.7%) |
| marketing_legit | 15 | 0 | 2/15 (13.3%) | 4/15 (26.7%) | - | - |
| notifications | 17 | 0 | 2/17 (11.8%) | 9/17 (52.9%) | - | - |
| other | 7 | 0 | 2/7 (28.6%) | 4/7 (57.1%) | - | - |
| personal | 20 | 0 | 5/20 (25.0%) | 11/20 (55.0%) | - | - |
| promo_junk | 0 | 7 | - | - | 7/7 (100.0%) | 7/7 (100.0%) |
| scam_investment_crypto | 0 | 7 | - | - | 7/7 (100.0%) | 7/7 (100.0%) |
| short_spam | 0 | 5 | - | - | 5/5 (100.0%) | 5/5 (100.0%) |
| transactional | 17 | 0 | 6/17 (35.3%) | 15/17 (88.2%) | - | - |
| work | 17 | 0 | 0/17 (0.0%) | 4/17 (23.5%) | - | - |

