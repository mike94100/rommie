#!/usr/bin/env bash
# Migration management script for Rommie
# Usage: ./scripts/migrate.sh [command] [options]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

cd "$PROJECT_ROOT"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

log_info() { echo -e "${BLUE}[INFO]${NC} $*"; }
log_success() { echo -e "${GREEN}[SUCCESS]${NC} $*"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $*"; }
log_error() { echo -e "${RED}[ERROR]${NC} $*"; }

usage() {
    cat << EOF
Rommie Migration Management

Usage: ./scripts/migrate.sh [command] [options]

Commands:
  upgrade [revision]    Upgrade to revision (default: head)
  downgrade [revision]  Downgrade to revision (default: -1)
  current              Show current revision
  history              Show migration history
  create [message]     Create new migration (autogenerate)
  show [revision]      Show migration SQL
  stamp [revision]     Stamp database with revision (no SQL)
  check                Check for pending migrations

Options:
  -h, --help           Show this help

Environment:
  ROMMIE_DATABASE__URL  Database URL (overrides config)

Examples:
  ./scripts/migrate.sh upgrade
  ./scripts/migrate.sh downgrade -1
  ./scripts/migrate.sh create "add user preferences"
  ./scripts/migrate.sh show head
EOF
}

run_alembic() {
    local cmd=("poetry" "run" "alembic" "$@")
    log_info "Running: ${cmd[*]}"
    "${cmd[@]}"
}

main() {
    if [[ $# -eq 0 ]]; then
        usage
        exit 0
    fi
    
    COMMAND="$1"
    shift
    
    case "$COMMAND" in
        upgrade)
            run_alembic upgrade "${1:-head}"
            ;;
        downgrade)
            run_alembic downgrade "${1:--1}"
            ;;
        current)
            run_alembic current
            ;;
        history)
            run_alembic history --verbose
            ;;
        create)
            if [[ $# -eq 0 ]]; then
                log_error "Migration message required"
                exit 1
            fi
            run_alembic revision --autogenerate -m "$*"
            ;;
        show)
            run_alembic show "${1:-head}"
            ;;
        stamp)
            run_alembic stamp "${1:-head}"
            ;;
        check)
            run_alembic check
            ;;
        -h|--help|help)
            usage
            ;;
        *)
            log_error "Unknown command: $COMMAND"
            usage
            exit 1
            ;;
    esac
}

main "$@"