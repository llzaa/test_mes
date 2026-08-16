@AGENTS.md

## Project Overview

Backend-first MES для виробництва металоконструкцій. Python/Django + React + PostgreSQL у Docker.

**Canonical:** `AGENTS.md` (rules), `docs/04_DATA_MODEL.md` (fields/invariants), `docs/03_WORKORDERS.md` (WO state machine).
OpenAPI live: `http://localhost:8000/api/docs/`.

## Non-Obvious Commands

```bash
./scripts/dev-up.sh -d                                      # start dev docker-compose
./scripts/dev-reset.sh                                      # wipe DB + re-seed
./scripts/test.sh                                           # all tests (backend + frontend)
docker compose exec backend uv run pytest
docker compose exec backend uv run ruff check
docker compose exec backend uv run mypy apps
docker compose exec backend uv run python manage.py migrate
docker compose exec backend uv run python manage.py run_health_checks
docker compose exec frontend npx biome check
```

## Non-Negotiable Reminders

Domain rules: `AGENTS.md` §1-17. Reminders Claude часто забуває:
- `float` заборонено → `Decimal` / `Integer`
- `User` soft-delete (`is_active=False`)
- `WorkOrder.status` — тільки через `apps.workorders.services.state.*`
- Services — functions, не classes
- Міграції — schema-only; data → `seed_kozivka` (`apps.bom.management.commands`); prod — оператор сам

## Memory

- Auto memory — increment через `~/.claude/projects/-home-qwerty-projects-mes/memory/MEMORY.md` (автоматично ON v2.1.59+).
- `/memory` — переглянути / редагувати memory files у сесії.
