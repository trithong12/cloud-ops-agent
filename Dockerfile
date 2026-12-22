# syntax=docker/dockerfile:1.7

# =============================================================================
# Production Dockerfile for Cloud Ops ADK Agent (Cloud Run v2)
# - Slim Python 3.12 runtime
# - Multi-stage dependency wheel build for minimal attack surface
# - Dedicated non-root runtime user (UID 10001)
# - Zero baked-in secrets or credentials
# =============================================================================

FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip \
    && /opt/venv/bin/pip install -r requirements.txt

# -----------------------------------------------------------------------------
# Final minimal non-root runtime image
# -----------------------------------------------------------------------------
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:${PATH}" \
    PORT=8080 \
    CLOUD_OPS_MODE=mock \
    MPLBACKEND=Agg

# Create non-root system user and group
RUN groupadd --gid 10001 appgroup \
    && useradd --uid 10001 --gid appgroup --shell /usr/sbin/nologin --create-home appuser

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
COPY agent/ ./agent/
COPY main.py ./main.py

# Writable ephemeral directories for SQLite session store and generated PPTX reports
RUN mkdir -p /app/.tmp /app/output \
    && chown -R appuser:appgroup /app

USER appuser

EXPOSE 8080

# Launches the ADK web server bound to Cloud Run's PORT (default 8080).
# Override CMD to run `python main.py` for CLI/batch report workflows.
CMD ["sh", "-c", "exec adk web --host 0.0.0.0 --port ${PORT:-8080} /app"]
