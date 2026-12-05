#!/usr/bin/env bash
# Frontend development script

set -euo pipefail

cd "$(dirname "$0")/../.."

echo "Starting frontend development server..."

# Install dependencies if needed
if [ ! -d "web/node_modules" ]; then
    echo "Installing dependencies..."
    cd web && pnpm install
fi

# Start dev server
cd web && pnpm run dev --host 0.0.0.0 --port 5173