# Modern evaluation set

Evaluation-only emails written to look like mail from 2024-2026. The model was trained on 2000-2008
corpora, so it wrongly flags modern legitimate mail (a shipping receipt scored 0.60, "free for lunch at 1?"
scored 0.39, both "suspicious"). This set measures that problem.

## Files
- `ham.jsonl`: 250 legitimate emails (label 0). Categories: transactional, account_security,
  notifications, marketing_legit, work, personal, finance_travel, other.
- `spam.jsonl`: modern spam (label 1), written separately.
- `real/*.jsonl`: real emails added by the team (see below). Gitignored.

## What is synthetic here
`ham.jsonl` is synthetic (`origin: "synthetic"`): hand-written to mimic how real companies and people write
today, with fictional people, addresses and numbers. About 30% are HTML with tables, inline styles, tracking
links and unsubscribe footers; roughly a third have Indian context (rupee amounts, UPI, HDFC/ICICI/SBI,
PAN/ITR); about 30 personal messages are very short, some with emoji, casual spelling or Hinglish. It
deliberately includes hard cases: legitimate OTPs, password resets and sign-in alerts, and promotional
wording ("50% off", "limited time", "free shipping"). It is a stopgap: real mail is the goal.

## Schema
One JSON object per line:

    {"id": "ham-0001", "subject": str, "body": str, "body_format": "text"|"html",
     "label": 0|1, "category": str, "split": "dev"|"holdout", "origin": "synthetic"|"real"}

## Dev / holdout rule
- `split` is stratified about 50/50 within each category.
- Decisions (thresholds, features, model choices) use `dev` only.
- `holdout` is reported once at the end and never tuned on.
- Never train on this set, in either split.

## Adding real emails
Put them in `eval/modern/real/*.jsonl` with the same schema and `origin: "real"`. That folder is gitignored
because it holds private mail. Add real emails only with the owner's consent, and strip anything you do not
need. Keep the same `dev`/`holdout` stratification and the same rules above.
Run the evaluation with `python -m spamfilter.golden --model-dir models [--split dev|holdout|all]`.
