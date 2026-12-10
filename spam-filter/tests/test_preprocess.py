"""Characterization tests for spamfilter.preprocess (current behaviour, not aspirations)."""
import time

import pytest

from spamfilter import preprocess as pp
from spamfilter.preprocess import (
    EMAIL_TOKEN, MAX_INPUT_CHARS, MAX_NORMALIZED_CHARS, NUM_TOKEN, PREPROCESS_VERSION, URL_TOKEN,
    build_model_input, looks_like_html, normalize_text, parse_raw_email,
)


def test_version_is_string():
    assert isinstance(PREPROCESS_VERSION, str) and PREPROCESS_VERSION


@pytest.mark.parametrize("value", [None, "", 0])
def test_empty_inputs(value):
    assert normalize_text(value) == ""


def test_lowercase_and_punctuation():
    assert normalize_text("Hello, WORLD!!  Free-money...") == "hello world free money"


def test_numbers_become_token_but_mixed_alnum_kept():
    out = normalize_text("Win 1000 dollars in 3 days, code abc123")
    assert out == f"win {NUM_TOKEN} dollars in {NUM_TOKEN} days code abc123"


def test_urls_and_emails():
    out = normalize_text("Visit http://evil.example.com/a?b=1 or www.x.org now, mail bob@corp.com")
    assert out == f"visit {URL_TOKEN} or {URL_TOKEN} now mail {EMAIL_TOKEN}"


def test_smashed_url_from_stripped_corpus():
    assert normalize_text("click httpxentcommailman today") == f"click {URL_TOKEN} today"


def test_html_autodetected_and_stripped():
    html_doc = "<html><head><title>T</title><style>p{}</style></head><body><p>Hello <b>World</b></p>" \
               "<script>evil()</script><a href='http://x.com/p'>link</a></body></html>"
    assert looks_like_html(html_doc)
    out = normalize_text(html_doc)
    assert "hello world link" in out
    assert "evil" not in out and "title" not in out
    assert URL_TOKEN in out  # href target kept


def test_force_html_flag():
    assert normalize_text("a < b and c > d", is_html=False) == "a b and c d"
    assert "p" not in normalize_text("<p>x</p>", is_html=True).split()


def test_html_entities_unescaped():
    assert normalize_text("fish &amp; chips &lt;3", is_html=False)
    assert "amp" not in normalize_text("fish &amp; chips", is_html=False)


def test_unicode_nfkc_and_non_latin():
    assert normalize_text("ＦＲＥＥ ｍｏｎｅｙ") == "free money"
    assert normalize_text("Привет, мир") == "привет мир"


def test_whitespace_collapsed():
    assert normalize_text("a\n\n\t b   c") == "a b c"


def test_non_string_coerced():
    assert normalize_text(12345) == NUM_TOKEN


def test_huge_input_truncated_and_fast():
    big = ("spam offer buy now " * 500_000)  # ~9.5M chars
    t0 = time.time()
    out = normalize_text(big)
    assert time.time() - t0 < 5
    assert len(out) <= MAX_NORMALIZED_CHARS
    assert MAX_INPUT_CHARS == pp.MAX_INPUT_CHARS


def test_huge_html_truncated_and_fast():
    big = "<div>" + "<p>word</p>" * 1_000_000
    t0 = time.time()
    out = normalize_text(big)
    assert time.time() - t0 < 10
    assert len(out) <= MAX_NORMALIZED_CHARS


def test_build_model_input_combines_subject_and_body():
    assert build_model_input("Re: Hello!", "Body 5 text") == f"re hello body {NUM_TOKEN} text"
    assert build_model_input(None, "body") == "body"
    assert build_model_input("subj", None) == "subj"
    assert build_model_input(None, None) == ""


def test_subject_never_treated_as_html():
    assert build_model_input("<b>x</b>", "y") == "b x b y"


def test_idempotent():
    once = build_model_input(None, "Hi <b>there</b>, 42 http://a.com")
    assert build_model_input(None, once) == once


# ---------------------------------------------------------------- parse_raw_email
SIMPLE = b"From: A <a@x.com>\r\nSubject: Hello there\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nPlain body\r\n"
MULTI = (
    b"From: b@y.com\r\nSubject: Multi\r\nMIME-Version: 1.0\r\n"
    b"Content-Type: multipart/alternative; boundary=XX\r\n\r\n"
    b"--XX\r\nContent-Type: text/html; charset=utf-8\r\n\r\n<p>HTML part</p>\r\n"
    b"--XX\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nText part\r\n--XX--\r\n"
)
HTML_ONLY = b"Subject: H\r\nContent-Type: text/html\r\n\r\n<html><body><b>only html</b></body></html>"


def test_parse_simple():
    p = parse_raw_email(SIMPLE)
    assert p.subject == "Hello there" and "a@x.com" in p.sender
    assert p.body.strip() == "Plain body" and p.is_html is False


def test_parse_prefers_plain_over_html():
    p = parse_raw_email(MULTI)
    assert "Text part" in p.body and not p.is_html


def test_parse_html_only():
    p = parse_raw_email(HTML_ONLY)
    assert p.is_html is True and "only html" in p.body


def test_parse_str_input():
    assert parse_raw_email(SIMPLE.decode()).subject == "Hello there"


def test_parse_encoded_subject():
    raw = b"Subject: =?utf-8?B?SGVsbG8gV29ybGQ=?=\r\n\r\nbody"
    assert parse_raw_email(raw).subject == "Hello World"


def test_parse_bad_charset_does_not_raise():
    raw = b"Subject: x\r\nContent-Type: text/plain; charset=nonsense-9\r\n\r\ncaf\xe9 body"
    p = parse_raw_email(raw)
    assert "body" in p.body


@pytest.mark.parametrize("raw", [b"", b"\x00\x01\x02garbage", "not an email at all", b"Subject:\r\n\r\n"])
def test_parse_malformed_never_raises(raw):
    p = parse_raw_email(raw)
    assert isinstance(p.subject, str) and isinstance(p.body, str)


def test_parse_truncates_raw_bytes():
    raw = b"Subject: big\r\n\r\n" + b"a" * (pp.MAX_RAW_EMAIL_BYTES + 10_000)
    p = parse_raw_email(raw)
    assert len(p.body) <= pp.MAX_RAW_EMAIL_BYTES


def test_end_to_end_raw_to_model_input():
    p = parse_raw_email(MULTI)
    assert build_model_input(p.subject, p.body, p.is_html) == "multi text part"
