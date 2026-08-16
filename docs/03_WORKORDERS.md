# Наряди

## Роль Нарядів

`WorkOrder` — основний виробничий документ-шапка. Його задача:

- зафіксувати **ціль** роботи (task lines);
- зафіксувати **планований вхід** у роботу (issue lines — що і скільки матеріалу треба видати);
- слугувати **батьком** для downstream-документів (`MaterialIssueNote`, `ProductionReport`, `GoodsReceipt`).

Жодних змін на складі `WorkOrder` сам по собі не робить. Усі рухи виконують підпорядковані документи при їх проведенні.

## Типи Нарядів

`work_order_type`:
- `cutter` — різання сировини у деталі. Завдання = деталі, видача = матеріал, випуск = деталі. Має оптимізацію + план розкрою.
- `welder` — **наряд зварювальника**: складання вузлів з деталей (ADR-0007). Завдання = **вузли** (`Assembly`), видача = **деталі** (на рівні «Деталь + кількість», згруповано по спільних деталях), випуск = **вузли** (`StockItem` kind=assembly). **Без** оптимізації / плану розкрою; має кнопку «Заповнити з вузлів». Той самий ланцюг документів (розхідний → звіт → прихідний), прихідний receive-only.

`fitter` — поза scope. Тип обирається при створенні наряду (кнопка «Новий наряд» → вибір типу → відповідна форма).

## State Machine (ADR-0004)

WO має два стани — `DRAFT ↔ POSTED`. `ISSUED` і `CANCELLED` видалено.

```
DRAFT ──post──► POSTED
  ▲              │
  └────unpost────┘  (заборонено якщо posted MIN/PR; DRAFT MIN/PR треба видалити)

DRAFT ──delete──► (зникає)  (заборонено якщо є MIN/PR/GR на цей WO)
```

### `DRAFT`

Повна редагованість task / issue lines. Cutter optimizer працює тільки тут. Номер закріплено з моменту створення (`POST /api/work-orders` → `allocate_work_order_number`).

### `POST` (`DRAFT → POSTED`)

Validate + lock only. **Стокові ефекти 0** (їх роблять subordinate документи).

**Guards:**
- `_assert_status(wo, DRAFT)`
- `_assert_work_date_set(wo)`
- `validate_can_issue(wo)` — перевірка дефіцитів матеріалів per IssueLine
- `sum(produced_qty) > sum(task_line.quantity)` per task → 409 «Перевиконання плану» (NOP на першому проводі; активний при cycle `post → unpost → редагували план → post`)
- `sum(produced_qty) < sum(task_line.quantity)` без `allow_deviation=True` → 409 «Недосдача»
- `allow_deviation=True` без `deviation_reason` → 400

**Effects:**
- `status = POSTED`, `posted_at = now()` (або custom з payload)
- Snapshot `required`/`available`/`deficit` на кожен IssueLine
- Init `actual_quantity = quantity` на issue + output lines (якщо NULL)
- Upsert OutputLine snapshot з агрегата `ProductionReportLine.produced_qty` per task_line

### `UNPOST` (`POSTED → DRAFT`)

**Guards:**
- `_assert_status(wo, POSTED)`
- `not exists(posted MaterialIssueNote OR posted ProductionReport)` → 409 «Спочатку розпровести [список]»
- `not exists(draft MaterialIssueNote OR draft ProductionReport)` → 409 «Спочатку видаліть draft-документи: [список]»

**Effects:**
- `status = DRAFT`, `posted_at = NULL`
- `actual_quantity = NULL` на всіх issue + output lines
- Optional `reason` → `django-simple-history._change_reason`

### `DELETE` (`DRAFT` only)

**Guards:**
- `_assert_status(wo, DRAFT)`
- `not exists(MaterialIssueNote OR ProductionReport OR GoodsReceipt on this WO)` → 409 з переліком блокерів. StockReceipt не має FK на WO, тому не блокує.

Cancel-flow видалено повністю (ADR-0004).

## Шапка Документа

Спільні поля: `project` (FK), `number` (auto per project+type: `C-001`), `work_order_type`, `status`, `posted_at`, `work_date`, `notes`, `created_by` (FK → User, required; "Майстер").

**Cutter-поля:** `kerf_mm` (ширина пропилу), `remnant_threshold_mm` (мінімальна корисна довжина залишку), `allow_join_from_two`.

## Line-Моделі

### `WorkOrderTaskLine` — що виготовити

Поля: `part` FK, `assembly` FK, `quantity` (planned), `operation` FK → Operation, `norm_hours_per_unit`, `store_transfer_quantity`, `notes`. `line_status` (`PLANNED → IN_PROGRESS → DONE`) — обчислюється з агрегата ProductionReport рядків.

Target за типом наряду: **cutter** — `part` required, `assembly` заборонена (виготовляємо деталь); **welder** — `assembly` required, `part` заборонена (збираємо вузол). `quantity` = скільки штук вузла зібрати.

### `WorkOrderIssueLine` — планована видача

Снепшот того що cutter / майстер запланував видати. `actual_quantity` — nullable legacy поле (заповнюється у POSTED через state-aware PATCH).

Target за типом наряду:
- **cutter** — рівно один з `{material_stock_lot, material_stock_item}` (матеріал; конкретний лот/обрізок, advisory).
- **welder** — видача рівня **«Деталь + кількість»** (план; ADR-0007). **Не** закріплює конкретні `StockItem`-штуки — однакові деталі взаємозамінні, резервацій немає (ADR-0001). Конкретні per-piece штуки обираються FIFO лише при створенні `MaterialIssueNote`. Видача групується по спільних деталях кількох вузлів.

> Відкрита розвилка імплементації (ADR-0007): (a) персистити `WorkOrderIssueLine` з `part`+`quantity` (schema-delta — наявна не-cutter гілка вимагала `stock_item`); або (b) не персистити, рахувати з task-lines × BOM на льоту. UX однаковий.

Поля: target FK(s), `quantity` (planned), snapshot fields (`required_quantity_snapshot`, `available_quantity_snapshot`, `deficit_quantity_snapshot`), `actual_quantity` (nullable), `notes`.

Editable у DRAFT: повна свобода. У POSTED: PATCH `actual_quantity + reason` (audit через `_change_reason`).

### `WorkOrderOutputLine` — read-only snapshot випуску

Read-only агрегат: при `WorkOrder.post` автоматично заповнюється з `SUM(ProductionReportLine.produced_qty)` per task_line. Прямі INSERT/UPDATE з API/сервісів заборонені. У POSTED: PATCH `actual_quantity + reason` (state-aware). Target: **cutter** — `part`; **welder** — `assembly` (випущені вузли).

### `WorkOrderCutPlanLine` / `WorkOrderCutPlanPlacement` — trace cutter planner-а

**Тільки cutter.** Наряд зварювальника плану розкрою не має взагалі (немає оптимізації).

Persisted trace результату `optimize`. **Advisory** (рекомендація для комірника при створенні `MaterialIssueNote`), не pre-allocation. Зберігає: source (рівно один з `source_material_stock_lot` або `source_material_stock_item`), segment / kerf / used length / remainder, expected remnant metadata.

Immutable у `POSTED`. Lot-sourced cut plan lines зберігають тільки FK на lot + segment / used length (fungible одиниці; конкретна штука не маркується).

## Довідники

### `Operation`

Каталог виробничих операцій. Поля: `code`, `name`, `work_order_types` (для яких типів WO), `is_active`. Seed: «Різання».

## `optimize` (Cutter)

Працює тільки у `draft`. Перебудовує `WorkOrderIssueLine` + `WorkOrderCutPlanLine` + `WorkOrderCutPlanPlacement`. Прогноз обрізків зберігається у `WorkOrderCutPlanLine.remainder_mm` (використовується для prefill у `GoodsReceipt` коли робітник повертає матеріал на склад).

Параметри: `kerf_mm`, `remnant_threshold_mm`, `allow_join_from_two`.

Algorithm + invariants (I1-I8 per-record, C1-C9 cross-record) + determinism — реалізація у `apps/workorders/services/cutter.py`; FFD bin-packing з обрізками раніше за raw, deterministic tie-breaks за `id ASC`. Error contract: 409 wrong state/kind/deficit, 400 missing/invalid params, 403 unauth.

### Cut plan editing (Phase 2)

Поряд з автоматичним FFD-планером (`POST /optimize`) майстер може **вручну
редагувати план** через `POST /api/work-orders/{id}/cut-plan/replace`.

**Дозволяється тільки у `DRAFT`.** Для POSTED WO — спершу unpost (ADR-0005:
universal post/unpost).

**Контракт endpoint-у:**

- Payload — повний план (`kerf_mm + lines[]` з placements кожного CPL).
- Backend atomic wipe-and-replace: видаляє CPL+Placements+IssueLine+OutputLine,
  створює новий план з payload.
- Auto-sync TaskLine.quantity: bi-directional (`+placement`++, `-placement`--).
  Невідомі part_id у placements → auto-create TaskLine з
  `_change_reason='cut-plan-edit-autocreate'`.
- Welded join = ≥2 placements з тим самим `task_line_id + is_join_segment=True`.
  Allow тільки коли `wo.allow_join_from_two=True`.
- Invariants — full enforcement у `services/cutter_replace_validators.py`:
  XOR source, source наявність + кількість, material match, project match,
  `Σplacements + N×kerf + remnant + scrap = source_length`, mutually-exclusive
  remnant/scrap, contiguous sort_order, welded join count exactly 2 per task.

**Error response:**

- 400 — payload validation (наприклад length-conservation broken).
- 409 — state conflict (WO not DRAFT, kind ≠ CUTTER).

**Picker endpoint:**

`GET /api/work-orders/{id}/cut-plan/sources` повертає flat list доступних
джерел (MaterialStockLot + MaterialStockItem remnants) для матеріалів,
що фігурують у task_lines.

### Cross-project material visibility (T11)

Material auto-fill — `GET /api/projects/{project_id}/material-stock-lots?include_cross_project_warehouses=true&material_id=...`. Endpoint розширює фільтр: замість `lot.project_id=path_project_id` повертає лоти **усіх warehouse-ів** для запитуваного матеріалу (project + global + foreign-project); `path_project_id` стає reference point для `requires_transfer`. Schema `MaterialStockLotOut` має поля `warehouse_project_id` (для UI badge «глобальний / проектний») і `requires_transfer` (computed boolean: `True` коли `warehouse.project_id != reference_project_id AND warehouse.project_id IS NOT NULL`). Глобальні warehouse (`project=NULL`) — завжди `requires_transfer=False`. Legacy callers (без `include_cross_project_warehouses`) отримують старий strict-filter behaviour.

UI у cutter auto-fill dialog:
- лоти `requires_transfer=False` — selectable (можна одразу обрати у Issue Line);
- лоти `requires_transfer=True` — disabled з badge «потрібне переміщення», hint «створи Transfer з чужого warehouse у свій склад, потім повертайся».

Constraint у `WorkOrderCutPlanLine.source_material_stock_lot` (cutter direct consume): β-rule — `source_material_stock_lot.warehouse.project ∈ {WO.project, NULL}` (примусово під час `post_work_order_cutter`).

## Subordinate Document Flows

### MIN-flow (`MaterialIssueNote`)

1. Operator вибирає WO → видно `wo.project` → доступні warehouse-и фільтруються `project ∈ {wo.project, NULL}`.
2. У формі обирається `source_warehouse`; список можливих target-ів (MSL/MSI/StockItem) фільтрується по `warehouse=source_warehouse`.
3. `post` — мутує stock з обраного warehouse: декремент `MaterialStockLot.quantity` / flip `MaterialStockItem.status` чи `StockItem.status` у `CONSUMED`.

β-cross-project barrier у `MaterialIssueNote.clean()`: `source_warehouse.project ∈ {WO.project, MIN.project, NULL}`; warehouse чужого проєкту відхиляється — спочатку треба `Transfer`. Деталі — `01_DOMAIN.md` §«Накладна на видачу матеріалів».

### GR-flow (`GoodsReceipt`)

1. Operator вибирає WO + `destination_warehouse` (warehouse цього ж проєкту або глобальний).
2. Lines: polymorphic target — material / part / assembly (catalog-level), `qty`, `is_remnant` (лише для material).
3. `post`:
   - material whole → find-or-merge `MaterialStockLot` у `destination_warehouse`;
   - material remnant → нові `MaterialStockItem` (`qty` штук) з `warehouse=destination_warehouse`;
   - part/assembly → per-piece `qty` нових `StockItem` з `warehouse=destination_warehouse`;
   - **Receive-only (ADR-0007):** прихідний **нічого не списує**. При прийомі вузла створюються `StockItem(assembly)` і **жодна деталь не споживається**. Списання деталей під вузол — окремий `MaterialIssueNote` у ланцюгу наряду зварювальника. Каскад Variant C прибрано. Прихідний без наряду може додати вузол без списання (ручний escape-hatch).

### Cutter-flow (`WorkOrder` + cutter optimize)

1. Material auto-fill повертає лоти у всіх warehouse, badge `requires_transfer` для cross-project (вище у §«Cross-project material visibility»).
2. Operator обирає лот зі свого warehouse (project або global); cross-project лот — disabled у UI, потребує Transfer.
3. `WorkOrderCutPlanLine.source_material_stock_lot` має β-rule: `warehouse.project ∈ {WO.project, NULL}` (перевіряється у `post_work_order_cutter` service).

### Welder-flow (`WorkOrder` welder, ADR-0007)

1. «Заповнити з вузлів»: обираєш вузол (`Assembly` проєкту) + кількість → BOM розкладається (один рівень) → рядок-завдання (вузол × N) + видача (деталі × N). Кілька вузлів → видача **групується** по спільних деталях.
2. Без оптимізації / плану розкрою. Видача — план рівня `Деталь+кількість`, конкретні штуки не закріплюються.
3. Ланцюг документів (як cutter): `post` (0 стоку) → `MaterialIssueNote` (списує деталі, FIFO per-piece) → `ProductionReport` (work-log) → `GoodsReceipt` (додає вузли, receive-only).
4. Deficit при `post`: `validate_can_issue` рахує наявні AVAILABLE `StockItem(part)` проєкту vs потрібно; недосдача/перевиконання — як cutter (`allow_deviation` + `deviation_reason`).

## Stock Effects Summary

| Подія | Що пише |
|---|---|
| `WorkOrder.post` / `.unpost` / `.delete` | — нічого — |
| `MaterialIssueNote.post` | прямі мутації стоку у `source_warehouse` (декремент `lot.quantity` або flip `item.status=consumed`); audit через `django-simple-history` |
| `MaterialIssueNote.unpost` | реверс мутацій; reincrement / unflip |
| `ProductionReport.post` / `.unpost` | 0 stock-мутацій (pure work-log, ADR-0003 Iter 1) |
| `GoodsReceipt.post` | створення/merge у `MaterialStockLot`/`MaterialStockItem`/`StockItem` у `destination_warehouse`. **Receive-only (ADR-0007): нічого не споживає** — для assembly лише create `StockItem(assembly)`, без каскаду |
| `GoodsReceipt.unpost` | soft-delete створених рядків / зменшення quantity (реверс-каскаду немає — каскаду немає) |
| `StockReceipt.post` / `.unpost` | створення/merge матеріальних лотів у `destination_warehouse` / реверс |
| `Transfer.post` / `.unpost` | переміщення raw stock між warehouse (MSL split+find-or-merge / MSI rebind); деталі/вузли НЕ переміщуються |

## Чого Немає В Поточній Моделі

- Окремий persisted WIP-контур (Iter 2 placeholder).
- Облік годин роботи (planned vs actual).
- Row-level permissions.
- Multi-project наряди.
- Reservations (видалено — ADR-0001).
- `MaterialReturnNote` (видалено — ADR-0002; повернення через `GoodsReceipt`).
- `WorkOrderReturnLine` (видалено разом з `MaterialReturnNote`).
- `ProductionReportReturnLine` (видалено у ADR-0003 Iter 1).
- Окрема роль комірника — наразі адмін підписує і MIN і PR.

Деталі по downstream-документам (MaterialIssueNote, ProductionReport, GoodsReceipt) — у `docs/04_DATA_MODEL.md` (field reference).
