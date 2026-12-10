# Model card: Smart Compose phrase model (`compose-20261210-1edbada`)

## Purpose
Suggest how the sentence being typed in the webmail compose window continues. Intended for business-style
English e-mail. Not a text generator: it only repeats short phrases that are frequent in ordinary mail.

## Model
- Word n-gram model, orders 1-5, lower-cased words plus the marks `, ; : . ! ?`, with sentence-start (`<s>`) and
  end-of-paragraph (`<eol>`) tokens. Contexts never cross a sentence boundary or an unknown token.
- Next-token probability = count(context, word) / (count(context) + 2), taken from the **longest** context seen
  at least 20 times (backoff to shorter contexts). Partial words (>= 2 typed characters) are completed from
  the words that match the typed letters, normalised among the matching candidates; if the typed text is
  already a whole word the model continues after it.
- Greedy extension: keep adding the most likely word while its probability stays above a threshold; stop at
  `. ! ?`, at the end of a paragraph, after `max_words`, or when no word is confident. Trailing function words
  ("the", "of", ...) and commas are trimmed. Casing is restored from context (sentence start, "I", days, months).
- Three position kinds with separate thresholds (`first`, `cont`) chosen on validation so each reaches >= 60%
  precision: `next` (caret after a space), `complete` (finishing a typed partial word), `exact` (typed word
  is complete, caret right after it).
- Artifact: 6,219 words, 29,345 stored n-grams (6,227 / 16,185 / 4,748 / 1,478 / 707 for orders 1-5), 0.29 MB.

## Training data
`spam_train.csv` (leakage-cleaned splits from the spam project), **ham rows only** (`label == 0`): Enron (10,151
docs after cleaning), CEAS-08 (7,486), SpamAssassin (1,460), Ling (316), plus the ham of `phishing_email.csv`
(27,178). The latter is lower-cased, has no punctuation and no line breaks (it is Enron-style mail), so it is
used as a plain word stream (no sentence tokens), after dropping 354 e-mails already present in a punctuated
source. 46,591 e-mails, 9.2 M tokens in total. Validation and test splits were never used for training.

### Cleaning (per e-mail, before counting)
The first line (subject) is dropped. Removed: quoted lines (`>`, `|`, `:` prefixes, lines with several `>`),
everything after "Original Message", "Forwarded by", "... wrote:", a header block (two or more `From:`/`To:`/
`Sent:`-style lines) or a `--` signature mark; single header-like lines; lines with URLs, e-mail addresses,
HTML tags, phone/fax/confidentiality boilerplate; lines under 60 % letters; duplicated lines; everything after
a sign-off ("Thanks," ...) except that the sign-off line is kept. Hard-wrapped lines are re-joined into
paragraphs. Digits, e-mail/URL chunks, tokens over 20 characters and any other non-word chunk become an
"unknown" token that no n-gram may contain. E-mails are cut at 30,000 characters.

### Vocabulary rules (privacy)
A word enters the vocabulary only if it occurs in >= 25 distinct e-mails, in at least two source families
(drops source-specific jargon and most names), and is not: on the blocklist (`data/blocklist.txt`) or name
list (`data/names.txt`), mostly capitalised in mid-sentence (>= 60 % over >= 5 cased occurrences), frequent on
header/signature lines (>= 15 % of its e-mails), or a single letter other than "a"/"i". Dropped: 6,447
single-source, 1,066 capitalised-name, 469 name-list, 27 blocklist, 24 single-letter, 4 header/signature.
Every stored n-gram occurs in >= 25 distinct e-mails (`min_docs`, configurable upward only, floor 10).
Names that appear in lower-case-only corpora (Enron, Ling) are caught only by the name list, the header/signature
signal and the two-source rule, so a few unusual names could still slip through; the final response gate and the
name list are the backstop. This is not a differential-privacy guarantee.

## Evaluation (held-out ham, test split reported once)
11,124 sampled caret positions (boundary / mid-word / just-after-word, 2,500 e-mails): trigger rate 25.8 %,
precision 62.5 % (exact prefix of the true continuation, ending at a word boundary), first-word accuracy 67.9 %,
on average 3.39 characters saved per suggestion shown (wrong suggestions count as 0; 0.88 per position). Mid-word completions carry most of the volume (62 % trigger, 65 % precision, ~2 chars saved);
next-word suggestions after a space are rare (5.5 % trigger, 67 % precision, 11.5 chars saved). Full numbers,
per position kind, the leakage check and latency: `reports/EVALUATION.md`.

## Limitations and risks
- Small data and a strict 25-email rule mean few long phrases survive: expect short completions, not sentences.
- Domain bias: about half the text is Enron-era energy-trading mail; Ling and a part of SpamAssassin/CEAS are
  mailing-list prose. Jargon ("assignee", "bug") can appear. Modern, informal, non-English or HTML-heavy mail
  is poorly covered.
- Near-duplicate e-mails (mailing lists, bounces) can still lift a phrase over the 25-document bar.
- Precision is measured against what people actually wrote; a correct suggestion can still be unwanted.
- English only; no personalisation; the subject is ignored.

---

# Phase 2: `compose-20261210-29db45b` (candidate, not LATEST)

Changes over v1 (see `reports/EVALUATION.md` for numbers):
- **Relaxed document-count rule.** n-grams made only of the 3,000 most frequent vocabulary words (plus the
  `<s> <eol> , ; : . ! ?` tokens) are kept from 10 distinct e-mails; everything else still needs 25. Names, blocklist
  words and capitalised words are not in the vocabulary, so they cannot enter through this rule. The floor of 10 is
  enforced at training, at load (`relaxed.min_docs >= 10`, every flagged entry must have 10 <= df < 25, every other
  entry >= 25) and `SMARTCOMPOSE_MIN_DOCS` can only raise it (raising it drops the relaxed entries). Entries admitted
  this way are flagged in `ngrams.npz` (`rel*` arrays). 47,559 / 17,411 / 6,017 / 2,767 n-grams of orders 2-5.
- Interpolated (Witten-Bell) scoring over all orders found instead of the single longest context (`params.scoring`).
- Five suggestion kinds (`next`, `complete`, `complete_long` for typed words of 6+ letters, `extend` = typed word is a
  vocabulary word but we propose a longer one, `exact`) each with `first / cont / cum` thresholds, tuned jointly so
  precision is >= 60 % overall and per position type on validation.
- Extra cleaning: list footers, "you are receiving", "this e-mail/message", "sent from my", separator lines.
- Not adopted: relaxing the two-source vocabulary rule (admits names), a neural reranker (not needed to explain the gap,
  no torch here).
Limits are unchanged and larger than v1's (2x the n-grams, still 0.6 MB); modern-style mail remains poorly covered
(0.17 chars saved per position on the 250 synthetic modern e-mails).
