import io
import json
import logging

import pytest
from fastapi.testclient import TestClient

from smartcompose.service.app import create_app
from smartcompose.service.config import ConfigError, Settings
from smartcompose.service.obs import JsonFormatter

from conftest import build_test_artifact

KEY = {"X-API-Key": "k1"}
PREFIX = "Thanks for the update. Let me kn"


def make(models_root, **kw):
    base = dict(model_dir=str(models_root), api_keys=("k1", "k2"), env="production")
    base.update(kw)
    return create_app(Settings(**base))


@pytest.fixture()
def client(models_root):
    with TestClient(make(models_root)) as c:
        yield c


def test_suggest_happy_path(client):
    r = client.post("/v1/suggest", json={"prefix": PREFIX, "subject": "Q3 report", "max_words": 6}, headers=KEY)
    assert r.status_code == 200
    j = r.json()
    assert set(j) == {"suggestion", "score", "model_version"}
    assert j["model_version"] == "compose-20260101-test123"
    assert j["suggestion"] is None or (j["suggestion"].strip() and "\n" not in j["suggestion"] and 0 <= j["score"] <= 1)
    assert r.headers["x-request-id"]


def test_suggestion_and_null_shapes(models_root):
    with TestClient(make(models_root)) as c:
        c.app.state.model.thresholds = {k: (0.0, 0.0) for k in ("next", "complete", "exact")}
        j = c.post("/v1/suggest", json={"prefix": PREFIX}, headers=KEY).json()
        assert j["suggestion"].startswith("ow ") and isinstance(j["score"], float)
        j = c.post("/v1/suggest", json={"prefix": "x"}, headers=KEY).json()
        assert j["suggestion"] is None and j["score"] is None


def test_long_prefix_uses_tail(client):
    r = client.post("/v1/suggest", json={"prefix": "lorem ipsum " * 300 + PREFIX}, headers=KEY)
    assert r.status_code == 200


def test_auth(client):
    body = {"prefix": PREFIX}
    assert client.post("/v1/suggest", json=body).status_code == 401
    r = client.post("/v1/suggest", json=body, headers={"X-API-Key": "nope"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "unauthorized"
    assert client.post("/v1/suggest", json=body, headers={"X-API-Key": "k2"}).status_code == 200
    assert client.get("/v1/model").status_code == 401
    assert client.get("/v1/model", headers=KEY).status_code == 200


@pytest.mark.parametrize("body", [
    {}, {"prefix": 5}, {"prefix": None}, {"prefix": "x", "max_words": 0}, {"prefix": "x", "max_words": 11},
    {"prefix": "x", "max_words": "6"}, {"prefix": "x", "subject": "s" * 201}, {"prefix": "x" * 8001},
])
def test_validation_errors_are_400_and_never_echo_input(client, body):
    r = client.post("/v1/suggest", json=body, headers=KEY)
    assert r.status_code == 400
    j = r.json()
    assert j["error"]["code"] == "bad_request"
    assert "xxxx" not in r.text


def test_malformed_json_is_400(client):
    r = client.post("/v1/suggest", content=b"{nope", headers={**KEY, "Content-Type": "application/json"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "bad_request"


def test_too_large_is_413(client):
    r = client.post("/v1/suggest", json={"prefix": "a" * 9000}, headers=KEY)
    assert r.status_code == 413 and r.json()["error"]["code"] == "payload_too_large"


def test_unknown_route_and_method(client):
    assert client.get("/nope", headers=KEY).status_code == 404
    assert client.get("/v1/suggest", headers=KEY).status_code == 405


def test_probes_and_metrics(client):
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/readyz").json()["status"] == "ready"
    client.post("/v1/suggest", json={"prefix": PREFIX}, headers=KEY)
    m = client.get("/metrics").text
    assert "smartcompose_http_requests_total" in m and "smartcompose_suggestions_total" in m
    assert "Thanks" not in m and "Let me" not in m
    info = client.get("/v1/model", headers=KEY).json()
    assert info["model_version"] == "compose-20260101-test123" and info["min_docs"] >= 10


def test_503_when_model_missing(tmp_path):
    with TestClient(make(tmp_path)) as c:  # empty dir: no LATEST
        assert c.get("/readyz").status_code == 503
        r = c.post("/v1/suggest", json={"prefix": PREFIX}, headers=KEY)
        assert r.status_code == 503 and r.json()["error"]["code"] == "model_unavailable"


def test_tampered_model_makes_service_unready(tmp_path):
    d = build_test_artifact(tmp_path)
    with open(d / "ngrams.npz", "ab") as f:
        f.write(b"x")
    with TestClient(make(tmp_path)) as c:
        assert c.get("/readyz").status_code == 503


def test_production_requires_keys_dev_does_not(models_root):
    with pytest.raises(ConfigError):
        create_app(Settings(model_dir=str(models_root), api_keys=(), env="production"))
    with TestClient(create_app(Settings(model_dir=str(models_root), api_keys=(), env="development"))) as c:
        assert c.post("/v1/suggest", json={"prefix": PREFIX}).status_code == 200
    with pytest.raises(ConfigError):
        Settings(env="staging").validate()


def test_settings_from_env():
    s = Settings.from_env({"SMARTCOMPOSE_ENV": "development", "SMARTCOMPOSE_MIN_DOCS": "40",
                           "SMARTCOMPOSE_API_KEYS": "a, b"})
    assert s.min_docs == 40 and s.api_keys == ("a", "b") and not s.is_production
    with pytest.raises(ConfigError):
        Settings.from_env({"SMARTCOMPOSE_ENV": "development", "SMARTCOMPOSE_MIN_DOCS": "9"})
    with pytest.raises(ConfigError):
        Settings.from_env({"SMARTCOMPOSE_ENV": "production"})
    assert "k1" not in repr(Settings(api_keys=("k1",)))


def test_never_logs_content(models_root, caplog):
    secret_prefix = "Thanks for the update. My secret passphrase is hunter2 and Let me kn"
    subject = "TOPSECRET-SUBJECT-XYZ"
    caplog.set_level(logging.DEBUG, logger="smartcompose")
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logging.getLogger("smartcompose").addHandler(handler)
    try:
        with TestClient(make(models_root, log_level="DEBUG")) as c:
            c.app.state.model.thresholds = {k: (0.0, 0.0) for k in ("next", "complete", "exact")}
            ok = c.post("/v1/suggest", json={"prefix": secret_prefix, "subject": subject}, headers=KEY)
            suggestion = ok.json()["suggestion"]
            c.post("/v1/suggest", json={"prefix": secret_prefix, "max_words": 99, "subject": subject}, headers=KEY)
            c.post("/v1/suggest", json={"prefix": secret_prefix * 200}, headers=KEY)  # 413
            c.post("/v1/suggest", content=b'{"prefix": "hunter2"', headers={**KEY, "Content-Type": "application/json"})
            metrics = c.get("/metrics").text
    finally:
        logging.getLogger("smartcompose").removeHandler(handler)
    logged = stream.getvalue() + "\n".join(r.getMessage() + json.dumps(getattr(r, "fields", {}), default=str)
                                           for r in caplog.records)
    assert suggestion and "request" in logged
    for needle in ("hunter2", "secret passphrase", subject, "Let me kn", suggestion.strip(), "update"):
        assert needle not in logged, needle
        assert needle not in metrics, needle
