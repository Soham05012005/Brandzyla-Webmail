import json

import pytest

from spamfilter import preprocess
from spamfilter.inference import MailInput, ModelLoadError, SpamModel, decide_label, resolve_model_dir

from conftest import HAM_TEXT, SPAM_TEXT, build_artifact


@pytest.fixture()
def model(models_root):
    return SpamModel.load(resolve_model_dir(models_root))


def test_resolve_follows_latest(models_root):
    d = resolve_model_dir(models_root)
    assert d.name == "spam-20260101-test123"
    assert resolve_model_dir(d) == d  # a version dir resolves to itself


def test_resolve_missing(tmp_path):
    with pytest.raises(ModelLoadError):
        resolve_model_dir(tmp_path)


def test_spam_vs_ham(model):
    s = model.classify(*SPAM_TEXT)
    h = model.classify(*HAM_TEXT)
    assert s.spam_score > h.spam_score
    assert s.label == "spam" and h.label == "ham"
    assert s.model_version == model.model_version
    assert 0.0 <= h.spam_score <= s.spam_score <= 1.0


def test_batch_matches_single_and_is_one_predict_call(model, monkeypatch):
    calls = []
    orig = model._pipeline.predict_proba
    monkeypatch.setattr(model._pipeline, "predict_proba", lambda X: (calls.append(len(X)), orig(X))[1])
    msgs = [MailInput(*SPAM_TEXT), MailInput(*HAM_TEXT), (None, "", None), MailInput(*SPAM_TEXT)]
    out = model.classify_batch(msgs)
    assert calls == [3]  # empty message skipped, one vectorized call
    assert [p.label for p in out] == ["spam", "ham", "ham", "spam"]
    single = model.classify(*HAM_TEXT)
    assert out[1].spam_score == pytest.approx(single.spam_score)


@pytest.mark.parametrize("subject,body", [(None, ""), ("", ""), (None, None), ("   ", "  \n ")])
def test_empty_input_is_ham_without_model(model, monkeypatch, subject, body):
    monkeypatch.setattr(model._pipeline, "predict_proba", lambda X: pytest.fail("model must not run"))
    p = model.classify(subject, body)
    assert p.label == "ham" and p.spam_score == 0.0


def test_classify_batch_empty_list(model):
    assert model.classify_batch([]) == []


def test_threshold_overrides(model):
    sc = model.classify(*HAM_TEXT).spam_score
    assert model.classify(*HAM_TEXT, spam_threshold=sc, suspicious_threshold=0.0).label == "spam"
    assert model.classify(*HAM_TEXT, spam_threshold=1.0, suspicious_threshold=sc).label == "suspicious"
    with pytest.raises(ModelLoadError):
        model.classify(*HAM_TEXT, spam_threshold=0.2, suspicious_threshold=0.5)


def test_load_time_threshold_override(models_root):
    m = SpamModel.load(resolve_model_dir(models_root), spam_threshold=0.99, suspicious_threshold=0.01)
    assert m.thresholds == {"spam": 0.99, "suspicious": 0.01}


def test_decide_label_boundaries():
    assert decide_label(0.9, 0.9, 0.6) == "spam"
    assert decide_label(0.6, 0.9, 0.6) == "suspicious"
    assert decide_label(0.59, 0.9, 0.6) == "ham"


def test_classify_raw(model):
    raw = (b"From: a@b.com\r\nSubject: Win FREE money now\r\nContent-Type: text/plain\r\n\r\n"
           b"free prize click here claim money\r\n")
    p = model.classify_raw(raw)
    assert p.label == "spam"


def test_tampered_artifact_refused(fresh_artifact):
    d, _ = fresh_artifact
    with open(d / "model.joblib", "ab") as f:
        f.write(b"x")
    with pytest.raises(ModelLoadError, match="sha256"):
        SpamModel.load(d)


def test_preprocess_version_mismatch_refused(tmp_path):
    d = build_artifact(tmp_path, preprocess_version="999")
    with pytest.raises(ModelLoadError, match="preprocess_version"):
        SpamModel.load(d)


def test_missing_metadata_key(fresh_artifact):
    d, _ = fresh_artifact
    meta = json.loads((d / "metadata.json").read_text())
    del meta["artifact_sha256"]
    (d / "metadata.json").write_text(json.dumps(meta))
    with pytest.raises(ModelLoadError):
        SpamModel.load(d)


def test_sklearn_version_warning(tmp_path, caplog):
    d = build_artifact(tmp_path, sklearn_version="0.0.1")
    with caplog.at_level("WARNING", logger="spamfilter.inference"):
        SpamModel.load(d)
    assert "sklearn version differs" in caplog.text


def test_uses_preprocess_entrypoint(model, monkeypatch):
    seen = []
    orig = preprocess.build_model_input
    monkeypatch.setattr(preprocess, "build_model_input", lambda *a, **k: (seen.append(a), orig(*a, **k))[1])
    model.classify("subj", "<p>hello</p>", True)
    assert seen == [("subj", "<p>hello</p>", True)]


# ---------------------------------------------------------------- short-message policy
POLICY = {"max_tokens": 4, "require_no_url": True, "thresholds": {"spam": 1.0, "suspicious": 1.0}}
SHORT = "free prize claim now"           # 4 tokens, scores as spam under normal thresholds
SHORT5 = "free prize claim now click"    # 5 tokens -> over the limit
LONG = "free prize click here claim money now win"


@pytest.fixture()
def pmodel(tmp_path):
    return SpamModel.load(build_artifact(tmp_path, short_message_policy=POLICY))


def test_short_no_url_uses_policy(pmodel):
    p = pmodel.classify(None, SHORT)
    assert p.applied_policy == "short_message" and p.label == "ham" and p.spam_score > 0.9


def test_boundary_exactly_max_tokens(pmodel):
    assert pmodel.classify(None, SHORT).applied_policy == "short_message"
    p5 = pmodel.classify(None, SHORT5)
    assert p5.applied_policy == "default" and p5.label == "spam"


def test_short_with_url_uses_normal(pmodel):
    p = pmodel.classify(None, "free prize http://x.com")  # 4 tokens incl. urltoken
    assert p.applied_policy == "default"


def test_require_no_url_false_applies_to_urls(tmp_path):
    pol = {**POLICY, "require_no_url": False}
    m = SpamModel.load(build_artifact(tmp_path, short_message_policy=pol))
    assert m.classify(None, "free prize http://x.com").applied_policy == "short_message"


def test_long_uses_normal(pmodel):
    p = pmodel.classify(None, LONG)
    assert p.applied_policy == "default" and p.label == "spam"


def test_empty_stays_default_ham(pmodel):
    p = pmodel.classify(None, "")
    assert (p.label, p.spam_score, p.applied_policy) == ("ham", 0.0, "default")


@pytest.mark.parametrize("bad", [
    {"max_tokens": 0, "thresholds": {"spam": 0.9, "suspicious": 0.8}},
    {"max_tokens": "8", "thresholds": {"spam": 0.9, "suspicious": 0.8}},
    {"max_tokens": 8, "thresholds": {"spam": 0.5, "suspicious": 0.8}},
    {"max_tokens": 8, "thresholds": {"spam": 1.5, "suspicious": 0.8}},
    {"max_tokens": 8, "thresholds": {"spam": 0.9}},
    {"max_tokens": 8, "require_no_url": "yes", "thresholds": {"spam": 0.9, "suspicious": 0.8}},
    {"thresholds": {"spam": 0.9, "suspicious": 0.8}},
    "nonsense",
])
def test_invalid_policy_refused(tmp_path, bad):
    d = build_artifact(tmp_path, short_message_policy=bad)
    with pytest.raises(ModelLoadError, match="short_message_policy"):
        SpamModel.load(d)


def test_overrides_do_not_touch_policy(tmp_path):
    d = build_artifact(tmp_path, short_message_policy=POLICY)
    m = SpamModel.load(d, spam_threshold=0.01, suspicious_threshold=0.0)
    assert m.short_policy["thresholds"] == {"spam": 1.0, "suspicious": 1.0}
    assert m.classify(None, SHORT).label == "ham"          # policy still applies
    assert m.classify(None, LONG).label == "spam"
    assert m.classify(None, SHORT, spam_threshold=0.0, suspicious_threshold=0.0).label == "ham"


def test_old_artifact_unchanged(model):
    assert model.short_policy is None
    p = model.classify(None, SHORT)
    assert p.applied_policy == "default" and p.label == "spam"
