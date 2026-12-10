"""Environment-driven configuration (plain os.environ, no extra dependency)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Mapping


class ConfigError(RuntimeError):
    pass


def _int(env: Mapping[str, str], name: str, default: int) -> int:
    raw = env.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        v = int(raw)
    except ValueError as e:
        raise ConfigError(f"{name} must be an integer, got {raw!r}") from e
    if v <= 0:
        raise ConfigError(f"{name} must be > 0")
    return v


def _opt_float(env: Mapping[str, str], name: str) -> float | None:
    raw = env.get(name)
    if raw is None or raw.strip() == "":
        return None
    try:
        v = float(raw)
    except ValueError as e:
        raise ConfigError(f"{name} must be a number, got {raw!r}") from e
    if not 0.0 <= v <= 1.0:
        raise ConfigError(f"{name} must be within [0, 1]")
    return v


@dataclass(frozen=True)
class Settings:
    model_dir: str = "models"
    api_keys: tuple[str, ...] = field(default=(), repr=False)  # never print keys
    env: str = "production"
    spam_threshold: float | None = None
    suspicious_threshold: float | None = None
    feedback_path: str = "feedback/feedback.jsonl"
    max_batch: int = 100
    max_request_bytes: int = 1_000_000
    log_level: str = "INFO"

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    def validate(self) -> None:
        if self.env not in ("production", "development"):
            raise ConfigError("SPAMFILTER_ENV must be 'production' or 'development'")
        if self.is_production and not self.api_keys:
            raise ConfigError("SPAMFILTER_API_KEYS is required when SPAMFILTER_ENV=production")
        if (
            self.spam_threshold is not None
            and self.suspicious_threshold is not None
            and self.suspicious_threshold > self.spam_threshold
        ):
            raise ConfigError("SPAMFILTER_SUSPICIOUS_THRESHOLD must be <= SPAMFILTER_SPAM_THRESHOLD")

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        env = os.environ if env is None else env
        keys = tuple(k.strip() for k in env.get("SPAMFILTER_API_KEYS", "").split(",") if k.strip())
        s = cls(
            model_dir=env.get("SPAMFILTER_MODEL_DIR", "models"),
            api_keys=keys,
            env=env.get("SPAMFILTER_ENV", "production").strip().lower(),
            spam_threshold=_opt_float(env, "SPAMFILTER_SPAM_THRESHOLD"),
            suspicious_threshold=_opt_float(env, "SPAMFILTER_SUSPICIOUS_THRESHOLD"),
            feedback_path=env.get("SPAMFILTER_FEEDBACK_PATH", "feedback/feedback.jsonl"),
            max_batch=_int(env, "SPAMFILTER_MAX_BATCH", 100),
            max_request_bytes=_int(env, "SPAMFILTER_MAX_REQUEST_BYTES", 1_000_000),
            log_level=env.get("SPAMFILTER_LOG_LEVEL", "INFO").upper(),
        )
        s.validate()
        return s
