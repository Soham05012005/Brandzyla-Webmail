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
    logger = logging.getLogger("smartcompose")
    logger.setLevel(level if level in logging._nameToLevel else "INFO")
    if not any(getattr(h, "_smartcompose", False) for h in logger.handlers):
        h = logging.StreamHandler(sys.stderr)
        h.setFormatter(JsonFormatter())
        h._smartcompose = True  # type: ignore[attr-defined]
        logger.addHandler(h)


class Metrics:
    """Counts, latencies and status codes only. Never receives prefix, subject or suggestion text."""

    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self.requests = Counter(
            "smartcompose_http_requests_total", "HTTP requests",
            ["endpoint", "method", "status"], registry=self.registry)
        self.latency = Histogram(
            "smartcompose_http_request_duration_seconds", "Request latency",
            ["endpoint"], registry=self.registry,
            buckets=(0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1))
        self.suggestions = Counter(
            "smartcompose_suggestions_total", "Suggest calls by outcome and kind",
            ["outcome", "kind"], registry=self.registry)
        self.scores = Histogram(
            "smartcompose_suggestion_score", "Confidence of returned suggestions", registry=self.registry,
            buckets=(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0))
        self.lengths = Histogram(
            "smartcompose_suggestion_length_chars", "Length of returned suggestions", registry=self.registry,
            buckets=(2, 4, 8, 12, 16, 24, 32, 48, 64, 100))
        self.model_info = Gauge(
            "smartcompose_model_info", "Loaded model (value is always 1)",
            ["model_version"], registry=self.registry)

    def observe_suggestion(self, kind: str, text: str | None, score: float | None) -> None:
        self.suggestions.labels("shown" if text else "none", kind).inc()
        if text:
            self.scores.observe(score or 0.0)
            self.lengths.observe(len(text))
