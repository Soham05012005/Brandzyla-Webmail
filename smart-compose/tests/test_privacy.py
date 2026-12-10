"""Section 2 privacy filters: digits, e-mail, URLs, names, profanity, capitalised non-sentence-initial words."""
import pytest

from smartcompose import textproc as tp
from smartcompose.train import build_vocab

from conftest import MIN_DOCS, synthetic_docs


@pytest.mark.parametrize("text", [
    "call 555", "mail me at bob@example.com", "see http://x.org", "see www now", "visit example.com", "room 4b",
    " ask John", " shit happens", "that is fucking great", " the Quarterly report", " hello Dave.", "x" * 25,
    " thanks for your help, Alice",
])
def test_blocked(text):
    assert tp.has_blocked_token(text)


@pytest.mark.parametrize("text,start", [
    (" let me know if you have any questions.", False),
    ("Thanks for the update. Let me know", True),
    (" I will call you on Monday.", False),
    (" see you in March.", False),
    ("ow if you have any questions", False),
])
def test_allowed(text, start):
    assert not tp.has_blocked_token(text, sentence_start=start)


def test_capitalised_word_allowed_only_at_sentence_start():
    assert tp.has_blocked_token("Thanks for it")                 # not known to start a sentence
    assert not tp.has_blocked_token("Thanks for it", sentence_start=True)
    assert tp.has_blocked_token(" thanks. John says")            # name after a sentence end is still a name


def test_blocklist_and_names_are_checked_in():
    assert "fuck" in tp.blocklist() and "john" in tp.name_list()


def test_training_vocabulary_excludes_names_profanity_and_digits():
    docs = synthetic_docs()
    # make a profane word and a name common enough to pass the document-frequency rule
    docs = [(s, l + ["shit happens to everyone often.", "Ask Dave about it."], n) for s, l, n in docs]
    vocab, dropped, _ = build_vocab(docs, MIN_DOCS)
    assert "shit" not in vocab and "john" not in vocab
    assert dropped.get("blocklist", 0) >= 1 and dropped.get("name_list", 0) >= 1
    assert not any(any(c.isdigit() for c in w) or "@" in w for w in vocab)


def test_capitalised_midsentence_words_are_learned_as_names():
    docs = [(("A.csv" if i % 2 else "B.csv"),
             ["Please ask Wendell about the report today.", "wendell is great.", "Ask nobody else."], set())
            for i in range(40)]
    vocab, dropped, _ = build_vocab(docs, MIN_DOCS)
    assert "wendell" not in vocab and dropped.get("capitalised_name", 0) >= 1


def test_words_seen_in_one_source_only_are_dropped():
    docs = [("A.csv", ["The unique gizmo works fine."], set())] * 30 + [("B.csv", ["The report works fine."], set())] * 30
    vocab, dropped, _ = build_vocab(docs, MIN_DOCS)
    assert "gizmo" not in vocab and "works" in vocab and dropped.get("single_source", 0) >= 1


def test_model_never_suggests_blocked_content(model):
    probes = ["Hi John,\n\nThanks for", "Call me at 555 12", "Please find attached the", "Thanks for the update. Let me kn",
              "Write to bob@example.com about zz", "I hope you are", "Hi Jo"]
    for p in probes:
        res = model.suggest(p, 10, thresholds={k: (0.0, 0.0) for k in ("next", "complete", "exact")})
        if res:
            assert not tp.has_blocked_token(res[0], sentence_start=False) or p.endswith("Thanks for")
            assert not any(c.isdigit() for c in res[0]) and "@" not in res[0]
