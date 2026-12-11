#!/bin/bash
# Rommie Unified Entrypoint - Runs API + Worker + Beat in single container

set -euo pipefail

# `docker compose run rommie <cmd>` / `docker run rommie <cmd>` should run the
# given command directly instead of booting the whole stack.
if [[ $# -gt 0 ]]; then
    exec "$@"
fi

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

log_info() { echo -e "${BLUE}[INFO]${NC} $*"; }
log_success() { echo -e "${GREEN}[SUCCESS]${NC} $*"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $*"; }
log_error() { echo -e "${RED}[ERROR]${NC} $*"; }

# Configuration from environment. Canonical knob is
# ROMMIE_DOWNLOADS__MAX_CONCURRENT (settings.downloads.max_concurrent);
# DOWNLOAD_CONCURRENCY is accepted as a legacy compose-era alias.
CONCURRENCY="${ROMMIE_DOWNLOADS__MAX_CONCURRENT:-${DOWNLOAD_CONCURRENCY:-1}}"
WORKER_QUEUES="downloads,romm_sync,source_health,notifications,cleanup"

log_info "Starting Rommie Unified Container"
log_info "Concurrency: $CONCURRENCY"
log_info "Worker Queues: $WORKER_QUEUES"

# Wait for dependencies
wait_for_service() {
    local host="$1"
    local port="$2"
    local service="$3"
    local max_attempts=30
    local attempt=1
    
    log_info "Waiting for $service at $host:$port..."
    while ! nc -z "$host" "$port" 2>/dev/null; do
        if [ $attempt -ge $max_attempts ]; then
            log_error "$service not available after $max_attempts attempts"
            exit 1
        fi
        sleep 2
        attempt=$((attempt + 1))
    done
    log_success "$service is ready"
}

# Parse DATABASE_URL for postgres host/port
if [[ -n "${ROMMIE_DATABASE__URL:-}" ]]; then
    # Extract host:port from postgresql://user:pass@host:port/db
    DB_HOST=$(echo "$ROMMIE_DATABASE__URL" | sed -E 's/.*@([^:]+):([0-9]+)\/.*/\1/')
    DB_PORT=$(echo "$ROMMIE_DATABASE__URL" | sed -E 's/.*@([^:]+):([0-9]+)\/.*/\2/')
    wait_for_service "$DB_HOST" "$DB_PORT" "PostgreSQL"
fi

# Parse VALKEY_URL for valkey host/port
if [[ -n "${ROMMIE_VALKEY__URL:-}" ]]; then
    # Extract host:port from valkey://host:port/db
    VALKEY_HOST=$(echo "$ROMMIE_VALKEY__URL" | sed -E 's/.*\/\/([^:]+):([0-9]+).*/\1/')
    VALKEY_PORT=$(echo "$ROMMIE_VALKEY__URL" | sed -E 's/.*\/\/([^:]+):([0-9]+).*/\2/')
    wait_for_service "$VALKEY_HOST" "$VALKEY_PORT" "Valkey"
fi

# An external Valkey is required (compose sidecar). The former embedded
# valkey-server fallback was removed: the binary is not in the runtime image.
if [[ -z "${ROMMIE_VALKEY__URL:-}" ]]; then
    log_error "ROMMIE_VALKEY__URL is not set; an external Valkey instance is required"
    exit 1
fi

# Run database migrations
log_info "Running database migrations..."
cd /app
python -m alembic upgrade head
log_success "Migrations complete"

# Function to handle shutdown (does not exit: the SIGTERM trap wraps it with
# exit 0, while the main flow below calls it after a child exits and then
# propagates the failure exit code).
shutdown() {
    log_warn "Stopping services..."
    pkill -P $$ 2>/dev/null || true
    wait
    log_success "All services stopped"
}

# Invoked indirectly via the trap below.
# shellcheck disable=SC2329
handle_signal() {
    log_warn "Shutdown signal received"
    shutdown
    exit 0
}

trap handle_signal SIGTERM SIGINT

# Start Celery Beat (scheduler)
log_info "Starting Celery Beat..."
celery -A rommie.celery_app:celery_app beat \
    --loglevel=info \
    --scheduler=celery.beat.PersistentScheduler \
    --schedule=/data/celerybeat-schedule &
BEAT_PID=$!
log_success "Celery Beat started (PID: $BEAT_PID)"

# Start Celery Worker
log_info "Starting Celery Worker (concurrency: $CONCURRENCY)..."
celery -A rommie.celery_app:celery_app worker \
    --loglevel=info \
    --concurrency="$CONCURRENCY" \
    --queues=downloads,romm_sync,source_health,notifications,cleanup \
    --pool=prefork &
WORKER_PID=$!
log_success "Celery Worker started (PID: $WORKER_PID)"

# Small delay to let worker/beat start
sleep 3

# Start FastAPI API Server in the background. The shell stays PID 1 so the
# trap above can forward SIGTERM/SIGINT to ALL children (uvicorn, worker,
# beat) for graceful shutdown; `exec` would replace the shell and orphan
# the Celery processes.
log_info "Starting FastAPI API Server on port 8000..."
# NOTE: no --log-config flag: uvicorn's CLI expects a file path there, and
# passing the literal None crashes it; the default config is fine.
UVICORN_ARGS=(--host 0.0.0.0 --port 8000 --workers 1)
if [[ "${ROMMIE_DEV_RELOAD:-0}" == "1" ]]; then
    UVICORN_ARGS+=(--reload --reload-dir /app/src)
    log_info "Development hot-reload enabled (ROMMIE_DEV_RELOAD=1)"
fi
uvicorn rommie.main:app "${UVICORN_ARGS[@]}" &
UVICORN_PID=$!
log_success "FastAPI API Server started (PID: $UVICORN_PID)"

# Main process: supervise beat + worker + uvicorn. If ANY child exits, stop
# the rest and propagate a failure exit so Docker/Compose restarts the
# container instead of leaving a half-dead stack marked healthy. (SIGTERM
# to PID 1 goes through handle_signal above and exits 0 after shutdown.)
set +e
wait -n "$BEAT_PID" "$WORKER_PID" "$UVICORN_PID"
CHILD_EXIT=$?
set -e
if [[ $CHILD_EXIT -eq 0 ]]; then
    CHILD_EXIT=1
fi
log_error "A managed process exited with code $CHILD_EXIT, stopping services..."
shutdown
exit "$CHILD_EXIT"