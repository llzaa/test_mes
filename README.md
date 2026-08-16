# MES

Backend-first MES для виробництва металоконструкцій.
Python 3.13 / Django Ninja / PostgreSQL 15 / React 19 (Bun + Vite) у Docker.

## Швидкий старт

```bash
./scripts/dev-up.sh -d         # підняти dev docker-compose
./scripts/dev-reset.sh         # wipe DB + seed_kozivka
./scripts/test.sh              # backend + frontend tests
```

OpenAPI live: `http://localhost:8000/api/docs/`

## Документація

- [`AGENTS.md`](AGENTS.md) — canonical domain rules + non-trivial change protocol
- [`CLAUDE.md`](CLAUDE.md) — dev commands + non-obvious reminders
- [`docs/00_SCOPE.md`](docs/00_SCOPE.md) — межі MVP
- [`docs/01_DOMAIN.md`](docs/01_DOMAIN.md) — словник домену
- [`docs/02_ARCHITECTURE.md`](docs/02_ARCHITECTURE.md) — стек і layering
- [`docs/03_WORKORDERS.md`](docs/03_WORKORDERS.md) — WorkOrder state machine
- [`docs/04_DATA_MODEL.md`](docs/04_DATA_MODEL.md) — field reference + invariants

## Ліцензія

Приватний проєкт.
