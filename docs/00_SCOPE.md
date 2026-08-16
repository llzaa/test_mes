# Межі Поточної Версії

## Що Це За Система

Backend-first MES-like система для виробництва металоконструкцій.

Головна задача:

- коректно моделювати проєктний BOM;
- вести канонічний склад з повним audit trail;
- проводити виробничі документи (наряди, накладні);
- рахувати дефіцити незалежно від UI;
- забезпечувати reversibility для всіх stock-changing операцій.

## Головний Принцип

Доменна коректність важливіша за швидкість UI або тимчасову зручність.

## Основний Виробничий Ланцюг

```
Проєкт
  → BOM (Materials, Parts, Assemblies, Components)
  → StockReceipt (зовнішній прихід) → MaterialStockLot / StockLot
  → WorkOrder (cutter) → MaterialIssueNote (видача) → cut → MaterialStockItem (remnant) + StockLot(part)
  → GoodsReceipt (прийом з цеху) → returns
  → Дефіцити / комплектність
```

## Що Входить У Поточний MVP

### Проєкти І BOM

- `Project` з кодом, назвою, замовником, нотатками.
- `Material`, `Part`, `Assembly`, `AssemblyComponent` (окремі моделі, не змішуються).
- Необмежена глибина BOM через рекурсивний `AssemblyComponent`.
- `ProjectDrawingFile` + `DrawingSheet` (двошарова модель: декілька PDF з багатьма аркушами). Part/Assembly прив'язані до конкретних аркушів через FK.

### Склад

- `MaterialStockLot` для raw-матеріалу (агрегований); `MaterialStockItem` для remnant-обрізків (per-piece, only).
- `StockLot` unified для партій деталей/вузлів (з `item_kind` discriminator).
- Документи з універсальним lifecycle `draft ↔ posted` (`unpost` повертає до `draft`): `StockReceipt`, `MaterialIssueNote`, `GoodsReceipt`, `ProductionReport`.
- `origin` enum (`receipt` / `work_order` / `adjustment`) + FK на джерело (`receipt_line`, `source_work_order`, `source_goods_receipt_line`).
- Audit — через `django-simple-history` на лотах/items/документах (без окремої ledger-таблиці).

### Наряди

- Єдиний `WorkOrder` (тільки тип `cutter` у MVP).
- State machine: **`draft ↔ posted`** (ADR-0004). `WorkOrder.post` = validation+lock only, 0 stock-мутацій (стокові ефекти у subordinate documents).
- Auto-numbering per project (`C-001`).
- Line-моделі: `WorkOrderTaskLine`, `WorkOrderIssueLine`, `WorkOrderOutputLine`, `WorkOrderCutPlanLine` + `Placement`.
- Planned vs Actual для issue/output lines (actual editable у `draft`; у `posted` — через state-aware PATCH з audit `_change_reason`).
- Довідник `Operation` замість текстових label.
- `created_by` FK → `core.User` як єдина responsible party (друкується як "Майстер").
- `optimize` для cutter (розкрій FFD); `post` / `unpost` через `apps.workorders.services.{state,cutter}`.

### Дефіцити

- Stateless read-model (без persistance).
- Рекурсивне розгортання потреби з BOM.
- Формула: `deficit = required − on_hand` (reservations прибрані ADR-0001).
- Порівняння з `StockLot(item_kind=part)`.
- Оцінка комплектності вузлів.

### Користувачі / Ролі

- Єдина модель `core.User` для актора і відповідальної особи.
- `admin` = Django `is_staff=True` (повний доступ, catalog/BOM/inventory writes).
- `operator` = звичайний authenticated User (наряди, stock consumption, BOM read).
- `worker` = User без email/password (тільки у списках виконавців, не входить у систему).
- Admin gating через `apps.core.permissions.require_admin`. Жодних Django Groups, жодного `User.role`.

### Seed / Demo

- Management command `seed_kozivka` — **єдина точка** наповнення БД на dev.
- Джерело: `project_example/kozivka.json` + PDF/DXF-файли з тієї ж папки.
- Створює: глобальний каталог UoM і `catalog.Material`, довідник Operation, admin + workers, проєкт Козівка з ~23 Materials / 291 Part / 154 Assembly + повний BOM + ProjectDrawingFiles. Документи (StockReceipt / WorkOrder / MIN / PR / GR) оператор створює вручну на чистому проекті.
- Усі мутації проходять через сервіси (`post_receipt`, `cutter.optimize`, `post_work_order`) — не прямі ORM writes.
- **Ідемпотентна за `--wipe`**: re-seed на існуючому KOZV potrebuje `--wipe`.
- **Prod:** команда не запускається за замовч (`DJANGO_AUTO_SEED_KOZIVKA=false`). Оператор робить вручну: `createsuperuser`, опційно додаткові admin-users через Django admin, власні Operation-коди.

## Що Свідомо Не Входить У MVP

- Окремий WIP-контур (Iter 2 placeholder).
- Reservations (видалені у ADR-0001) і planning horizon для deficits.
- Procurement, фінансовий контур, machine integration, markups на кресленнях.
- Row-level permissions, мобільний додаток, JWT auth.

## Критерії Успіху

Система придатна до поточного етапу, якщо вона:

1. підтримує `draft ↔ posted` lifecycle усіх документів через universal `post`/`unpost`;
2. не змішує raw / remnant / part / assembly;
3. рахує дефіцити коректно (без stale reservation state);
4. зберігає провенанс для кожної stock entity (`origin` + FK на джерело);
5. дозволяє редагування planned (у DRAFT) і actual (у POSTED через state-aware PATCH з audit reason);
6. зберігає повний audit trail через `django-simple-history` на лотах / items / документах;
7. імпортує проєкт у canonical BOM (схема `09_IMPORT_FORMAT.md`);
8. проходить локальну Docker-перевірку (`./scripts/test.sh`).
