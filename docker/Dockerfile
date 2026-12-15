# Rommie Unified - Single container running API + Worker + Beat
# Multi-stage build for smaller final image

# ============================================================
# Build Stage
# ============================================================
FROM python:3.12-slim AS builder

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Poetry
ENV POETRY_VERSION=2.5.2 \
    POETRY_HOME=/opt/poetry \
    POETRY_VIRTUALENVS_IN_PROJECT=true \
    POETRY_NO_INTERACTION=1
RUN curl -sSL https://install.python-poetry.org | python3 -

ENV PATH="/opt/poetry/bin:$PATH"
WORKDIR /app

# Copy dependency files (README.md included so `poetry check` validates
# the declared readme path; the lock check fails the build on stale locks)
COPY pyproject.toml poetry.lock README.md ./

# Install dependencies (without the project itself)
RUN poetry check --lock && poetry install --only=main --no-root --no-interaction

# ============================================================
# Web Build Stage (SPA served by the API in production)
# ============================================================
FROM node:24-alpine AS web-builder

RUN corepack enable pnpm
WORKDIR /web

COPY web/package.json web/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

COPY web/ ./
RUN pnpm run build

# ============================================================
# Postgres client stage (pg_dump binary for scheduled backups)
# ============================================================
FROM docker.io/library/postgres:18 AS pg-client

# ============================================================
# Runtime Stage
# ============================================================
FROM python:3.12-slim AS runtime

# Install runtime dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    ca-certificates \
    procps \
    netcat-openbsd \
    p7zip-full \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user
RUN groupadd -r -g 1000 rommie && \
    useradd -r -g rommie -u 1000 -m -d /home/rommie -s /bin/bash rommie

WORKDIR /app

# Copy virtual environment from builder
COPY --from=builder --chown=rommie:rommie /app/.venv /app/.venv

# pg_dump for scheduled backups (glibc binary from the Debian postgres image)
COPY --from=pg-client /usr/lib/postgresql/18/bin/pg_dump /usr/local/bin/pg_dump

# Copy application code and the built SPA
COPY --chown=rommie:rommie src/ ./src/
COPY --from=web-builder --chown=rommie:rommie /web/dist ./web/dist
COPY --chown=rommie:rommie alembic/ ./alembic/
COPY --chown=rommie:rommie alembic.ini ./
COPY --chown=rommie:rommie pyproject.toml ./

# Create required directories
RUN mkdir -p /data/postgres /data/valkey /downloads/staging /downloads/torrents /config /roms && \
    chown -R rommie:rommie /data /downloads /config /roms

# Switch to non-root user
USER rommie

# Activate virtual environment
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH="/app/src" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Default environment (overridden by docker-compose)
ENV ROMMIE_CONFIG_PATH=/config/config.toml \
    ROMMIE_APP__ENV=production \
    ROMMIE_DOWNLOADS__STAGING_PATH=/downloads/staging \
    ROMMIE_ROMM__LIBRARY_PATH=/roms \
    ROMMIE_CELERY__BROKER_URL=redis://valkey:6379/1 \
    ROMMIE_CELERY__RESULT_BACKEND=redis://valkey:6379/2 \
    DOWNLOAD_CONCURRENCY=1

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=20s --retries=3 \
    CMD curl -f http://localhost:8000/api/health/ready || exit 1

EXPOSE 8000

# ============================================================
# Entry Point - Runs API + Worker + Beat in one container
# ============================================================
COPY --chown=rommie:rommie docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]