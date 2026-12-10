"""FastAPI app. Endpoints are sync `def` so CPU-bound predict runs in the threadpool."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException

from ..inference import MailInput, ModelLoadError, SpamModel, resolve_model_dir
from .config import Settings
from .errors import STATUS_CODES, AppError, error_body
from .feedback import FeedbackStore
from .middleware import RequestMiddleware
from .obs import Metrics, setup_logging
from .schemas import (BatchRequest, BatchResponse, ClassifyRequest, ClassifyResponse,
                      FeedbackRequest, FeedbackResponse, Thresholds)
from .security import require_api_key

log = logging.getLogger("spamfilter.service")
_HTML = {"text": False, "html": True, "auto": None}


def _model(request: Request) -> SpamModel:
    m = request.app.state.model
    if m is None:
        raise AppError(503, "model_unavailable", "model not loaded")
    return m


def _response(m: SpamModel, message_id, pred, metrics: Metrics) -> ClassifyResponse:
    metrics.observe_prediction(pred.label, pred.spam_score, pred.applied_policy)
    return ClassifyResponse(
        message_id=message_id, label=pred.label, spam_score=round(pred.spam_score, 4),
        model_version=pred.model_version, thresholds=Thresholds(**m.thresholds),
        applied_policy=pred.applied_policy)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    settings.validate()  # production without API keys -> refuse to start
    setup_logging(settings.log_level)
    metrics = Metrics()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            model_dir = resolve_model_dir(settings.model_dir)
            model = SpamModel.load(model_dir, settings.spam_threshold, settings.suspicious_threshold)
            app.state.model = model
            metrics.model_info.labels(model.model_version).set(1)
            log.info("model loaded", extra={"fields": {
                "model_version": model.model_version, "thresholds": model.thresholds}})
        except ModelLoadError as e:
            app.state.model = None
            log.error("model load failed; service will report not ready",
                      extra={"fields": {"reason": str(e)}})
        yield

    app = FastAPI(title="Spam filter", version="1.0.0", lifespan=lifespan,
                  docs_url="/docs" if not settings.is_production else None,
                  redoc_url=None, openapi_url="/openapi.json" if not settings.is_production else None)
    app.state.settings = settings
    app.state.model = None
    app.state.metrics = metrics
    app.state.feedback = FeedbackStore(settings.feedback_path)
    app.add_middleware(RequestMiddleware, max_bytes=settings.max_request_bytes, metrics=metrics)

    # ------------------------------------------------------------- errors
    @app.exception_handler(AppError)
    async def _app_error(_, exc: AppError):
        return JSONResponse(error_body(exc.code, exc.message), status_code=exc.status)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_, exc: StarletteHTTPException):
        code = STATUS_CODES.get(exc.status_code, "error")
        return JSONResponse(error_body(code, str(exc.detail)), status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_, exc: RequestValidationError):
        # Build the message from locations + messages only; never echo `input` (email content).
        parts = [".".join(str(p) for p in e["loc"] if p != "body") + ": " + e["msg"]
                 for e in exc.errors()[:5]]
        return JSONResponse(error_body("validation_error", "; ".join(parts)), status_code=422)

    # -------------------------------------------------------------- probes
    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    @app.get("/readyz")
    def readyz(request: Request):
        m = request.app.state.model
        if m is None:
            return JSONResponse({"status": "unavailable"}, status_code=503)
        return {"status": "ready", "model_version": m.model_version}

    @app.get("/metrics")
    def metrics_endpoint():  # no auth: restrict at the network layer (see README)
        return Response(generate_latest(metrics.registry), media_type=CONTENT_TYPE_LATEST)

    # ----------------------------------------------------------------- API
    @app.get("/v1/model", dependencies=[Depends(require_api_key)])
    def model_info(request: Request):
        m = _model(request)
        md = m.metadata
        return {
            "model_version": m.model_version,
            "created_at": md.get("created_at"),
            "preprocess_version": md.get("preprocess_version"),
            "thresholds": m.thresholds,
            "trained_thresholds": md.get("thresholds"),
            "threshold_policy": md.get("threshold_policy"),
            "short_message_policy": m.short_policy,
            "metrics_test": (md.get("metrics") or {}).get("test"),
        }

    @app.post("/v1/classify", response_model=ClassifyResponse, dependencies=[Depends(require_api_key)])
    def classify(req: ClassifyRequest, request: Request):
        m = _model(request)
        pred = m.classify(req.subject, req.body, _HTML[req.body_format])
        out = _response(m, req.message_id, pred, metrics)
        request.state.log_fields = {"message_id": req.message_id, "label": pred.label,
                                    "score": out.spam_score, "model_version": pred.model_version,
                                    "applied_policy": pred.applied_policy}
        return out

    @app.post("/v1/classify/batch", response_model=BatchResponse, dependencies=[Depends(require_api_key)])
    def classify_batch(req: BatchRequest, request: Request):
        m = _model(request)
        if len(req.messages) > settings.max_batch:
            raise AppError(422, "batch_too_large", f"at most {settings.max_batch} messages per batch")
        preds = m.classify_batch(
            [MailInput(x.subject, x.body, _HTML[x.body_format]) for x in req.messages])
        results = [_response(m, x.message_id, p, metrics) for x, p in zip(req.messages, preds)]
        counts: dict[str, int] = {}
        for p in preds:
            counts[p.label] = counts.get(p.label, 0) + 1
        pol: dict[str, int] = {}
        for p in preds:
            pol[p.applied_policy] = pol.get(p.applied_policy, 0) + 1
        request.state.log_fields = {"batch_size": len(preds), "labels": counts, "policies": pol,
                                    "model_version": m.model_version}
        return BatchResponse(results=results)

    @app.post("/v1/classify/raw", response_model=ClassifyResponse, dependencies=[Depends(require_api_key)])
    async def classify_raw(request: Request):
        m = _model(request)
        ctype = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if ctype != "message/rfc822":
            raise AppError(415, "unsupported_media_type", "Content-Type must be message/rfc822")
        raw = await request.body()  # size enforced by middleware
        pred = await run_in_threadpool(m.classify_raw, raw)
        mid = (request.headers.get("x-message-id") or "")[:256] or None
        out = _response(m, mid, pred, metrics)
        request.state.log_fields = {"message_id": mid, "label": pred.label,
                                    "score": out.spam_score, "model_version": pred.model_version,
                                    "applied_policy": pred.applied_policy}
        return out

    @app.post("/v1/feedback", status_code=202, response_model=FeedbackResponse,
              dependencies=[Depends(require_api_key)])
    def feedback(req: FeedbackRequest, request: Request):
        request.app.state.feedback.append(req.model_dump())
        request.state.log_fields = {"message_id": req.message_id, "user_label": req.user_label}
        return FeedbackResponse()

    return app


def __getattr__(name: str):  # lazy module-level `app` so importing never needs prod env vars
    if name == "app":
        global app
        app = create_app()
        return app
    raise AttributeError(name)
