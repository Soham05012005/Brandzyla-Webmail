"""FastAPI app. Endpoints are sync `def` so CPU-bound prediction runs in the threadpool."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from starlette.exceptions import HTTPException as StarletteHTTPException

from ..model import ComposeModel, ModelLoadError, resolve_model_dir
from .config import Settings
from .errors import STATUS_CODES, AppError, error_body
from .middleware import RequestMiddleware
from .obs import Metrics, setup_logging
from .schemas import SuggestRequest, SuggestResponse
from .security import require_api_key

log = logging.getLogger("smartcompose.service")


def _model(request: Request) -> ComposeModel:
    m = request.app.state.model
    if m is None:
        raise AppError(503, "model_unavailable", "model not loaded")
    return m


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    settings.validate()  # production without API keys -> refuse to start
    setup_logging(settings.log_level)
    metrics = Metrics()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            model = ComposeModel.load(resolve_model_dir(settings.model_dir), min_docs=settings.min_docs)
            app.state.model = model
            metrics.model_info.labels(model.model_version).set(1)
            log.info("model loaded", extra={"fields": {
                "model_version": model.model_version,
                "min_docs": model.metadata.get("effective_min_docs")}})
        except ModelLoadError as e:
            app.state.model = None
            log.error("model load failed; service will report not ready",
                      extra={"fields": {"reason": str(e)}})
        yield

    app = FastAPI(title="Smart Compose", version="1.0.0", lifespan=lifespan,
                  docs_url="/docs" if not settings.is_production else None,
                  redoc_url=None, openapi_url="/openapi.json" if not settings.is_production else None)
    app.state.settings = settings
    app.state.model = None
    app.state.metrics = metrics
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
        # Locations + messages only; never echo `input` (it is the user's draft).
        parts = [".".join(str(p) for p in e["loc"] if p != "body") + ": " + e["msg"]
                 for e in exc.errors()[:5]]
        return JSONResponse(error_body("bad_request", "; ".join(parts)), status_code=400)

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
            "min_docs": md.get("effective_min_docs", md.get("min_docs")),
            "max_order": md.get("max_order"),
            "thresholds": md.get("thresholds"),
            "metrics_test": md.get("metrics", {}).get("test"),
        }

    @app.post("/v1/suggest", response_model=SuggestResponse, dependencies=[Depends(require_api_key)])
    def suggest(req: SuggestRequest, request: Request):
        m = _model(request)
        res = m.suggest(req.prefix[-1000:], req.max_words)
        text, score = res if res else (None, None)
        # kind is a coarse label (next / complete / exact), never content
        metrics.observe_suggestion("any", text, score)
        request.state.log_fields = {"shown": text is not None, "prefix_chars": len(req.prefix),
                                    "suggestion_chars": len(text) if text else 0,
                                    "model_version": m.model_version}
        return SuggestResponse(suggestion=text, score=score, model_version=m.model_version)

    return app


def __getattr__(name: str):  # lazy module-level `app` so importing never needs prod env vars
    if name == "app":
        global app
        app = create_app()
        return app
    raise AttributeError(name)
