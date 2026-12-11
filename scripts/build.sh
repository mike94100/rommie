#!/usr/bin/env bash
# Build script for Rommie Docker images (Unified)
# Usage: ./scripts/build.sh [options]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

cd "$PROJECT_ROOT"

# Default values
REGISTRY="${REGISTRY:-ghcr.io}"
IMAGE_NAME="${IMAGE_NAME:-${GITHUB_REPOSITORY:-rommie}}"
VERSION="${VERSION:-$(cat pyproject.toml | grep '^version' | head -1 | cut -d'"' -f2)}"
PUSH=false
PLATFORMS="linux/amd64,linux/arm64"
NO_CACHE=false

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
Build Rommie Docker Image (Unified)

Usage: ./scripts/build.sh [options]

Options:
  -r, --registry REGISTRY    Docker registry (default: ghcr.io)
  -n, --name NAME            Image name (default: directory name)
  -v, --version VERSION      Version tag (default: from pyproject.toml)
  -p, --push                 Push image to registry
  --platform PLATFORMS       Target platforms (default: linux/amd64,linux/arm64)
  --no-cache                 Build without cache
  -h, --help                 Show this help

Environment Variables:
  REGISTRY        Docker registry
  IMAGE_NAME      Image name
  VERSION         Version tag
  DOCKER_BUILDKIT Enable BuildKit (recommended: 1)

Examples:
  ./scripts/build.sh
  ./scripts/build.sh --push --registry docker.io --name myuser/rommie
  VERSION=1.0.0 ./scripts/build.sh --push
EOF
}

parse_args() {
    while [[ $# -gt 0 ]]; do
        case $1 in
            -r|--registry)
                REGISTRY="$2"
                shift 2
                ;;
            -n|--name)
                IMAGE_NAME="$2"
                shift 2
                ;;
            -v|--version)
                VERSION="$2"
                shift 2
                ;;
            -p|--push)
                PUSH=true
                shift
                ;;
            --platform)
                PLATFORMS="$2"
                shift 2
                ;;
            --no-cache)
                NO_CACHE=true
                shift
                ;;
            -h|--help)
                usage
                exit 0
                ;;
            *)
                log_error "Unknown option: $1"
                usage
                exit 1
                ;;
        esac
    done
}

build_image() {
    local dockerfile="$1"
    local service="$2"
    # Unified image: a single tag namespace (no per-service suffix).
    local tag_base="${REGISTRY}/${IMAGE_NAME}"
    
    log_info "Building ${service} image..."
    log_info "  Dockerfile: ${dockerfile}"
    log_info "  Tags: ${tag_base}:${VERSION}, ${tag_base}:latest"
    log_info "  Platforms: ${PLATFORMS}"
    
    local build_cmd=(
        docker buildx build
        --file "${dockerfile}"
        --platform "${PLATFORMS}"
        --tag "${tag_base}:${VERSION}"
        --tag "${tag_base}:latest"
        --label "org.opencontainers.image.title=Rommie ${service^}"
        --label "org.opencontainers.image.version=${VERSION}"
        --label "org.opencontainers.image.source=https://github.com/${GITHUB_REPOSITORY:-unknown}"
        --label "org.opencontainers.image.licenses=MIT"
    )
    
    if [[ "$NO_CACHE" == "true" ]]; then
        build_cmd+=(--no-cache)
    fi
    
    if [[ "$PUSH" == "true" ]]; then
        build_cmd+=(--push)
    else
        build_cmd+=(--load)
    fi
    
    build_cmd+=(.)
    
    if "${build_cmd[@]}"; then
        log_success "Built ${service} successfully"
    else
        log_error "Failed to build ${service}"
        return 1
    fi
}

main() {
    parse_args "$@"
    
    log_info "Building Rommie Unified image"
    log_info "  Registry: ${REGISTRY}"
    log_info "  Image: ${IMAGE_NAME}"
    log_info "  Version: ${VERSION}"
    log_info "  Push: ${PUSH}"
    
    # Ensure buildx is available
    if ! docker buildx version &> /dev/null; then
        log_error "docker buildx is not available. Please install Docker Buildx."
        exit 1
    fi
    
    # Create/use builder
    if ! docker buildx inspect rommie-builder &> /dev/null; then
        log_info "Creating buildx builder..."
        docker buildx create --name rommie-builder --use
    else
        docker buildx use rommie-builder
    fi
    
    # Build unified image
    local failed=0

    if [[ "$PUSH" == "false" ]]; then
        # docker buildx --load cannot load a multi-platform manifest list;
        # local (non-push) builds use the first requested platform only.
        PLATFORMS="${PLATFORMS%%,*}"
    fi

    build_image "docker/Dockerfile" "rommie" || failed=1
    
    if [[ $failed -eq 0 ]]; then
        log_success "Unified image built successfully!"
        
        if [[ "$PUSH" == "true" ]]; then
            log_info "Image pushed to ${REGISTRY}/${IMAGE_NAME}"
            log_info "  ${REGISTRY}/${IMAGE_NAME}:${VERSION}"
        else
            log_info "Image loaded locally (use --push to push to registry)"
        fi
    else
        log_error "Build failed"
        exit 1
    fi
}

main "$@"