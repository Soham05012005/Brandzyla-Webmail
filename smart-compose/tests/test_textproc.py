from smartcompose import textproc as tp


def kinds(line):
    return [(t.text, t.kind) for t in tp.tokenize_line(line)]


def test_tokenize_words_punct_and_contractions():
    assert kinds("Thanks, I'm done.") == [("thanks", "w"), (",", "p"), ("i'm", "w"), ("done", "w"), (".", "p")]
    assert kinds("don ' t worry") == [("don't", "w"), ("worry", "w")]  # tokenised-corpus apostrophes


def test_tokenize_digits_urls_and_emails_are_unknown():
    out = kinds("call 555 1234 or bob@example.com see http://x.org e-mail abc123")
    unk = [t for t, k in out if k == "u"]
    assert "555" in unk and "bob@example.com" in unk and "http://x.org" in unk and "abc123" in unk


def test_overlong_tokens_are_unknown():
    assert kinds("a" * 30)[0][1] == "u"


def test_capitalisation_flag():
    toks = tp.tokenize_line("Meet Alice at NASA today")
    assert [t.cap for t in toks] == [True, True, False, False, False]  # ALLCAPS is not "Capitalised"


def test_split_sentences_and_detokenize():
    toks = tp.tokenize_line("Thanks for the update. Let me know, ok?")
    sents = tp.split_sentences(toks)
    assert [tp.detokenize(s) for s in sents] == ["thanks for the update.", "let me know, ok?"]


def test_case_word():
    assert tp.case_word("thanks", True) == "Thanks"
    assert tp.case_word("thanks", False) == "thanks"
    assert tp.case_word("i'm", False) == "I'm"
    assert tp.case_word("monday", False) == "Monday"


def test_clean_lines_drops_quotes_headers_forwards_and_signature():
    raw = "Re: plan\n" + "\n".join([
        "Hi team,", "", "I think the plan looks good to me overall.", "> quoted line here", "",
        "From: someone", "Sent: Monday", "Visit http://spam.example now", "Call 555-1234 ext 5",
        "Thanks,", "Bob Smith", "VP Sales", "-----Original Message-----", "this must be gone"])
    out = tp.clean_lines(raw)
    joined = " ".join(out)
    assert "plan looks good" in joined
    assert "quoted" not in joined and "Sent" not in joined and "http" not in joined
    assert "Bob" not in joined and "gone" not in joined


def test_signoff_is_kept_and_what_follows_is_not():
    raw = "s\nSounds good to me.\nThanks,\nBob Smith\nVP Sales\nmore text"
    assert tp.clean_lines(raw) == ["Sounds good to me.", "Thanks,"]


def test_clean_lines_rejoins_wrapped_lines():
    raw = "subj\nI wanted to let you know that the meeting is moved to\nthursday at noon. Please confirm\nif that works for you."
    assert tp.clean_lines(raw) == [
        "I wanted to let you know that the meeting is moved to thursday at noon. Please confirm if that works for you."]


def test_clean_lines_cuts_wrote_and_signature_delimiter():
    assert tp.clean_lines("s\nSounds good to me.\nOn Mon, Jan 1, John wrote:\nold stuff") == ["Sounds good to me."]
    assert tp.clean_lines("s\nSounds good to me.\n--\nBob\nold stuff") == ["Sounds good to me."]
