"""Logging + Prometheus metrics. Nothing here ever receives email content."""
from __future__ import annotations

import json
import logging
import sys

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram

_STD = set(logging.makeLogRecord({}).__dict__) | {"message", "asctime", "fields"}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S") + f".{int(record.msecs):03d}Z",
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        out.update(getattr(record, "fields", {}) or {})
        if record.exc_info:
            out["exc_type"] = record.exc_info[0].__name__ if record.exc_info[0] else None
        return json.dumps(out, default=str)


def setup_logging(level: str = "INFO") -> None:
    logger = logging.getLogger("spamfilter")
    logger.setLevel(level if level in logging._nameToLevel else "INFO")
    if not any(getattr(h, "_spamfilter", False) for h in logger.handlers):
        h = logging.StreamHandler(sys.stderr)
        h.setFormatter(JsonFormatter())
        h._spamfilter = True  # type: ignore[attr-defined]
        logger.addHandler(h)


class Metrics:
    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self.requests = Counter(
            "spamfilter_http_requests_total", "HTTP requests",
            ["endpoint", "method", "status"], registry=self.registry)
        self.latency = Histogram(
            "spamfilter_http_request_duration_seconds", "Request latency",
            ["endpoint"], registry=self.registry,
            buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5))
        self.predictions = Counter(
            "spamfilter_predictions_total", "Predictions by label and policy", ["label", "policy"], registry=self.registry)
        self.scores = Histogram(
            "spamfilter_spam_score", "Spam score distribution", registry=self.registry,
            buckets=(0.01, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99, 1.0))
        self.model_info = Gauge(
            "spamfilter_model_info", "Loaded model (value is always 1)",
            ["model_version"], registry=self.registry)

    def observe_prediction(self, label: str, score: float, policy: str = "default") -> None:
        self.predictions.labels(label, policy).inc()
        self.scores.observe(score)
