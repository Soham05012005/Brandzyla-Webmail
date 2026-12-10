"""Environment-driven configuration (plain os.environ, no extra dependency)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Mapping

from ..model import MIN_DOCS_FLOOR


class ConfigError(RuntimeError):
    pass


def _int(env: Mapping[str, str], name: str, default: int | None) -> int | None:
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


@dataclass(frozen=True)
class Settings:
    model_dir: str = "models"
    api_keys: tuple[str, ...] = field(default=(), repr=False)  # never print keys
    env: str = "production"
    min_docs: int | None = None  # may only raise the artifact's own minimum; never below the floor
    max_request_bytes: int = 8192
    log_level: str = "INFO"

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    def validate(self) -> None:
        if self.env not in ("production", "development"):
            raise ConfigError("SMARTCOMPOSE_ENV must be 'production' or 'development'")
        if self.is_production and not self.api_keys:
            raise ConfigError("SMARTCOMPOSE_API_KEYS is required when SMARTCOMPOSE_ENV=production")
        if self.min_docs is not None and self.min_docs < MIN_DOCS_FLOOR:
            raise ConfigError(f"SMARTCOMPOSE_MIN_DOCS must be >= {MIN_DOCS_FLOOR}")

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        env = os.environ if env is None else env
        keys = tuple(k.strip() for k in env.get("SMARTCOMPOSE_API_KEYS", "").split(",") if k.strip())
        s = cls(
            model_dir=env.get("SMARTCOMPOSE_MODEL_DIR", "models"),
            api_keys=keys,
            env=env.get("SMARTCOMPOSE_ENV", "production").strip().lower(),
            min_docs=_int(env, "SMARTCOMPOSE_MIN_DOCS", None),
            max_request_bytes=_int(env, "SMARTCOMPOSE_MAX_REQUEST_BYTES", 8192),
            log_level=env.get("SMARTCOMPOSE_LOG_LEVEL", "INFO").upper(),
        )
        s.validate()
        return s
