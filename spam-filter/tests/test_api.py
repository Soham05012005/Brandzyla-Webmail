import io
import json
import logging

import pytest
from fastapi.testclient import TestClient

from spamfilter.service.app import create_app
from spamfilter.service.config import ConfigError, Settings
from spamfilter.service.obs import JsonFormatter

from conftest import SPAM_TEXT, HAM_TEXT, build_artifact

KEY = {"X-API-Key": "k1"}


def make(models_root, tmp_path, **kw):
    base = dict(model_dir=str(models_root), api_keys=("k1", "k2"), env="production",
                feedback_path=str(tmp_path / "fb" / "feedback.jsonl"))
    base.update(kw)
    return create_app(Settings(**base))


@pytest.fixture()
def client(models_root, tmp_path):
    with TestClient(make(models_root, tmp_path)) as c:
        yield c


def spam_payload(**kw):
    return {"message_id": "m1", "subject": SPAM_TEXT[0], "body": SPAM_TEXT[1], **kw}


def test_classify_happy(client):
    r = client.post("/v1/classify", json=spam_payload(), headers=KEY)
    assert r.status_code == 200
    j = r.json()
    assert j["message_id"] == "m1" and j["label"] == "spam"
    assert j["thresholds"] == {"spam": 0.9, "suspicious": 0.6}
    assert j["model_version"] == "spam-20260101-test123"
    assert j["spam_score"] == round(j["spam_score"], 4)
    assert r.headers["x-request-id"]


def test_classify_ham_html_and_formats(client):
    r = client.post("/v1/classify", headers=KEY, json={
        "body": f"<html><body><p>{HAM_TEXT[1]}</p></body></html>", "subject": HAM_TEXT[0],
        "body_format": "html"})
    assert r.status_code == 200 and r.json()["label"] == "ham" and r.json()["message_id"] is None
    assert client.post("/v1/classify", headers=KEY, json={"body": "x", "body_format": "pdf"}).status_code == 422


def test_empty_body_is_ham(client):
    j = client.post("/v1/classify", headers=KEY, json={"body": ""}).json()
    assert j["label"] == "ham" and j["spam_score"] == 0.0


def test_auth(client):
    assert client.post("/v1/classify", json=spam_payload()).status_code == 401
    r = client.post("/v1/classify", json=spam_payload(), headers={"X-API-Key": "nope"})
    assert r.status_code == 401
    assert r.json() == {"error": {"code": "unauthorized", "message": "missing or invalid API key"}}
    assert client.post("/v1/classify", json=spam_payload(), headers={"X-API-Key": "k2"}).status_code == 200
    for path in ("/v1/model",):
        assert client.get(path).status_code == 401
    assert client.post("/v1/feedback", json={"message_id": "a", "user_label": "spam"}).status_code == 401
    assert client.post("/v1/classify/batch", json={"messages": [{"body": "x"}]}).status_code == 401


def test_open_endpoints_need_no_auth(client):
    assert client.get("/healthz").status_code == 200
    assert client.get("/readyz").status_code == 200
    assert client.get("/metrics").status_code == 200


def test_batch(client):
    msgs = [spam_payload(message_id="a"),
            {"message_id": "b", "subject": HAM_TEXT[0], "body": HAM_TEXT[1]}]
    r = client.post("/v1/classify/batch", json={"messages": msgs}, headers=KEY)
    assert r.status_code == 200
    res = r.json()["results"]
    assert [x["message_id"] for x in res] == ["a", "b"]
    assert [x["label"] for x in res] == ["spam", "ham"]


def test_batch_limits(models_root, tmp_path):
    with TestClient(make(models_root, tmp_path, max_batch=2)) as c:
        ok = c.post("/v1/classify/batch", headers=KEY, json={"messages": [{"body": "a"}] * 2})
        assert ok.status_code == 200
        big = c.post("/v1/classify/batch", headers=KEY, json={"messages": [{"body": "a"}] * 3})
        assert big.status_code == 422 and big.json()["error"]["code"] == "batch_too_large"
        empty = c.post("/v1/classify/batch", headers=KEY, json={"messages": []})
        assert empty.status_code == 422


def test_size_limit_content_length(models_root, tmp_path):
    with TestClient(make(models_root, tmp_path, max_request_bytes=500)) as c:
        r = c.post("/v1/classify", headers=KEY, json={"body": "x" * 2000})
        assert r.status_code == 413
        assert r.json()["error"]["code"] == "payload_too_large"
        # small request still fine
        assert c.post("/v1/classify", headers=KEY, json={"body": "x" * 10}).status_code == 200


def test_size_limit_enforced_on_streamed_body(models_root, tmp_path):
    """No Content-Length (chunked): limit must be enforced while reading."""
    with TestClient(make(models_root, tmp_path, max_request_bytes=500)) as c:
        def gen():
            for _ in range(10):
                yield b'{"body": "' + b"x" * 200 + b'"}'
        r = c.post("/v1/classify", headers={**KEY, "Content-Type": "application/json"}, content=gen())
        assert r.status_code == 413


def test_field_max_length(client):
    r = client.post("/v1/classify", headers=KEY, json={"body": "x", "message_id": "m" * 300})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


def test_validation_error_does_not_echo_input(client):
    r = client.post("/v1/classify", headers=KEY, json={"body": 12345, "subject": "SECRETSUBJECT" * 1000})
    assert r.status_code == 422
    assert "SECRETSUBJECT" not in r.text


def test_raw_mime(client):
    raw = (b"From: spammer@example.com\r\nSubject: Win FREE money now\r\n"
           b"Content-Type: text/plain\r\n\r\nfree prize click here claim money\r\n")
    r = client.post("/v1/classify/raw", content=raw,
                    headers={**KEY, "Content-Type": "message/rfc822", "X-Message-Id": "raw-1"})
    assert r.status_code == 200
    assert r.json()["label"] == "spam" and r.json()["message_id"] == "raw-1"
    bad = client.post("/v1/classify/raw", content=raw, headers={**KEY, "Content-Type": "text/plain"})
    assert bad.status_code == 415


def test_raw_mime_garbage_does_not_500(client):
    r = client.post("/v1/classify/raw", content=b"\xff\xfe\x00garbage",
                    headers={**KEY, "Content-Type": "message/rfc822"})
    assert r.status_code == 200


def test_feedback_written(client, tmp_path):
    path = tmp_path / "fb" / "feedback.jsonl"
    r = client.post("/v1/feedback", headers=KEY, json={
        "message_id": "m9", "user_label": "ham", "predicted_label": "spam",
        "spam_score": 0.95, "model_version": "v1"})
    assert r.status_code == 202
    client.post("/v1/feedback", headers=KEY, json={"message_id": "m10", "user_label": "spam",
                                                   "subject": "s", "body": "consented content"})
    lines = [json.loads(x) for x in path.read_text().splitlines()]
    assert len(lines) == 2
    assert lines[0]["message_id"] == "m9" and lines[0]["user_label"] == "ham" and "ts" in lines[0]
    assert "body" not in lines[0] and "subject" not in lines[0]  # content only if provided
    assert lines[1]["body"] == "consented content"


def test_feedback_validation(client):
    assert client.post("/v1/feedback", headers=KEY,
                       json={"message_id": "m", "user_label": "maybe"}).status_code == 422


def test_feedback_threadsafe(client, tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    def post(i):
        return client.post("/v1/feedback", headers=KEY, json={"message_id": f"m{i}", "user_label": "spam"}).status_code
    with ThreadPoolExecutor(8) as ex:
        assert set(ex.map(post, range(40))) == {202}
    lines = (tmp_path / "fb" / "feedback.jsonl").read_text().splitlines()
    assert len(lines) == 40 and all(json.loads(x) for x in lines)


def test_model_endpoint(client):
    j = client.get("/v1/model", headers=KEY).json()
    assert j["model_version"] == "spam-20260101-test123"
    assert j["thresholds"] == {"spam": 0.9, "suspicious": 0.6}
    assert j["metrics_test"] == {"roc_auc": 1.0} and j["created_at"]


def test_threshold_override_via_settings(models_root, tmp_path):
    with TestClient(make(models_root, tmp_path, spam_threshold=0.9999, suspicious_threshold=0.0001)) as c:
        j = c.post("/v1/classify", headers=KEY, json=spam_payload()).json()
        assert j["thresholds"] == {"spam": 0.9999, "suspicious": 0.0001}
        assert j["label"] in ("spam", "suspicious")
        assert c.get("/v1/model", headers=KEY).json()["thresholds"]["spam"] == 0.9999


def test_readyz_503_when_model_missing(tmp_path):
    with TestClient(make(tmp_path / "nothing", tmp_path)) as c:
        assert c.get("/healthz").status_code == 200
        assert c.get("/readyz").status_code == 503
        r = c.post("/v1/classify", headers=KEY, json={"body": "x"})
        assert r.status_code == 503 and r.json()["error"]["code"] == "model_unavailable"


def test_service_refuses_tampered_model(tmp_path):
    d = build_artifact(tmp_path)
    (d / "model.joblib").write_bytes(b"evil")
    with TestClient(make(tmp_path, tmp_path)) as c:
        assert c.get("/readyz").status_code == 503


def test_production_requires_api_keys(models_root, tmp_path):
    with pytest.raises(ConfigError):
        create_app(Settings(model_dir=str(models_root), env="production", api_keys=()))


def test_settings_from_env():
    s = Settings.from_env({"SPAMFILTER_ENV": "development", "SPAMFILTER_MAX_BATCH": "7",
                           "SPAMFILTER_API_KEYS": " a, b ,,", "SPAMFILTER_SPAM_THRESHOLD": "0.8"})
    assert s.api_keys == ("a", "b") and s.max_batch == 7 and s.spam_threshold == 0.8
    with pytest.raises(ConfigError):
        Settings.from_env({})  # production default, no keys
    with pytest.raises(ConfigError):
        Settings.from_env({"SPAMFILTER_ENV": "development", "SPAMFILTER_MAX_BATCH": "abc"})
    with pytest.raises(ConfigError):
        Settings.from_env({"SPAMFILTER_ENV": "development", "SPAMFILTER_SPAM_THRESHOLD": "2"})


def test_development_without_keys_allows_and_warns_once(models_root, tmp_path, caplog):
    app = create_app(Settings(model_dir=str(models_root), env="development", api_keys=(),
                              feedback_path=str(tmp_path / "f.jsonl")))
    with caplog.at_level("WARNING", logger="spamfilter.service"):
        with TestClient(app) as c:
            assert c.post("/v1/classify", json={"body": "x"}).status_code == 200
            assert c.post("/v1/classify", json={"body": "x"}).status_code == 200
    assert sum("NOT authenticated" in r.getMessage() for r in caplog.records) == 1


def test_request_id_propagated(client):
    r = client.get("/healthz", headers={"X-Request-Id": "abc-123"})
    assert r.headers["x-request-id"] == "abc-123"
    r = client.get("/healthz", headers={"X-Request-Id": "bad id with spaces\n"})
    assert r.headers["x-request-id"] != "bad id with spaces"


def test_unknown_route_and_method_use_error_envelope(client):
    r = client.get("/nope")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
    r = client.get("/v1/classify", headers=KEY)
    assert r.status_code == 405 and r.json()["error"]["code"] == "method_not_allowed"


def test_internal_error_does_not_leak(models_root, tmp_path, monkeypatch):
    app = make(models_root, tmp_path)
    with TestClient(app, raise_server_exceptions=False) as c:
        monkeypatch.setattr(app.state.model, "classify", lambda *a, **k: 1 / 0)
        r = c.post("/v1/classify", headers=KEY, json={"body": "x"})
        assert r.status_code == 500
        assert r.json() == {"error": {"code": "internal_error", "message": "internal server error"}}
        assert "Traceback" not in r.text and "division" not in r.text


def test_metrics_endpoint(client):
    client.post("/v1/classify", headers=KEY, json=spam_payload())
    client.post("/v1/classify", headers={"X-API-Key": "bad"}, json=spam_payload())
    text = client.get("/metrics").text
    assert 'spamfilter_http_requests_total{endpoint="/v1/classify",method="POST",status="200"} 1.0' in text
    assert 'status="401"' in text
    assert 'spamfilter_predictions_total{label="spam",policy="default"} 1.0' in text
    assert "spamfilter_spam_score_bucket" in text
    assert "spamfilter_http_request_duration_seconds_bucket" in text
    assert 'spamfilter_model_info{model_version="spam-20260101-test123"} 1.0' in text


def test_no_content_in_logs(models_root, tmp_path, caplog):
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger("spamfilter")
    root.addHandler(handler)
    secrets = ["TOPSECRETSUBJECT", "TOPSECRETBODYWORDS", "secret.sender@evil.example"]
    try:
        with caplog.at_level("DEBUG", logger="spamfilter"):
            with TestClient(make(models_root, tmp_path, log_level="DEBUG")) as c:
                c.post("/v1/classify", headers=KEY, json={
                    "message_id": "log-1", "subject": secrets[0], "body": secrets[1], "sender": secrets[2]})
                c.post("/v1/classify/batch", headers=KEY, json={"messages": [
                    {"subject": secrets[0], "body": secrets[1]}]})
                c.post("/v1/classify/raw", headers={**KEY, "Content-Type": "message/rfc822"},
                       content=f"From: {secrets[2]}\r\nSubject: {secrets[0]}\r\n\r\n{secrets[1]}".encode())
                c.post("/v1/feedback", headers=KEY, json={"message_id": "log-1", "user_label": "spam",
                                                          "body": secrets[1]})
                c.post("/v1/classify", headers=KEY, json={"body": 5, "subject": secrets[0]})  # 422
    finally:
        root.removeHandler(handler)
    out = stream.getvalue() + caplog.text + "".join(str(r.__dict__) for r in caplog.records)
    for s in secrets:
        assert s not in out and s.lower() not in out.lower()
    lines = [json.loads(l) for l in stream.getvalue().splitlines() if '"msg": "request"' in l]
    first = next(l for l in lines if l.get("message_id") == "log-1" and l["path"] == "/v1/classify")
    assert {"request_id", "status", "latency_ms", "label", "score", "model_version"} <= first.keys()


def test_batch_101_default_limit(models_root, tmp_path):
    with TestClient(make(models_root, tmp_path)) as c:
        r = c.post("/v1/classify/batch", headers=KEY, json={"messages": [{"body": "a"}] * 101})
        assert r.status_code == 422 and r.json()["error"]["code"] == "batch_too_large"


def test_applied_policy_in_api_and_model_endpoint(models_root, tmp_path):
    pol = {"max_tokens": 4, "require_no_url": True, "thresholds": {"spam": 1.0, "suspicious": 1.0}}
    root = tmp_path / "pm"
    build_artifact(root, short_message_policy=pol)
    with TestClient(make(root, tmp_path, spam_threshold=0.5, suspicious_threshold=0.1)) as c:
        j = c.post("/v1/classify", headers=KEY, json={"body": "free prize claim now"}).json()
        assert j["applied_policy"] == "short_message" and j["label"] == "ham"
        j = c.post("/v1/classify", headers=KEY, json={"body": "free prize click here claim money now win"}).json()
        assert j["applied_policy"] == "default" and j["label"] == "spam"
        assert c.get("/v1/model", headers=KEY).json()["short_message_policy"] == pol
        assert 'policy="short_message"' in c.get("/metrics").text
    with TestClient(make(models_root, tmp_path)) as c:  # old artifact
        assert c.get("/v1/model", headers=KEY).json()["short_message_policy"] is None
        assert c.post("/v1/classify", headers=KEY, json={"body": "free prize"}).json()["applied_policy"] == "default"
