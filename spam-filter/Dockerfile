# syntax=docker/dockerfile:1
# NOTE: models/*/model.joblib is gitignored. Build with the artifact present in ./models
# (models/<version>/{model.joblib,metadata.json} + models/LATEST), or mount/bake it from your
# model registry and set SPAMFILTER_MODEL_DIR.

FROM python:3.13-slim AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
COPY requirements.txt .
RUN python -m venv /opt/venv && /opt/venv/bin/pip install -r requirements.txt
COPY pyproject.toml ./
COPY src ./src
RUN /opt/venv/bin/pip install --no-deps .

FROM python:3.13-slim
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    SPAMFILTER_ENV=production \
    SPAMFILTER_MODEL_DIR=/app/models \
    SPAMFILTER_FEEDBACK_PATH=/data/feedback/feedback.jsonl
RUN useradd --system --uid 10001 --no-create-home app \
    && mkdir -p /app /data/feedback && chown -R app /data
COPY --from=build /opt/venv /opt/venv
WORKDIR /app
COPY models ./models
USER app
VOLUME ["/data/feedback"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/readyz', timeout=2).status==200 else 1)"
# SPAMFILTER_API_KEYS must be supplied at runtime (production refuses to start without it).
# Each worker loads its own copy of the model; tune WEB_CONCURRENCY to cores/memory.
CMD ["sh", "-c", "exec uvicorn spamfilter.service.app:app --host 0.0.0.0 --port 8000 --workers ${WEB_CONCURRENCY:-1} --proxy-headers --forwarded-allow-ips='*'"]
