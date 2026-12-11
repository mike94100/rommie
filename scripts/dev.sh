#!/usr/bin/env bash
# Development startup script for Rommie (Unified)
# Usage: ./scripts/dev.sh [command]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
COMPOSE_FILES=(-f docker/docker-compose.yml -f docker/docker-compose.dev.yml)

cd "$PROJECT_ROOT"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

log_info() { echo -e "${BLUE}[INFO]${NC} $*"; }
log_success() { echo -e "${GREEN}[SUCCESS]${NC} $*"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $*"; }
log_error() { echo -e "${RED}[ERROR]${NC} $*"; }

check_requirements() {
    log_info "Checking requirements..."
    
    if ! command -v docker &> /dev/null; then
        log_error "Docker is not installed"
        exit 1
    fi
    
    if ! command -v docker compose &> /dev/null; then
        log_error "Docker Compose is not installed"
        exit 1
    fi
    
    # Compose mounts ./config relative to docker/ — the live config must
    # live at docker/config/config.toml (not repo-root config.toml).
    mkdir -p docker/config docker/backups
    if [[ ! -f "docker/config/config.toml" ]]; then
        log_warn "docker/config/config.toml not found, copying from example..."
        cp config.toml.example docker/config/config.toml
        log_warn "Please edit docker/config/config.toml with your settings"
    fi
    
    log_success "Requirements check passed"
}

start() {
    log_info "Starting Rommie development environment (Unified)..."
    check_requirements
    
    # Start core services first
    log_info "Starting PostgreSQL and Valkey..."
    docker compose "${COMPOSE_FILES[@]}" up -d postgres valkey
    
    # Wait for health checks
    log_info "Waiting for databases to be healthy..."
    sleep 5
    
    # Run migrations
    log_info "Running database migrations..."
    docker compose "${COMPOSE_FILES[@]}" run --rm rommie python -m alembic upgrade head
    
    # Start all services (rommie includes API + Worker + Beat)
    log_info "Starting all services..."
    docker compose "${COMPOSE_FILES[@]}" up -d
    
    log_success "Rommie development environment started!"
    log_info "API: http://localhost:8000"
    log_info "Frontend: http://localhost:5173"
    log_info "API Docs: http://localhost:8000/docs"
    log_info "pgAdmin: http://localhost:5050 (with --profile tools)"
    log_info "Valkey Commander: http://localhost:8081 (with --profile tools)"
    log_info "Mailhog: http://localhost:8025 (with --profile tools)"
}

stop() {
    log_info "Stopping Rommie development environment..."
    docker compose "${COMPOSE_FILES[@]}" down
    log_success "Stopped"
}

restart() {
    stop
    start
}

logs() {
    local service="${1:-}"
    if [[ -n "$service" ]]; then
        docker compose "${COMPOSE_FILES[@]}" logs -f "$service"
    else
        docker compose "${COMPOSE_FILES[@]}" logs -f
    fi
}

shell() {
    local service="${1:-rommie}"
    docker compose "${COMPOSE_FILES[@]}" exec "$service" bash
}

migrate() {
    local direction="${1:-upgrade}"
    local revision="${2:-head}"
    
    log_info "Running migration: $direction $revision"
    docker compose "${COMPOSE_FILES[@]}" run --rm rommie python -m alembic "$direction" "$revision"
}

makemigrations() {
    local message="${1:-auto migration}"
    log_info "Creating migration: $message"
    docker compose "${COMPOSE_FILES[@]}" run --rm rommie python -m alembic revision --autogenerate -m "$message"
}

# test/lint/format run on the HOST via Poetry (dev deps are not in the runtime
# image): `poetry install --extras dev` once locally.
test() {
    local test_type="${1:-unit}"
    log_info "Running $test_type tests..."
    poetry run pytest "tests/$test_type" -v
}

lint() {
    log_info "Running linters..."
    poetry run ruff check src/ tests/
    poetry run ruff format --check src/ tests/
    poetry run mypy src/rommie
    poetry run bandit -r src/rommie -ll --skip B101,B601
}

format() {
    log_info "Formatting code..."
    poetry run ruff format src/ tests/
    poetry run ruff check --fix src/ tests/
}

clean() {
    log_warn "This will remove all containers, volumes, and data!"
    read -p "Are you sure? (y/N) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        docker compose "${COMPOSE_FILES[@]}" down -v --remove-orphans
        docker system prune -f
        log_success "Cleaned up"
    else
        log_info "Cancelled"
    fi
}

status() {
    docker compose "${COMPOSE_FILES[@]}" ps
}

help() {
    cat << EOF
Rommie Development Script (Unified)

Usage: ./scripts/dev.sh [command]

Commands:
  start           Start development environment (default)
  stop            Stop all services
  restart         Restart all services
  logs [service]  Show logs (optionally for specific service)
  shell [service] Open shell in service (default: rommie)
  migrate [dir] [rev]  Run migrations (default: upgrade head)
  makemigrations [msg]  Create new migration
  test [type]     Run tests (unit|integration|e2e)
  lint            Run all linters
  format          Format code with ruff
  clean           Remove all containers, volumes, and data
  status          Show service status
  help            Show this help

Examples:
  ./scripts/dev.sh start
  ./scripts.dev.sh logs rommie
  ./scripts.dev.sh makemigrations "add user table"
  ./scripts.dev.sh test unit
EOF
}

# Main command dispatch
COMMAND="${1:-start}"
shift || true

case "$COMMAND" in
    start) start ;;
    stop) stop ;;
    restart) restart ;;
    logs) logs "$@" ;;
    shell) shell "$@" ;;
    migrate) migrate "$@" ;;
    makemigrations) makemigrations "$@" ;;
    test) test "$@" ;;
    lint) lint ;;
    format) format ;;
    clean) clean ;;
    status) status ;;
    help|--help|-h) help ;;
    *) log_error "Unknown command: $COMMAND"; help; exit 1 ;;
esac