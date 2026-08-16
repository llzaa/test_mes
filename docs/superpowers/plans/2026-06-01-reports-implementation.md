# Звіти MES — план реалізації

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Зробити хаб звітів `/reports` з 4 звітами на 2 движках: ОСВ (склад) і BOM (дефіцит/готовність).

**Architecture:** Звіти — read-only проекції без ORM-моделей. ОСВ-движок реконструює залишки з рухів (ledger прибрано). BOM-движок переходить на брутто-модель «Потрібно/Зроблено/Не вистачає». Frontend — TanStack Router під `/reports`, переюз `ReportTable`.

**Tech Stack:** Django + Django-Ninja (Pydantic schemas), pytest. React + TanStack Router/Query, Zod, Biome, Vitest browser-mode.

**Spec:** `docs/superpowers/specs/2026-06-01-reports-design.md`

**Перед стартом кожної фази:** прочитати у spec відповідний розділ движка та CONTEXT.md (canonical терміни). Backend-тести: `docker compose exec backend uv run pytest <path> -v`. Frontend: `cd frontend && bun run test`.

---

## Фаза 1 — ОСВ: справжній кінцевий залишок

**Проблема:** `_summary_row` рахує `closing = receipt − issue` (сальдо за період), а не залишок станом на `period_to`. Треба: `closing = Σ(усі рухи з posted_at ≤ period_to)`.

**Підхід:** дозволити `query_movements` приймати `period_from=None` (з початку часів). Тоді closing-події = усі рухи до `to`; receipt/issue — рухи в `[from, to]`. Агрегатор отримує два набори.

### File Structure (Фаза 1)
- Modify: `backend/apps/reports/services/movements_source.py` — `query_movements` приймає `period_from: date | None`.
- Modify: `backend/apps/reports/services/stock_movements.py` — оркестратор робить 2 запити (period + closing).
- Modify: `backend/apps/reports/services/movements_aggregator.py` — `aggregate_by_preset` бере `closing_by_item`.
- Test: `backend/apps/reports/tests/test_closing_balance.py` (новий).

### Task 1.1: `query_movements` приймає відкритий початок періоду

**Files:**
- Modify: `backend/apps/reports/services/movements_source.py`
- Test: `backend/apps/reports/tests/test_closing_balance.py`

- [ ] **Step 1: Написати падаючий тест**

```python
# backend/apps/reports/tests/test_closing_balance.py
import datetime as dt
import pytest
from apps.reports.services.movements_source import query_movements

pytestmark = pytest.mark.django_db


def test_query_movements_open_start_includes_all_before_to(stock_receipt_factory):
    """period_from=None → події з усієї історії до period_to включно."""
    # Прихід 10.01 (до періоду) і 10.05 (у періоді)
    stock_receipt_factory(posted_date=dt.date(2026, 1, 10), quantity=5)
    stock_receipt_factory(posted_date=dt.date(2026, 5, 10), quantity=3)

    events = query_movements(period_from=None, period_to=dt.date(2026, 5, 31))

    assert sum(e.qty_delta for e in events) == 8
```

> Якщо фабрики `stock_receipt_factory` немає — спершу глянути наявні фабрики в `backend/apps/reports/tests/conftest.py` чи `backend/conftest.py` і використати їх; за потреби створити мінімальну фабрику posted `StockReceipt` з одним рядком.

- [ ] **Step 2: Запустити тест — переконатися, що падає**

Run: `docker compose exec backend uv run pytest apps/reports/tests/test_closing_balance.py -v`
Expected: FAIL (TypeError: period_from повинен бути date, або фабрика відсутня).

- [ ] **Step 3: Змінити сигнатуру та фільтри**

У `movements_source.py` змінити сигнатуру `query_movements` і кожного екстрактора: `period_from: date | None`. У кожному екстракторі фільтр по даті від низу робити умовним:

```python
def query_movements(
    *,
    period_from: date | None,
    period_to: date,
    project_ids: list[int] | None = None,
    warehouse_ids: list[int] | None = None,
    item_kinds: list[ItemKind] | None = None,
    group_ids: list[int] | None = None,
) -> list[MovementEvent]:
    ...
```

У кожному з 4 екстракторів, де зараз `...__posted_at__date__gte=period_from`, замінити на умовний фільтр:

```python
    qs = LineModel.objects.filter(<doc>__status="posted", <doc>__posted_at__date__lte=period_to)
    if period_from is not None:
        qs = qs.filter(<doc>__posted_at__date__gte=period_from)
```

(Застосувати до `extract_stockreceipt_movements`, `extract_goodsreceipt_movements`, `extract_transfer_movements`, `extract_min_movements` — точні імена FK взяти з наявного коду.)

- [ ] **Step 4: Запустити тест — переконатися, що проходить**

Run: `docker compose exec backend uv run pytest apps/reports/tests/test_closing_balance.py -v`
Expected: PASS.

- [ ] **Step 5: Регрес — наявні тести reports зелені**

Run: `docker compose exec backend uv run pytest apps/reports -v`
Expected: усі PASS (наявні виклики передають `period_from: date`, що сумісно).

- [ ] **Step 6: Commit**

```bash
git add backend/apps/reports/services/movements_source.py backend/apps/reports/tests/test_closing_balance.py
git commit -m "feat(reports): query_movements supports open-start period for closing balance"
```

### Task 1.2: closing-баланс у рядках ОСВ

**Files:**
- Modify: `backend/apps/reports/services/stock_movements.py`
- Modify: `backend/apps/reports/services/movements_aggregator.py`
- Test: `backend/apps/reports/tests/test_closing_balance.py`

- [ ] **Step 1: Написати падаючий тест на справжній кін. залишок**

```python
def test_closing_balance_is_stock_at_period_end(stock_receipt_factory, material_issue_factory):
    # 10 прийшло до періоду, у періоді +4 / −3 → кін. залишок = 11
    stock_receipt_factory(posted_date=dt.date(2026, 1, 1), quantity=10, material=mat)
    stock_receipt_factory(posted_date=dt.date(2026, 5, 5), quantity=4, material=mat)
    material_issue_factory(posted_date=dt.date(2026, 5, 6), quantity=3, material=mat)

    report = generate_stock_movements_report(
        StockMovementsFilter(period_from=dt.date(2026, 5, 1), period_to=dt.date(2026, 5, 31))
    )
    item_row = next(r for r in report.rows if r.group_type == "material")
    assert item_row.receipt_qty == Decimal(4)
    assert item_row.issue_qty == Decimal(3)
    assert item_row.closing_balance == Decimal(11)  # не 1 (період-нетто), а 11 (справжній)
```

- [ ] **Step 2: Запустити — FAIL** (closing буде 1, бо рахується період-нетто).

Run: `docker compose exec backend uv run pytest apps/reports/tests/test_closing_balance.py::test_closing_balance_is_stock_at_period_end -v`

- [ ] **Step 3: Оркестратор рахує два набори подій**

У `stock_movements.py`, `generate_stock_movements_report`:

```python
    period_events = query_movements(
        period_from=filt.period_from, period_to=filt.period_to,
        project_ids=filt.project_ids, warehouse_ids=filt.warehouse_ids,
        item_kinds=filt.item_kinds, group_ids=filt.group_ids,
    )
    closing_events = query_movements(
        period_from=None, period_to=filt.period_to,
        project_ids=filt.project_ids, warehouse_ids=filt.warehouse_ids,
        item_kinds=filt.item_kinds, group_ids=filt.group_ids,
    )
    closing_by_item = _closing_by_item(closing_events)
    labels = _collect_labels(period_events)
    rows = aggregate_by_preset(
        period_events, preset=filt.preset, closing_by_item=closing_by_item, **labels
    )
```

Додати helper у `stock_movements.py`:

```python
def _closing_by_item(events: list[MovementEvent]) -> dict[tuple[str, int, int], int]:
    """Залишок на period_to: ключ (item_kind, item_id, warehouse_id) → Σ qty_delta."""
    acc: dict[tuple[str, int, int], int] = {}
    for e in events:
        key = (e.item_kind, e.item_id, e.warehouse_id)
        acc[key] = acc.get(key, 0) + e.qty_delta
    return acc
```

- [ ] **Step 4: Агрегатор використовує `closing_by_item` для item/document рівнів, а суми груп згортає знизу вгору**

У `movements_aggregator.py`: `aggregate_by_preset` приймає `closing_by_item: dict[tuple[str,int,int], int]`. На рівні item рядка `closing_balance` = сума `closing_by_item` по складах цього item у поточній групі; групові рядки сумують closing своїх дітей (а не `receipt − issue`). `receipt_qty`/`issue_qty` лишаються з period-подій.

Замінити в `_summary_row` обчислення `closing` на параметр, що передається ззовні (сума closing дітей), а не `receipt − issue`. Точну форму згортки реалізувати відповідно до наявної рекурсії пресетів.

- [ ] **Step 5: Запустити — PASS** (closing = 11).

Run: `docker compose exec backend uv run pytest apps/reports/tests/test_closing_balance.py -v`

- [ ] **Step 6: Регрес reports + commit**

```bash
docker compose exec backend uv run pytest apps/reports -v
git add backend/apps/reports/services/stock_movements.py backend/apps/reports/services/movements_aggregator.py backend/apps/reports/tests/test_closing_balance.py
git commit -m "feat(reports): true closing balance (stock at period end) in OSV rows"
```

---

## Фаза 2 — ОСВ frontend: формат таблиці + 3 точки входу

**Передумова:** Фаза 1 завершена (бекенд віддає коректний `closing_balance`).

### File Structure (Фаза 2)
- Modify: `frontend/src/features/reports/ReportTable.tsx` — одиниця біля цифри; підсумок у рядку групи; колонки Прибуток/Витрата/Кін. залишок.
- Modify: `frontend/src/features/reports/ReportFiltersPanel.tsx` — додати фільтри склад/проєкт/група + селектор групування.
- Modify: `frontend/src/routes/reports/stock-movements.tsx` — search-схема: прибрати рік-дефолти на користь місяця; додати фільтри в URL.
- Create: `frontend/src/routes/reports/stock-balances.tsx`, `frontend/src/routes/reports/material-consumption.tsx` — 2 нові точки входу (переюз сторінки з дефолтами).
- Modify: `frontend/src/features/reports/pages/stock-movements-page.tsx` — параметризувати «вид» (рухи/залишки/витрати).

> **Перед кодом:** прочитати поточні `ReportTable.tsx`, `ReportFiltersPanel.tsx`, `stock-movements-page.tsx` повністю — нижче задачі описують зміни відносно наявної структури.

### Task 2.1: Одиниця виміру біля кожної цифри (варіант А)

**Files:**
- Modify: `frontend/src/features/reports/ReportTable.tsx`
- Test: `frontend/src/features/reports/ReportTable.test.tsx`

- [ ] **Step 1: Падаючий тест**

```tsx
// рендер рядка з unit_code="м", receipt_qty="540" → у клітинці "540 м"
it('shows unit next to each number', async () => {
  render(<ReportTable rows={[{ level: 2, group_type: 'material', group_id: 1,
    label: 'Труба', unit_code: 'м', receipt_qty: '540', issue_qty: '192',
    closing_balance: '1164', drill_url: null }]} />)
  await expect.element(page.getByText('540 м')).toBeVisible()
  await expect.element(page.getByText('1164 м')).toBeVisible()
})
```

- [ ] **Step 2: Run — FAIL.** `cd frontend && bun run test ReportTable`
- [ ] **Step 3:** У `ReportTable.tsx` для числових клітинок (receipt/issue/closing) рендерити значення з `unit_code` поруч (`{value} {row.unit_code}`), ховати при `'0'`/порожньому. Прибрати окрему колонку «Од.», якщо була.
- [ ] **Step 4: Run — PASS.**
- [ ] **Step 5: Commit** `git commit -m "feat(reports/ui): unit shown next to each quantity"`

### Task 2.2: Підсумок у рядку групи (різні одиниці компактно)

**Files:** Modify `ReportTable.tsx`; Test `ReportTable.test.tsx`.

- [ ] **Step 1:** Тест: груповий рядок (level<deepest) з мішаними одиницями дітей показує по рядку на одиницю в клітинці (`+3 156 м` / `+7,6 т`). (Бекенд для груп з мішаними одиницями має віддавати `unit_code=null` і структуру підсумків по одиницях — узгодити з Task 2.4 нижче; якщо бекенд віддає одну одиницю, показувати одне число.)
- [ ] **Step 2:** Run — FAIL.
- [ ] **Step 3:** Рендер: якщо `unit_code === null` на груповому рядку — показати стек значень по одиницях (структура з бекенду); інакше одне число + одиниця.
- [ ] **Step 4:** Run — PASS.
- [ ] **Step 5:** Commit `git commit -m "feat(reports/ui): per-unit subtotals inside group row"`

### Task 2.3: Фільтри (склад / проєкт / група) + селектор групування

**Files:** Modify `ReportFiltersPanel.tsx`, `routes/reports/stock-movements.tsx`, `stock-movements-page.tsx`.

- [ ] **Step 1:** Тест на панель: рендериться date-range «з/по» (без пресетів), випадні склад/проєкт/група, перемикач групування (by_warehouse/by_project/by_material → мітки «За складом / За проєктом / За групою номенклатури»).
- [ ] **Step 2:** Run — FAIL.
- [ ] **Step 3:** Додати поля у `ReportFiltersPanel` (RHF+Zod), завести `warehouse_ids/project_ids/group_ids/preset` у `SearchSchema` маршруту й прокидати в `fetchStockMovements`. Дефолт періоду — поточний місяць (1-ше число → кінець місяця) замість року.
- [ ] **Step 4:** Run — PASS.
- [ ] **Step 5:** Commit `git commit -m "feat(reports/ui): warehouse/project/group filters + grouping switch"`

### Task 2.4: Три точки входу (рухи / залишки / витрати)

**Files:** Create `routes/reports/stock-balances.tsx`, `routes/reports/material-consumption.tsx`; Modify `stock-movements-page.tsx` (параметр `view`).

- [ ] **Step 1:** Тест: сторінка з `view="consumption"` фільтрує рядки на витрату (issue_qty>0); `view="balances"` ховає нульові кін. залишки.
- [ ] **Step 2:** Run — FAIL.
- [ ] **Step 3:** Параметризувати сторінку пропом `view: 'movements' | 'balances' | 'consumption'`; нові маршрути рендерять ту саму сторінку з відповідним `view` і дефолтами. (Фільтрація «лише витрата» — на клієнті або параметром бекенду; для MVP — на клієнті.)
- [ ] **Step 4:** Run — PASS.
- [ ] **Step 5:** Commit `git commit -m "feat(reports/ui): stock-balances and material-consumption entry points"`

---

## Фаза 3 — Дефіцит/Готовність: брутто-модель

**Доменна зміна.** Перехід нетто → брутто: `Потрібно` = повний BOM-explosion (без зменшення на зібрані вузли), `Зроблено` = AVAILABLE+CONSUMED, `Не вистачає = max(0, Потрібно − Зроблено)`. Оновити CONTEXT.md **до** коду.

### File Structure (Фаза 3)
- Modify: `CONTEXT.md` — canonical терміни (Потрібно/Зроблено/Не вистачає).
- Modify: `backend/apps/deficits/services/calculate.py` — брутто-explosion + made для деталей і вузлів.
- Modify: `backend/apps/deficits/schemas.py` — поля рядків (`made`, `deficit`), summary.
- Test: `backend/apps/deficits/tests/test_gross_model.py` (новий).
- Modify: `frontend/src/features/deficits/components/deficits-tree.tsx`, `deficits-summary-cards.tsx`, `lib/filter-tree.ts` — колонки Потрібно/Зроблено/Не вистачає; фільтри вузол/склад.

### Task 3.1: Оновити CONTEXT.md (домен перед кодом)

**Files:** Modify `CONTEXT.md` (розділ дефіцитів, рядки ~99-163).

- [ ] **Step 1:** Замінити канонічну таблицю термінів на брутто-модель:

```markdown
| UI | Бек-поле | Зміст |
|---|---|---|
| **Потрібно** | `required` | Повна потреба за BOM (quantity_planned × склад BOM), без зменшення на зібрані вузли. |
| **Зроблено** | `made` | Виготовлено всього = StockItem (AVAILABLE + CONSUMED) по проекту. Спожиті у вузли рахуються. |
| **Не вистачає** | `deficit = max(0, required − made)` | Скільки ще треба виготовити. |
```

Прибрати згадки `on_hand` як основи дефіциту; зазначити, що матеріал — поза скоупом (лишається посилання на існуючий рядок 161).

- [ ] **Step 2: Commit** `git commit -m "docs(deficits): switch canonical model to gross required vs made"`

### Task 3.2: Брутто-explosion у calculate.py

**Files:** Modify `backend/apps/deficits/services/calculate.py`; Test `backend/apps/deficits/tests/test_gross_model.py`.

- [ ] **Step 1: Падаючий тест**

```python
# Ферма (план 8) містить 4× Стійка. Зроблено: 6 Стійок AVAILABLE + 8 CONSUMED = 14.
def test_gross_required_vs_made(...):
    result = calculate_deficit(project)
    stiyka = next(r for r in result["parts_index"] if r["code"] == "СТ-1")
    assert stiyka["required"] == 32   # 8×4 брутто, без зменшення
    assert stiyka["made"] == 14       # available + consumed
    assert stiyka["deficit"] == 18    # 32 − 14
```

- [ ] **Step 2: Run — FAIL.** `docker compose exec backend uv run pytest apps/deficits/tests/test_gross_model.py -v`

- [ ] **Step 3: Реалізувати брутто-explosion.**

Замінити нетто-каскад: explosion не зменшує demand на `on_hand`. Для деталей:

```python
def _gross_required_parts(project) -> dict[int, int]:
    """Повний BOM-explosion: для кожної деталі сума по всіх шляхах від top-level."""
    assemblies = {a.id: a for a in project.assemblies.prefetch_related("components")}
    child_ids = set(AssemblyComponent.objects.filter(
        project=project, component_assembly_id__isnull=False
    ).values_list("component_assembly_id", flat=True))
    top = [a for a in assemblies.values() if a.id not in child_ids]

    part_req: dict[int, int] = defaultdict(int)
    def walk(assembly, multiplier):
        for c in assembly.components.all():
            if c.component_part_id:
                part_req[c.component_part_id] += multiplier * c.quantity
            elif c.component_assembly_id:
                walk(assemblies[c.component_assembly_id], multiplier * c.quantity)
    for a in top:
        walk(a, a.quantity_planned)
    return part_req
```

> Захист від циклів BOM уже має існувати на рівні валідації BOM; якщо ні — додати `visited` set і підняти помилку (узгодити з наявною cycle-перевіркою).

`made(part)` = наявний `_aggregate_made_part` (AVAILABLE+CONSUMED). `deficit = max(0, required − made)`.

- [ ] **Step 4: Run — PASS.**
- [ ] **Step 5: Регрес deficits** `docker compose exec backend uv run pytest apps/deficits -v` (оновити/виправити наявні тести під нову модель).
- [ ] **Step 6: Commit** `git commit -m "feat(deficits): gross required vs made deficit model"`

### Task 3.3: `made` для вузлів + дерево/summary

**Files:** Modify `calculate.py`, `schemas.py`; Test `test_gross_model.py`.

- [ ] **Step 1:** Тест: вузол показує `required` (брутто), `made` (AVAILABLE+CONSUMED для assembly), `deficit`. Summary: «ще виготовити вузлів/деталей» = Σ deficit.
- [ ] **Step 2:** Run — FAIL.
- [ ] **Step 3:** Додати `_aggregate_made_assembly` (дзеркало `_aggregate_made_part` з `item_kind=ASSEMBLY`). У `_build_assembly_node` замінити `on_hand`→`made`, `must_build`→`deficit = max(0, required − made)`. Оновити `schemas.py`: у `AssemblyNode`/`PartLeaf` поля `made`, `deficit` (прибрати/перейменувати `on_hand`/`must_build`). Оновити summary.
- [ ] **Step 4:** Run — PASS.
- [ ] **Step 5: Commit** `git commit -m "feat(deficits): made-based assemblies + tree/summary fields"`

### Task 3.4: Frontend — колонки + фільтри вузол/склад

**Files:** Modify `deficits-tree.tsx`, `deficits-summary-cards.tsx`, `lib/filter-tree.ts`, `pages/deficits-page.tsx`. Перегенерувати orval-клієнт після зміни схеми.

- [ ] **Step 1:** Регенерувати API-типи: `cd frontend && bun run <orval-script>` (взяти точну команду з package.json). Оновити Zod/типи `DeficitsResponse` під нові поля.
- [ ] **Step 2:** Тест дерева: колонки **Потрібно · Зроблено · Не вистачає** (без «Готовність %», без підказки «з них на складі»). Run — FAIL.
- [ ] **Step 3:** Оновити `deficits-tree.tsx`: рендер `made`/`deficit`; прибрати `progressPercent`-колонку. У `filter-tree.ts` додати фільтри `assemblies: Set<number>` (піддерево) і `warehouses` (scope зробленого), а фільтр по деталі/матеріалу → плоский список (як у мокапах). Summary-картки: «Ще виготовити вузлів/деталей».
- [ ] **Step 4:** Run — PASS. `cd frontend && bun run test deficits`
- [ ] **Step 5: Commit** `git commit -m "feat(deficits/ui): required/made/deficit columns + assembly & warehouse filters"`

---

## Фаза 4 — Хаб звітів `/reports`

**Files:**
- Modify: `frontend/src/features/reports/pages/reports-index-page.tsx` — галерея з 4 карток.
- Modify: `frontend/src/routes/reports/index.tsx` — за потреби.

### Task 4.1: Галерея 4 звітів

- [ ] **Step 1:** Тест: index-сторінка показує картки «Дефіцит / Готовність», «Складські залишки», «Рухи стоку», «Витрати матеріалів» з посиланнями на відповідні маршрути. Run — FAIL.
- [ ] **Step 2:** Реалізувати картки (Link на `/reports/stock-movements`, `/reports/stock-balances`, `/reports/material-consumption`, і на дефіцит — через сторінку з вибором проєкту). Дефіцит-картка веде на новий `/reports/deficit` з пікером проєкту, що редіректить/рендерить наявну сторінку дефіциту (переюз `features/deficits`).
- [ ] **Step 3: Run — PASS.**
- [ ] **Step 4: Commit** `git commit -m "feat(reports/ui): reports hub gallery with 4 reports"`

### Task 4.2: Точка входу дефіциту через хаб (вибір проєкту)

**Files:** Create `frontend/src/routes/reports/deficit.tsx` (+ можливо невеликий project-picker).

- [ ] **Step 1:** Тест: `/reports/deficit` без проєкту показує селектор проєкту; з `?project_id=` рендерить дефіцит. Run — FAIL.
- [ ] **Step 2:** Реалізувати маршрут: search `{ project_id?: number }`; якщо немає — список проєктів; якщо є — переюз компонента дефіциту з `features/deficits`. Лишити наявний `/projects/{id}/deficits` (рішення відкрите питання #5 — підтвердити: лишаємо обидва).
- [ ] **Step 3: Run — PASS.**
- [ ] **Step 4: Commit** `git commit -m "feat(reports/ui): deficit entry via hub with project picker"`

---

## Фінальна перевірка

- [ ] Повний прогін: `./scripts/test.sh` — зелений.
- [ ] `docker compose exec backend uv run ruff check` і `uv run mypy apps` — чисто.
- [ ] `cd frontend && npx biome check` — чисто.
- [ ] Ручна перевірка кожного з 4 звітів у браузері (дані seed `seed_kozivka`).

## Відкриті питання (підтвердити під час виконання)

1. **`origin=adjustment`** для StockItem/лотів оминає документні рухи → не потрапляє в ОСВ-залишок. Чи є такі коригування в проді? Якщо так — потрібен 5-й «source» для adjustments (окрема задача).
2. **`Складські залишки`** — як «станом на дату» (один date-параметр) чи період із кін. залишком? План реалізує період; за потреби спростити до однієї дати.
3. **Брутто-модель і нащадки `must_build`** — переконатися, що `must_build` не використовується деінде поза дефіцитом (grep по `must_build`), інакше узгодити.
4. **`/projects/{id}/deficits`** — лишити, редіректити чи перенести під `/reports`.
