# Звіти — Design

> Brainstorming: 2026-05-26. Ціль: дати оператору табличний інструмент аналогічний "Відомості по товарах на складах" з 1С, без широкого generic-querying.

## Мотивація

Поточний MES має документи (StockReceipt, GoodsReceipt, MaterialIssueNote, Transfer, WorkOrder, ProductionReport) і inventory-моделі (`MaterialStockLot`, `MaterialStockItem`, `StockItem`), але не має **агрегаційного шару** для звітності. Оператор хоче відповідати на ті ж питання, на які в 1С відповідає універсальний звіт «Відомість по товарах на складах»:

1. Що рухалось на складі за період?
2. Які поточні залишки?
3. Що готово / що залишилось виготовити для проєкту?

### Чому не Cube.js / Metabase

Окремий BI-сервіс → +infrastructure, +дублювання domain-моделі, +окрема auth. Для solo-проєкту overkill — простіше тримати один Django+React стек.

### Чому не повний 1С-style query builder

Generic «обери будь-які dimensions/measures» конфліктує з принципом AGENTS.md «explicit Pydantic schemas, no arbitrary querying». Domain correctness важливіше за UI-гнучкість. Беремо середній шлях: **фіксовані звіти з обмеженим набором фільтрів і пресетами групування**.

---

## Scope

### Фаза 1: Звіт «Склад: рух і залишки»

Універсальний табличний звіт по руху і залишках номенклатури (матеріали, обрізки, деталі, вузли) — наш аналог «Відомості по товарах на складах».

**Фільтри (всі опційні крім періоду):**
- Період: `from`, `to` (обов'язкові; default — поточний рік);
- Проєкт: один / список / «всі» / «без проєкту» (для глобального складу);
- Склад: один / список / всі;
- Тип номенклатури: чекбокси `material_raw` / `material_remnant` / `part` / `assembly`, default — все ввімкнено;
- Група номенклатури (`NomenclatureGroup`): одна / список / всі.

**Колонки таблиці:**
- Назва (з відступом за рівнем — імітація tree)
- Одиниця виміру (з UoM моделі, per-row — бо різні)
- Прихід
- Витрата
- Кін. залишок

**Групування — 3 пресети:**
| Пресет | Порядок рівнів |
|---|---|
| По складах (default) | Склад → Група → Номенклатура → Документ |
| По матеріалах | Група → Номенклатура → Склад → Документ |
| По проєктах | Проєкт → Склад → Група → Номенклатура → Документ |

**Drill-down:** на найнижчому рівні (документ) — клік відкриває сам документ (`<Link to={drill_url}>` з View Transitions).

### Фаза 2: Звіт «Стан проєкту»

Багатовкладковий звіт по готовності виробництва. Зверху — селектор проєкту, нижче — вкладки:

| Вкладка | Що показує | Джерело |
|---|---|---|
| Комплектність | План / Виготовлено / Залишок по вузлах і деталях; кольоровий індикатор готовності | `BOM` + `StockItem(status=AVAILABLE)` + `ProductionReportLine.produced_qty` |
| Дефіцити | Чого бракує: матеріали (потрібно/є/дефіцит), деталі (потрібно/є/дефіцит); дерево по вузлах | вже існуюча логіка `apps/deficits` |
| Витрачено матеріалу | Скільки кожного матеріалу пішло саме на цей проєкт (тон / м² / шт) | агрегат `MaterialIssueNoteLine` за `note.project` + cutter-консьюм за WO.project |
| Години | Норматив (plan) vs факт; розбивка по операціях і виконавцях | `ProductionReportLine.hours_spent` vs `WorkOrderTaskLine.norm_hours_per_unit × quantity` |

Деталізація кожної вкладки — окремий брейншторм у Фазі 2 (зараз фіксуємо лише структуру).

---

## Не входить у MVP

- Drag-drop конструктор групування як у 1С (з'явиться лише за окремим запитом, не зараз);
- Збереження користувацьких пресетів («Варіанти звіту» в 1С);
- Експорт у Excel / PDF (друк — через `window.print()` з print stylesheet);
- Графіки, дашборди, KPI-tiles;
- Email scheduling / автоматичні розсилки;
- Generic Query Builder з вибором полів;
- Реальний час (live-оновлення) — звіт re-fetches at-will, не push.

---

## Архітектура

### Backend

**Новий додаток:** `apps/reports/`. Окремий від domain-apps, бо звіти — крос-доменна агрегація (читають з `inventory`, `workorders`, `warehouse`, `bom`).

Структура:
```
apps/reports/
├── api/
│   ├── stock.py         # /api/reports/stock-movements
│   └── project.py       # /api/reports/project/* (Phase 2)
├── services/
│   ├── stock_movements.py   # композиція руху з документів
│   └── project_status/      # Phase 2
├── schemas.py           # Pydantic Out / Filter моделі
└── tests/
```

**Сервіс-функції, не класи** (AGENTS.md §architecture). Жодних моделей у Phase 1 — звіти повністю read-only.

### Звідки беруться «рухи»

`InventoryTransaction`-ledger знято (ADR-0003 Iter 1). Усі stock-зміни походять з документів. Сервіс `stock_movements` реконструює рухи **UNION ALL** запитом по line-таблицях усіх документів, що зачіпали stock у періоді:

| Документ | Внесок у звіт |
|---|---|
| `StockReceipt.lines` (`status=POSTED`) | ↑ Прихід у `destination_warehouse` |
| `GoodsReceipt.lines` (`status=POSTED`) | ↑ Прихід у `destination_warehouse` |
| `Transfer.lines` (`status=POSTED`) | ↓ Витрата з `source_warehouse`, ↑ Прихід у `destination_warehouse` |
| `MaterialIssueNoteLine` (`status=POSTED`) | ↓ Витрата зі `source_warehouse` |
| `WorkOrderCutPlanLine` (`WO.status=POSTED`, плюс created MSI з `source_work_order`) | ↓ Витрата матеріалу, ↑ Прихід обрізків |
| `ProductionReport` | 0 stock-мутацій (ADR-0003) — НЕ входить у звіт як рух |

Кожен line → tuple `(warehouse_id, project_id, item_kind, item_id, group_id, unit_code, posted_at, qty_delta_signed, document_type, document_id, document_number, document_date)`. UNION ALL → groupby за пресетом → агрегат.

«Кін. залишок» обчислюється як `Прихід − Витрата` накопичено в межах періоду. Альтернатива — поточний stock з `MaterialStockLot.quantity` тільки коли `period_to ≥ today` (тобто звіт «по сьогодні»). Прийняте рішення: завжди рахуємо з рухів, не від поточного stock — щоб звіт за минулий період відповідав реальності того моменту.

### API

**Endpoint:**
```
GET /api/reports/stock-movements
```

**Query params (Pydantic `StockMovementsFilter`):**
```python
class StockMovementsFilter(Schema):
    period_from: date              # required
    period_to: date                # required (inclusive)
    preset: Literal["by_warehouse", "by_material", "by_project"] = "by_warehouse"
    project_ids: list[int] | None = None       # None = всі, [] = без проєкту
    warehouse_ids: list[int] | None = None
    item_kinds: list[Literal["material_raw", "material_remnant", "part", "assembly"]] | None = None
    group_ids: list[int] | None = None
```

**Response (`StockMovementsReportOut`):**
```python
class StockMovementsRow(Schema):
    level: int                              # 0..N depth
    group_type: Literal[
        "warehouse", "project", "nomenclature_group",
        "material", "part", "assembly", "document",
    ]
    group_id: int | None                    # FK у відповідну сутність
    label: str                              # людська назва (для документа — номер+дата)
    unit_code: str | None                   # "м²", "т", "шт"; None для агрегатних рівнів
    receipt_qty: Decimal                    # Прихід
    issue_qty: Decimal                      # Витрата
    closing_balance: Decimal                # Кін. залишок (по цій гілці)
    drill_url: str | None                   # лише для document-рівня

class StockMovementsReportOut(Schema):
    period: PeriodOut
    preset: str
    rows: list[StockMovementsRow]
    generated_at: datetime
```

Backend завжди повертає **flat list з полем `level`**, не tree-of-trees. Frontend збирає дерево за `level`. Це простіше тестувати, кешувати, пагінувати (якщо колись потрібно).

### Frontend

**Маршрути:**
- `/reports` — index, перелік доступних звітів
- `/reports/stock-movements` — звіт по складу
- `/reports/project/$projectId` — Phase 2

**Компоненти:**
- `<ReportFiltersPanel>` — period + project + warehouse + types + group filters (RHF + Zod);
- `<ReportPresetSwitcher>` — 3 кнопки-радіо для пресета групування;
- `<ReportTable>` — TanStack Table з `getGroupedRowModel + getExpandedRowModel`. Сервер вже повертає рівні (`level`), таблиця рендерить з відступом і expand/collapse.
- Drill-down — звичайний `<Link>` (View Transitions on Link navigation вже глобально ввімкнено).

Стан фільтрів — у URL search params (для shareable links). Дані — TanStack Query Suspense.

---

## Інваріанти і domain-correctness

- Звіт читає лише `POSTED` документи (drafts не впливають на stock).
- `Decimal` для всіх кількостей, ніколи `float`.
- Раз і назавжди визначений `unit_code` per row — щоб уникнути плутанини (наприклад, не змішувати «м²» і «т» в одній клітинці).
- Cross-project: для пресета «По проєктах» рядки з `project_id=NULL` (raw stock на глобальному складі) йдуть у спец-групу «Без проєкту».
- Звіт **не змінює** жоден domain-стан — pure read-side.

---

## Тестування

- pytest + factory_boy:
  - 1 фікстура з 2 проєктами, 3 складами, 5 матеріалами, 10 документами в межах періоду;
  - тест на кожен пресет: рядки в правильному порядку, агрегати співпадають з сирими сумами;
  - тест на фільтри: project / warehouse / type / group — звужують вибірку як очікувано;
  - тест на edge cases: порожній період, період без рухів, документ на межі періоду;
  - тест на drill-down URL: правильно генерується для кожного типу документа;
- frontend: vitest browser-mode для `<ReportTable>` (grouping + expand);
- e2e (Playwright): один happy-path — відкрити, обрати фільтри, перемкнути пресет, клікнути drill-down.

---

## Фазинг

| Фаза | Зміст | DoD |
|---|---|---|
| 1 | Звіт «Склад: рух і залишки» з 3 пресетами і drill-down | endpoint + UI route + tests зелені + ручна перевірка на seed_kozivka |
| 2 | Звіт «Стан проєкту» — вкладка «Комплектність» | endpoint + UI + tests |
| 3 | «Стан проєкту»: «Дефіцити», «Витрачено матеріалу», «Години» — по черзі | per-tab |
| 4 (opt) | Excel export, друк, saved presets | за окремим запитом |

---

## Ризики і відкриті питання

- **Продуктивність:** UNION ALL по 5 line-таблицях за рік може бути повільним на великих обсягах. Mitigation: індекси на `(posted_at, source_warehouse_id)` / `(posted_at, destination_warehouse_id)` уже є; при потребі — materialized view. Перевірити на seed_kozivka після Phase 1 завершення.
- **Cutter material consumption:** наразі `WorkOrderCutPlanLine` посилається на `MaterialStockLot` / `MaterialStockItem` як source, але «коли точно лот декрементнувся» — у `WorkOrder.post`. Потрібно подивитися сервіс і визначити коректне джерело руху (cutplan line з WO.posted_at vs прямо historical record на лоту). **Відкрите** — уточнити у Phase 1 implementation.
- **Документи, що тільки створюють обрізки:** GR з `is_remnant=True` створює нові MSI. Виглядає як ↑ для обрізка у destination_warehouse. Перевірити, що звіт коректно показує «з нуля до N».
- **Транзитні переміщення:** `Transfer` зі складу A на склад B повинен показатись двічі (↓A, ↑B) — це ОК для звіту «по складах», але у звіті «по матеріалах» один рядок з 0-сумою непотрібний. Можливо потрібно фільтрувати `qty_delta=0` на агрегатному рівні. Уточнити при реалізації.
- **«Без проєкту» group:** raw stock на глобальному складі — куди його відносити у пресеті «По проєктах»? Поточне рішення — окрема група «Без проєкту» внизу.
- **Heterogeneous-unit агрегація:** коли під одним вузлом групи є рядки з різними одиницями (наприклад «Склад: Козівка ангар» містить і м², і т, і шт), сума `receipt_qty` на агрегатному рівні не має фізичного сенсу. У 1С це обходиться тим, що грубих міжодиничних сум просто не показують (видно на скріні: на рівні «Склад» немає одного загального числа). Те ж саме у нас: на агрегатному рівні з гетерогенними одиницями — `unit_code=null` і поля кількості показуються тільки коли всі піддочірні рядки мають однакову одиницю. Інакше — пусто. Алгоритм перевіряється при реалізації.

---

## Що далі

Після затвердження цього design — перехід до writing-plans для Phase 1 implementation plan.
