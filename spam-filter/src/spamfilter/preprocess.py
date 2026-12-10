"""Text normalization shared by training AND serving.

Every string the model sees -- at training time and in production -- must pass
through `build_model_input` / `normalize_text`. This removes the format
differences between the source corpora (raw HTML, spaced punctuation, smashed
URLs) and makes live emails look like training data.

Changing the behaviour of anything in this module changes the model's input
space: bump PREPROCESS_VERSION and retrain. Model artifacts record the version
they were trained with and the service refuses to load a mismatched artifact.
"""
from __future__ import annotations

import email
import email.policy
import html
import re
import unicodedata
import warnings
from dataclasses import dataclass

from bs4 import BeautifulSoup, MarkupResemblesLocatorWarning

PREPROCESS_VERSION = "1"

# Raw characters considered before any processing (guards CPU on huge inputs).
MAX_INPUT_CHARS = 200_000
# Characters of normalized text handed to the model.
MAX_NORMALIZED_CHARS = 20_000
# Raw RFC 822 bytes parsed by parse_raw_email.
MAX_RAW_EMAIL_BYTES = 2_000_000

URL_TOKEN = "urltoken"
EMAIL_TOKEN = "emailtoken"
NUM_TOKEN = "numtoken"

_HTML_HINT_RE = re.compile(
    r"<\s*(?:html|body|head|div|p|br|table|tr|td|a\s|font|span|img|style|center|b>|!doctype)",
    re.IGNORECASE,
)
_URL_RE = re.compile(r"(?:https?://|www\.)[^\s<>\"']+", re.IGNORECASE)
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_NON_WORD_RE = re.compile(r"[\W_]+", re.UNICODE)
# URLs whose punctuation was already stripped upstream, e.g. "httpxentcommailman".
_SMASHED_URL_RE = re.compile(r"\b(?:https?|www)[a-z0-9]{3,}\b")
_STANDALONE_NUM_RE = re.compile(r"\b\d+\b")
_WS_RE = re.compile(r"\s+")


def looks_like_html(text: str) -> bool:
    return bool(_HTML_HINT_RE.search(text[:20_000]))


def html_to_text(markup: str) -> str:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", MarkupResemblesLocatorWarning)
        soup = BeautifulSoup(markup, "html.parser")
    for tag in soup(["script", "style", "head", "title", "meta", "noscript"]):
        tag.decompose()
    # Keep link targets: they are strong spam signals and would otherwise vanish.
    hrefs = [a.get("href", "") for a in soup.find_all("a") if a.get("href")]
    text = soup.get_text(separator=" ")
    if hrefs:
        text += " " + " ".join(hrefs)
    return text


def normalize_text(text: str | None, is_html: bool | None = None) -> str:
    """Map arbitrary email text into the model's canonical token space.

    is_html: True/False to force, None to auto-detect.
    """
    if not text:
        return ""
    if not isinstance(text, str):
        text = str(text)
    text = text[:MAX_INPUT_CHARS]
    if is_html is None:
        is_html = looks_like_html(text)
    if is_html:
        text = html_to_text(text)
    text = html.unescape(text)
    text = unicodedata.normalize("NFKC", text).lower()
    text = _URL_RE.sub(f" {URL_TOKEN} ", text)
    text = _EMAIL_RE.sub(f" {EMAIL_TOKEN} ", text)
    text = _NON_WORD_RE.sub(" ", text)
    text = _SMASHED_URL_RE.sub(URL_TOKEN, text)
    text = _STANDALONE_NUM_RE.sub(NUM_TOKEN, text)
    text = _WS_RE.sub(" ", text).strip()
    return text[:MAX_NORMALIZED_CHARS]


def build_model_input(subject: str | None, body: str | None, is_html: bool | None = None) -> str:
    """The single entry point for turning an email into model input."""
    parts = [normalize_text(subject, is_html=False), normalize_text(body, is_html=is_html)]
    return " ".join(p for p in parts if p)


@dataclass(frozen=True)
class ParsedEmail:
    subject: str
    sender: str
    body: str
    is_html: bool


def parse_raw_email(raw: bytes | str) -> ParsedEmail:
    """Parse an RFC 822 / MIME message. Prefers text/plain, falls back to text/html.

    Never raises on malformed mail: worst case returns the decoded raw text as body.
    """
    if isinstance(raw, str):
        raw = raw.encode("utf-8", errors="replace")
    raw = raw[:MAX_RAW_EMAIL_BYTES]
    try:
        msg = email.message_from_bytes(raw, policy=email.policy.default)
        subject = str(msg.get("subject", "") or "")
        sender = str(msg.get("from", "") or "")
        part = msg.get_body(preferencelist=("plain", "html"))
        if part is None:
            return ParsedEmail(subject, sender, "", False)
        is_html = part.get_content_type() == "text/html"
        try:
            body = part.get_content()
        except Exception:  # bad charset / transfer encoding
            payload = part.get_payload(decode=True) or b""
            body = payload.decode("utf-8", errors="replace")
        if not isinstance(body, str):
            body = str(body)
        return ParsedEmail(subject, sender, body, is_html)
    except Exception:
        return ParsedEmail("", "", raw.decode("utf-8", errors="replace"), False)
