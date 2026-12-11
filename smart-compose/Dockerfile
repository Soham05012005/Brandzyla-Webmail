# syntax=docker/dockerfile:1
# The trained artifact (models/<version>/{vocab.json,ngrams.npz,metadata.json} + models/LATEST) is
# committed to the repo and baked into the image. Mount a newer one and set SMARTCOMPOSE_MODEL_DIR to override.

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
    SMARTCOMPOSE_ENV=production \
    SMARTCOMPOSE_MODEL_DIR=/app/models
RUN useradd --system --uid 10001 --no-create-home app && mkdir -p /app && chown -R app /app
COPY --from=build /opt/venv /opt/venv
WORKDIR /app
COPY models ./models
USER app
EXPOSE 8790
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8790/readyz', timeout=2).status==200 else 1)"
# SMARTCOMPOSE_API_KEYS must be supplied at runtime (production refuses to start without it).
# Each worker loads its own copy of the model (well under 10 MB of RAM); tune WEB_CONCURRENCY to cores.
CMD ["sh", "-c", "exec uvicorn smartcompose.service.app:app --host 0.0.0.0 --port 8790 --workers ${WEB_CONCURRENCY:-1} --proxy-headers --forwarded-allow-ips='*'"]
