"""Shared fixtures: build a tiny but real model artifact from synthetic e-mails (no dependency on the trained model)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from smartcompose import textproc as tp  # noqa: E402
from smartcompose.train import build_tables, build_vocab, encode_docs, save_artifact  # noqa: E402

MIN_DOCS = 10


def synthetic_docs(n: int = 60):
    """Two 'sources' of polite business mail. 'john' is a name; phone numbers are digits; 'zzyzx' is rare."""
    docs = []
    for i in range(n):
        src = "A.csv" if i % 2 else "B.csv"
        lines = [
            "Hi John,",
            "Thanks for the update. Let me know if you have any questions.",
            "Please find attached the report for your review.",
        ]
        if i % 3 == 0:
            lines.append("I hope you are doing well.")
        if i % 5 == 0:
            lines.append("Call me at 555 1234 or write to bob@example.com about zzyzx" + str(i) + ".")
        if i < 8:
            lines.append("This sentence is rare and appears in few emails only.")
        lines.append("Thanks,")
        docs.append((src, lines, {"john"} if i % 4 == 0 else set()))
    return docs


def build_test_artifact(root: Path, *, version="compose-20260101-test123", min_docs=MIN_DOCS, docs=None) -> Path:
    docs = docs or synthetic_docs()
    vocab, dropped, _ = build_vocab(docs, min_docs)
    word2id = {w: i for i, w in enumerate(vocab)}
    flat, off = encode_docs(docs, word2id)
    arrays = build_tables(flat, off, min_docs, lambda *_: None)
    thresholds = {k: {"first": 0.3, "cont": 0.3} for k in ("next", "complete", "exact")}
    return save_artifact(root, vocab, arrays, min_docs=min_docs, version=version, thresholds=thresholds,
                         training={"sources": ["A.csv", "B.csv"], "train_ham_docs": len(docs),
                                   "vocab_dropped": dropped})


@pytest.fixture(scope="session")
def _artifact_root(tmp_path_factory):
    root = tmp_path_factory.mktemp("models")
    build_test_artifact(root)
    return root


@pytest.fixture()
def models_root(_artifact_root):
    return _artifact_root


@pytest.fixture(scope="session")
def model(_artifact_root):
    from smartcompose.model import ComposeModel, resolve_model_dir
    return ComposeModel.load(resolve_model_dir(_artifact_root))


@pytest.fixture()
def fresh_artifact(tmp_path):
    """A private artifact a test may tamper with."""
    return build_test_artifact(tmp_path), tmp_path
