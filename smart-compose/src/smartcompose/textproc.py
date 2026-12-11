"""Text cleaning, tokenisation, casing and the privacy filters shared by training and serving.

Everything here is pure and deterministic.  Tokens are lower-cased words, a few punctuation marks and
"unknown" tokens (digits, e-mail addresses, URLs, anything else) which break n-grams.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources

# --------------------------------------------------------------------------- vocabulary layout
UNK, BOS, EOL = 0, 1, 2
PUNCT_TOKENS = [",", ";", ":", ".", "!", "?"]
SENT_END = {".", "!", "?"}
SPECIALS = ["<unk>", "<s>", "<eol>"] + PUNCT_TOKENS  # ids 0..8
N_SPECIAL = len(SPECIALS)
MAX_WORD_LEN = 20

DAYS_MONTHS = {
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
    "january", "february", "march", "april", "june", "july", "august", "september",
    "october", "november", "december",
}  # ("may" is a modal verb: never capitalised)
I_FORMS = {"i", "i'm", "i'll", "i've", "i'd"}
COMMON_CAPS = DAYS_MONTHS | I_FORMS  # the only words allowed to be capitalised mid-sentence

# Trailing words a suggestion should not end on.
DANGLING = {
    "the", "a", "an", "and", "or", "but", "to", "of", "in", "on", "at", "for", "with", "by", "from",
    "that", "this", "these", "those", "as", "if", "so", "than", "then", "is", "are", "was", "were",
    "be", "been", "i", "you", "we", "they", "he", "she", "it", "my", "your", "our", "their", "its",
    "his", "her", "will", "would", "can", "could", "should", "have", "has", "had", "do", "does",
    "did", "not", "no", "any", "some", "which", "who", "what", "when", "where", "how", "i'm", "i'll",
    "i've", "i'd", "we'll", "we're", "we've", "you'll", "you're", "you've", "about", "into", "also",
}


@lru_cache(maxsize=None)
def _data_lines(name: str) -> frozenset[str]:
    text = resources.files("smartcompose.data").joinpath(name).read_text(encoding="utf-8")
    return frozenset(
        ln.strip().lower() for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")
    )


def blocklist() -> frozenset[str]:
    """Profanity / slur blocklist (checked into the repo)."""
    return _data_lines("blocklist.txt")


def name_list() -> frozenset[str]:
    """Common personal / organisation names that must never be suggested."""
    return _data_lines("names.txt")


# --------------------------------------------------------------------------- tokenisation
_CLEAN_WORD = re.compile(r"^([a-z]+(?:'[a-z]+)*)([,;:.!?]*)$")
_APOS = re.compile(r"(?<=\w) ' (?=\w)|(?<=\w)’(?=\w)")


@dataclass(frozen=True)
class Tok:
    text: str   # lower-cased token text (raw chunk for unknown tokens)
    kind: str   # "w" word, "p" punctuation, "u" unknown
    cap: bool = False  # original token was Capitalised (Xxxx), not ALLCAPS / lower


def _punct_tokens(run: str) -> list[Tok]:
    if not run:
        return []
    for ch in run:
        if ch in SENT_END:
            return [Tok(ch, "p")]
    return [Tok(run[0], "p")]


def tokenize_line(line: str) -> list[Tok]:
    """Split one line into tokens. Case is folded; capitalisation of words is remembered."""
    line = _APOS.sub("'", line)
    out: list[Tok] = []
    for chunk in line.split():
        low = chunk.lower()
        m = _CLEAN_WORD.match(low)
        if m and len(m.group(1)) <= MAX_WORD_LEN:
            w = m.group(1)
            cap = chunk[0].isupper() and chunk[1:2].islower() if len(chunk) > 1 else False
            out.append(Tok(w, "w", cap))
            out.extend(_punct_tokens(m.group(2)))
        elif low and all(c in ",;:.!?" for c in low):
            out.extend(_punct_tokens(low))
        else:
            out.append(Tok(low[:40], "u"))
    return out


def split_sentences(toks: list[Tok]) -> list[list[Tok]]:
    """Split a token list at sentence-ending punctuation (the mark stays with its sentence)."""
    sents: list[list[Tok]] = []
    cur: list[Tok] = []
    for t in toks:
        cur.append(t)
        if t.kind == "p" and t.text in SENT_END:
            sents.append(cur)
            cur = []
    if cur:
        sents.append(cur)
    return sents


def detokenize(toks: list[Tok]) -> str:
    out = ""
    for t in toks:
        if t.kind == "p":
            out += t.text
        else:
            out += (" " if out else "") + t.text
    return out


# --------------------------------------------------------------------------- cleaning
_HEADER = re.compile(
    r"^\s*(from|to|cc|bcc|sent|subject|date|reply-to|return-path|received|message-id|mime-version|"
    r"in-reply-to|references|importance|priority|attachments?|x-[a-z-]+|content-[a-z-]+)\s*:", re.I)
_CUT = re.compile(
    r"(original message|forwarded by|forwarded message|begin forwarded|reply message|"
    r"^-{2,}\s*(on|from)\b)", re.I)
_WROTE = re.compile(r"\bwrote\s*:?\s*$|\bwrites\s*:?\s*$", re.I)
_SIGNOFF = re.compile(
    r"^(best|kind|warm|best wishes|many thanks|thanks|thank you|thanks again|regards|best regards|"
    r"kind regards|warm regards|with regards|sincerely|yours sincerely|yours truly|yours|cheers|"
    r"cordially|respectfully|thx|rgds)\s*[,!.]*\s*$", re.I)
_JUNK_LINE = re.compile(
    r"(@|https?:|www\.|\.com\b|\.net\b|\.org\b|confidential|intended recipient|unsubscribe|click here|"
    r"mailing list|do not reply|disclaimer|privileged|\bfax\b|\btel\b|\bphone\b|\bmobile\b|"
    r"\bcell\b|\bext\b|copyright|all rights reserved|"
    r"you are receiving|you received this|to unsubscribe|list info|listinfo|sponsored by|this e-?mail|"
    r"this message|sent from my|view this email|_{5,}|={5,}|[*]{5,})", re.I)
_TAGS = re.compile(r"</?[a-zA-Z][^>]{0,80}>")
_SPACE_BEFORE_PUNCT = re.compile(r"\s+([,.;:!?])")


def clean_lines(raw: str, *, collect_names: set | None = None) -> list[str]:
    """Return the body paragraphs worth learning from.

    Drops the subject line, quoted lines (``>`` and friends), forwarded / original-message blocks,
    header-like lines, URL / e-mail / signature-ish lines and everything after a sign-off or ``--``.
    Hard-wrapped lines are re-joined into paragraphs.  ``collect_names`` (if given) receives words seen
    on header / signature lines, a name signal.
    """
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    if len(lines) > 1:
        lines = lines[1:]  # first line is the subject
    out: list[tuple[str, bool]] = []  # (line, starts_new_paragraph)
    seen: set[str] = set()
    sign_budget = 0
    gap = True
    for i, ln in enumerate(lines):
        s = ln.strip()
        if not s:
            gap = True
            continue
        norm = _SPACE_BEFORE_PUNCT.sub(r"", s)
        if sign_budget:  # names right after a sign-off: collect as a name signal, then stop
            if collect_names is not None and len(s) < 60:
                collect_names.update(re.findall(r"[a-z]+", s.lower()))
            sign_budget -= 1
            if not sign_budget:
                break
            continue
        if s in ("--", "-- ") or (s.startswith("--") and not s.strip("- ")) and len(s) <= 3:
            break  # signature delimiter
        if s.startswith((">", "|", ":")) or s.count(">") >= 2:
            gap = True
            continue
        if _CUT.search(norm) and len(norm) < 140:
            break
        if _WROTE.search(norm) and len(norm) < 200:
            if collect_names is not None:
                collect_names.update(re.findall(r"[a-z]+", norm.lower()))
            break
        if _HEADER.match(norm):
            if collect_names is not None:
                collect_names.update(re.findall(r"[a-z]+", norm.lower()))
            nxt = next((x for x in lines[i + 1:i + 4] if x.strip()), "")
            if _HEADER.match(_SPACE_BEFORE_PUNCT.sub(r"", nxt.strip())):
                break  # a header block: forwarded / quoted message follows
            gap = True
            continue
        if _TAGS.search(s) or _JUNK_LINE.search(s):
            gap = True
            continue
        letters = sum(c.isalpha() for c in s)
        if letters < 0.6 * len(s) or len(s) > 3000:
            gap = True
            continue
        key = norm.lower()
        if key in seen:
            gap = True
            continue
        seen.add(key)
        out.append((norm, gap))
        gap = False
        if _SIGNOFF.match(norm):
            sign_budget = 3 if collect_names is not None else 0
            if not sign_budget:
                break
    # re-join hard-wrapped lines: a long line that does not end a sentence continues on the next line
    paras: list[str] = []
    for line, new_par in out:
        if (paras and not new_par and len(paras[-1].split("\n")[-1]) >= 45
                and paras[-1][-1] not in ".!?:;" and not _SIGNOFF.match(line)):
            paras[-1] = paras[-1] + " " + line
        else:
            paras.append(line)
    return paras


# --------------------------------------------------------------------------- privacy filters
_DOMAINISH = re.compile(r"(\w\.\w|\bwww\b|\bhttps?\b|\.(com|net|org|edu|gov|io|co|uk|de|ru|info)\b)", re.I)


def has_blocked_token(text: str, sentence_start: bool = False) -> bool:
    """True if ``text`` contains something a suggestion must never contain (CONTRACT section 2).

    Digits, ``@``, URLs / domain-like tokens, blocklisted or name-list words, over-long tokens, and
    capitalised words that are neither a common capitalised word (I, days, months) nor sentence-initial.
    ``sentence_start`` says whether the text begins a sentence (its first word may then be capitalised).
    """
    if any(c.isdigit() for c in text) or "@" in text or "://" in text:
        return True
    if _DOMAINISH.search(text):
        return True
    blocked, names = blocklist(), name_list()
    at_start = sentence_start
    for m in re.finditer(r"[A-Za-z']+|[.!?]", text):
        w = m.group(0)
        if w in SENT_END:
            at_start = True
            continue
        lw = w.lower()
        if lw in blocked or lw in names or len(w) > MAX_WORD_LEN:
            return True
        if w[0].isupper() and lw not in COMMON_CAPS and not at_start:
            return True
        at_start = False
    return False


def capitalise(word: str) -> str:
    return word[:1].upper() + word[1:]


def case_word(word: str, sentence_start: bool) -> str:
    """Casing rule for generated words: capitalise at sentence start, and the pronoun I."""
    if word in COMMON_CAPS:
        return capitalise(word)
    return capitalise(word) if sentence_start else word
