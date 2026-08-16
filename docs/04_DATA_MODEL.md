# Backend Data Model

> **Поточний стан після ADR-0003/0004/0005:** документообіг standalone (FK `work_order` і `project` опційні); `InventoryTransaction`-ledger знято; WorkOrder — `DRAFT ↔ POSTED`; повернення матеріалу через `GoodsReceipt`; usual post/unpost для всіх документів. `Supplier` модель введена в Iter 1 і прибрана у post-Iter-1 cleanup.

## Числова Точність

| Значення | Django тип |
|---|---|
| Довжина (мм) | `PositiveIntegerField` |
| Маса (кг) | `DecimalField(max_digits=10, decimal_places=3)` |
| Години | `DecimalField(max_digits=6, decimal_places=2)` |
| Ціна UAH | `DecimalField(max_digits=10, decimal_places=2)` |
| Площа м² | `DecimalField(max_digits=10, decimal_places=4)` |
| Кількість (штуки) | `PositiveIntegerField` |
| Kerf (мм) | `DecimalField(max_digits=5, decimal_places=2)` |

**`float` не використовується ніколи.**

---

## Контракт дат документів (1С-семантика)

Кожен документ (StockReceipt, WorkOrder, MaterialIssueNote, ProductionReport,
GoodsReceipt, Transfer) має **три різні моменти**, які не змішуються:

| Шар | Поле | Хто керує | Backdate | Роль |
|---|---|---|---|---|
| **Облікова дата** | `*_date` (`document_date`/`work_date`/`issue_date`/`shift_date`/`receipt_date`/`transfer_date`), `DateField` | оператор (у DRAFT) | ✅ так | = 1С-«Дата»: **драйвер періоду/хронології у звітах**; заднім числом — саме тут |
| **Час проведення** | `posted_at`, `DateTime, nullable` | система (`timezone.now()` у post, `None` у unpost) | ❌ ні | read-only аудит «коли фактично провели»; оператор НЕ задає |
| **Технічна** | `created_at`, `auto_now_add` | система | ❌ | «коли завели рядок»; для логів/сортування |

- `status` (`draft`/`posted`) = стан «проведено?»; «хто провів/завів» — прямі FK (`created_by`/`storekeeper`/`recipient`).
- **`updated_at` на документах знято** (лишився тільки на stock/sequence/line-моделях); аудит змін («що і коли») — у `django-simple-history`.
- **Звіт руху** (`apps.reports`) ключиться на **облікову дату**, не на `posted_at`: документ, датований минулим періодом, потрапляє у свій період незалежно від часу проведення. ОСВ-форма: Опочаток | Прихід | Видаток | Закінець (`opening_balance = closing − обороти`).
  - **Idle-stock:** позиція із залишком, але **без руху** у вікні, **показується** як Опочаток=Закінець, 0 обороту (носій — синтетична `MovementEvent(qty_delta=0, is_synthetic=True)`, метадані з `closing_events`; document-рядок не емітиться). Підсумки складу/групи/проєкту включають лежачий запас. Пін: `apps/reports/tests/test_backdate_and_opening.py`.
- Бекдейт «просто працює» без перепроведення послідовності: ledger знято (ADR-0003), звіт реконструюється з поточного стану документів щоразу.

---

## 1. BOM (`apps.bom`)

### `Project`

Кореневий виробничий контекст.

| Поле | Тип | Notes |
|---|---|---|
| `code` | CharField, unique | ручне |
| `name` | CharField | |
| `customer_name` | CharField, blank | |
| `notes` | TextField, blank | |
| `is_active` | BooleanField, default=True | для прихованих/архівних |
| `created_at`, `updated_at` | DateTime | |

Historical: ✅.

### `Part`

| Поле | Тип | Notes |
|---|---|---|
| `project` | FK → Project, CASCADE | |
| `material` | FK → catalog.Material, PROTECT | глобальний матеріал |
| `no` | PositiveIntegerField, nullable | інженерна «поз. N» з креслення — як деталь називають у цеху і як на неї посилаються специфікації марок |
| `code` | CharField | auto через `generate_code(project, kind=DET)` |
| `name` | CharField | |
| `qty_total` | PositiveIntegerField, default 0 | скільки штук деталі потрібно на проєкт **за кресленням** — дзеркало `Assembly.quantity_planned`. `0` = на аркуші не вказано |
| `length_mm` | PositiveIntegerField, nullable | |
| `unit_weight_kg` | Decimal, nullable | |
| `drawing_sheet` | FK → DrawingSheet, PROTECT, nullable | |
| `dxf_file` | FileField, nullable | `upload_to="dxf/%Y/%m/"` для CNC plate-деталей |
| `default_unit` | FK → UnitOfMeasure, PROTECT, nullable | |
| `group` | FK → NomenclatureGroup, PROTECT, nullable | |
| `notes`, `is_active`, `created_at`, `updated_at` | стандарт | |

Інваріанти: `(project, code)` unique; `(project, no)` unique серед рядків з `no IS NOT NULL` (partial constraint); `group.project == project`. Historical: ✅.

`no` — nullable, бо деталь можна завести вручну, поза кресленням. Для деталей з імпорту воно обов'язкове де-факто: саме `no` робить повторний імпорт того самого проєкту additive (деталь із таким номером уже є → пропускаємо, а не дублюємо) і саме за ним специфікації марок посилаються на деталі. Деталі без `no` імпорт трактує як непов'язані й виносить у звіт.

`qty_total` — задекларована кресленням потреба, а не похідна від BOM. Тримати її окремо потрібно, бо це **друге незалежне джерело** тієї самої величини: `Σ по марках (кількість на екземпляр × тираж марки)` має дати рівно `qty_total`, і розбіжність означає помилку читання креслення або помилку самого креслення. Без збереженого `qty_total` звірка неможлива для пакета, завантаженого частинами (аркуші деталей і аркуші марок приходять різними порціями).

### `Assembly`

| Поле | Тип | Notes |
|---|---|---|
| `project` | FK → Project, CASCADE | |
| `code` | CharField | auto через `generate_code(project, kind=ASM)` |
| `name` | CharField | |
| `quantity_planned` | PositiveIntegerField | |
| `unit_weight_kg` | Decimal, nullable | |
| `paint_area_m2` | Decimal, nullable | |
| `drawing_sheet` | FK → DrawingSheet, PROTECT, nullable | |
| `default_unit` | FK → UnitOfMeasure, PROTECT, nullable | |
| `group` | FK → NomenclatureGroup, PROTECT, nullable | |
| `notes`, `is_active`, timestamps | стандарт | |

Інваріанти: `(project, code)` unique; `drawing_sheet.file.project == project`; `group.project == project`. Historical: ✅.

### `AssemblyComponent`

Рекурсивний BOM-row.

| Поле | Тип |
|---|---|
| `project` | FK |
| `parent_assembly` | FK → Assembly |
| `component_part` | FK → Part, nullable |
| `component_assembly` | FK → Assembly, nullable |
| `quantity` | PositiveIntegerField |

Інваріанти: рівно одна ціль з `component_part` / `component_assembly`; усі з одного проєкту; цикли заборонені (`clean()`). Index: `parent_assembly`. Historical: ✅.

### `ProjectDrawingFile`

| Поле | Тип |
|---|---|
| `project` | FK → Project |
| `name` | CharField |
| `pdf` | FileField, `upload_to="drawings/%Y/%m/"` |
| `uploaded_at`, `uploaded_by` | DateTime + FK → User, PROTECT |

Historical: ✅ (metadata only).

### `DrawingSheet`

| Поле | Тип |
|---|---|
| `file` | FK → ProjectDrawingFile, CASCADE |
| `sheet_no` | CharField |
| `pdf_page_number` | PositiveIntegerField |
| `preview_image_path` | CharField |

Інваріант: `(file, sheet_no)` unique. Historical: ✅.

API: `GET /api/drawing-sheets/{id}/` — повертає `DrawingSheetOut` з `preview_url`, `pdf_url`, `file_name`.

### `UnitOfMeasure`

Глобальний каталог одиниць виміру.

| Поле | Тип | Notes |
|---|---|---|
| `code` | CharField(16), unique, auto, editable=False | формат `U-{pk+1}` через `save()` |
| `name` | CharField(64) | "Штука", "Кілограм", "Метр" |
| `short_name` | CharField(8) | "шт", "кг", "м" |
| `is_active` | BooleanField | |
| timestamps | DateTime | |

Historical: ✅.

### `NomenclatureGroup`

Project-scoped ієрархічний довідник.

| Поле | Тип | Notes |
|---|---|---|
| `project` | FK → Project, CASCADE | |
| `parent` | FK → self, PROTECT, nullable | |
| `code` | CharField(64) | |
| `name` | CharField(255) | |
| `is_active` | BooleanField | |

Інваріанти: `parent.project == project`; цикли заборонені; `(project, parent, code)` unique. Index: `(project, parent)`. Computed: `depth`. Historical: ✅.

Глобальна група: `NomenclatureGroup` з `project=NULL` (catalog tree поряд з `catalog.Material`).

---

## 2. Catalog (`apps.catalog`)

### `catalog.Material`

Глобальний каталог матеріалів. PROTECT cascade від усіх посилань.

| Поле | Тип | Notes |
|---|---|---|
| `code` | CharField(64), unique global | ручне (JSON-key `MAT-NNN`) |
| `name` | CharField(255), required | "Профіль 100x60x3", "Лист 6x75" |
| `profile` | CharField(64), blank | сортамент (e.g. "T6", "L75x75x6") |
| `steel_grade` | CharField(32), blank | "С245", "С255", "С345" |
| `default_unit` | FK → UnitOfMeasure, PROTECT, nullable | "шт" / "кг" / "м" |
| `group` | FK → NomenclatureGroup, PROTECT, nullable | global only (`group.project IS NULL`) |
| `notes`, `is_active`, timestamps | стандарт | |

Інваріанти: `code` глобально unique; `group_id IS NULL OR group.project_id IS NULL`; `name` not blank. Historical: ✅.

Service: `apps.catalog.services.materials.get_or_create_material(code, name, defaults)` — повертає `(Material, created: bool)`; дедуплікує за `code`; existing wins.

Re-attach: `apps.bom.services.parts.attach_material(part, material)` + `bulk_attach_material(parts, material)`.

---

## 3. Inventory (`apps.inventory`)

### `StockReceiptNumberSequence`

Per-project лічильник для авто-номерації SR.

| Поле | Тип |
|---|---|
| `project` | FK → Project, CASCADE |
| `next_number` | PositiveIntegerField, default=1 |
| `updated_at` | DateTime |

Алокація: `apps.inventory.services.numbering.allocate_receipt_number(project)` під `select_for_update` повертає `{PROJ4}-SR-{N:04d}` (PROJ4 — перші 4 символи `Project.code`).

### `StockReceipt`

Зовнішня поставка.

| Поле | Тип | Notes |
|---|---|---|
| `project` | FK | |
| `destination_warehouse` | FK → warehouse.Warehouse, PROTECT, nullable | склад призначення; `null=True` для DRAFT, обов'язково при `post` (service guard) |
| `title` | CharField | |
| `number` | CharField(32), auto, db_index | `{PROJ4}-SR-{NNNN}` |
| `document_number` | CharField, blank | номер від постачальника |
| `document_date` | DateField, default=now | **облікова дата** (1С-«Дата») — драйвер звітів, backdatable |
| `notes` | TextField, blank | |
| `status` | CharField, choices=DRAFT/POSTED | |
| `posted_at` | DateTime, nullable | read-only аудит «коли провели» (`now()`); оператор не задає |
| `created_by` | FK → User, PROTECT, nullable | |
| `created_at` | DateTime | (`updated_at` знято — аудит у `simple-history`) |

При `post`: усі створені `MaterialStockLot` / `StockItem` отримують `warehouse=sr.destination_warehouse`; обрізки (MSI) не створюються тут. Cross-project дозволено (raw stock може лежати у будь-якому warehouse, незалежно від `project`).

Historical: ✅.

### `StockReceiptLine`

| Поле | Тип | Notes |
|---|---|---|
| `receipt` | FK → StockReceipt, CASCADE | |
| `line_type` | enum | `material` / `part` / `assembly` |
| `material` / `part` / `assembly` | FK, рівно один | відповідно до `line_type` |
| `quantity` | PositiveIntegerField | |
| `length_mm`, `weight_kg` | nullable | для material — per-unit |
| `unit_price`, `currency`, `vat_rate` | dead-fields, Iter 2 wiring | |
| `notes` | TextField, blank | |

Historical: ✅.

При `post`: raw → `MaterialStockLot` (per-receipt-line, новий рядок з `quantity=line.quantity`); parts/assemblies → `StockItem` per-piece (цикл створення `line.quantity` рядків з `quantity=1` кожен); обрізки (MSI) тут не створюються.

### `MaterialStockLot`

Aggregated raw stock — 1 рядок = N однакових штук.

| Поле | Тип | Notes |
|---|---|---|
| `project` | FK → bom.Project, PROTECT, **nullable** | ownership tag; `NULL` = нічийний (спільний пул). Не локація (ADR-0006) |
| `material` | FK → catalog.Material, PROTECT | |
| `warehouse` | FK → warehouse.Warehouse, PROTECT | фізична локація; **обов'язково завжди** (вкл. `quantity=0`/історичні рядки) |
| `quantity` | PositiveIntegerField | штук у партії |
| `length_mm` | PositiveIntegerField, nullable | довжина однієї штуки |
| `width_mm`, `height_mm` | PositiveIntegerField, nullable | |
| `weight_kg` | Decimal(10,3), nullable | маса однієї штуки |
| `origin` | enum | `receipt` / `adjustment` |
| `receipt_line` | FK → StockReceiptLine, PROTECT, nullable | якщо origin=receipt |
| `purchase_price` | Decimal, nullable | Iter 2 wiring з SR |
| `notes` | TextField, blank | |
| `is_deleted` (db_index), `deleted_at` | soft-delete | автоматично коли `quantity=0` |
| timestamps | DateTime | |

Інваріанти: `origin=receipt → receipt_line NOT NULL`; `origin=adjustment → receipt_line NULL, notes обов'язкове`; `quantity >= 0`; `warehouse NOT NULL` (завжди). `origin=work_order` НЕ дозволено (обрізки → `MaterialStockItem`). Власність на `project` (nullable); локація (`warehouse`) і власність незалежні — будь-який лот у будь-якому складі (ADR-0006). `Transfer` перепризначає `project` (перештамп, вкл. `NULL`).

Indexes: `(project, material, is_deleted)`; `(project, material, length_mm, is_deleted)` (для find-or-merge); `(warehouse, material, is_deleted)` (для warehouse-scoped пошуку).

Managers: `objects.active()`, `objects.available()`. Historical: ✅.

**Receipt:** find-or-merge у existing lot з тими ж `(project, material, length_mm, width_mm, height_mm, weight_kg)`, інакше створюється новий — без циклу.

**Cutter:** lazy-explode на віртуальні штуки через `WorkOrderIssueLine.material_stock_lot` FK; при post `lot.quantity -= used_count`; коли 0 → `is_deleted=True`.

### `MaterialStockItem`

Per-piece — **тільки** обрізки.

| Поле | Тип | Notes |
|---|---|---|
| `project` | FK → bom.Project, PROTECT, **nullable** | ownership tag; `NULL` = нічийний обрізок (спільний пул) |
| `material` | FK → catalog.Material, PROTECT | |
| `warehouse` | FK → warehouse.Warehouse, PROTECT | фізична локація; **обов'язково завжди** (вкл. CONSUMED/історичні) |
| `origin` | enum | `work_order` / `adjustment`. `receipt` НЕ дозволено |
| `length_mm` | PositiveIntegerField | обов'язкове |
| `width_mm`, `height_mm` | PositiveIntegerField, nullable | |
| `weight_kg` | Decimal(10,3), nullable | |
| `status` | enum | `available` / `consumed` |
| `notes` | TextField, blank | |
| `source_work_order` | FK → WorkOrder, PROTECT, nullable | якщо origin=work_order |
| `source_goods_receipt_line` | FK → warehouse.GoodsReceiptLine, SET_NULL, nullable | для GR.unpost discovery |
| `purchase_price` | Decimal, nullable | Iter 2 wiring |
| `is_deleted` (db_index), `deleted_at` | soft-delete | |
| timestamps | DateTime | |

**Видалено (Phase 11.5):** `stock_type` (завжди remnant); `parent_item` (lineage без штрихкодів — фікція); `receipt_line` (обрізки не з receipt).

Інваріанти: `origin=work_order → source_work_order NOT NULL`; `origin=adjustment → source_work_order NULL, notes обов'язкове`; `length_mm` обов'язкове; `warehouse NOT NULL` (завжди). Власність на `project` (nullable); локація вільна — будь-який обрізок у будь-якому складі. `Transfer` переміщує між warehouse + перештамповує `project`.

Indexes: `(project, material, status, is_deleted)`; `(project, is_deleted)`. Managers: `objects` (active), `all_objects`. Historical: ✅.

### `StockItem`

**Per-piece** одиниця деталі або вузла на складі (unified discriminator з MSI-аналогом для raw remnants). **1 рядок = 1 фізична штука.** Receipt of `N` штук → `N` окремих рядків.

| Поле | Тип | Notes |
|---|---|---|
| `project` | FK, **NOT NULL** | related_name=`stock_items`; **catalog-locked** = `part`/`assembly`.project (деталь/вузол завжди мають проект) |
| `item_kind` | enum | `part` / `assembly` |
| `part` | FK → Part, nullable | exactly-one з assembly |
| `assembly` | FK → Assembly, nullable | exactly-one з part |
| `warehouse` | FK → warehouse.Warehouse, PROTECT | фізична локація; **обов'язково завжди** (вкл. CONSUMED/історичні). Жодного β-constraint — будь-який склад (ADR-0006) |
| `origin` | enum | `receipt` / `work_order` / `adjustment` |
| `quantity` | PositiveIntegerField | **завжди 1** (legacy, dead-weight; буде видалено) |
| `status` | enum | `available` / `consumed` (дзеркало MSI) |
| `notes` | TextField, blank | per-piece |
| `receipt_line` | FK, nullable | якщо origin=receipt |
| `source_work_order` | FK, nullable | якщо origin=work_order |
| `source_goods_receipt_line` | FK → warehouse.GoodsReceiptLine, SET_NULL, nullable | штука СТВОРЕНА цим рядком GR — для точного GR.unpost discovery (ортогональний до `origin`) |
| `consumed_by_goods_receipt_line` | FK → warehouse.GoodsReceiptLine, SET_NULL, nullable | **видаляється (ADR-0007)** — поле обслуговувало Variant C cascade у GR, який прибрано (прихідний receive-only). Списання деталей під вузол — через `MaterialIssueNote` (`consumed`-flip + history), не через GR |
| `purchase_price` | Decimal, nullable | per-piece має сенс; Iter 2 wiring |
| `is_deleted`, `deleted_at` | soft-delete | admin error correction |
| timestamps | DateTime | |

Інваріанти: `item_kind=part → part NOT NULL, assembly NULL` (і навпаки); `origin=receipt → receipt_line NOT NULL`; `origin=work_order → source_work_order NOT NULL`; `project == part/assembly.project` (catalog-locked); `warehouse NOT NULL` (завжди).

**Власність деталі/вузла catalog-locked (ADR-0006):** `StockItem.project` дорівнює проєкту креслення (`Part.project` / `Assembly.project`) і **не перепризначається переміщенням** — для перевласнення потрібна окрема операція (списання + новий прихід). Локація ж вільна: `Transfer` **переміщує** деталь/вузол між будь-якими складами (лише warehouse, проєкт незмінний — рядок дозволений, якщо `transfer.target_project` = проєкту штуки). Жодного β-constraint «warehouse vs project». Детальна семантика — `CONTEXT.md` §«Власність stock».

**Producers (per-piece):**
- `StockReceipt.post`: `_create_part_stock_lot` / `_create_assembly_stock_lot` — цикл-створення `line.quantity` рядків з `quantity=1` кожен.
- `GoodsReceipt.post`: `_apply_part` / `_apply_assembly` — теж цикл-створення (find-or-merge видалено).

**Consumers (`MaterialIssueNoteLine.stock_lot` FK):**
- `MIN.post`: target StockItem → `status=CONSUMED` (qty_issued завжди = 1, як для MSI).
- `MIN.unpost`: `status=AVAILABLE`.

**Reversers:**
- `SR.unpost`: `_validate_items_untouched` перевіряє `count(line.created_stock_items.filter(is_deleted=False, status=AVAILABLE)) == line.quantity`; `_soft_delete_created_lots` пройде по всіх N штуках з save() (для simple_history).
- `GR.unpost`: key-based discovery — знайти `line.qty` available pieces за `(project, item_kind, part_id/assembly_id, status=AVAILABLE)`, soft-delete.

Read-side: `deficits` і `availability` використовують `COUNT('id')` замість `Sum('quantity')` (per-piece math).

Constraints: `stockitem_kind_matches_fk`, `stockitem_origin_source_coherent`. Indexes: `stockitem_project_kind_idx`, `stockitem_proj_del_idx`. Historical: ✅.

> **Legacy aliases (deferred rename):** FK поле `ProductionReportLine.consumed_from_lot` досі носить стару назву `*_lot`. Вказує на `StockItem` через FK; rename до `consumed_from_item` (чи аналогічний) відкладено окремим follow-up. FK на `MaterialIssueNoteLine` і `WorkOrderIssueLine` вже перейменовано на `stock_item` у коді.

### Audit-trail (no ledger)

`InventoryTransaction` ledger видалено. Audit-trail на:
- `django-simple-history` snapshot'ах на `MaterialStockLot`, `MaterialStockItem`, `StockItem`, документах — кожне `save()` пише запис з `history_user`, `history_date`, `history_change_reason`.
- статусах + `posted_at` + `created_by` на самих документах.
- FK на джерело з лотів/items на документи (`MaterialStockLot.receipt_line`, `MaterialStockItem.source_goods_receipt_line`, `StockItem.receipt_line`, `StockItem.source_goods_receipt_line` / `.consumed_by_goods_receipt_line`, `*.source_work_order`).

`unpost` обходить lines документа і реверсує стан стоку напряму (re-credit qty / re-status / soft-delete створених лотів).

---

## 4. Work Orders (`apps.workorders`)

### `Operation`

Каталог виробничих операцій.

| Поле | Тип | Notes |
|---|---|---|
| `code` | CharField(32), unique | |
| `name` | CharField(128) | |
| `work_order_types` | ArrayField(CharField, size=3) | список типів WO |
| `is_active` | BooleanField | |
| timestamps | DateTime | |

Historical: ✅. Seed: `("CUT", "Різання", [WorkOrderType.CUTTER])`, `("WELD", "Зварювання", [WorkOrderType.WELDER])` (ADR-0007).

### `WorkOrderNumberSequence`

| Поле | Тип |
|---|---|
| `project` | FK |
| `work_order_type` | enum |
| `next_number` | PositiveIntegerField |

`(project, work_order_type)` unique. `select_for_update` при allocation.

### `WorkOrder`

| Поле | Тип | Notes |
|---|---|---|
| `project` | FK | |
| `number` | CharField | auto per `(project, type)` — `C-001` (cutter), `З-001` (welder) |
| `work_order_type` | enum | `cutter` / `welder` (ADR-0007). `fitter` — поза scope |
| `status` | enum | **`draft` / `posted`** (ADR-0004) |
| `work_date` | DateField | **облікова дата** (1С-«Дата») — драйвер звітів, backdatable |
| `notes` | TextField, blank | |
| `created_by` | FK → User, PROTECT | майстер ("Майстер" у Excel export) |
| `posted_at` | DateTime, nullable | read-only аудит «коли провели» (`now()`); оператор не задає |
| `kerf_mm`, `remnant_threshold_mm`, `allow_join_from_two` | nullable | cutter-only |

> `created_at` присутній; `updated_at` знято (аудит змін — у `simple-history`).

Інваріанти: `(project, number)` unique; state transitions тільки через `apps.workorders.services.{state,cutter}`; posted document editing — тільки через state-aware PATCH з audit reason. Historical: ✅.

> Поля `issued_at`, `cancelled_at`, `cancel_reason` видалені у ADR-0004. Endpoints `/issue`, `/cancel`, `/cancel-preflight` видалено; `/recall` перейменовано на `/unpost`.

### `WorkOrderTaskLine`

| Поле | Тип | Notes |
|---|---|---|
| `work_order` | FK | (base) |
| `part` | FK → Part, nullable | cutter: required; welder: заборонене |
| `assembly` | FK, nullable | cutter: заборонене; welder: required (вузол, який збираємо) |
| `quantity` | PositiveIntegerField | planned, locked у POSTED |
| `operation` | FK → Operation | |
| `norm_hours_per_unit` | Decimal(6,2) | |
| `line_status` | enum | `PLANNED → IN_PROGRESS → DONE` (computed з ProductionReport) |
| `store_transfer_quantity` | nullable | snapshot |
| `notes` | TextField, blank | |

Property: `unit` — з Part/Assembly («шт»).

### `WorkOrderIssueLine`

| Поле | Тип |
|---|---|
| `work_order` | FK |
| `material_stock_lot` | FK → MaterialStockLot, PROTECT, nullable |
| `material_stock_item` | FK → MaterialStockItem, PROTECT, nullable |
| `stock_item` | FK → StockItem, PROTECT, nullable |
| `part` | FK → Part, PROTECT, nullable — **welder, опція (a)** видачі рівня «Деталь+кількість» (див. розвилку нижче, ADR-0007) |
| `quantity` | PositiveIntegerField — planned |
| `actual_quantity` | PositiveIntegerField, nullable — editable у POSTED через state-aware PATCH |
| `required_quantity_snapshot`, `available_quantity_snapshot`, `deficit_quantity_snapshot` | nullable |
| `notes` | TextField, blank |

Constraint: exactly one target NOT NULL (CHECK).
- **cutter** — рівно один з `material_stock_lot` / `material_stock_item` (матеріал; advisory).
- **welder** — видача рівня «Деталь+кількість» (план; ADR-0007). **Не** закріплює конкретний `StockItem` — без резервацій (ADR-0001); per-piece штуки обираються FIFO лише у `MaterialIssueNote`. Видача групується по спільних деталях кількох вузлів.

> Відкрита розвилка (ADR-0007): (a) персистити з `part`+`quantity` (тоді CHECK-constraint оновлюється; попередня не-cutter гілка вимагала `stock_item`); або (b) не персистити issue-lines для welder, рахувати з task-lines × BOM на льоту. UX однаковий — вирішується при імплементації.

### `WorkOrderOutputLine`

Read-only snapshot. При `WorkOrder.post` авто-заповнюється з `SUM(ProductionReportLine.produced_qty)` per task_line.

| Поле | Тип | Notes |
|---|---|---|
| `work_order` | FK | |
| `part`, `assembly` | FK, exactly-one | |
| `quantity` | PositiveIntegerField | planned |
| `actual_quantity` | PositiveIntegerField, nullable | editable у POSTED через state-aware PATCH |
| `storekeeper` | FK → User | |
| `notes` | TextField, blank | |

Прямі INSERT/UPDATE з API/services заборонені — лише auto-generation у `state.post_work_order`.

### `WorkOrderCutPlanLine`

| Поле | Тип | Notes |
|---|---|---|
| `work_order` | FK, CASCADE | |
| `task_line` | FK → WorkOrderTaskLine, PROTECT, nullable | NULL для multi-placement |
| `output_line` | FK → WorkOrderOutputLine, PROTECT, nullable | NULL якщо task_line=NULL |
| `source_material_stock_lot` | FK → MaterialStockLot, PROTECT, nullable | exactly-one з msi |
| `source_material_stock_item` | FK → MaterialStockItem, PROTECT, nullable | exactly-one з lot |
| `source_length_mm` | PositiveIntegerField | довжина source-штуки |
| `segment_length_mm` | PositiveIntegerField | довжина сегменту |
| `kerf_mm` | Decimal(5,2) | ширина пропилу |
| `remnant_length_mm` | PositiveIntegerField, nullable | XOR з scrap_length_mm |
| `scrap_length_mm` | PositiveIntegerField, nullable | XOR з remnant_length_mm |
| `sort_order` | PositiveIntegerField | |

Constraint: `cutplanline_exactly_one_source` (`source_material_stock_lot` XOR `source_material_stock_item`). `clean()`: `source_length_mm >= segment_length_mm`; `remnant_length_mm` і `scrap_length_mm` взаємовиключні; якщо `task_line=NULL` → `output_line=NULL`. Immutable у POSTED.

#### Mutation entry points

- `POST /api/work-orders/{id}/optimize` — FFD planner (`services/cutter.py`).
  Full atomic replace.
- `POST /api/work-orders/{id}/cut-plan/replace` — manual editor commit
  (`services/cutter_replace.py`). Full atomic replace з user-built payload.
  Auto-sync TaskLine.quantity.

Інкрементальних CRUD-endpoint-ів на CPL/Placement **немає** — будь-яка зміна
плану проходить через один з двох atomic replace-ів. Це гарантує invariant
preservation (`Σplacements + N*kerf + remnant + scrap = source_length`,
mutually-exclusive remnant/scrap, etc).

### `WorkOrderCutPlanPlacement`

| Поле | Тип |
|---|---|
| `cut_plan_line` | FK |
| `task_line`, `output_line` | FK (child identity для multi-placement) |
| `part` | FK |
| `part_code_snapshot`, `part_length_mm` | |
| `is_join_segment` | BooleanField |
| `sort_order` | PositiveIntegerField |

Інваріанти: належить тому самому WO; `task_line.part == output_line.part == part`; immutable після post.

### Subordinate Documents (теж у `apps.workorders`)

Документи MIN + PR живуть у `apps/workorders/models.py` (історично разом з WO; FK `work_order` опційний — ADR-0005).

### `MaterialIssueNote`

Видача матеріалів зі складу.

| Поле | Тип | Notes |
|---|---|---|
| `number` | CharField(96), unique | per-project `НВ-{project.code}-{NNNN}` (race-safe counter `DocumentNumberSequence`); draft без проєкту тримає temp `НВ-NEW-…` до встановлення project |
| `work_order` | FK → WorkOrder, PROTECT, nullable | ADR-0005 standalone |
| `project` | FK → Project, nullable | auto-fill якщо WO задано |
| `issue_date` | DateField | |
| `storekeeper` | FK → User, PROTECT | |
| `recipient` | FK → User, PROTECT | |
| `source_warehouse` | FK → warehouse.Warehouse, PROTECT, nullable | склад джерело; `null=True` для DRAFT, обов'язково при `post` (service guard) |
| `status` | enum DRAFT/POSTED | |
| `posted_at` | DateTime, nullable | |
| `notes` | TextField, blank | |
| `created_by` | FK → User, PROTECT | |
| `created_at` | DateTime, auto | |

Інваріант: для POSTED `posted_at IS NOT NULL`; якщо `work_order` задано → `project == work_order.project` (auto-fill у services).

**Cross-project barrier при `post` (ADR-0006):** кожен спожитий `line.target.project` має **рівно** дорівнювати effective project видачі (`work_order.project` або `note.project`). Нічийний (`stock.project IS NULL`) і чужий матеріал спожити **не можна** — спочатку `Transfer` із перештампом у проект. Перенесено зі складу (`source_warehouse` більше не має `project`) на сам stock. Семантика — `CONTEXT.md` §«Споживання матеріалу». Historical: ✅.

### `MaterialIssueNoteLine`

| Поле | Тип | Notes |
|---|---|---|
| `note` | FK → MaterialIssueNote, CASCADE | |
| `material_stock_lot` | FK → MaterialStockLot, PROTECT, nullable | raw |
| `material_stock_item` | FK → MaterialStockItem, PROTECT, nullable | обрізок |
| `stock_item` | FK → StockItem, PROTECT, nullable | готова деталь/вузол (FK поки що в коді носить legacy ім'я `stock_lot` у деяких таблицях) |
| `qty_issued` | PositiveIntegerField > 0 | |
| `lot_substituted` | BooleanField, default False | прапор підміни cutter-рекомендації |
| `substitution_reason` | TextField, blank | обов'язковий якщо `lot_substituted=True` |
| `notes` | CharField(255), blank | |

Constraint: exactly-one з `{material_stock_lot, material_stock_item, stock_item}` NOT NULL.

**Warehouse coherency (`clean()`):** обраний target (MSL/MSI/StockItem) має лежати у `note.source_warehouse` — `line.target.warehouse_id == note.source_warehouse_id`. UI відображає лише stock з обраного складу; constraint — додатковий захист від admin/service shortcut.

### `ProductionReport`

Work-log за зміну.

| Поле | Тип | Notes |
|---|---|---|
| `number` | CharField(96), unique | per-project `ЗВ-{project.code}-{NNNN}` (race-safe counter `DocumentNumberSequence`); draft без проєкту тримає temp `ЗВ-NEW-…` до встановлення project |
| `work_order` | FK → WorkOrder, PROTECT, nullable | ADR-0005 |
| `project` | FK → Project, nullable | auto-fill |
| `shift_date` | DateField | бізнес-дата |
| `created_by` | FK → User, PROTECT | виконавець |
| `status` | enum DRAFT/POSTED | |
| `posted_at` | DateTime, nullable | |
| `reversal_of` | FK → self, PROTECT, nullable | dormant — закритий період |
| `notes` | TextField, blank | |
| `created_at` | DateTime, auto | |

PR.post — 0 stock-мутацій (pure work-log).

### `ProductionReportLine`

| Поле | Тип | Notes |
|---|---|---|
| `report` | FK → ProductionReport, CASCADE | |
| `task_line` | FK → WorkOrderTaskLine, PROTECT | |
| `produced_qty` | PositiveIntegerField | |
| `hours_spent` | Decimal(6,2) | |
| `material_consumed_qty` | PositiveIntegerField | |
| `consumed_from_lot` | FK → StockItem, PROTECT, nullable | єдиний consumption FK |
| `notes` | CharField(255), blank | |

> Тільки **один** consumption FK (`consumed_from_lot`) — не polymorphic. Material consumption tracking — через cutter-план + MIN, не на PR-лінії.

---

## 5. Warehouse (`apps.warehouse`)

### `Warehouse`

Іменована **фізична локація** для stock-у — довідник. Множинність: N штук. Склад **не має `project`** (ADR-0006) — це чиста локація («де лежить»), ортогональна до власності (`stock.project`). Усі склади рівнозначні; «глобальний/проектний склад» скасовано.

| Поле | Тип | Notes |
|---|---|---|
| `code` | CharField(32), unique | Бізнес-ідентифікатор складу |
| `name` | CharField(255) | Людська назва |
| `responsible` | FK → User, PROTECT | Відповідальний |
| `notes` | TextField, blank | Коментар |
| `is_active` | BooleanField, default=True | Soft-disable замість delete |
| `created_at` | DateTime, auto_now_add | |
| `updated_at` | DateTime, auto_now | |

`related_name`: `material_stock_lots`, `material_stock_items`, `stock_items`, `incoming_stock_receipts`, `incoming_goods_receipts`, `outgoing_issues`, `outgoing_transfers`, `incoming_transfers`, `transfer_seqs`.

**Видалення (ADR-0006):** `warehouse` обов'язковий завжди (на stock немає `SET_NULL`-slot-ів), тому склад, на який є **будь-яке** посилання (вкл. CONSUMED/історичні рядки та документи), hard-delete-ну **не підлягає** — `delete_warehouse` (`apps.warehouse.services.warehouse_service`) дозволяє його лише для геть порожнього складу без жодного FK (прибирання помилково створених). Звичайний шлях «прибрати склад» — `is_active=False` (soft-archive: зникає з нових документів, історичні посилання залишаються коректними).

Historical: ✅ (`HistoricalRecords`). Семантика — `CONTEXT.md` §«Склади».

### `TransferNumberSequence`

Per-warehouse per-year лічильник для авто-номерації `Transfer`. Sequence прив'язана до `source_warehouse` (а не destination): обчислюється у момент створення документа за вихідним складом.

| Поле | Тип |
|---|---|
| `warehouse` | FK → Warehouse, CASCADE, related_name=`transfer_seqs` |
| `year` | PositiveSmallIntegerField |
| `next_number` | PositiveIntegerField, default=1 |
| `updated_at` | DateTime, auto_now |

Constraints: `(warehouse, year)` unique (`uniq_transfer_seq_warehouse_year`). Формат номера: `T-{warehouse_code}-{YYYY}-{NNNN}`. Алокація через `apps.warehouse.services.numbering.allocate_transfer_number` під `select_for_update`.

### `Transfer`

Документ переміщення **будь-якого** stock між warehouse + опційний перештамп проєкту матеріалу (ADR-0006). Переміщує `MaterialStockLot` (split + find-or-merge у destination), `MaterialStockItem` (rebind warehouse) та `StockItem` part|assembly (rebind warehouse, проєкт незмінний). Семантика — `CONTEXT.md` §«Переміщення між складами».

| Поле | Тип | Notes |
|---|---|---|
| `number` | CharField(32), unique | auto `T-{WAREHOUSE}-{YYYY}-{NNNN}` |
| `source_warehouse` | FK → Warehouse, PROTECT | warehouse-джерело |
| `destination_warehouse` | FK → Warehouse, PROTECT | warehouse-приймач |
| `target_project` | FK → Project, PROTECT, **nullable** | призначення власності: перештамповує `project` матеріалу/обрізку (вкл. `NULL` = нічийний). Деталь/вузол — має дорівнювати їх проєкту |
| `transfer_date` | DateField | бізнес-дата переміщення |
| `status` | enum DRAFT/POSTED | universal post/unpost (ADR-0005) |
| `posted_at` | DateTime, nullable | заповнюється при `post` |
| `notes` | TextField, blank | |
| `created_at` | DateTime, auto_now_add | |
| `created_by` | FK → User, PROTECT | actor-of-record (раніше було окреме поле `responsible` — видалено, YAGNI: робітники без access не створюють документи, тому `created_by` = відповідальний за документ) |

Constraints (`clean()`): заборонений лише повний **no-op** — `source_warehouse == destination_warehouse` **і** `target_project` не змінює проєкт жодного рядка (той самий склад дозволено, якщо змінюється проєкт). Рядок деталі/вузла дозволений, лише якщо `target_project == stock_item.project` (їх проєкт catalog-locked). Historical: ✅.

**`post_transfer` (`apps.warehouse.services.transfer`):** під `@transaction.atomic` + `select_for_update`:
- для MSL line: декремент `src.quantity -= line.quantity`; у destination — find-or-merge у існуючий MSL з тими ж `(material, length_mm, origin, project=target_project)`, або новий `MaterialStockLot.create(warehouse=dest, project=target_project, ...)`;
- для MSI line: rebind `msi.warehouse = dest`, `msi.project = target_project` (status AVAILABLE; line.quantity = 1);
- для StockItem line: rebind `si.warehouse = dest` (проєкт незмінний);
- `status=POSTED`, `posted_at=timezone.now()`.

**`unpost_transfer`:** дзеркальна операція — повертає stock у `source_warehouse` **і відновлює вихідний `project`** (тому на `TransferLine` зберігається `original_project`). Гард: target MSL повинен мати достатньо `quantity` для зворотного декременту (якщо частина уже використана у виробництві — unpost відхиляється з 409).

### `TransferLine`

| Поле | Тип | Notes |
|---|---|---|
| `transfer` | FK → Transfer, CASCADE, related_name=`lines` | |
| `material_stock_lot` | FK → MaterialStockLot, PROTECT, nullable | raw lot — polymorphic target (рівно один з трьох) |
| `material_stock_item` | FK → MaterialStockItem, PROTECT, nullable | обрізок — polymorphic target |
| `stock_item` | FK → StockItem, PROTECT, nullable | деталь/вузол — polymorphic target (rebind warehouse only) |
| `original_project` | FK → Project, PROTECT, nullable | вихідний `project` партії на момент `post` — для відновлення на `unpost` |
| `quantity` | PositiveIntegerField | штук до переміщення (для MSI/StockItem завжди 1) |
| `notes` | CharField(255), blank | |

Constraints:
- `transferline_exactly_one_target` — рівно один з `{material_stock_lot, material_stock_item}` NOT NULL;
- `transferline_qty_positive` — `quantity > 0`;
- `transferline_msi_quantity_must_be_1` — для MSI `quantity = 1` (обрізок per-piece).

`clean()` дублює constraint-перевірки на рівні Python для admin/service-shortcut.

### `GoodsReceiptNumberSequence`

Per-project per-year лічильник для авто-номерації GR.

| Поле | Тип |
|---|---|
| `project` | FK → Project, CASCADE |
| `year` | PositiveIntegerField |
| `next_number` | PositiveIntegerField, default=1 |
| `updated_at` | DateTime |

`(project, year)` unique. Формат: `GR-YYYY-NNNNNN`.

### `GoodsReceipt`

Прийом з цеху (ADR-0003 Iter 1).

| Поле | Тип | Notes |
|---|---|---|
| `number` | CharField, auto | `GR-YYYY-NNNNNN` per (project, year) |
| `receipt_date` | DateField | |
| `project` | FK → Project, nullable | |
| `storekeeper` | FK → User | |
| `work_order` | FK → WorkOrder, PROTECT, nullable | |
| `destination_warehouse` | FK → warehouse.Warehouse, PROTECT, nullable | склад призначення; `null=True` для DRAFT, обов'язково при `post` (service guard) |
| `created_by` | FK → User | |
| `status` | enum DRAFT/POSTED | |
| `posted_at` | DateTime, nullable | |
| `notes` | TextField, blank | |
| `production_report` | OneToOneField → ProductionReport, PROTECT, nullable | Якщо GR створений з PR через "quick" autofill → FK на джерело. Unique → 1 GR per PR. |

При `post`:
- material whole → find-or-merge `MaterialStockLot` у `destination_warehouse` (з тими ж `material, length_mm, ...`);
- material remnant (`is_remnant=True`) → нові `MaterialStockItem` (`qty` штук) з `warehouse=destination_warehouse` і FK `source_goods_receipt_line`;
- part/assembly → per-piece create `qty` нових `StockItem` рядків з `warehouse=destination_warehouse`, `project=part/assembly.project` (catalog-locked; склад не обмежує — ADR-0006).
- **Receive-only (ADR-0007):** прихідний **нічого не споживає**. Для assembly-рядка — лише create `StockItem(item_kind=assembly)`, **без** будь-якого каскадного списання складових. Наявний раніше Assembly cascade (Variant C, `_apply_assembly` + `_cascade_consume_constituents`) **прибирається**. Списання деталей під вузол — окремим `MaterialIssueNote` у ланцюгу [наряду зварювальника](03_WORKORDERS.md). Прихідний без наряду додає вузол без списання (ручний escape-hatch).

Historical: ✅.

### `GoodsReceiptLine`

| Поле | Тип | Notes |
|---|---|---|
| `goods_receipt` | FK, CASCADE | |
| `material` / `part` / `assembly` | FK, exactly-one | polymorphic target |
| `qty` | PositiveIntegerField | |
| `length_mm`, `width_mm`, `height_mm` | nullable | для материалу — на одиницю |
| `weight_kg` | Decimal, nullable | |
| `is_remnant` | BooleanField | тільки для material — створює MSI замість merge у MSL |
| `notes` | CharField, blank | |

При `post`: material whole → find-or-merge `MaterialStockLot`; material remnant → нові `MaterialStockItem` (`qty` штук, FK `source_goods_receipt_line`); part/assembly → **per-piece** create `qty` нових `StockItem` рядків (без find-or-merge), кожен з FK `source_goods_receipt_line` на рядок-джерело. **Нічого не споживається (ADR-0007).** `unpost` реверсує через **провенанс** (не key-based): знаходить власні штуки рядка за `source_goods_receipt_line` і soft-delete; якщо хоч одна вже `CONSUMED` (видана/поглинута далі) — 409 (товар залишив склад). Reverse-cascade прибрано разом з cascade — для assembly soft-delete створених `StockItem(assembly)`, без повернення складових (їх GR і не чіпав). GR лишається повністю зворотним (ADR-0005).

---

## 6. Core / Users (`apps.core`)

### `User`

Розширення Django `AbstractUser`. Єдина модель для актора + відповідальної особи.

| Поле | Тип | Notes |
|---|---|---|
| `tab_no` | CharField(64), unique, **required** | primary business identifier |
| `email` | EmailField, nullable | partial unique (унікальний коли not-null); обов'язковий лише для логін-користувачів |
| `password` | Argon2 hash | для не-логін users `set_unusable_password()` |
| `last_name`, `first_name`, `patronymic` | CharField, blank | ПІБ |
| `full_name` | CharField, denormalized | auto-composed у `save()` |
| `position` | FK → Position, PROTECT, nullable | спеціальність |
| `notes` | TextField, blank | |
| Django standard | `is_active`, `is_staff`, `is_superuser`, `groups`, `user_permissions` | |

Конфігурація:
- `USERNAME_FIELD = "tab_no"`
- `REQUIRED_FIELDS = ["email"]` (для createsuperuser; runtime email опційний)
- Login через email — `EmailBackend` робить `User.objects.get(email=...)`

Ролі через `is_staff`:
- `is_staff=True` → API write до catalog/BOM/inventory (`require_admin`)
- `is_staff=False` + email/password → operator
- worker = user без email/password (FK у audit-полях)

Інваріант (`User.clean()`): `is_superuser=True → email обов'язковий`. Soft-delete через `is_active=False`. Historical: ✅.

### `Position`

| Поле | Тип |
|---|---|
| `code` | CharField, unique |
| `name` | CharField |
| `is_active` | BooleanField |

Historical: ✅.

### `SystemHealthCheck`

| Поле | Тип |
|---|---|
| `check_type` | enum (`inventory_integrity`, `orphaned_records`, `wip_balance_consistency`) |
| `project` | FK, nullable (null = system-wide) |
| `passed` | BooleanField |
| `issues_found` | JSONField, default=list |
| `ran_at`, `duration_ms`, `ran_by` | DateTime + duration + FK → User |

`reservation_consistency` варіант видалений разом зі StockReservation. `wip_balance_consistency` — soft-check (read-model, не блокувальний).

---

## 7. Deficits (`apps.deficits`)

Stateless read-model — окремих persisted моделей немає. Обчислюється runtime з BOM expansion (`AssemblyComponent`) проти `StockItem(item_kind=part, status=available)` для деталей (Count) і `MaterialStockLot + MaterialStockItem(status=available)` для матеріалів. Формули і expansion — у `apps/deficits/services/`. Без reservation layer (ADR-0001).

---

## 8. Source Of Truth

| Truth | Модель |
|---|---|
| BOM | `apps.bom.models` + `apps.catalog.models` |
| Inventory | `apps.inventory.models` (lots, items, receipts) |
| Warehouses | `apps.warehouse.models.Warehouse` (довідник); FK на MSL/MSI/StockItem; `Transfer`+`TransferLine` для переміщень raw stock |
| Documents | `apps.workorders.models` (WO, MIN, PR) + `apps.warehouse.models` (GR, Transfer) + `apps.inventory.models` (SR) |
| Deficits | Runtime calculation over BOM + inventory (без reservation layer) |
| Audit | `django-simple-history` snapshots на лотах/items/документах |
| Health | `SystemHealthCheck` records |

---

## 9. Soft-Delete Convention

Моделі з `is_deleted + deleted_at`: `MaterialStockLot`, `MaterialStockItem`, `StockItem`. Опційно: `Project`, `Part`, `Assembly` (для history-safety).

`catalog.Material` — `is_active` (soft-disable), не `is_deleted`.

Managers: `objects` (exclude deleted) + `all_objects` (включаючи).

User — `is_active=False` (Django built-in).
