# KerbIQ API (FastAPI + simulation engine). Build context: repository root.
#   docker build -f services/sim/Dockerfile -t kerbiq-api .
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PROJECT_ENVIRONMENT=/opt/venv
RUN pip install --no-cache-dir "uv>=0.13,<0.14"
WORKDIR /app/services/sim

# Dependencies first (cached layer), exactly as locked.
COPY services/sim/pyproject.toml services/sim/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project && rm -rf /root/.cache

# Code, model inputs and the files the API serves.
COPY services/sim/kerbiq ./kerbiq
COPY services/sim/data/processed ./data/processed
COPY config /app/config
COPY scenarios /app/scenarios
COPY docs/ASSUMPTIONS.md docs/VALIDATION.md /app/docs/
COPY demo /app/demo

ENV PATH=/opt/venv/bin:$PATH PYTHONPATH=/app/services/sim
# runs/ is a volume; on first start the API unpacks demo/kerbiq-demo-runs.tar.xz into it.
VOLUME /app/runs
EXPOSE 8000
RUN useradd --create-home kerbiq && mkdir -p /app/runs && chown -R kerbiq /app/runs
USER kerbiq
HEALTHCHECK --interval=10s --timeout=3s --start-period=30s --retries=6 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/health').status==200 else 1)"
# Keep-alive 75 s (uvicorn default 5 s): behind Docker Desktop's port proxy, a server-side idle
# close is not always passed to the client, which then reuses a dead connection and hangs.
CMD ["uvicorn", "kerbiq.api:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-keep-alive", "75"]
