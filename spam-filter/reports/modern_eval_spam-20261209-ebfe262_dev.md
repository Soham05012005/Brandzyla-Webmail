# Modern golden-set evaluation: spam-20261209-ebfe262 (split=dev)

Thresholds: spam >= 0.8935, suspicious >= 0.3416. Short-message policy: none.

## Overall (graymail excluded)

| group | n ham | n spam | ham -> spam tier | ham banner (susp+spam) | spam recall (spam tier) | spam recall (any flag) |
|---|---|---|---|---|---|---|
| all | 143 | 461 | 37/143 (25.9%) | 88/143 (61.5%) | 169/461 (36.7%) | 290/461 (62.9%) |

## By origin (graymail excluded)

| group | n ham | n spam | ham -> spam tier | ham banner (susp+spam) | spam recall (spam tier) | spam recall (any flag) |
|---|---|---|---|---|---|---|
| real | 31 | 383 | 9/31 (29.0%) | 23/31 (74.2%) | 106/383 (27.7%) | 217/383 (56.7%) |
| synthetic | 112 | 78 | 28/112 (25.0%) | 65/112 (58.0%) | 63/78 (80.8%) | 73/78 (93.6%) |

## Graymail (marketing_legit; excluded from headline and gate)

| group | n ham | n spam | ham -> spam tier | ham banner (susp+spam) | spam recall (spam tier) | spam recall (any flag) |
|---|---|---|---|---|---|---|
| graymail | 15 | 0 | 2/15 (13.3%) | 6/15 (40.0%) | - | - |

## By category

| group | n ham | n spam | ham -> spam tier | ham banner (susp+spam) | spam recall (spam tier) | spam recall (any flag) |
|---|---|---|---|---|---|---|
| account_security | 15 | 0 | 7/15 (46.7%) | 15/15 (100.0%) | - | - |
| advance_fee_lottery | 0 | 8 | - | - | 8/8 (100.0%) | 8/8 (100.0%) |
| bec_invoice | 0 | 10 | - | - | 4/10 (40.0%) | 6/10 (60.0%) |
| credential_phishing | 0 | 15 | - | - | 12/15 (80.0%) | 15/15 (100.0%) |
| extortion_techsupport | 0 | 8 | - | - | 7/8 (87.5%) | 8/8 (100.0%) |
| finance_travel | 15 | 0 | 9/15 (60.0%) | 11/15 (73.3%) | - | - |
| intern_phishing | 0 | 89 | - | - | 67/89 (75.3%) | 87/89 (97.8%) |
| intern_spam | 0 | 294 | - | - | 39/294 (13.3%) | 130/294 (44.2%) |
| intern_valid | 31 | 0 | 9/31 (29.0%) | 23/31 (74.2%) | - | - |
| job_task_scam | 0 | 8 | - | - | 6/8 (75.0%) | 8/8 (100.0%) |
| kyc_tax_loan_india | 0 | 8 | - | - | 8/8 (100.0%) | 8/8 (100.0%) |
| marketing_legit | 15 | 0 | 2/15 (13.3%) | 6/15 (40.0%) | - | - |
| notifications | 18 | 0 | 1/18 (5.6%) | 7/18 (38.9%) | - | - |
| other | 8 | 0 | 0/8 (0.0%) | 2/8 (25.0%) | - | - |
| personal | 20 | 0 | 4/20 (20.0%) | 11/20 (55.0%) | - | - |
| promo_junk | 0 | 8 | - | - | 7/8 (87.5%) | 8/8 (100.0%) |
| scam_investment_crypto | 0 | 8 | - | - | 6/8 (75.0%) | 7/8 (87.5%) |
| short_spam | 0 | 5 | - | - | 5/5 (100.0%) | 5/5 (100.0%) |
| transactional | 18 | 0 | 5/18 (27.8%) | 14/18 (77.8%) | - | - |
| work | 18 | 0 | 2/18 (11.1%) | 5/18 (27.8%) | - | - |

