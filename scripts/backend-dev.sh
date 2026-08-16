#!/usr/bin/env bash
set -euo pipefail

cd /workspace/backend

# Sync dependencies (auto-creates uv.lock on first run during rebuild phases)
if [ -f uv.lock ] && [ -d .venv ]; then
  uv sync --frozen
else
  uv sync
fi

# Apply migrations
uv run python manage.py migrate

# Seed Козівка project on first run with full PDF/DXF assets (~1-2 min).
# Skips silently if already seeded. To force re-seed run manually:
#   docker compose run --rm backend uv run python manage.py seed_kozivka --wipe
if uv run python manage.py help seed_kozivka >/dev/null 2>&1; then
  uv run python manage.py seed_kozivka 2>&1 || \
    echo "  (seed_kozivka skipped — DB likely already populated)"
fi

uv run python manage.py runserver 0.0.0.0:8000
