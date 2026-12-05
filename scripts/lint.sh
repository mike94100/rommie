#!/usr/bin/env bash
# Linting script for Rommie
# Usage: ./scripts/lint.sh [options]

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

FIX=false
CHECK_ONLY=false

parse_args() {
    while [[ $# -gt 0 ]]; do
        case $1 in
            --fix)
                FIX=true
                shift
                ;;
            --check)
                CHECK_ONLY=true
                shift
                ;;
            -h|--help)
                cat << EOF
Linting script for Rommie

Usage: ./scripts/lint.sh [options]

Options:
  --fix      Auto-fix issues where possible
  --check    Only check, don't fix (exit code 1 on issues)
  -h, --help Show this help
EOF
                exit 0
                ;;
            *)
                log_error "Unknown option: $1"
                exit 1
                ;;
        esac
    done
}

run_ruff() {
    log_info "Running Ruff..."
    if [[ "$FIX" == "true" ]]; then
        poetry run ruff check --fix src/ tests/
        poetry run ruff format src/ tests/
    elif [[ "$CHECK_ONLY" == "true" ]]; then
        poetry run ruff check src/ tests/
        poetry run ruff format --check src/ tests/
    else
        poetry run ruff check src/ tests/
        poetry run ruff format --check src/ tests/
    fi
}

run_mypy() {
    log_info "Running MyPy..."
    poetry run mypy src/rommie
}

run_bandit() {
    log_info "Running Bandit (security)..."
    poetry run bandit -r src/rommie -ll --skip B101,B601
}

run_validate() {
    log_info "Validating pyproject.toml..."
    poetry run validate-pyproject
}

main() {
    parse_args "$@"
    
    log_info "Starting lint checks..."
    
    local failed=0
    
    run_ruff || failed=1
    run_mypy || failed=1
    run_bandit || failed=1
    run_validate || failed=1
    
    if [[ $failed -eq 0 ]]; then
        log_success "All lint checks passed!"
    else
        log_error "Some lint checks failed"
        exit 1
    fi
}

main "$@"