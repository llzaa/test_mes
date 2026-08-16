# Deficits Page Rework — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Переробити сторінку «Дефіцити» під канонічну доменну мову з `/home/qwerty/projects/mes/CONTEXT.md` — 3 прогрес-картки (Готовність / Деталей виготовлено / Вузлів зібрано), колонки таблиці «Потрібно / Є / Бракує» з нотацією `path / project` для деталей у кількох вузлах, прогрес-лейбл `Б1-1 · 0/42 (0%)` у рядку вузла, вага дефіциту в кг як бонус-метрика.

**Architecture:** Бекенд розширює `Summary` двома полями (`total_assemblies_required_units`, `total_part_deficit_weight_kg`); інші числа вже доступні через існуючі бек-поля. Фронт переписує `deficits-summary-cards.tsx` (3 картки замість 4) і `deficits-tree.tsx` (нові формати клітинок), оновлює `messages.ts` i18n. `filter-tree.ts` змінює фільтрацію з path-based на project-based, узгоджуючись з новою семантикою «Бракує = project-wide». WO-моки оновлюються щоб відповідати новій `Summary` shape.

**Tech Stack:** Backend — Django 5 + Ninja + Pydantic schemas + pytest. Frontend — Bun + React 19 + TanStack Router/Query + Tailwind v4 + shadcn/ui + Vitest browser-mode. API types регенеруються через orval з live OpenAPI.

**Canonical reference:** `/home/qwerty/projects/mes/CONTEXT.md` — всі лейбли, формули і доменна семантика прийняті в grill-сесії.

---

## File Structure

### Backend (3 файли)

- `backend/apps/deficits/schemas.py` — додати два поля у `Summary`
- `backend/apps/deficits/services/calculate.py` — обчислювати нові поля
- `backend/apps/deficits/tests/test_calculate_basic.py` — нові тести
- `backend/apps/deficits/tests/test_api.py` — нові інваріанти

### Frontend (6 файлів + auto-regen)

- `frontend/src/lib/i18n/messages.ts` — перепис лейблів для `deficits.summary` і `deficits.columns`
- `frontend/src/features/deficits/components/deficits-summary-cards.tsx` — повний переклад на 3 нові картки
- `frontend/src/features/deficits/components/deficits-tree.tsx` — нова таблична розкладка (Потрібно/Є/Бракує) + прогрес-лейбл у рядку вузла + path/project нотація у рядку деталі
- `frontend/src/features/deficits/lib/filter-tree.ts` — фільтр базується на `project_deficit`, не `pathDeficit`
- `frontend/src/features/deficits/lib/__tests__/filter-tree.test.ts` — Vitest unit-тест для логіки фільтрації (новий файл)
- `frontend/src/features/work-orders/components/__tests__/cutter-wo-detail.browser.test.tsx` — оновити Summary mock
- `frontend/src/features/work-orders/components/__tests__/material-auto-fill-dialog.browser.test.tsx` — оновити Summary mock

### Auto-regenerated

- `frontend/src/lib/api/generated/types.ts/summary.ts` — orval перетягне нові бек-поля

---

## Task 1: Backend — додати `total_assemblies_required_units` у Summary

**Files:**
- Modify: `backend/apps/deficits/schemas.py`
- Modify: `backend/apps/deficits/services/calculate.py:119-127`
- Modify: `backend/apps/deficits/tests/test_api.py:60-65` (додати інваріант)

- [ ] **Step 1.1: Написати failing-тест на API-інваріант**

Edit `backend/apps/deficits/tests/test_api.py` — у тесті `test_get_deficits_invariants_d1_d3_d10` додати наприкінці:

```python
    # D7: total_assemblies_required_units >= assemblies_must_build_total
    # (загальна потреба >= залишок до виконання)
    assert (
        data["summary"]["total_assemblies_required_units"]
        >= data["summary"]["assemblies_must_build_total"]
    )
    # D8: для shared_part_project (1 top-level demand 1) total = 1
    # На цьому fixture top-level один → total demand = 1
```

(Останній рядок-коментар — без assert. Решта тестів покривають shared_part_project, де `quantity_planned=1` у двох top-level A/B → total demand = 2 для fixture, не 1; залишимо нерівність як general invariant.)

- [ ] **Step 1.2: Запустити тест — має фейлити**

Run: `docker compose exec -T backend uv run pytest apps/deficits/tests/test_api.py::test_get_deficits_invariants_d1_d3_d10 -v`
Expected: FAIL з `KeyError: 'total_assemblies_required_units'`

- [ ] **Step 1.3: Додати поле у `Summary` schema**

Edit `backend/apps/deficits/schemas.py`:

```python
class Summary(Schema):
    distinct_parts_required: int
    parts_with_deficit: int
    total_part_required_units: int
    total_part_deficit_units: int
    distinct_assemblies_required: int
    total_assemblies_required_units: int
    assemblies_must_build_total: int
    top_level_assemblies_must_build: int
```

- [ ] **Step 1.4: Обчислити `total_assemblies_required_units` у calculate.py**

Edit `backend/apps/deficits/services/calculate.py` (рядок 117 і далі):

```python
    distinct_assemblies_required = sum(1 for aid, demand in assembly_demand.items() if demand > 0)
    total_assemblies_required_units = sum(assembly_demand.values())

    summary = {
        "distinct_parts_required": len(parts_index_rows),
        "parts_with_deficit": sum(1 for r in parts_index_rows if r["deficit"] > 0),
        "total_part_required_units": sum(r["required"] for r in parts_index_rows),
        "total_part_deficit_units": sum(r["deficit"] for r in parts_index_rows),
        "distinct_assemblies_required": distinct_assemblies_required,
        "total_assemblies_required_units": total_assemblies_required_units,
        "assemblies_must_build_total": assemblies_must_build_total,
        "top_level_assemblies_must_build": top_level_assemblies_must_build,
    }
```

- [ ] **Step 1.5: Запустити тест — має passes**

Run: `docker compose exec -T backend uv run pytest apps/deficits/tests/test_api.py::test_get_deficits_invariants_d1_d3_d10 -v`
Expected: PASS

- [ ] **Step 1.6: Прогнати всі deficit-тести**

Run: `docker compose exec -T backend uv run pytest apps/deficits -q`
Expected: усі passed (21 tests + новий інваріант)

- [ ] **Step 1.7: Commit**

```bash
git add backend/apps/deficits/schemas.py backend/apps/deficits/services/calculate.py backend/apps/deficits/tests/test_api.py
git commit -m "feat(deficits): add total_assemblies_required_units to Summary"
```

---

## Task 2: Backend — додати `total_part_deficit_weight_kg` у Summary

**Files:**
- Modify: `backend/apps/deficits/schemas.py`
- Modify: `backend/apps/deficits/services/calculate.py:72-96`
- Modify: `backend/apps/deficits/tests/test_calculate_basic.py:7-19` (новий тест)

- [ ] **Step 2.1: Написати failing-тест у `test_calculate_basic.py`**

Edit `backend/apps/deficits/tests/test_calculate_basic.py` — додати новий тест **після** `test_basic_no_stock_returns_expected_parts`:

```python
@pytest.mark.django_db
def test_summary_includes_deficit_weight_kg(basic_project):
    """Сума ваги дефіциту = sum(deficit × unit_weight_kg).

    basic_project: 1 Assembly A × 3 Part P-1, склад порожній → deficit=3.
    Тест нічого не знає про конкретне unit_weight_kg, тому перевіряє
    лише наявність поля і його type.
    """
    from decimal import Decimal

    result = calculate_deficit(basic_project)
    weight = result["summary"]["total_part_deficit_weight_kg"]
    assert isinstance(weight, Decimal)
    assert weight >= Decimal("0")
```

- [ ] **Step 2.2: Запустити тест — має фейлити**

Run: `docker compose exec -T backend uv run pytest apps/deficits/tests/test_calculate_basic.py::test_summary_includes_deficit_weight_kg -v`
Expected: FAIL з `KeyError: 'total_part_deficit_weight_kg'`

- [ ] **Step 2.3: Додати поле у `Summary` schema**

Edit `backend/apps/deficits/schemas.py` — нагорі додати import:

```python
from __future__ import annotations

from decimal import Decimal

from ninja import Schema
```

І в Summary:

```python
class Summary(Schema):
    distinct_parts_required: int
    parts_with_deficit: int
    total_part_required_units: int
    total_part_deficit_units: int
    total_part_deficit_weight_kg: Decimal
    distinct_assemblies_required: int
    total_assemblies_required_units: int
    assemblies_must_build_total: int
    top_level_assemblies_must_build: int
```

- [ ] **Step 2.4: Обчислити вагу у `calculate.py`**

Edit `backend/apps/deficits/services/calculate.py` — знайти блок `parts_map = ...` (рядок ~78) і модифікувати:

```python
    # ---- Part-level deficit ----
    parts_index_rows: list[dict] = []
    part_info_by_id: dict[int, dict] = {}
    all_part_ids = set(part_required.keys())
    from apps.bom.models import Part

    parts_map = {
        p.id: p for p in Part.objects.filter(id__in=all_part_ids).select_related("material")
    }
    for pid in sorted(all_part_ids, key=lambda pid: parts_map[pid].code):
        p = parts_map[pid]
        required = part_required[pid]
        on_hand = part_on_hand.get(pid, 0)
        deficit = max(0, required - on_hand)
        row = {
            "id": pid,
            "code": p.code,
            "name": p.name,
            "material_code": p.material.code if p.material_id else "",
            "required": required,
            "on_hand": on_hand,
            "deficit": deficit,
            "unit_weight_kg": p.unit_weight_kg or Decimal("0"),
        }
        parts_index_rows.append(row)
        part_info_by_id[pid] = row
```

І додати import зверху:

```python
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import TYPE_CHECKING
```

Потім у `summary = {...}`:

```python
    summary = {
        "distinct_parts_required": len(parts_index_rows),
        "parts_with_deficit": sum(1 for r in parts_index_rows if r["deficit"] > 0),
        "total_part_required_units": sum(r["required"] for r in parts_index_rows),
        "total_part_deficit_units": sum(r["deficit"] for r in parts_index_rows),
        "total_part_deficit_weight_kg": sum(
            (r["deficit"] * r["unit_weight_kg"] for r in parts_index_rows),
            Decimal("0"),
        ),
        "distinct_assemblies_required": distinct_assemblies_required,
        "total_assemblies_required_units": total_assemblies_required_units,
        "assemblies_must_build_total": assemblies_must_build_total,
        "top_level_assemblies_must_build": top_level_assemblies_must_build,
    }
```

(Зверни увагу: `unit_weight_kg` додано у row тільки для агрегації — це **не** експонується у `PartInfo` Pydantic schema, тому не потрапляє в JSON. Ця властивість лишається internal.)

- [ ] **Step 2.5: Запустити тест — має passes**

Run: `docker compose exec -T backend uv run pytest apps/deficits/tests/test_calculate_basic.py::test_summary_includes_deficit_weight_kg -v`
Expected: PASS

- [ ] **Step 2.6: Прогнати всі тести deficits + workorders + bom + inventory**

Run: `docker compose exec -T backend uv run pytest apps/deficits apps/workorders apps/bom apps/inventory -q`
Expected: всі passed

- [ ] **Step 2.7: ruff + mypy**

Run:
```bash
docker compose exec -T backend uv run ruff check apps/deficits
docker compose exec -T backend uv run mypy apps/deficits
```
Expected: All checks passed / no issues

- [ ] **Step 2.8: Commit**

```bash
git add backend/apps/deficits/schemas.py backend/apps/deficits/services/calculate.py backend/apps/deficits/tests/test_calculate_basic.py
git commit -m "feat(deficits): add total_part_deficit_weight_kg to Summary"
```

---

## Task 3: Frontend — регенерувати API types

**Files:**
- Auto-modify: `frontend/src/lib/api/generated/types.ts/summary.ts`

- [ ] **Step 3.1: Регенерувати**

Run: `docker compose exec -T frontend bun run generate-api`
Expected: orval pulls live OpenAPI, generates new types

- [ ] **Step 3.2: Перевірити нову shape Summary**

Run: `cat frontend/src/lib/api/generated/types.ts/summary.ts`
Expected: містить `total_assemblies_required_units: number;` і `total_part_deficit_weight_kg: string;` (Decimal serializes до string)

- [ ] **Step 3.3: Перевірити tsc**

Run: `docker compose exec -T frontend bun x tsc --noEmit 2>&1 | head -30`
Expected: errors на старих місцях, які використовують Summary mocks (cutter-wo-detail, material-auto-fill-dialog) — це очікувано, вони будуть полагоджені у Task 8.

- [ ] **Step 3.4: Commit регенерованих типів**

```bash
git add frontend/src/lib/api/generated/types.ts/summary.ts
git commit -m "chore(api): regenerate types for Summary additions"
```

---

## Task 4: Frontend — переписати i18n лейбли

**Files:**
- Modify: `frontend/src/lib/i18n/messages.ts:358-396` (секція `deficits`)

- [ ] **Step 4.1: Знайти поточну секцію `deficits`**

Read `frontend/src/lib/i18n/messages.ts` рядки 358-396.

- [ ] **Step 4.2: Замінити секцію `deficits.summary`**

Знайти:
```typescript
    summary: {
      readiness: 'Готовність',
      readinessHint: 'Покрито з потреби',
      partsWithDeficit: 'Деталей з дефіцитом',
      partsWithDeficitOf: 'з {total} у потребі',
      totalDeficitUnits: 'Бракує штук',
      assembliesToBuild: 'Вузлів на виготовлення',
      topLevelHint: 'з них кінцевих: {n}',
    },
```

Замінити на:
```typescript
    summary: {
      readiness: 'Готовність',
      readinessHint: 'Покрито з потреби проекту',
      partsMade: 'Деталей виготовлено',
      assembliesMade: 'Вузлів зібрано',
      ofTotal: 'з {total}',
      weightHint: '~{t} т бракує',
    },
```

- [ ] **Step 4.3: Оновити заголовок колонки «Бракує»**

Знайти у секції `deficits.columns`:
```typescript
      deficit: 'Бракує / Виготовити',
```

Замінити на:
```typescript
      missing: 'Бракує',
```

(Перейменування ключа `deficit` → `missing` важливе, бо «дефіцит» у глосарії = весь концепт, а в колонці тепер «Бракує»; всюди у компонентах звертаємось до `messages.deficits.columns.missing`.)

- [ ] **Step 4.4: Перевірити biome + tsc**

Run:
```bash
docker compose exec -T frontend bun x biome check src/lib/i18n/messages.ts
docker compose exec -T frontend bun x tsc --noEmit 2>&1 | grep "deficits.columns.deficit\|partsWithDeficit\|totalDeficitUnits\|assembliesToBuild\|topLevelHint" | head -20
```
Expected: biome ok; tsc показує помилки на старі ключі у `deficits-summary-cards.tsx`, `deficits-tree.tsx` — це очікувано, вони перейдуть у Task 5, 6.

- [ ] **Step 4.5: Commit**

```bash
git add frontend/src/lib/i18n/messages.ts
git commit -m "refactor(i18n): rename deficits labels per CONTEXT.md (progress-oriented)"
```

---

## Task 5: Frontend — переробити `deficits-summary-cards.tsx`

**Files:**
- Modify: `frontend/src/features/deficits/components/deficits-summary-cards.tsx`

- [ ] **Step 5.1: Прочитати поточний компонент**

Read `frontend/src/features/deficits/components/deficits-summary-cards.tsx`.

- [ ] **Step 5.2: Замінити вміст**

Перезаписати файл повністю:

```tsx
import { KpiCard } from '@/features/projects/components/kpi-card'
import type { Summary } from '@/lib/api/generated/types.ts/summary'
import { formatInteger } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { Hammer, Package, TrendingUp } from 'lucide-react'

interface DeficitsSummaryCardsProps {
  summary: Summary
}

/**
 * 3-card progress summary for the Deficits page.
 *
 * Cards mirror the production hierarchy (Project ← Assemblies ← Parts):
 *  1. Readiness % — composite KPI across the whole project.
 *  2. Parts made: X of Y — production progress of cutting workshop;
 *     subline shows tonnage of remaining deficit (intuitive for metal-fab).
 *  3. Assemblies made: X of Y — production progress of assembly workshop.
 *
 * All numbers come straight from `summary` — no client derivation beyond
 * the two ratios and the tonnage division.
 */
export function DeficitsSummaryCards({ summary }: DeficitsSummaryCardsProps) {
  const partsRequired = summary.total_part_required_units
  const partsDeficit = summary.total_part_deficit_units
  const partsMade = Math.max(0, partsRequired - partsDeficit)

  const asmRequired = summary.total_assemblies_required_units
  const asmDeficit = summary.assemblies_must_build_total
  const asmMade = Math.max(0, asmRequired - asmDeficit)

  const readinessRatio = partsRequired > 0 ? partsMade / partsRequired : 1
  const readinessPercent = Math.round(readinessRatio * 100)
  const readinessEmphasis =
    readinessPercent === 100 ? 'success' : readinessPercent >= 50 ? 'warning' : 'destructive'

  const deficitTonnes = Number.parseFloat(summary.total_part_deficit_weight_kg) / 1000
  const tonnesLabel = Number.isFinite(deficitTonnes) ? deficitTonnes.toFixed(1) : '0.0'

  const partsEmphasis = partsDeficit > 0 ? 'destructive' : 'success'
  const asmEmphasis = asmDeficit > 0 ? 'warning' : 'success'

  return (
    <div className="mb-4 grid grid-cols-1 gap-4 sm:grid-cols-3">
      <KpiCard
        icon={TrendingUp}
        label={messages.deficits.summary.readiness}
        value={`${readinessPercent}%`}
        emphasis={readinessEmphasis}
        hint={messages.deficits.summary.readinessHint}
      />
      <KpiCard
        icon={Package}
        label={messages.deficits.summary.partsMade}
        value={`${formatInteger(partsMade)} ${messages.deficits.summary.ofTotal.replace('{total}', formatInteger(partsRequired))}`}
        emphasis={partsEmphasis}
        hint={
          partsDeficit > 0
            ? messages.deficits.summary.weightHint.replace('{t}', tonnesLabel)
            : undefined
        }
      />
      <KpiCard
        icon={Hammer}
        label={messages.deficits.summary.assembliesMade}
        value={`${formatInteger(asmMade)} ${messages.deficits.summary.ofTotal.replace('{total}', formatInteger(asmRequired))}`}
        emphasis={asmEmphasis}
      />
    </div>
  )
}
```

- [ ] **Step 5.3: Перевірити biome + tsc на компонент**

Run:
```bash
docker compose exec -T frontend bun x biome check src/features/deficits/components/deficits-summary-cards.tsx
docker compose exec -T frontend bun x tsc --noEmit 2>&1 | grep deficits-summary-cards | head -5
```
Expected: biome clean; tsc — no errors на цьому файлі.

- [ ] **Step 5.4: Commit**

```bash
git add frontend/src/features/deficits/components/deficits-summary-cards.tsx
git commit -m "feat(deficits): rebuild summary cards as 3 progress KPIs"
```

---

## Task 6: Frontend — переробити `deficits-tree.tsx`

**Files:**
- Modify: `frontend/src/features/deficits/components/deficits-tree.tsx`

- [ ] **Step 6.1: Прочитати поточний файл**

Read `frontend/src/features/deficits/components/deficits-tree.tsx`.

- [ ] **Step 6.2: Оновити TreeRow interface — додати поля для path/project та progress**

Знайти `interface TreeRow {...}` і замінити:

```typescript
interface TreeRow {
  key: string
  kind: RowKind
  depth: number
  // Display
  code: string
  name: string
  materialLabel: string | null // parts only — full readable label or fallback code
  // Required: для деталі може мати два числа path/project; для assembly — одне.
  required: number | null
  requiredProject: number | null // лише для part-row; null для assembly/cyclic
  onHand: number | null
  // Третя числова комірка — `missing` для деталі (project-wide), `mustBuild` для вузла.
  mustBuild: number | null
  missing: number | null
  // Severity flags
  partHasDeficit: boolean
  assemblyHasShortfall: boolean
  // Progress label "0/42 (0%)" — лише для assembly
  progressLabel: string | null
  // Expansion
  hasChildren: boolean
  isExpanded: boolean
  toggleKey: string | null
  // Internal id
  entityId: number
}
```

- [ ] **Step 6.3: Оновити docstring коментар над TreeRow**

Знайти:
```typescript
/**
 * Flat row record produced by the tree walk.
 *
 * Same trick as `BomTree` — pre-compute rows on every (expanded, tree) change
 * so render is straightforward and Up/Down keyboard nav is index arithmetic.
 *
 * Column slots are fixed (3 numeric columns) — the field accessor diverges per
 * `kind`: assemblies show `required / on_hand / must_build`; parts show
 * `required_from_path / project_on_hand / path_deficit`. "Required" and
 * "deficit" are path-scoped (this branch only) — `on_hand` is shared across
 * paths because inventory is a project-wide pool. The third numeric column
 * caption changes per row kind via header decoration.
 */
```

Замінити на:
```typescript
/**
 * Flat row record produced by the tree walk.
 *
 * Same trick as `BomTree` — pre-compute rows on every (expanded, tree) change
 * so render is straightforward and Up/Down keyboard nav is index arithmetic.
 *
 * Column slots are fixed (3 numeric columns) — the field accessor diverges per
 * `kind`. For an assembly row the cells render `required / on_hand / must_build`.
 * For a part row they render `required_from_path (/ project_total_required) /
 * project_on_hand / project_deficit` — «Потрібно» shows two numbers («path /
 * project») when the same part appears in multiple assemblies; «Є» and «Бракує»
 * are project-wide, because inventory is a single pool.
 *
 * Assembly rows additionally carry a `progressLabel` ("0/42 (0%)") rendered
 * inline next to the code, so the row tells "how far this branch is" without
 * needing to expand it.
 */
```

- [ ] **Step 6.4: Оновити імпорт messages (`columns.deficit` → `columns.missing`)**

Знайти у JSX header:
```tsx
          {messages.deficits.columns.deficit}
```
Замінити на:
```tsx
          {messages.deficits.columns.missing}
```

- [ ] **Step 6.5: Прочитати поточний `walkAssembly` та оновити поля для assembly-row**

Знайти blok `out.push({ key, kind: 'assembly', ... })` всередині `walkAssembly`. Замінити на:

```typescript
  const requiredAsm = node.required
  const onHandAsm = node.on_hand
  const progressPercent =
    requiredAsm > 0
      ? Math.min(100, Math.round((Math.min(onHandAsm, requiredAsm) / requiredAsm) * 100))
      : 100
  const progressLabel = `${onHandAsm}/${requiredAsm} (${progressPercent}%)`

  out.push({
    key,
    kind: 'assembly',
    depth,
    code: node.code,
    name: node.name,
    materialLabel: null,
    required: requiredAsm,
    requiredProject: null,
    onHand: onHandAsm,
    mustBuild: node.must_build,
    missing: null,
    partHasDeficit: false,
    assemblyHasShortfall: node.must_build > 0,
    progressLabel,
    hasChildren,
    isExpanded,
    toggleKey: hasChildren ? key : null,
    entityId: node.id,
  })
```

- [ ] **Step 6.6: Оновити рядок part — додати requiredProject, замінити deficit на project_deficit**

Знайти у `walkAssembly` блок `if (child.kind === 'part') { ... out.push({ kind: 'part', ... }) ... }`. Замінити (включно з обчисленнями зверху) на:

```typescript
    if (child.kind === 'part') {
      const leaf = child as PartLeaf
      const childKey = PART_KEY(key, leaf.id)
      // «Бракує» тепер project-wide (узгоджено в CONTEXT.md):
      // склад єдиний для проекту, тому path-deficit штучний.
      const hasDeficit = leaf.project_deficit > 0
      const matSchema = leaf.material_code ? materialByCode?.get(leaf.material_code) : undefined
      const materialLabel = matSchema ? formatMaterial(matSchema) : leaf.material_code || null
      // requiredProject показуємо тільки коли воно відрізняється від path —
      // інакше «42 / 42» виглядає шумно; UI рендерить друге число умовно.
      const showProjectRequired =
        leaf.project_total_required !== leaf.required_from_path
          ? leaf.project_total_required
          : null
      out.push({
        key: childKey,
        kind: 'part',
        depth: depth + 1,
        code: leaf.code,
        name: leaf.name,
        materialLabel,
        required: leaf.required_from_path,
        requiredProject: showProjectRequired,
        onHand: leaf.project_on_hand,
        mustBuild: null,
        missing: leaf.project_deficit,
        partHasDeficit: hasDeficit,
        assemblyHasShortfall: false,
        progressLabel: null,
        hasChildren: false,
        isExpanded: false,
        toggleKey: null,
        entityId: leaf.id,
      })
      continue
    }
```

- [ ] **Step 6.7: Оновити cyclic блок**

Знайти `out.push({ kind: 'cyclic', ... })` і замінити:

```typescript
      out.push({
        key: ASSEMBLY_KEY(key, sub.id),
        kind: 'cyclic',
        depth: depth + 1,
        code: sub.code,
        name: sub.name,
        materialLabel: null,
        required: null,
        requiredProject: null,
        onHand: null,
        mustBuild: null,
        missing: null,
        partHasDeficit: false,
        assemblyHasShortfall: false,
        progressLabel: null,
        hasChildren: false,
        isExpanded: false,
        toggleKey: null,
        entityId: sub.id,
      })
```

- [ ] **Step 6.8: Оновити DeficitsRow (рендер) — додати progressLabel у Structure cell і path/project у Required cell**

Знайти у `DeficitsRow` блок Structure cell (`<div className="flex min-w-0 items-center gap-2 px-3 py-2" style={indentStyle}>`). Замінити вміст його `<span>` (де `row.name || row.code`):

```tsx
        <span
          className={cn(
            'truncate text-sm',
            row.kind === 'assembly' && 'font-semibold',
            row.kind === 'cyclic' && 'italic',
            codeColor,
          )}
        >
          {row.name || row.code}
          {row.kind === 'cyclic' && ` (${messages.deficits.badges.cyclicRef})`}
        </span>
        {row.progressLabel && (
          <span
            className={cn(
              'ml-2 shrink-0 text-xs font-mono',
              row.assemblyHasShortfall ? 'text-status-issued' : 'text-status-posted',
            )}
          >
            · {row.progressLabel}
          </span>
        )}
        {row.materialLabel && (
          <span className="ml-2 truncate text-xs text-muted-foreground">· {row.materialLabel}</span>
        )}
```

- [ ] **Step 6.9: Оновити Required cell (показує path/project для part)**

Знайти у `DeficitsRow`:

```tsx
      {/* Required */}
      <div
        className={cn(
          'px-3 py-2 text-right font-mono tabular-nums max-md:hidden',
          row.partHasDeficit && 'text-destructive',
        )}
      >
        {row.required !== null ? formatInteger(row.required) : '—'}
      </div>
```

Замінити на:

```tsx
      {/* Required: для part — "42 / 44" коли project відрізняється від path. */}
      <div
        className={cn(
          'px-3 py-2 text-right font-mono tabular-nums max-md:hidden',
          row.partHasDeficit && 'text-destructive',
        )}
      >
        {row.required !== null ? (
          row.requiredProject !== null ? (
            <>
              {formatInteger(row.required)}
              <span className="text-muted-foreground"> / {formatInteger(row.requiredProject)}</span>
            </>
          ) : (
            formatInteger(row.required)
          )
        ) : (
          '—'
        )}
      </div>
```

- [ ] **Step 6.10: Оновити Missing cell — рендерить project-wide для part без знака «−»**

Знайти:

```tsx
      {/* Deficit (parts) / must-build (assemblies) */}
      <div
        className={cn(
          'px-3 py-2 text-right font-mono tabular-nums',
          row.kind === 'part' && row.partHasDeficit && 'font-semibold text-destructive',
          row.kind === 'assembly' && row.assemblyHasShortfall && 'font-semibold text-status-issued',
          !row.partHasDeficit && !row.assemblyHasShortfall && 'text-muted-foreground',
        )}
      >
        {row.kind === 'part' && row.deficit !== null && row.deficit > 0
          ? `−${formatInteger(row.deficit)}`
          : row.kind === 'assembly' && row.mustBuild !== null && row.mustBuild > 0
            ? formatInteger(row.mustBuild)
            : '—'}
      </div>
```

Замінити на:

```tsx
      {/* Missing: project-wide для part, must_build для assembly. */}
      <div
        className={cn(
          'px-3 py-2 text-right font-mono tabular-nums',
          row.kind === 'part' && row.partHasDeficit && 'font-semibold text-destructive',
          row.kind === 'assembly' && row.assemblyHasShortfall && 'font-semibold text-status-issued',
          !row.partHasDeficit && !row.assemblyHasShortfall && 'text-muted-foreground',
        )}
      >
        {row.kind === 'part' && row.missing !== null && row.missing > 0
          ? formatInteger(row.missing)
          : row.kind === 'assembly' && row.mustBuild !== null && row.mustBuild > 0
            ? formatInteger(row.mustBuild)
            : '—'}
      </div>
```

(Зверни увагу: видалили мінус для part-«Бракує» — це позитивне число «скільки бракує», не «-X дельта».)

- [ ] **Step 6.11: Видалити поле `deficit` з TreeRow (якщо лишилось) — заміна на `missing`**

Перевірити що поле `deficit:` в `TreeRow` interface повністю замінене на `missing:`. У ранніх кроках це зробилось, але переконатись що nigdzie не лишилось згадок `row.deficit`.

Run: `grep -n "row\.deficit\b" frontend/src/features/deficits/components/deficits-tree.tsx`
Expected: empty

- [ ] **Step 6.12: Перевірити biome + tsc**

Run:
```bash
docker compose exec -T frontend bun x biome check src/features/deficits/components/deficits-tree.tsx
docker compose exec -T frontend bun x tsc --noEmit 2>&1 | grep deficits-tree | head -5
```
Expected: clean.

- [ ] **Step 6.13: Commit**

```bash
git add frontend/src/features/deficits/components/deficits-tree.tsx
git commit -m "feat(deficits): rework tree columns to Потрібно/Є/Бракує with path/project for parts"
```

---

## Task 7: Frontend — оновити `filter-tree.ts` (project-based фільтрація)

**Files:**
- Modify: `frontend/src/features/deficits/lib/filter-tree.ts`
- Create: `frontend/src/features/deficits/lib/__tests__/filter-tree.test.ts`

- [ ] **Step 7.1: Написати failing-тест Vitest**

Створити файл `frontend/src/features/deficits/lib/__tests__/filter-tree.test.ts`:

```typescript
import { describe, expect, test } from 'vitest'
import type { AssemblyNode } from '@/lib/api/generated/types.ts/assemblyNode'
import type { PartLeaf } from '@/lib/api/generated/types.ts/partLeaf'
import { filterDeficitsTree } from '../filter-tree'

function makePart(
  id: number,
  code: string,
  pathRequired: number,
  projectOnHand: number,
  projectTotal: number,
  materialCode = 'M',
): PartLeaf {
  return {
    kind: 'part',
    id,
    code,
    name: `Part ${code}`,
    material_code: materialCode,
    quantity_per_parent: 1,
    required_from_path: pathRequired,
    project_on_hand: projectOnHand,
    project_total_required: projectTotal,
    project_deficit: Math.max(0, projectTotal - projectOnHand),
  }
}

function makeAssembly(
  id: number,
  code: string,
  required: number,
  onHand: number,
  children: (AssemblyNode | PartLeaf)[] = [],
): AssemblyNode {
  return {
    kind: 'assembly',
    id,
    code,
    name: `A ${code}`,
    required,
    on_hand: onHand,
    must_build: Math.max(0, required - onHand),
    children,
  }
}

describe('filterDeficitsTree', () => {
  test('mode=all keeps everything', () => {
    const tree = [makeAssembly(1, 'B1', 5, 0, [makePart(10, 'P1', 5, 0, 5)])]
    expect(filterDeficitsTree(tree, 'all', new Set())).toHaveLength(1)
  })

  test('mode=with-deficit hides fully-covered branch', () => {
    // Part fully covered (project_deficit = 0), assembly must_build = 0 → hide
    const tree = [makeAssembly(1, 'B1', 5, 5, [makePart(10, 'P1', 5, 5, 5)])]
    expect(filterDeficitsTree(tree, 'with-deficit', new Set())).toHaveLength(0)
  })

  test('mode=with-deficit keeps assembly with shortfall even when no part-deficit children', () => {
    // Assembly must_build > 0 (нема на складі), part covered (project_on_hand >= project_total)
    const tree = [makeAssembly(1, 'B1', 5, 0, [makePart(10, 'P1', 5, 5, 5)])]
    const result = filterDeficitsTree(tree, 'with-deficit', new Set())
    expect(result).toHaveLength(1)
  })

  test('material filter keeps only branches with matching materials', () => {
    const tree = [
      makeAssembly(1, 'B1', 5, 0, [makePart(10, 'P-A', 5, 0, 5, 'MAT-A')]),
      makeAssembly(2, 'B2', 5, 0, [makePart(11, 'P-B', 5, 0, 5, 'MAT-B')]),
    ]
    const result = filterDeficitsTree(tree, 'all', new Set(['MAT-A']))
    expect(result).toHaveLength(1)
    expect(result[0]?.code).toBe('B1')
  })

  test('project_deficit drives filter, not path-deficit (новий контракт)', () => {
    // Part path=5 але project_deficit=0 (вистачає в проекті) → НЕ показувати
    const tree = [makeAssembly(1, 'B1', 5, 0, [makePart(10, 'P1', 5, 999, 5)])]
    const result = filterDeficitsTree(tree, 'with-deficit', new Set())
    // Assembly сам має must_build=5 → лишається, але без part-leaf-у з нульовим дефіцитом
    expect(result).toHaveLength(1)
    expect(result[0]?.children).toHaveLength(0)
  })
})
```

- [ ] **Step 7.2: Запустити тест — має фейлити на останньому case**

Run: `docker compose exec -T frontend bun x vitest run src/features/deficits/lib/__tests__/filter-tree.test.ts`
Expected: 4 з 5 pass, останній case ("project_deficit drives filter") — FAIL, бо поточна реалізація використовує `pathDeficitOf(leaf) > 0`.

- [ ] **Step 7.3: Замінити логіку filter-tree.ts**

Read `frontend/src/features/deficits/lib/filter-tree.ts` і замінити функцію `partMatches`:

```typescript
function partMatches(
  leaf: PartLeaf,
  mode: DeficitsFilterMode,
  materials: ReadonlySet<string>,
): boolean {
  if (materials.size > 0 && !materials.has(leaf.material_code)) return false
  if (mode === 'all') return true
  // «З дефіцитом» = project-wide deficit > 0. Path-deficit зник з UI,
  // тож фільтр узгоджуємо з тим, що показує колонка «Бракує».
  return leaf.project_deficit > 0
}
```

Та видалити функцію `pathDeficitOf` (вона більше не потрібна).

- [ ] **Step 7.4: Запустити тест — мають passes**

Run: `docker compose exec -T frontend bun x vitest run src/features/deficits/lib/__tests__/filter-tree.test.ts`
Expected: всі passed.

- [ ] **Step 7.5: biome + tsc**

Run:
```bash
docker compose exec -T frontend bun x biome check src/features/deficits/lib
docker compose exec -T frontend bun x tsc --noEmit 2>&1 | grep filter-tree
```
Expected: clean.

- [ ] **Step 7.6: Commit**

```bash
git add frontend/src/features/deficits/lib/filter-tree.ts frontend/src/features/deficits/lib/__tests__/filter-tree.test.ts
git commit -m "refactor(deficits): filter by project_deficit (not path), add unit tests"
```

---

## Task 8: Frontend — оновити WO mocks

**Files:**
- Modify: `frontend/src/features/work-orders/components/__tests__/cutter-wo-detail.browser.test.tsx`
- Modify: `frontend/src/features/work-orders/components/__tests__/material-auto-fill-dialog.browser.test.tsx`

- [ ] **Step 8.1: Оновити mock у cutter-wo-detail**

Read `frontend/src/features/work-orders/components/__tests__/cutter-wo-detail.browser.test.tsx`, знайти `summary:` блок і замінити:

```typescript
  summary: {
    distinct_parts_required: 1,
    parts_with_deficit: 1,
    total_part_required_units: 4,
    total_part_deficit_units: 2,
    total_part_deficit_weight_kg: '0',
    distinct_assemblies_required: 0,
    total_assemblies_required_units: 0,
    assemblies_must_build_total: 0,
    top_level_assemblies_must_build: 0,
  },
```

- [ ] **Step 8.2: Оновити mock у material-auto-fill-dialog**

Знайти `summary:` блок:

```typescript
  summary: {
    distinct_parts_required: 4,
    parts_with_deficit: 3,
    total_part_required_units: 15,
    total_part_deficit_units: 12,
    total_part_deficit_weight_kg: '0',
    distinct_assemblies_required: 0,
    total_assemblies_required_units: 0,
    assemblies_must_build_total: 0,
    top_level_assemblies_must_build: 0,
  },
```

- [ ] **Step 8.3: tsc**

Run: `docker compose exec -T frontend bun x tsc --noEmit 2>&1 | head -20`
Expected: empty (no errors)

- [ ] **Step 8.4: Commit**

```bash
git add frontend/src/features/work-orders/components/__tests__/cutter-wo-detail.browser.test.tsx frontend/src/features/work-orders/components/__tests__/material-auto-fill-dialog.browser.test.tsx
git commit -m "test(wo): update Summary mocks for new deficits fields"
```

---

## Task 9: Final verification

**Files:** none (verification only)

- [ ] **Step 9.1: Backend full test sweep**

Run: `docker compose exec -T backend uv run pytest apps/deficits apps/workorders apps/bom apps/inventory -q`
Expected: усі passed

- [ ] **Step 9.2: Backend lint + types**

Run:
```bash
docker compose exec -T backend uv run ruff check apps/deficits
docker compose exec -T backend uv run mypy apps/deficits
```
Expected: All checks passed / Success: no issues found

- [ ] **Step 9.3: Frontend tsc**

Run: `docker compose exec -T frontend bun x tsc --noEmit 2>&1 | tail -5`
Expected: empty

- [ ] **Step 9.4: Frontend biome**

Run: `docker compose exec -T frontend bun x biome check src 2>&1 | tail -5`
Expected: `Checked N files in Xms. No fixes applied.`

- [ ] **Step 9.5: Frontend vitest для deficits**

Run: `docker compose exec -T frontend bun x vitest run src/features/deficits 2>&1 | tail -20`
Expected: всі pass

- [ ] **Step 9.6: Візуально відкрити сторінку**

Запустити (якщо ще не запущено): `./scripts/dev-up.sh -d`, відкрити `http://localhost:5173/projects/1/deficits` у Chrome через MCP, зробити screenshot для верифікації візуалу.

Очікувано:
- 3 картки нагорі: «Готовність 0%», «Деталей виготовлено 0 з 10 347 (~24 т бракує)», «Вузлів зібрано 0 з 1146».
- Дерево: колонки «Структура / Потрібно / Є / Бракує».
- Б1-1 рядок: «Б1-1 · 0/42 (0%)» з амбер-progress лейблом.
- Деталь 83 під Б1-1: у «Потрібно» рендерить «42 / 44» (якщо у Б1-2 теж використовується).
- У «Бракує» — позитивне число, без мінуса.

(Якщо `seed_kozivka` не дає Деталь 83 у двох вузлах одночасно — формат `path / project` не буде в скріні; це нормально, перевіряється лише на BOM-структурах з дублями.)

---

## Self-Review Notes

**Spec coverage:**
- ✅ 3 картки: Task 5 (Готовність + Деталі + Вузли з progress і weight subline)
- ✅ Колонки «Потрібно / Є / Бракує»: Task 4 (rename i18n) + Task 6 (rendering)
- ✅ path/project для деталей: Task 6 (showProjectRequired logic у walkAssembly + Required cell у DeficitsRow)
- ✅ Прогрес-лейбл у вузла «Б1-1 · 0/42 (0%)»: Task 6 (progressLabel + Structure cell render)
- ✅ Backend: вага дефіциту: Task 2
- ✅ Backend: total_assemblies_required_units: Task 1
- ✅ Прибрати «Бракує / Виготовити» → «Бракує»: Task 4
- ✅ Фільтри лишити: збережено в Task 7 (тільки змінено predicate)
- ✅ Зберегти кнопки розгорнути/згорнути все: не торкаємось, лишаються

**Placeholder scan:** Жодних TBD / TODO / "add appropriate validation" — кожен крок має конкретний код / команду / очікуваний вивід.

**Type consistency:**
- `TreeRow.missing` (нове ім'я) узгоджене скрізь — Step 6.2 (interface), 6.5/6.6/6.7 (push), 6.10 (render).
- `messages.deficits.columns.missing` узгоджене з Step 4.3 (i18n) і Step 6.4 (header).
- `summary.total_part_deficit_weight_kg` як string у frontend (Decimal serialization) — Step 5.2 використовує `parseFloat()`.
- WO моки в Task 8 містять **усі** нові поля Summary, які з'явилися в Task 1 і Task 2.
