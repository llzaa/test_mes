# Словник Домену

> **Поточний стан після ADR-0003/0004/0005:** документообіг standalone (документи мають опційні FK на `work_order` і `project`); `InventoryTransaction`-ledger знято — stock мутації напряму на лотах/items, audit через `django-simple-history`; `WorkOrder` має тільки `draft↔posted`; повернення матеріалу — через `GoodsReceipt` (не `MaterialReturnNote` / `ProductionReportReturnLine`); universal post/unpost для всіх документів.

## Проєкт

`Project` — окремий виробничий контекст. Усі BOM, inventory, work orders, deficits належать одному проєкту.

Поля: `code` (ручне, unique per project), `name`, `customer_name` (опційний), `notes`.

Вага проєкту рахується з BOM on-demand, не кешується.

## Матеріал

`catalog.Material` — глобальний каталог матеріалів (профіль, марка сталі, стандарти, стандартна довжина). Один склад, один пул. Проєкти посилаються через `Part.material`, але не мають власних копій. **Не** є складською одиницею.

Інваріант: `code` глобально unique.

## Деталь

`Part` — виготовлена деталь проєкту. Належить одному `Project`, посилається на один `catalog.Material`, `project + code` unique. Має код, назву, довжину, масу. Опційно прив'язана до `DrawingSheet` через FK.

## Вузол

`Assembly` — виробничий вузол / виріб. `project + code` unique. Має власний код, назву, планову кількість у проєкті, масу, площу фарбування. Опційно прив'язаний до `DrawingSheet` через FK.

**Part і Assembly — окремі таблиці, не об'єднуються.** Канонічне правило AGENTS.md §1.

## Компонент Вузла

`AssemblyComponent` — рекурсивний зв'язок BOM. Один рядок містить рівно одну ціль: або `component_part`, або `component_assembly`.

Інваріанти: усі зв'язані сутності з одного проєкту; цикли заборонені.

## PDF-файл Креслень

`ProjectDrawingFile` — завантажений PDF-файл у контексті проєкту. Поля: `project` FK, `name`, `pdf` (FileField), `uploaded_at`, `uploaded_by`. Один проєкт може мати декілька файлів.

## Аркуш Креслення

`DrawingSheet` — окрема сторінка PDF-файлу. Поля: `file` FK → `ProjectDrawingFile`, `sheet_no`, `pdf_page_number`, `preview_image_path`. Інваріант: `(file, sheet_no)` unique.

Part і Assembly посилаються на `DrawingSheet` через FK (nullable, `on_delete=PROTECT`).

## Партія Сировини (Raw Stock Lot)

`MaterialStockLot` — **агрегована партія сировини**. 1 рядок = N однакових фізичних штук одного матеріалу й розміру.

- `quantity: PositiveIntegerField` — скільки штук у партії.
- Виміри (`length_mm`, `width_mm`, `height_mm`, `weight_kg`) описують ОДНУ штуку; всі однакові у межах партії.
- `origin` enum: `receipt` (куплено, заповнено `receipt_line` FK) / `adjustment` (інвентаризація, обов'язкові `notes`).
- Soft-delete через `is_deleted + deleted_at` (автоматично коли `quantity=0`).

**Receipt behaviour:** при надходженні N штук — find-or-merge у existing lot з тими ж `(project, material, length_mm)` (open, не deleted), інакше створюється новий. Без циклу `for i in range(N): create(...)`.

**Cutter consumption:** lazy-explode — `lot.quantity -= 1` за один обраний "віртуальний шматок" (через `WorkOrderIssueLine.material_stock_lot` FK). Конкретна фізична штука не маркується (без штрихкодів це фікція).

## Обрізок (Remnant Stock Item)

`MaterialStockItem` — **per-piece** модель тільки для обрізків. Кожен рядок = одна фізична штука з унікальною пост-різу довжиною.

Чому per-piece: на відміну від raw, обрізки мають реально різні `length_mm` (1750мм, 2200мм, 1450мм...). Cutter-optimizer мусить обирати конкретний обрізок за довжиною — агрегувати їх неможливо без втрати інформації.

- `status` enum: `available` / `consumed`.
- `origin` enum: `work_order` (заповнено `source_work_order` FK) / `adjustment`. **`receipt` заборонено** — обрізки не купуються.
- `source_goods_receipt_line` FK — використовується для `GoodsReceipt.unpost` discovery (Iter 1).
- **Немає `parent_item` FK** (lineage до матки без штрихкодів — фікція).
- **Немає `stock_type` field** (завжди remnant).
- Soft-delete через `is_deleted + deleted_at`.

## Партія Деталей / Вузлів (Stock Lot)

`StockLot` — канонічна партія для `Part` або `Assembly`.

- `item_kind` discriminator: `part` (заповнено `part` FK) або `assembly` (заповнено `assembly` FK).
- `origin` enum: `receipt` / `work_order` / `adjustment`. Traceability через FK: `receipt_line`, `source_work_order`.
- Soft-delete через `is_deleted + deleted_at`.

## Склад (Warehouse)

`Warehouse` (`apps.warehouse.Warehouse`) — іменована **фізична локація** для stock-у. **Довідник** (CRUD у `/catalog/warehouses/`); множинність — N штук. Склад **не має проекту** (ADR-0006) — це чиста локація («де лежить»), ортогональна до власності («чиє»).

Поля: `code` (unique), `name`, `responsible` (FK → User), `notes`, `is_active`. Поля `project` **немає**.

Стара формула «склад єдиний для проєкту» застаріла. Терміни «глобальний склад» / «проектний склад» **скасовано** — після того як склад втратив `project`, усі склади рівнозначні. Канонічний глосарій — `CONTEXT.md` §«Склади».

### Власність stock (проект)

Кому stock «належить» — визначає `project` на самому stock-записі, не склад. Будь-який stock може лежати в будь-якому складі (β-constraint знято).

| Сутність | `project` на stock | Cross-project переміщення |
|---|---|---|
| `MaterialStockLot` (сировина) | **nullable** (може бути нічийним) | ✓ через `Transfer` (перештамп) |
| `MaterialStockItem` (обрізок) | **nullable** | ✓ через `Transfer` (перештамп) |
| `StockItem(kind=part)` | **обов'язковий**, = `catalog.Part.project` | ✗ catalog-locked (перевласнення — списання+прихід) |
| `StockItem(kind=assembly)` | **обов'язковий**, = `catalog.Assembly.project` | ✗ catalog-locked |

`warehouse` обов'язковий **завжди** (вкл. спожиті/історичні рядки — штука зберігає склад походження). Детальна семантика — `CONTEXT.md` §«Власність stock» та §«Інваріант "де живе stock"».

### Нічийний stock

`MaterialStockLot` / `MaterialStockItem` із `project=NULL` — стан зберігання/спільного пулу. Зберігати й переміщати можна, але **спожити напряму не можна** — спершу `Transfer` із перештампом у проект.

### Переміщення (Transfer)

`Transfer` (`apps.warehouse.Transfer`) переміщає **будь-який** stock (`MaterialStockLot` / `MaterialStockItem` / `StockItem` part|assembly) між складами та опційно перепризначає проект матеріалу.

- Шапка: `destination_warehouse` (обов'язково) + `target_project` (nullable: проект або «без проекту»).
- Джерело — імпліцитне з рядків (кожна партія несе поточний склад+проект; UI показує «було → стане»).
- `target_project` **перештамповує** `project` лише на матеріалі/обрізку (зокрема в `NULL`). Деталь/вузол — проект незмінний; рядок деталі/вузла дозволений, лише якщо `target_project` = його проекту.
- Дозволено той самий склад, якщо змінюється проект; заборонений лише повний no-op (той самий склад + той самий проект).
- `unpost` відновлює вихідний проект матеріалу (тому вихідний `project` зберігається на `TransferLine`).

Lifecycle: `draft ↔ posted`. Для MSI-line — `quantity = 1`. Номер `T-{warehouse_code}-{YYYY}-{NNNN}`, per source warehouse.

### Споживання матеріалу

Видача у виробництво (`MaterialIssueNote`, cutter) для WO проекту X дозволена тільки якщо `stock.project == X` **рівно**. Ні нічийний (`NULL`), ні чужий (Y) матеріал спожити напряму **не можна** — спершу `Transfer` із перештампом у X. Доменна семантика — `CONTEXT.md` §«Споживання матеріалу».

### Видалення складу

`warehouse` обов'язковий завжди, тому склад, через який щось проходило, **не видаляється** — лише `is_active=False` (soft-archive: зникає з нових документів, історія коректна). Hard-delete — лише для складу без жодного посилання (геть порожній, помилково створений).

## Накладна Прибуткова (StockReceipt)

`StockReceipt` — надходження матеріалів/деталей/вузлів ззовні (постачальник, разовий прихід). Має `destination_warehouse` FK на header — склад призначення; nullable у `draft`, обов'язково при `post`.

Lifecycle: **`draft ↔ posted`** (universal post/unpost). У `draft` — повністю editable. У `posted` — для кожного рядка створено / змерджено `MaterialStockLot` (raw) або `StockLot` (parts/assemblies) з `warehouse=destination_warehouse`. Receipt **не** створює `MaterialStockItem` — обрізки народжуються тільки з cutter-наряду / `GoodsReceipt` з `is_remnant=true`.

> Поля `unit_price` / `currency` / `vat_rate` додані у Iter 1 як dead-fields для майбутньої price-tracking (wiring у Iter 2). Модель контрагента (`Supplier`) була введена в Iter 1 і прибрана в post-Iter-1 cleanup — рішення про tracking постачальника відкладене.

## Рядок Накладної (StockReceiptLine)

`StockReceiptLine` — рядок прибуткової. Поля: `receipt` FK, `line_type` (`material` / `part` / `assembly`), polymorphic target (`material` / `part` / `assembly` — exactly-one), `quantity`, `length_mm`, `weight_kg` (для material — вимір однієї одиниці), `notes`.

При `post`: raw → `MaterialStockLot` (find-or-merge по `(project, material, length_mm)`) з `quantity = line.quantity`; parts/assemblies → `StockLot` (find-or-merge); обрізки не створюються.

## Прийом з цеху (GoodsReceipt)

`GoodsReceipt` (`apps.warehouse.GoodsReceipt`) — документ прийому готових деталей / вузлів / залишків матеріалу з виробничого цеху на склад. Введено у ADR-0003 Iter 1.

Відмінність від `StockReceipt`: StockReceipt = склад ← зовнішня поставка; GoodsReceipt = склад ← цех (внутрішнє повернення / прийом виробленого). Має `storekeeper`, опційний `work_order` FK, дозволяє рядок `is_remnant=true` для прийому обрізків.

Поля: `number` (auto, `GR-YYYY-NNNNNN`), `receipt_date`, `project`, `storekeeper`, `work_order` (nullable), `destination_warehouse` (FK → Warehouse, nullable у draft, обов'язково при post), `created_by`, `status` (`draft` / `posted`), `posted_at`, `notes`.

Рядки (`GoodsReceiptLine`): polymorphic target (material / part / assembly — exactly-one), `qty`, виміри, `is_remnant` (тільки для material), `notes`.

Lifecycle: `draft ↔ posted`. У `posted` — для кожного рядка: material whole → find-or-merge `MaterialStockLot` у `destination_warehouse`; material remnant → нові `MaterialStockItem` (`qty` штук) з `warehouse=destination_warehouse`, FK `source_goods_receipt_line`; part/assembly → per-piece create `qty` нових `StockItem` рядків з `warehouse=destination_warehouse`.

**Receive-only (ADR-0007):** `GoodsReceipt` **нічого не списує** — лише додає. При прийомі вузла створюються per-piece `StockItem(item_kind=assembly)` і **жодна деталь не споживається**. Наявний раніше assembly-каскад (Variant C, що споживав складові при прийомі) прибрано: «прийом, що списує» — доменна категорійна помилка. Списання деталей під вузол робить **`MaterialIssueNote`** у ланцюгу [[наряд зварювальника|наряд-зварювальника]] (наряд → розхідний списав деталі → звіт → прихідний додав вузли). Прихідний без наряду може додати вузол без списання — ручний escape-hatch (корекції / ввід залишків); парність розхідного — на операторі.

`unpost` реверсує: цільові lots/items мусять мати достатньо одиниць (`quantity >= line.qty`; MSI ще `status=available`); вузол-рядок просто soft-delete створених `StockItem(assembly)` (реверс-каскаду немає — каскаду немає).

## Накладна на видачу матеріалів (MaterialIssueNote)

`MaterialIssueNote` (MIN, `apps.workorders.MaterialIssueNote`) — фізична передача матеріалів зі складу у виробництво. Створюється ручно (опційно "на підставі" WO) комірником.

Поля шапки: `number`, `work_order` (FK nullable), `project` (FK nullable; auto-fill якщо WO задано), `issue_date`, `storekeeper`, `recipient`, `source_warehouse` (FK → Warehouse, nullable у draft, обов'язково при post), `created_by`, `status` (`draft` / `posted`).

Рядки: polymorphic target (`material_stock_lot` / `material_stock_item` / `stock_item` — рівно один), `qty_issued`.

**Споживання (cross-project barrier, ADR-0006):** спожитий stock мусить мати `stock.project == note.project` (effective project = WO.project або MIN.project) **рівно**. Нічийний (`NULL`) і чужий матеріал спожити **не можна** — спочатку `Transfer` із перештампом у проект. Деталь/вузол — те саме (у них проект завжди є). Додатково: кожен `line.target.warehouse` має дорівнювати `note.source_warehouse` — UI фільтрує stock по обраному warehouse, constraint захищає від admin/service shortcut.

Lifecycle: `draft ↔ posted`. У `posted` — `qty_issued ≤ lot.quantity` (інакше 409 «Не вистачає N шт»). Прямі мутації: декремент `lot.quantity` або flip `item.status=consumed`. `unpost` реверсує: reincrement / unflip; audit через `_change_reason`. Гард: жоден posted `ProductionReport` не споживав матеріал з цього MIN (Iter 2).

## Виробничий звіт за зміну (ProductionReport)

`ProductionReport` (PR, `apps.workorders.ProductionReport`) — work-log робітника за зміну.

Поля шапки: `number`, `work_order` (FK nullable), `project` (FK nullable; auto-fill якщо WO задано), `shift_date`, `created_by` (виконавець), `status` (`draft` / `posted`), `posted_at`.

Рядки (`ProductionReportLine`): `task_line` (FK на task), `produced_qty`, `material_consumed_qty`, `consumed_from_*` (FK на лот/обрізок/StockLot — exactly-one), `hours_spent`.

Lifecycle: `draft ↔ posted`. **PR.post — pure work log, 0 stock-мутацій** (ADR-0003 Iter 1; раніше писало `WIP_CONSUME` пари). `unpost` — просто status flip (немає transactions для дзеркалення); гард: WO не `posted`. `reversal_of` (FK на self) — dormant placeholder для майбутньої фази "закритий період".

> Returns у цеху — через окремий `GoodsReceipt` з рядком `is_remnant=true` для обрізків. `ProductionReportReturnLine` видалено.

## Розпровести (unpost)

`unpost` — універсальна дія для всіх документів MES, що відкочує stock-зміни проведеного документа і повертає його статус у `draft` для редагування.

Реалізація: документи знають що вони створили через FK (`MaterialStockLot.receipt_line`, `MaterialStockItem.source_goods_receipt_line`); `unpost` обходить lines і реверсує state напряму (re-credit / re-available / soft-delete). Audit — через `django-simple-history` з `_change_reason`.

Скасування ще-не-проведеного документа: `delete` у `DRAFT` (блокується дочірніми документами). Скасування проведеного: `unpost → delete`. Жоден документ не має термінального `CANCELLED`.

## Наряд

`WorkOrder` — основний виробничий документ.

Типи: `cutter` (порізка матеріалу у деталі) і `welder` ([[наряд зварювальника|наряд-зварювальника]] — складання вузлів з деталей, ADR-0007). `fitter` — поза scope.

Статуси: **`draft` ↔ `posted`** (ADR-0004; `issued` і `cancelled` видалено).

- `draft` — план, повна editable;
- `posted` — наряд закрито (validate + lock; стокових ефектів немає — їх виконують subordinate документи), immutable; actual_quantity редагується тільки через state-aware PATCH з audit reason.

Поля шапки: `project` + `number` (unique, auto `C-001`), `work_order_type` (завжди `cutter` у MVP), `status`, `posted_at`, `work_date`, `notes`, `created_by` (FK → User — майстер, друкується як "Майстер"). Cutter-поля: `kerf_mm`, `remnant_threshold_mm`, `allow_join_from_two`.

## Рядок Завдання (WorkOrderTaskLine)

Що документ повинен виготовити. Для cutter: `part` FK обов'язкова, `assembly` заборонена.

Поля: `part` / `assembly` FK, `quantity` (planned, locked у posted), `operation` FK → Operation, `norm_hours_per_unit`, `line_status` (`PLANNED → IN_PROGRESS → DONE` — обчислюється з агрегата `ProductionReport`), `store_transfer_quantity`, `notes`.

Property `unit` — повертає одиницю з Part/Assembly («шт»).

## Рядок Списання (WorkOrderIssueLine)

Планований вхід у роботу. Фактична видача — у `MaterialIssueNoteLine.qty_issued`; `actual_quantity` лишилось як nullable legacy поле для state-aware PATCH у POSTED.

Поля: `material_stock_lot` / `material_stock_item` / `stock_lot` FK (рівно один — exactly-one constraint), `quantity` (planned), snapshot поля (`required_quantity_snapshot`, `available_quantity_snapshot`, `deficit_quantity_snapshot`), `actual_quantity` (nullable), `notes`.

Editable: у DRAFT — повна свобода; у POSTED — PATCH `actual_quantity + reason` (audit через `_change_reason`).

## Рядок Випуску (WorkOrderOutputLine)

Read-only snapshot фактичного виходу. Для cutter: `part` FK обов'язкова.

Поля: `part` / `assembly` FK (рівно один), `quantity` (planned), `actual_quantity` (editable у POSTED через state-aware PATCH), `storekeeper` FK → User, `notes`.

При `WorkOrder.post` автоматично заповнюється з `SUM(ProductionReportLine.produced_qty)` per task_line.

## Рядок Плану Розкрою (WorkOrderCutPlanLine)

Persisted trace planner-а для cutter. Advisory (рекомендація для комірника при створенні `MaterialIssueNote`), не pre-allocation.

Поля: source — рівно один з `material_stock_lot` (raw lot) або `material_stock_item` (remnant) FK + exactly-one constraint; planned segment; `output_line`; remainder / scrap metadata.

Immutable у POSTED (для зміни — `unpost` у DRAFT + `optimize` наново).

## Дочірній Рядок Плану Розкрою (WorkOrderCutPlanPlacement)

`WorkOrderCutPlanPlacement` — child-identity для multi-placement cut rows. Поля: `cut_plan_line`, `task_line`, `output_line`, `part`, `part_code_snapshot`, `part_length_mm`, `is_join_segment`, `sort_order`.

## Work-In-Progress (WIP)

> **Dormant у ADR-0003 Iter 1.** WIP-логіка вилучена з `ProductionReport.post` (тепер 0 inventory tx). Гард `wip_balance == 0` для `WO.post` знято. У Iter 2 повернеться як soft-computed read-model для health-checks; блокування `WO.post` за WIP-залишком не повертатиметься.

## Дефіцит

Різниця між потребою (розгорнутою з `AssemblyComponent`) і наявним складом.

Формула: `deficit = required − on_hand`. Без врахування "committed by issued WOs" — резервацій більше не існує (ADR-0001). Окремих persisted deficit-моделей немає; read-model обчислюється runtime.

## Operation

Каталог виробничих операцій. Поля: `code` (unique, напр. `CUT_STEEL`), `name`, `work_order_types` (ArrayField), `is_active`. Використовується `WorkOrderTaskLine.operation` FK.

## Position

Глобальний каталог посад (без project FK). Поля: `code` (unique, напр. `WELDER`, `MASTER`), `name`, `is_active`. Використовується `User.position` FK.

## User

Єдина модель для актора і відповідальної особи. Розширення Django `AbstractUser`.

Поля: `tab_no` (CharField, unique, **обов'язковий** — primary business identifier), `email` (nullable; обов'язковий лише для логін-користувачів), `password` (Argon2; для не-логін users — `set_unusable_password()`), `last_name`, `first_name`, `patronymic`, `full_name` (auto-composed), `position` FK → Position (nullable), `notes`, standard Django (`is_active`, `is_staff`, `is_superuser`).

Ролі:
- **admin** — `is_staff=True`; API write до catalog/BOM/inventory (`apps.core.permissions.require_admin`).
- **operator** — `is_staff=False` + має email/password; наряди, споживання стоку.
- **worker** — без email/password; з'являється лише як FK у audit-полях (`storekeeper`, виконавець).

Soft-delete через `is_active=False`. Жодних auth Groups, жодного `User.role`.

## SystemHealthCheck

Результат запуску перевірки цілісності системи. Поля: `check_type` (`inventory_integrity`, `orphaned_records`, `wip_balance_consistency`), `project` FK (nullable; null = system-wide), `passed`, `issues_found` (JSONField), `ran_at`, `duration_ms`, `ran_by`.

`wip_balance_consistency` — soft-check WIP balance per WO (read-model, не блокувальний — див. WIP вище).

## Глобальна група номенклатури

`bom.NomenclatureGroup` з `project=NULL` — global catalog tree поряд з `catalog.Material`.

## Джерело Правди

- BOM truth: `apps.bom` + `apps.catalog` моделі.
- Inventory truth: `apps.inventory` (lots/items/SR) + `apps.warehouse` (Warehouse, GR, Transfer) моделі.
- Warehouse truth: `apps.warehouse.Warehouse` (довідник) + FK на MSL/MSI/StockItem; `Transfer` + `TransferLine` для переміщень raw stock між warehouse.
- Document truth: статуси + `posted_at` + `created_by` на самих документах.
- Deficit truth: runtime calculation over BOM + inventory (без резервацій).
- Audit truth: `django-simple-history` з `history_user` + `history_change_reason` на лотах/items/документах.
- UI ніколи не рахує ці інваріанти самостійно.
