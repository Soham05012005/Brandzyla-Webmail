"""Shared fixtures: build a tiny, real model artifact (no dependency on the trained model)."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import joblib
import pytest
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from spamfilter import preprocess

SPAM = [
    "win free money now click here claim your prize",
    "cheap viagra pills discount buy now limited offer",
    "congratulations you won lottery claim free prize click",
    "urgent act now free money guaranteed click here",
    "buy cheap pills online discount offer free",
    "free prize winner claim now click link",
    "make money fast guaranteed free offer click",
    "limited time offer win cash prize now",
    "discount pills no prescription buy now cheap",
    "you are a winner free gift claim click here",
]
HAM = [
    "meeting tomorrow at noon in the conference room",
    "please review the attached quarterly report draft",
    "lunch on friday with the team sounds good",
    "can you send me the project schedule before the call",
    "thanks for your help with the budget numbers",
    "reminder the design review is moved to thursday",
    "notes from the planning session are attached",
    "happy birthday hope you have a great day",
    "the invoice for last month is attached please confirm",
    "see you at the standup tomorrow morning",
]

SPAM_TEXT = ("Win FREE money now! Click here to claim your prize", "free prize click here claim money")
HAM_TEXT = ("Meeting tomorrow", "please review the attached report for the team meeting")


def build_artifact(model_dir: Path, version="spam-20260101-test123", **overrides) -> Path:
    texts = [preprocess.build_model_input(None, t) for t in SPAM + HAM]
    y = [1] * len(SPAM) + [0] * len(HAM)
    pipe = Pipeline([
        ("tfidf", TfidfVectorizer(ngram_range=(1, 2))),
        ("clf", LogisticRegression(C=50, random_state=42)),
    ]).fit(texts, y)
    d = model_dir / version
    d.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipe, d / "model.joblib")
    meta = {
        "model_version": version,
        "created_at": "2026-01-01T00:00:00+00:00",
        "preprocess_version": preprocess.PREPROCESS_VERSION,
        "python_version": sys.version.split()[0],
        "sklearn_version": sklearn.__version__,
        "artifact_sha256": hashlib.sha256((d / "model.joblib").read_bytes()).hexdigest(),
        "thresholds": {"spam": 0.9, "suspicious": 0.6},
        "threshold_policy": {"spam_max_fpr": 0.001, "suspicious_max_fpr": 0.01, "selected_on": "validation"},
        "metrics": {"validation": {}, "test": {"roc_auc": 1.0}},
    }
    meta.update(overrides)
    (d / "metadata.json").write_text(json.dumps(meta))
    (model_dir / "LATEST").write_text(version)
    return d


@pytest.fixture(scope="session")
def _artifact_root(tmp_path_factory):
    root = tmp_path_factory.mktemp("models")
    build_artifact(root)
    return root


@pytest.fixture()
def models_root(_artifact_root):
    return _artifact_root


@pytest.fixture()
def fresh_artifact(tmp_path):
    """A private artifact a test may tamper with."""
    return build_artifact(tmp_path), tmp_path
