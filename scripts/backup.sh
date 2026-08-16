#!/usr/bin/env bash
# Backup PostgreSQL database from MES prod container.
# Run via cron: 0 3 * * * /opt/mes/scripts/backup.sh
#
# Usage: ./scripts/backup.sh [--keep-days=30] [--keep-weekly=12]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
BACKUP_DIR="${MES_BACKUP_DIR:-/var/backups/mes/db}"
KEEP_DAYS="${MES_BACKUP_KEEP_DAYS:-30}"
COMPOSE_FILE="${MES_COMPOSE_FILE:-$PROJECT_ROOT/docker-compose.prod.yml}"
ENV_FILE="${MES_ENV_FILE:-$PROJECT_ROOT/.envs/prod.env}"

DATE="$(date +%Y-%m-%d_%H-%M)"
TARGET="$BACKUP_DIR/$DATE.sql.gz"

mkdir -p "$BACKUP_DIR"

echo "── Backing up PostgreSQL to $TARGET"

docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" exec -T db \
    pg_dump -U "${POSTGRES_USER:-mes}" "${POSTGRES_DB:-mes}" \
    | gzip > "$TARGET"

if [[ ! -s "$TARGET" ]]; then
    echo "✗ Backup failed — empty file"
    rm -f "$TARGET"
    exit 1
fi

BACKUP_SIZE="$(du -h "$TARGET" | cut -f1)"
echo "✓ Backup complete: $TARGET ($BACKUP_SIZE)"

# Rotate old backups
echo "── Rotating backups older than $KEEP_DAYS days"
find "$BACKUP_DIR" -name "*.sql.gz" -mtime "+$KEEP_DAYS" -delete
echo "✓ Rotation done"

# Optional: list recent backups
echo ""
echo "Recent backups:"
ls -lh "$BACKUP_DIR" | tail -5
