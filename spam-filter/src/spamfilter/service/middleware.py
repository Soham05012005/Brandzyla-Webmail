"""Pure-ASGI middleware: request id, size limit, access log, metrics, last-resort 500."""
from __future__ import annotations

import logging
import re
import time
import traceback
import uuid

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

from .errors import PayloadTooLarge, STATUS_CODES, error_body
from .obs import Metrics

log = logging.getLogger("spamfilter.access")
_RID_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
KNOWN_PATHS = {"/healthz", "/readyz", "/metrics", "/v1/model", "/v1/classify",
               "/v1/classify/batch", "/v1/classify/raw", "/v1/feedback"}
QUIET_PATHS = {"/healthz", "/readyz", "/metrics"}


class RequestMiddleware:
    def __init__(self, app, *, max_bytes: int, metrics: Metrics):
        self.app, self.max_bytes, self.metrics = app, max_bytes, metrics

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        t0 = time.perf_counter()
        headers = Headers(scope=scope)
        rid = headers.get("x-request-id") or ""
        if not _RID_RE.match(rid):
            rid = uuid.uuid4().hex
        state = scope.setdefault("state", {})
        state["request_id"] = rid
        status = 500
        started = False
        total = 0

        async def send_w(message):
            nonlocal status, started
            if message["type"] == "http.response.start":
                started, status = True, message["status"]
                MutableHeaders(scope=message)["X-Request-Id"] = rid
            await send(message)

        async def receive_w():
            nonlocal total
            msg = await receive()
            if msg["type"] == "http.request":
                total += len(msg.get("body", b""))
                if total > self.max_bytes:
                    raise PayloadTooLarge()
            return msg

        async def respond(code: int, err: str, text: str):
            await JSONResponse(error_body(err, text), status_code=code)(scope, receive, send_w)

        cl = headers.get("content-length")
        try:
            if cl and cl.isdigit() and int(cl) > self.max_bytes:
                await respond(413, "payload_too_large", "request body too large")
            else:
                await self.app(scope, receive_w, send_w)
        except PayloadTooLarge:
            if not started:
                await respond(413, "payload_too_large", "request body too large")
        except Exception as exc:  # last resort: never leak details to the client
            frames = "".join(traceback.format_tb(exc.__traceback__)) if log.isEnabledFor(logging.DEBUG) else ""
            log.error("unhandled error", extra={"fields": {
                "request_id": rid, "path": scope["path"], "exc_type": type(exc).__name__,
                "frames": frames}})
            if not started:
                await respond(500, "internal_error", "internal server error")

        elapsed = time.perf_counter() - t0
        route = scope.get("route")
        path = scope["path"]
        endpoint = getattr(route, "path", None) or (path if path in KNOWN_PATHS else "unmatched")
        self.metrics.requests.labels(endpoint, scope["method"], str(status)).inc()
        self.metrics.latency.labels(endpoint).observe(elapsed)
        fields = {"request_id": rid, "method": scope["method"], "path": path,
                  "status": status, "latency_ms": round(elapsed * 1000, 2)}
        fields.update(state.get("log_fields", {}))
        log.log(logging.DEBUG if path in QUIET_PATHS else logging.INFO, "request",
                extra={"fields": fields})
