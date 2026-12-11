from __future__ import annotations

import hmac
import logging

from fastapi import Request

from .errors import AppError

log = logging.getLogger("smartcompose.service")


def key_is_valid(provided: str, keys: tuple[str, ...]) -> bool:
    ok = False
    pb = provided.encode("utf-8")
    for k in keys:  # compare against every key: no early exit
        ok |= hmac.compare_digest(pb, k.encode("utf-8"))
    return ok


def require_api_key(request: Request) -> None:
    settings = request.app.state.settings
    if not settings.api_keys:
        # Only reachable in development (production refuses to start without keys).
        if not getattr(request.app.state, "warned_open", False):
            request.app.state.warned_open = True
            log.warning("no API keys configured (development): requests are NOT authenticated")
        return
    provided = request.headers.get("x-api-key")
    if not provided or not key_is_valid(provided, settings.api_keys):
        raise AppError(401, "unauthorized", "missing or invalid API key")
