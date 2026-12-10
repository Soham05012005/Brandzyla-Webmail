from __future__ import annotations

from starlette.exceptions import HTTPException as StarletteHTTPException


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


class PayloadTooLarge(StarletteHTTPException):
    """Subclasses HTTPException so FastAPI's body parsing re-raises it unchanged."""

    def __init__(self) -> None:
        super().__init__(413, "request body too large")


STATUS_CODES = {
    400: "bad_request",
    401: "unauthorized", 404: "not_found", 405: "method_not_allowed",
    413: "payload_too_large", 415: "unsupported_media_type", 422: "validation_error",
    503: "model_unavailable",
}


def error_body(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message}}
