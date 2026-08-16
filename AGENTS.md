# MES Project Instructions

## Purpose

Backend-first MES-like система для виробництва металоконструкцій. Моделює виробництво через project-scoped domain entities, inventory (з traceability), cutting, work orders, deficits.

## Core Principle

**Domain correctness matters more than UI speed.** Якщо trade-off між швидкістю UI і чистотою backend-моделі — обираємо backend.

## Canonical Domain Rules

1. **Distinct catalogs:** assemblies, manufactured parts, purchased parts, raw materials, remnants — різні концепти; raw stock і manufactured stock ніколи не зливаються в одну сутність. BOM — unlimited nesting.
2. **Remnants reusable.** Reusable stock items, не disposable leftovers.
3. **Cutter atomic:** one cut → one source consumed → explicit outputs produced.
4. **Inventory transactional & auditable.** Усі stock-changing операції — `@transaction.atomic` + `select_for_update()`.
5. **Work orders are business documents**, не transient UI forms.
6. **WorkOrder state: `draft ↔ posted` only** (ADR-0004). `cancelled` як terminal — видалено. `WorkOrder.post` = validation+lock only, 0 stock effects (ADR-0003). Переходи — тільки через `apps.workorders.services.{state,cutter}`.
7. **Universal post/unpost** (ADR-0005). Усі документи реверсуються: `post → unpost → edit → post`. Жоден документ MES не має термінального `CANCELLED`; для скасування — `delete` у DRAFT (блокується дочірніми) або `unpost+delete` у POSTED.
8. **Stock flows через subordinate documents**, не через WorkOrder:
   - `MaterialIssueNote` (`apps.workorders.models`) — склад → видача в цех (stock-check тільки тут)
   - `GoodsReceipt` (`apps.warehouse.models`) — склад ← прийом з цеху (returns живуть тут; не у `MaterialReturnNote` / `ProductionReportReturnLine` — обидва видалені)
   - `StockReceipt` (`apps.inventory.models`) — зовнішній прихід
   - `ProductionReport` (`apps.workorders.models`) — pure work-log, 0 stock-мутацій
   Документи доступні лише через **глобальні URLs** (`/material-issues/`, `/production-reports/`, `/warehouse/goods-receipts/`, `/stock-receipts`); FK на `work_order` і `project` — опційні і незалежні (auto-fill: якщо `work_order` задано, `project` має співпадати).
9. **Audit через `django-simple-history`** на лотах/items/документах. `InventoryTransaction`-ledger знято (ADR-0003 Iter 1) — мутації напряму на `MaterialStockLot`/`MaterialStockItem`/`StockItem`. Reversibility через FK провенансу (наприклад `MaterialStockLot.receipt_line`, `MaterialStockItem.source_goods_receipt_line`, `StockItem.receipt_line` / `.source_work_order`).
10. **`StockItem` per-piece з `item_kind` discriminator** (part / assembly): 1 рядок = 1 фізична штука деталі/вузла (дзеркало MSI для raw remnants). Part і Assembly catalogs — окремі моделі. `MIN.line.stock_lot` (legacy field name) FK → конкретна штука, qty_issued завжди = 1; consumption = `status=CONSUMED`.
11. **Material stock split за фізичною природою:**
    - `MaterialStockLot` — aggregated raw. 1 row = N identical pieces (same `material`, same `length_mm`); receipt merges у існуючий лот або створює новий. `quantity: PositiveIntegerField`.
    - `MaterialStockItem` — per-piece, **remnants only**. Унікальний `length_mm` після cut. Без `stock_type`, без `parent_item` FK.
    - Cutter consumption: один cut = одна одиниця (або virtual piece з lazy-explode MaterialStockLot, або один MaterialStockItem).
12. **Stock provenance explicit:** `origin` enum (`receipt` / `work_order` / `adjustment`) + FK на джерело.
13. **Planned vs Actual** на line-моделях. Actual editable у `draft`.
14. **Single `User` model** — actor = responsible party. `tab_no` primary business identifier (unique, required). `email` + `password` опційні (workers без access не мають). FK всюди прямі: `WorkOrder.created_by`, `MaterialIssueNote.{storekeeper,recipient,created_by}`, `ProductionReport.created_by`, `GoodsReceipt.{storekeeper,created_by}`, `uploaded_by`. WO має `created_by` як master responsible (друкується "Майстер" на paper export). Admin gating через Django `is_staff` (`apps.core.permissions.require_admin`); no Groups, no `User.role`.

## Scope Discipline

Заборонено:
- Silently expand MVP scope або додавати advanced features поза `docs/00_SCOPE.md`.
- Compatibility aliases / legacy моделі.
- `float` (тільки `Decimal` / `Integer`).
- Hard-delete `User` (soft-delete `is_active=False`).
- Bypass `post` для inventory changes.
- Mutate `WorkOrder.status` поза `apps.workorders.services.{state,cutter}`.
- `RunPython` data-операції в migrations — schema-only; seed через `seed_kozivka`.

Якщо щось видається відсутнім — flag у PR description як open question, не імплементуй припущення як факт.

## Non-Trivial Change Protocol

1. Restate change.
2. Identify impacted modules.
3. Identify impacted docs.
4. Name risks / ambiguities.
5. Implement smallest correct change (TDD where applicable).

**Canonical docs to review:**
- `docs/00_SCOPE.md` — межі
- `docs/01_DOMAIN.md` — словник
- `docs/02_ARCHITECTURE.md` — стек / layering
- `docs/03_WORKORDERS.md`, `docs/04_DATA_MODEL.md` — коли WO або backend modeling
- `apps/bom/import_schema.py` (Pydantic) — coли import / seeding

Domain changes → оновити `01_DOMAIN.md`, `03_WORKORDERS.md`, `04_DATA_MODEL.md` **перед** кодом.

## Architecture Conventions

- **Auth:** Django Session (не JWT). **Permissions:** `is_staff` через `apps.core.permissions.require_admin`; no Groups, no `User.role`.
- **Services:** functions, не classes; organized by feature files.
- **Schemas:** explicit Pydantic input/output; не `ModelSchema` для writes.
- **Transactions:** явний `@transaction.atomic`; немає `ATOMIC_REQUESTS`. **Concurrency:** `select_for_update()` на критичних мутаціях (stock, numbering).
- **Errors:** centralized Ninja handlers; raise `ValidationError` / `PermissionDenied` у services. Shape завжди `{errors: {field: [...], non_field_errors: [...]}}`.
- **URLs:** flat endpoints з `?project_id=` query filter для project-scoped списків (`GET /api/work-orders?project_id=...`); nested `/api/projects/{id}/parts/{part_id}/` та `/assemblies/{aid}/` для PATCH/DELETE на catalog-сутностях; catalog mounted з prefix `/catalog/` (`/api/catalog/materials/{id}/`). Документи — глобальні (`/api/material-issues/`, `/api/production-reports/`, `/api/warehouse/goods-receipts/`, `/api/stock-receipts/`). Kebab-case.
- **Pagination:** тільки для collections > 500.
- **Frontend stack:** Bun + Biome. TanStack Router (file-based) + Query Suspense (loaders). React Hook Form + Zod. Tailwind v4 (`@theme` у `index.css`). shadcn/ui + Base UI primitives. Inter + JetBrains Mono. Vitest browser-mode (`vitest-browser-react`, не jsdom) + Playwright e2e.
- **Frontend patterns:** inline edit через `useOptimistic` + RHF `onBlur`; View Transitions on Link navigation.

## Error Response Codes

HTTP-semantic; body завжди `{"errors": {"field": [...], ...}}`.

- **422** — Ninja / Pydantic schema validation (automatic).
- **400** — business validation (invalid quantity, missing required business field).
- **409** — state conflict (wrong status, cross-project FK, concurrent resource conflict, delete-with-subordinate-documents, unique-constraint duplicates).
- **403** — `require_admin` / `PermissionDenied`.
- **429** — rate limit (`django-ratelimit`).

Explicit state guards (`_assert_draft`, `_assert_posted`) і state-machine errors raise 409; constraint-violation (unique duplicates) — 409; інші `ValidationError` з `full_clean()` — 400. BOM-cycle 409 MAY include `cycle_path: [str, ...]`.

## Numerical / Time Precision

- Lengths (mm) → `PositiveIntegerField`.
- Weights (kg), prices (UAH), area (m²), hours → `DecimalField`.
- **Never `float`.**
- Backend stores UTC; display in Europe/Kyiv (Intl / date-fns + `uk`). Format: `ДД.ММ.РРРР ГГ:хх`.

## Security

- CSRF active. CORS whitelisted to production domain only.
- Argon2 hashing. `django-ratelimit` on login.
- `.env.prod` з `chmod 600`, never in git. `DEBUG=False` in prod.

## Audit

- `django-simple-history` for key models (users, projects, BOM, receipts, work orders, MaterialStockLot, MaterialStockItem, StockItem). Per-row snapshots з `history_user` + `history_change_reason`.
- `SystemHealthCheck` records for integrity monitoring.
- Document audit: статуси + `posted_at` + `created_by` тримаються на самих документах.

## Testing

- Backend: `pytest + pytest-django + factory_boy + freezegun`.
- Frontend: `vitest` browser-mode (`vitest-browser-react`) + Playwright e2e.
- DoD = всі тести зелені. `./scripts/test.sh` перед claiming done; для incremental — targeted docker invocations у `CLAUDE.md`.

## Tooling

- **ruff** (Python format + lint). **mypy + django-stubs** (strict — `apps/` mypy-clean). **Biome** (JS).
- **Git hooks:** husky (`frontend/.husky/`) dispatcher → pre-commit framework (ruff, gitleaks, pygrep) + lint-staged (biome) + commitlint (Conventional Commits).
- Fresh clone: `cd frontend && bun install` (husky + `core.hooksPath`); `uv sync --project backend` (pre-commit).

## Review Expectations (solo)

Перед push на non-trivial change — verify:
- Correctness: збережені domain invariants?
- Data safety: migrations schema-only? history auditable?
- Extensibility: design дозволяє Iter 2 без refactor?
- Tests: `./scripts/test.sh` зелений?

## Documentation Responsibility

- Domain → `01_DOMAIN.md`, `03_WORKORDERS.md`, `04_DATA_MODEL.md` **before** code.
- Architecture → `02_ARCHITECTURE.md`.
- Scope → `00_SCOPE.md`.
- Import-format → `apps/bom/import_schema.py` (Pydantic) — code-only.
- Canonical docs не повинні drift від коду.
