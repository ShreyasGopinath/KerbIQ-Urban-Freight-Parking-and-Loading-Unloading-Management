# KerbIQ API on a Hugging Face Docker Space (free CPU: 2 vCPU, 16 GB RAM).
# Spaces run the container as user 1000 and route traffic to port 7860.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PROJECT_ENVIRONMENT=/opt/venv
RUN pip install --no-cache-dir "uv>=0.13,<0.14" && useradd --create-home --uid 1000 user
WORKDIR /app/services/sim
COPY services/sim/pyproject.toml services/sim/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project && rm -rf /root/.cache
COPY services/sim/kerbiq ./kerbiq
COPY services/sim/data/processed ./data/processed
COPY config /app/config
COPY scenarios /app/scenarios
COPY docs /app/docs
COPY demo /app/demo
# runs/ is temporary on free Spaces: the demo snapshot unpacks into it on every start.
RUN mkdir -p /app/runs && chown -R user /app/runs
ENV PATH=/opt/venv/bin:$PATH PYTHONPATH=/app/services/sim
USER user
EXPOSE 7860
CMD ["uvicorn", "kerbiq.api:app", "--host", "0.0.0.0", "--port", "7860", "--timeout-keep-alive", "75"]
