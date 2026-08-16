#!/usr/bin/env bash
# Manual deploy script for MES on VPS.
# Usage: ./scripts/deploy.sh
#
# Prerequisites:
#   - Running on VPS
#   - Docker + docker compose installed
#   - .envs/prod.env configured
#   - External Caddy configured with mes.example.com host block
#   - /var/www/mes/ exists and writable

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

COMPOSE_FILE="docker-compose.prod.yml"
ENV_FILE=".envs/prod.env"

if [[ ! -f "$ENV_FILE" ]]; then
    echo "✗ Missing $ENV_FILE — create it first"
    exit 1
fi

echo "── Pulling latest code from git"
git pull

echo ""
echo "── Rebuilding backend container"
docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" up -d --build --remove-orphans backend db

echo ""
echo "── Applying migrations"
docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" exec -T backend \
    uv run python manage.py migrate --noinput

echo ""
echo "── Collecting static files"
docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" exec -T backend \
    uv run python manage.py collectstatic --noinput

echo ""
echo "── Running system health checks"
docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" exec -T backend \
    uv run python manage.py run_health_checks || echo "(Health checks had warnings — review)"

echo ""
echo "── Backend deployed"

# Frontend deploy reminder
cat <<'EOF'

────────────────────────────────────────────────────
Frontend deploy (run locally, not on VPS):

    cd frontend
    bun install
    bun run build
    rsync -avz --delete dist/ vps:/var/www/mes/

────────────────────────────────────────────────────
EOF
