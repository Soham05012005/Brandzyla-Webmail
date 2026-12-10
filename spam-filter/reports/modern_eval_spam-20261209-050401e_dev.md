# Modern golden-set evaluation: spam-20261209-050401e (split=dev)

Thresholds: spam >= 0.8956, suspicious >= 0.3936. Short-message policy: {"max_tokens": 8, "require_no_url": true, "thresholds": {"spam": 0.99, "suspicious": 0.6}}.

## Overall (graymail excluded)

| group | n ham | n spam | ham -> spam tier | ham banner (susp+spam) | spam recall (spam tier) | spam recall (any flag) |
|---|---|---|---|---|---|---|
| all | 143 | 461 | 29/143 (20.3%) | 85/143 (59.4%) | 307/461 (66.6%) | 406/461 (88.1%) |

## By origin (graymail excluded)

| group | n ham | n spam | ham -> spam tier | ham banner (susp+spam) | spam recall (spam tier) | spam recall (any flag) |
|---|---|---|---|---|---|---|
| real | 31 | 383 | 4/31 (12.9%) | 21/31 (67.7%) | 247/383 (64.5%) | 334/383 (87.2%) |
| synthetic | 112 | 78 | 25/112 (22.3%) | 64/112 (57.1%) | 60/78 (76.9%) | 72/78 (92.3%) |

## Graymail (marketing_legit; excluded from headline and gate)

| group | n ham | n spam | ham -> spam tier | ham banner (susp+spam) | spam recall (spam tier) | spam recall (any flag) |
|---|---|---|---|---|---|---|
| graymail | 15 | 0 | 2/15 (13.3%) | 8/15 (53.3%) | - | - |

## By category

| group | n ham | n spam | ham -> spam tier | ham banner (susp+spam) | spam recall (spam tier) | spam recall (any flag) |
|---|---|---|---|---|---|---|
| account_security | 15 | 0 | 7/15 (46.7%) | 15/15 (100.0%) | - | - |
| advance_fee_lottery | 0 | 8 | - | - | 8/8 (100.0%) | 8/8 (100.0%) |
| bec_invoice | 0 | 10 | - | - | 4/10 (40.0%) | 6/10 (60.0%) |
| credential_phishing | 0 | 15 | - | - | 12/15 (80.0%) | 15/15 (100.0%) |
| extortion_techsupport | 0 | 8 | - | - | 7/8 (87.5%) | 8/8 (100.0%) |
| finance_travel | 15 | 0 | 8/15 (53.3%) | 11/15 (73.3%) | - | - |
| intern_phishing | 0 | 89 | - | - | 70/89 (78.7%) | 85/89 (95.5%) |
| intern_spam | 0 | 294 | - | - | 177/294 (60.2%) | 249/294 (84.7%) |
| intern_valid | 31 | 0 | 4/31 (12.9%) | 21/31 (67.7%) | - | - |
| job_task_scam | 0 | 8 | - | - | 5/8 (62.5%) | 7/8 (87.5%) |
| kyc_tax_loan_india | 0 | 8 | - | - | 7/8 (87.5%) | 8/8 (100.0%) |
| marketing_legit | 15 | 0 | 2/15 (13.3%) | 8/15 (53.3%) | - | - |
| notifications | 18 | 0 | 1/18 (5.6%) | 7/18 (38.9%) | - | - |
| other | 8 | 0 | 0/8 (0.0%) | 2/8 (25.0%) | - | - |
| personal | 20 | 0 | 2/20 (10.0%) | 9/20 (45.0%) | - | - |
| promo_junk | 0 | 8 | - | - | 7/8 (87.5%) | 8/8 (100.0%) |
| scam_investment_crypto | 0 | 8 | - | - | 6/8 (75.0%) | 7/8 (87.5%) |
| short_spam | 0 | 5 | - | - | 4/5 (80.0%) | 5/5 (100.0%) |
| transactional | 18 | 0 | 5/18 (27.8%) | 13/18 (72.2%) | - | - |
| work | 18 | 0 | 2/18 (11.1%) | 7/18 (38.9%) | - | - |

