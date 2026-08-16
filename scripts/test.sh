#!/usr/bin/env bash
# Run all tests (backend + frontend).
# Usage: ./scripts/test.sh [--backend-only | --frontend-only]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR/.."

MODE="${1:-all}"

run_backend() {
    echo "── Backend tests ─────────────────────────────────"
    docker compose exec -T backend uv run pytest "$@"
}

run_backend_lint() {
    echo "── Backend lint ──────────────────────────────────"
    docker compose exec -T backend uv run ruff check
    docker compose exec -T backend uv run ruff format --check
}

run_backend_type() {
    echo "── Backend typecheck ─────────────────────────────"
    docker compose exec -T backend uv run mypy apps
}

run_frontend() {
    echo "── Frontend tests ────────────────────────────────"
    docker compose exec -T frontend bun run test
}

run_frontend_lint() {
    echo "── Frontend lint ─────────────────────────────────"
    docker compose exec -T frontend bun run lint
    docker compose exec -T frontend bun x tsc --noEmit
}

case "$MODE" in
    --backend-only)
        run_backend_lint
        run_backend_type
        run_backend
        ;;
    --frontend-only)
        run_frontend_lint
        run_frontend
        ;;
    all|*)
        run_backend_lint
        run_backend_type
        run_backend
        run_frontend_lint
        run_frontend
        ;;
esac

echo ""
echo "✓ Усі тести passed"
