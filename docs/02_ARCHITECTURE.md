# Огляд Архітектури

> Стек і тулінг — див. `AGENTS.md` § Architecture Conventions + Tooling.

## Архітектурний Принцип

Backend-first MES. Backend — джерело правди для BOM, inventory, deficits, planner; виконує доменну логіку у services; проводить документи (post / unpost) транзакційно; видає `/api/*` контракти через Ninja + Pydantic. Frontend — окремий SPA у `frontend/`, працює поверх контрактів; після `post`/`unpost` перечитує канонічний стан.

## Структура Apps

### `apps.bom`
- `Project`, `Material`, `Part`, `Assembly`, `AssemblyComponent` (рекурсивний).
- `ProjectDrawingFile` + `DrawingSheet`.
- Management commands: `seed_kozivka` (єдина seed-точка), `import_project_bom`.
- Services: BOM imports, PDF processing, structure tree.

### `apps.catalog`
- Глобальний каталог: `Material` (з `code` unique). `UnitOfMeasure` + `NomenclatureGroup` живуть у `apps.bom`.

### `apps.inventory`
- `StockReceipt`, `StockReceiptLine` (зовнішній прихід).
- `MaterialStockLot` (aggregated raw), `MaterialStockItem` (per-piece remnants), `StockLot` (unified part/assembly з `item_kind`).
- Provenance: `origin` enum + FK на джерело.

### `apps.warehouse`
- `Warehouse` — довідник фізичних складів = **чиста локація без `project`** (ADR-0006). FK на `MaterialStockLot`, `MaterialStockItem`, `StockItem` (`apps.inventory`); `warehouse` обов'язковий завжди. Власність несе `stock.project`, не склад — жодного β-constraint «що в якому складі».
- `GoodsReceipt` + `GoodsReceiptLine` + `GoodsReceiptNumberSequence` — склад ← прийом з цеху (returns живуть тут). `destination_warehouse` FK на header (обов'язково при post).
- `Transfer` + `TransferLine` + `TransferNumberSequence` — переміщення **будь-якого** stock (MSL / MSI / StockItem) між warehouse + опційний перештамп `target_project` (лише матеріал/обрізок; деталь/вузол — проект catalog-locked).
- Services: `warehouse_service` (CRUD + delete-protection), `numbering` (GR + Transfer лічильники), `goods_receipt` (post / unpost — **receive-only**, assembly cascade Variant C прибрано per ADR-0007), `transfer` (post / unpost з find-or-merge у destination).

### `apps.workorders`
- `WorkOrder` (state machine `draft ↔ posted`, ADR-0004) + `WorkOrderNumberSequence`.
- Lines: `WorkOrderTaskLine`, `WorkOrderIssueLine`, `WorkOrderOutputLine`.
- Cut plan: `WorkOrderCutPlanLine` + `WorkOrderCutPlanPlacement`.
- Subordinate documents (історично у тому ж app): `MaterialIssueNote` + `MaterialIssueNoteLine` (склад → видача в цех); `ProductionReport` + `ProductionReportLine` (pure work-log, 0 stock-мутацій).
- `Operation` catalog.
- Services: `state` (post / unpost), `cutter` (FFD optimize), `material_issue`, `production_report`, `numbering`, `traceability`.

### `apps.deficits`
- Stateless read-model. Розгортання потреби з BOM, порівняння з `StockLot(item_kind=part)`.

### `apps.core`
- `User` (`tab_no` unique required; optional `email` / `password`; `position` FK; `is_staff` для admin gating).
- `Position` довідник.
- Auth (login, logout, me, csrf).
- Permission helpers (`require_admin`, `user_display_name`).
- Ninja exception handlers.
- Health endpoints (`/health`), `SystemHealthCheck` model + `run_health_checks` management command.

### `apps.common`
- Shared utilities (validators, getters, api_utils).

## Backend Layering

```
API (apps/<app>/api.py)  — thin: parse → service → schema
  ↓
Services (apps/<app>/services/*.py)  — functions, @transaction.atomic
  ↓
Models (apps/<app>/models.py)  — data + clean() validation
  ↓
PostgreSQL
```

Правила: API endpoints тонкі; services — functions (не classes); models тонкі (без бізнес-логіки); schemas explicit (Create / Update / Output Pydantic); transactions — explicit `@transaction.atomic` (немає `ATOMIC_REQUESTS`); `select_for_update()` на critical mutations (stock, numbering).

## Document State Machines

Усі документи MES (WorkOrder, StockReceipt, MaterialIssueNote, GoodsReceipt, ProductionReport, Transfer) мають однакову universal dual-state модель:

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> draft : edit (full freedom)
    draft --> posted : post\nlock + validation + stock effects*
    posted --> draft : unpost\nreverse stock effects
    draft --> [*] : delete (blocked by children)
```

`WorkOrder.post` — validation+lock only, 0 stock effects (stock-changes у subordinate documents). Subordinate documents (`MaterialIssueNote.post`, `GoodsReceipt.post`, `StockReceipt.post`, `Transfer.post`) — реальні stock-мутації. `ProductionReport.post` — pure work-log, 0 stock-мутацій (returns живуть у `GoodsReceipt`).

Для скасування проведеного документа: `unpost → delete`. Для скасування ще-не-проведеного: `delete` у `DRAFT` (блокується дочірніми документами).

## Reversibility Principle

> Будь-який документ при `unpost` повертає систему до стану перед його впливом.

Реалізація:
1. Stock мутації — напряму на лотах / items (без окремої append-only ledger-таблиці).
2. Audit — через `django-simple-history` на моделях.
3. `unpost` обходить lines документа і реверсує state: re-credit / re-available / soft-delete створених лотів.
4. Документи знають що вони створили через FK (`MaterialStockLot.receipt_line`, `MaterialStockItem.source_goods_receipt_line`).

## Deployment Architecture

VPS з host-level Caddy (shared з іншими проєктами) + docker-compose (postgres + backend gunicorn). React SPA build → `/var/www/mes/`. Caddy routing: `/api/*`, `/admin/*`, `/media/*` → backend; `/*` → static SPA. Media через Django (auth required), не статично.

## Persistence Strategy

- Реляційні таблиці = source of truth.
- `post` / `unpost` атомарні через `@transaction.atomic`.
- `django-simple-history` = field-level change log; немає окремої `InventoryTransaction`-ledger таблиці (ADR-0003 Iter 1).
- Snapshot-поля зберігаються на line-моделях (не конструюються у frontend).
- Cutter placements — `WorkOrderCutPlanPlacement` (multi-placement supported).

## API Contract Structure

**Flat endpoints з `?project_id=` filter** для project-scoped списків:
```
GET  /api/work-orders?project_id=...
GET  /api/parts?project_id=...
GET  /api/assemblies?project_id=...
GET  /api/deficits?project_id=...
GET  /api/drawings?project_id=...
```

**Nested для PATCH/DELETE на catalog-сутностях:**
```
PATCH /api/projects/{id}/parts/{part_id}/
PATCH /api/projects/{id}/assemblies/{aid}/
```

**Document actions** (ADR-0005, global):
```
GET  /api/work-orders/{id}
POST /api/work-orders/{id}/post
POST /api/work-orders/{id}/unpost

GET  /api/material-issues/
GET  /api/production-reports/
GET  /api/warehouse/goods-receipts/
GET  /api/stock-receipts/
GET  /api/transfers/                  (warehouse → warehouse переміщення)

GET  /api/catalog/materials/{id}/     (router mounted з prefix /catalog)
GET  /api/catalog/warehouses/{id}/    (warehouse довідник)
GET  /api/nomenclature-groups/{id}/
```

**Response envelope:**
- Single object: bare JSON.
- List без pagination: bare array.
- List з pagination: `{items, total, limit, offset}`.
- Errors: `{errors: {field: [...], non_field_errors: [...]}}`.

**Error envelope extensions:** BOM cycle 409 — body includes `cycle_path: [str, ...]` для highlight у frontend. Інші 4xx не мають `cycle_path`.

## Authentication & Authorization

- Django Session (не JWT).
- Admin gating: `is_staff` через `apps.core.permissions.require_admin`.
- `is_superuser=True` → automatic `is_staff=True` (Django invariant).
- Non-staff authenticated user = operator.
- Жодних auth Groups, жодного `User.role`.

## Інваріанти Домену

- BOM не має циклів.
- Part і Assembly — окремі таблиці, не змішуються.
- `MaterialStockItem` (remnant) споживається явно (identity matters).
- `cutter` випускає `Part` (`StockLot(item_kind=part)`), не `Assembly`. Returns з цеху — через `GoodsReceipt`.
- Posted документ immutable (винятки: state-aware PATCH на actual + reason у POSTED, `unpost` для повного reverse).
- Audit — через `django-simple-history`, не через ledger-таблицю.
- `unpost` = full reversal (немає часткового).
- Один `User` для actor + responsible party; admin / operator / worker — через `is_staff` + наявність `email`/`password`.
- Локація і власність — незалежні осі (ADR-0006): `warehouse` (де лежить, обов'язковий завжди) vs `stock.project` (чиє). Матеріал/обрізок — `project` nullable (може бути нічийним); деталь/вузол — `project` обов'язковий і catalog-locked. `Transfer` переміщує будь-який stock + перештамповує проект матеріалу. Споживання строге: `stock.project == WO.project`.
