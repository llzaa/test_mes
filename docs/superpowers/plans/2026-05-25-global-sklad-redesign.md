# Global Sklad Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Перенести сторінку «Склад» з project-scoped (`/projects/$id/inventory`) у глобальну (`/stock`) з K1-агрегованою таблицею (всі parts+assemblies+materials+remnants в одному списку, групування за `(code, warehouse)`) і фільтрами warehouse strip-bar + type + search.

**Architecture:** Backend — новий aggregating endpoint `GET /api/stock` (UNION ALL над `MaterialStockLot` + `MaterialStockItem(AVAILABLE)` + `StockItem(AVAILABLE)`), окремий `GET /api/stock/origins` для drill-down. Frontend — нова feature `features/stock/`, нова route `/stock`, видалення `features/inventory/` після cutover.

**Tech Stack:** Django Ninja, Pydantic, `simple_history`, PostgreSQL. Frontend: TanStack Router (file-based), TanStack Query Suspense, shadcn/ui, Tailwind v4. Vitest browser-mode + Playwright e2e.

---

## File Structure

### Backend

**Create:**
- `backend/apps/inventory/services/stock_query.py` — union query (parts/assemblies/materials/remnants) з фільтрами, групуванням за `(code, warehouse)`
- `backend/apps/inventory/services/stock_origins.py` — breakdown по `source_work_order` / `receipt_line` для одного `(code, warehouse)` ключа
- `backend/apps/inventory/tests/test_stock_query.py`
- `backend/apps/inventory/tests/test_stock_origins.py`
- `backend/apps/inventory/tests/test_stock_api.py`

**Modify:**
- `backend/apps/inventory/schemas.py` — додати `StockListItem`, `StockListResponse`, `WarehouseTotal`, `StockOriginsResponse`
- `backend/apps/inventory/api.py` — додати endpoints `GET /stock`, `GET /stock/origins`

### Frontend

**Create:**
- `frontend/src/features/stock/types.ts` — TS-типи (StockItem, WarehouseTotal, StockOrigin)
- `frontend/src/features/stock/queries/stock-list-query.ts`
- `frontend/src/features/stock/queries/stock-origins-query.ts`
- `frontend/src/features/stock/components/stock-table.tsx`
- `frontend/src/features/stock/components/warehouse-strip.tsx`
- `frontend/src/features/stock/components/type-filter.tsx`
- `frontend/src/features/stock/components/stock-search.tsx`
- `frontend/src/features/stock/components/stock-row-expand.tsx`
- `frontend/src/features/stock/components/__tests__/stock-table.browser.test.tsx`
- `frontend/src/features/stock/components/__tests__/warehouse-strip.browser.test.tsx`
- `frontend/src/features/stock/pages/stock-page.tsx`
- `frontend/src/routes/stock.tsx` — TanStack route (flat, top-level)

**Modify:**
- `frontend/src/components/layout/sidebar.tsx` — прибрати `Склад` з projectNav (з `lotsListQuery` badge), додати у `globalNav` після Номенклатури/Довідників
- `frontend/src/lib/i18n/messages.ts` — додати `stock.*` messages (column headers, filter labels, empty states)
- `frontend/tests/e2e/` — додати/оновити e2e для `/stock`

**Delete (Phase 7, cutover):**
- `frontend/src/features/inventory/` (вся папка)
- `frontend/src/routes/projects/$projectId/_layout/inventory.tsx`
- Будь-які пов'язані project-scoped `lotsListQuery` сайдбар-хуки

---

## Phase 1: Backend — aggregating endpoint

### Task 1.1: Pydantic schemas

**Files:**
- Modify: `backend/apps/inventory/schemas.py` (додати в кінець файлу)

- [ ] **Step 1: Додати schemas**

```python
# наприкінці backend/apps/inventory/schemas.py

class StockItemType(str, Enum):
    MATERIAL = "material"
    REMNANT = "remnant"
    PART = "part"
    ASSEMBLY = "assembly"


class StockListItem(Schema):
    """K1-агрегований рядок: одна група = (code, warehouse_id, item_type, AVAILABLE)."""
    key: str  # синтетичний "<type>:<code>:<warehouse_id>:<size_mm or 0>"
    item_type: StockItemType
    code: str
    name: str
    size_mm: int | None  # лише для material/remnant
    warehouse_id: int | None  # None лише якщо legacy historical
    warehouse_code: str | None
    warehouse_name: str | None
    quantity: int


class WarehouseTotal(Schema):
    """Для strip-bar chips."""
    warehouse_id: int | None  # None = global pseudo-warehouse OR ALL
    warehouse_code: str
    warehouse_name: str
    quantity: int


class StockListResponse(Schema):
    total: int
    items: list[StockListItem]
    warehouse_totals: list[WarehouseTotal]  # включає псевдо-рядок "ALL" з warehouse_id=None, code="ALL"


class StockOriginEntry(Schema):
    """Один рядок у breakdown-блоці (для expand-row)."""
    origin: str  # "work_order" | "receipt" | "adjustment"
    label: str  # людський підпис: "Наряд KOZV-C-001" / "Прихідний ордер #42"
    ref_kind: str | None  # "work_order" | "stock_receipt" | None для adjustment
    ref_id: int | None
    quantity: int
    latest_at: datetime


class StockOriginsResponse(Schema):
    key: str  # ехо ключа з запиту, для зв'язку
    origins: list[StockOriginEntry]
```

- [ ] **Step 2: Перевірити імпорти**

```bash
docker compose exec backend uv run python -c "from apps.inventory import schemas; print(schemas.StockListItem)"
```
Expected: `<class 'apps.inventory.schemas.StockListItem'>`

- [ ] **Step 3: Commit**

```bash
git add backend/apps/inventory/schemas.py
git commit -m "feat(inventory): add stock list/origins Pydantic schemas"
```

---

### Task 1.2: stock_query service — TDD red

**Files:**
- Create: `backend/apps/inventory/tests/test_stock_query.py`
- Create: `backend/apps/inventory/services/stock_query.py` (заглушка)

- [ ] **Step 1: Написати failing test (емпті state)**

```python
# backend/apps/inventory/tests/test_stock_query.py
import pytest
from apps.inventory.services.stock_query import query_stock_grouped


@pytest.mark.django_db
def test_query_stock_empty_db_returns_empty():
    result = query_stock_grouped(
        warehouse_ids=None,
        item_types=None,
        search=None,
        limit=50,
        offset=0,
    )
    assert result["total"] == 0
    assert result["items"] == []
```

- [ ] **Step 2: Створити заглушку**

```python
# backend/apps/inventory/services/stock_query.py
from __future__ import annotations


def query_stock_grouped(
    *,
    warehouse_ids: list[int] | None,
    item_types: list[str] | None,
    search: str | None,
    limit: int,
    offset: int,
) -> dict:
    raise NotImplementedError
```

- [ ] **Step 3: Run test, verify it fails**

```bash
docker compose exec backend uv run pytest apps/inventory/tests/test_stock_query.py::test_query_stock_empty_db_returns_empty -v
```
Expected: FAIL з NotImplementedError

- [ ] **Step 4: Commit failing test**

```bash
git add backend/apps/inventory/tests/test_stock_query.py backend/apps/inventory/services/stock_query.py
git commit -m "test(inventory): add failing test for stock_query empty state"
```

---

### Task 1.3: stock_query — minimal pass (empty case)

**Files:**
- Modify: `backend/apps/inventory/services/stock_query.py`

- [ ] **Step 1: Імплементувати empty-case**

```python
# backend/apps/inventory/services/stock_query.py
from __future__ import annotations

from django.db.models import QuerySet


def query_stock_grouped(
    *,
    warehouse_ids: list[int] | None,
    item_types: list[str] | None,
    search: str | None,
    limit: int,
    offset: int,
) -> dict:
    """K1-агрегований stock listing.

    Повертає dict {"total": int, "items": list[dict]}, де `items` —
    список груп `(item_type, code, warehouse_id, size_mm)` з сумарною
    кількістю AVAILABLE рядків з кожного з трьох джерел:
    `MaterialStockLot`, `MaterialStockItem(status=AVAILABLE)`,
    `StockItem(status=AVAILABLE, is_deleted=False)`.
    """
    rows = _collect_rows(
        warehouse_ids=warehouse_ids,
        item_types=item_types,
        search=search,
    )
    rows_sorted = sorted(rows, key=lambda r: (r["warehouse_code"] or "", r["code"]))
    total = len(rows_sorted)
    return {
        "total": total,
        "items": rows_sorted[offset : offset + limit],
    }


def _collect_rows(*, warehouse_ids, item_types, search) -> list[dict]:
    return []  # тимчасово — буде заповнено у наступних tasks
```

- [ ] **Step 2: Run test, verify pass**

```bash
docker compose exec backend uv run pytest apps/inventory/tests/test_stock_query.py::test_query_stock_empty_db_returns_empty -v
```
Expected: PASS

- [ ] **Step 3: Commit**

```bash
git add backend/apps/inventory/services/stock_query.py
git commit -m "feat(inventory): scaffold query_stock_grouped (empty case)"
```

---

### Task 1.4: stock_query — StockItem (parts) aggregation

**Files:**
- Modify: `backend/apps/inventory/tests/test_stock_query.py`
- Modify: `backend/apps/inventory/services/stock_query.py`

- [ ] **Step 1: Failing test — два однакові StockItem-parts групуються**

```python
# backend/apps/inventory/tests/test_stock_query.py (додати в кінець)
from apps.inventory.tests.factories import StockItemFactory


@pytest.mark.django_db
def test_two_identical_stock_items_group_into_one_row():
    si1 = StockItemFactory(item_kind="part", status="available")
    si2 = StockItemFactory(
        item_kind="part",
        part=si1.part,
        warehouse=si1.warehouse,
        project=si1.project,
        status="available",
    )

    result = query_stock_grouped(
        warehouse_ids=None, item_types=None, search=None, limit=50, offset=0
    )

    assert result["total"] == 1
    row = result["items"][0]
    assert row["item_type"] == "part"
    assert row["code"] == si1.part.code
    assert row["warehouse_id"] == si1.warehouse.id
    assert row["quantity"] == 2
```

- [ ] **Step 2: Run, verify FAIL**

```bash
docker compose exec backend uv run pytest apps/inventory/tests/test_stock_query.py::test_two_identical_stock_items_group_into_one_row -v
```
Expected: FAIL (total=0, бо `_collect_rows` ще порожній)

- [ ] **Step 3: Імплементувати StockItem-частину**

```python
# backend/apps/inventory/services/stock_query.py
from collections import defaultdict
from django.db.models import Count, Q
from apps.inventory.models import StockItem


def _collect_rows(*, warehouse_ids, item_types, search) -> list[dict]:
    rows: list[dict] = []
    rows.extend(_stock_item_rows(warehouse_ids=warehouse_ids, item_types=item_types, search=search))
    return rows


def _stock_item_rows(*, warehouse_ids, item_types, search) -> list[dict]:
    if item_types is not None and not ({"part", "assembly"} & set(item_types)):
        return []
    qs = (
        StockItem.objects.filter(status="available", is_deleted=False)
        .select_related("part", "assembly", "warehouse")
    )
    if warehouse_ids is not None:
        qs = qs.filter(warehouse_id__in=warehouse_ids)
    if item_types is not None:
        qs = qs.filter(item_kind__in=[t for t in item_types if t in ("part", "assembly")])
    if search:
        qs = qs.filter(
            Q(part__code__icontains=search)
            | Q(part__name__icontains=search)
            | Q(assembly__code__icontains=search)
            | Q(assembly__name__icontains=search)
        )

    buckets: dict[tuple, dict] = defaultdict(
        lambda: {"quantity": 0}
    )
    for si in qs:
        catalog = si.part if si.item_kind == "part" else si.assembly
        if catalog is None:
            continue
        wh = si.warehouse
        key = (si.item_kind, catalog.code, si.warehouse_id, None)
        bucket = buckets[key]
        if bucket["quantity"] == 0:
            bucket.update(
                {
                    "key": f"{si.item_kind}:{catalog.code}:{si.warehouse_id or 0}:0",
                    "item_type": si.item_kind,
                    "code": catalog.code,
                    "name": catalog.name,
                    "size_mm": None,
                    "warehouse_id": si.warehouse_id,
                    "warehouse_code": wh.code if wh else None,
                    "warehouse_name": wh.name if wh else None,
                }
            )
        bucket["quantity"] += 1

    return list(buckets.values())
```

- [ ] **Step 4: Run, verify PASS**

```bash
docker compose exec backend uv run pytest apps/inventory/tests/test_stock_query.py -v
```
Expected: 2 PASS

- [ ] **Step 5: Commit**

```bash
git add backend/apps/inventory/tests/test_stock_query.py backend/apps/inventory/services/stock_query.py
git commit -m "feat(inventory): aggregate StockItem(parts/assemblies) in stock_query"
```

---

### Task 1.5: stock_query — different warehouses ≠ group

**Files:**
- Modify: `backend/apps/inventory/tests/test_stock_query.py`

- [ ] **Step 1: Failing test**

```python
@pytest.mark.django_db
def test_same_part_in_different_warehouses_are_separate_rows():
    from apps.warehouse.tests.factories import WarehouseFactory
    wh1 = WarehouseFactory()
    wh2 = WarehouseFactory(project=wh1.project)
    si1 = StockItemFactory(item_kind="part", warehouse=wh1, status="available")
    StockItemFactory(
        item_kind="part",
        part=si1.part,
        project=si1.project,
        warehouse=wh2,
        status="available",
    )

    result = query_stock_grouped(
        warehouse_ids=None, item_types=None, search=None, limit=50, offset=0
    )

    assert result["total"] == 2
    keys = sorted(r["warehouse_id"] for r in result["items"])
    assert keys == sorted([wh1.id, wh2.id])
```

- [ ] **Step 2: Run, verify it PASSES** (логіка key-tuple вже включає warehouse_id)

```bash
docker compose exec backend uv run pytest apps/inventory/tests/test_stock_query.py::test_same_part_in_different_warehouses_are_separate_rows -v
```
Expected: PASS (просто закріпили інваріант)

- [ ] **Step 3: Commit (regression test)**

```bash
git add backend/apps/inventory/tests/test_stock_query.py
git commit -m "test(inventory): regression — same part in different warehouses ≠ group"
```

---

### Task 1.6: stock_query — CONSUMED/deleted excluded

**Files:**
- Modify: `backend/apps/inventory/tests/test_stock_query.py`

- [ ] **Step 1: Failing test**

```python
@pytest.mark.django_db
def test_consumed_and_deleted_stock_items_excluded():
    StockItemFactory(item_kind="part", status="consumed")
    StockItemFactory(item_kind="part", is_deleted=True, status="available")
    si = StockItemFactory(item_kind="part", status="available")

    result = query_stock_grouped(
        warehouse_ids=None, item_types=None, search=None, limit=50, offset=0
    )

    assert result["total"] == 1
    assert result["items"][0]["warehouse_id"] == si.warehouse_id
```

- [ ] **Step 2: Run, verify PASS** (фільтр `status="available", is_deleted=False` уже стоїть)

```bash
docker compose exec backend uv run pytest apps/inventory/tests/test_stock_query.py::test_consumed_and_deleted_stock_items_excluded -v
```
Expected: PASS

- [ ] **Step 3: Commit**

```bash
git add backend/apps/inventory/tests/test_stock_query.py
git commit -m "test(inventory): regression — consumed/deleted excluded from stock listing"
```

---

### Task 1.7: stock_query — MaterialStockLot aggregation

**Files:**
- Modify: `backend/apps/inventory/tests/test_stock_query.py`
- Modify: `backend/apps/inventory/services/stock_query.py`

- [ ] **Step 1: Failing test**

```python
@pytest.mark.django_db
def test_material_stock_lot_aggregated_by_length_and_warehouse():
    from apps.inventory.tests.factories import MaterialStockLotFactory
    lot = MaterialStockLotFactory(quantity=12, length_mm=6000)

    result = query_stock_grouped(
        warehouse_ids=None, item_types=None, search=None, limit=50, offset=0
    )

    assert result["total"] == 1
    row = result["items"][0]
    assert row["item_type"] == "material"
    assert row["code"] == lot.material.code
    assert row["size_mm"] == 6000
    assert row["quantity"] == 12
    assert row["warehouse_id"] == lot.warehouse_id
```

- [ ] **Step 2: Run, verify FAIL** (matetial source ще не додано)

```bash
docker compose exec backend uv run pytest apps/inventory/tests/test_stock_query.py::test_material_stock_lot_aggregated_by_length_and_warehouse -v
```
Expected: FAIL (total=0)

- [ ] **Step 3: Додати material lots до `_collect_rows`**

```python
# backend/apps/inventory/services/stock_query.py
from apps.inventory.models import MaterialStockLot


def _collect_rows(*, warehouse_ids, item_types, search) -> list[dict]:
    rows: list[dict] = []
    rows.extend(_stock_item_rows(warehouse_ids=warehouse_ids, item_types=item_types, search=search))
    rows.extend(_material_lot_rows(warehouse_ids=warehouse_ids, item_types=item_types, search=search))
    return rows


def _material_lot_rows(*, warehouse_ids, item_types, search) -> list[dict]:
    if item_types is not None and "material" not in item_types:
        return []
    qs = (
        MaterialStockLot.objects.filter(quantity__gt=0)
        .select_related("material", "warehouse")
    )
    if warehouse_ids is not None:
        qs = qs.filter(warehouse_id__in=warehouse_ids)
    if search:
        qs = qs.filter(
            Q(material__code__icontains=search) | Q(material__name__icontains=search)
        )

    buckets: dict[tuple, dict] = defaultdict(lambda: {"quantity": 0})
    for lot in qs:
        wh = lot.warehouse
        key = ("material", lot.material.code, lot.warehouse_id, lot.length_mm)
        bucket = buckets[key]
        if bucket["quantity"] == 0:
            bucket.update(
                {
                    "key": f"material:{lot.material.code}:{lot.warehouse_id or 0}:{lot.length_mm}",
                    "item_type": "material",
                    "code": lot.material.code,
                    "name": lot.material.name,
                    "size_mm": lot.length_mm,
                    "warehouse_id": lot.warehouse_id,
                    "warehouse_code": wh.code if wh else None,
                    "warehouse_name": wh.name if wh else None,
                }
            )
        bucket["quantity"] += lot.quantity

    return list(buckets.values())
```

- [ ] **Step 4: Run, verify PASS**

```bash
docker compose exec backend uv run pytest apps/inventory/tests/test_stock_query.py -v
```
Expected: 4 PASS

- [ ] **Step 5: Commit**

```bash
git add backend/apps/inventory/tests/test_stock_query.py backend/apps/inventory/services/stock_query.py
git commit -m "feat(inventory): aggregate MaterialStockLot in stock_query"
```

---

### Task 1.8: stock_query — MaterialStockItem (remnants)

**Files:**
- Modify: `backend/apps/inventory/tests/test_stock_query.py`
- Modify: `backend/apps/inventory/services/stock_query.py`

- [ ] **Step 1: Failing test**

```python
@pytest.mark.django_db
def test_material_stock_item_remnant_listed_as_remnant_type():
    from apps.inventory.tests.factories import MaterialStockItemFactory
    msi = MaterialStockItemFactory(length_mm=1250, status="available")

    result = query_stock_grouped(
        warehouse_ids=None, item_types=None, search=None, limit=50, offset=0
    )

    assert result["total"] == 1
    row = result["items"][0]
    assert row["item_type"] == "remnant"
    assert row["size_mm"] == 1250
    assert row["quantity"] == 1
```

- [ ] **Step 2: Run, verify FAIL**

```bash
docker compose exec backend uv run pytest apps/inventory/tests/test_stock_query.py::test_material_stock_item_remnant_listed_as_remnant_type -v
```
Expected: FAIL

- [ ] **Step 3: Імплементувати MSI частину**

```python
# backend/apps/inventory/services/stock_query.py
from apps.inventory.models import MaterialStockItem


def _collect_rows(*, warehouse_ids, item_types, search) -> list[dict]:
    rows: list[dict] = []
    rows.extend(_stock_item_rows(warehouse_ids=warehouse_ids, item_types=item_types, search=search))
    rows.extend(_material_lot_rows(warehouse_ids=warehouse_ids, item_types=item_types, search=search))
    rows.extend(_remnant_rows(warehouse_ids=warehouse_ids, item_types=item_types, search=search))
    return rows


def _remnant_rows(*, warehouse_ids, item_types, search) -> list[dict]:
    if item_types is not None and "remnant" not in item_types:
        return []
    qs = (
        MaterialStockItem.objects.filter(status="available")
        .select_related("material", "warehouse")
    )
    if warehouse_ids is not None:
        qs = qs.filter(warehouse_id__in=warehouse_ids)
    if search:
        qs = qs.filter(
            Q(material__code__icontains=search) | Q(material__name__icontains=search)
        )

    buckets: dict[tuple, dict] = defaultdict(lambda: {"quantity": 0})
    for msi in qs:
        wh = msi.warehouse
        key = ("remnant", msi.material.code, msi.warehouse_id, msi.length_mm)
        bucket = buckets[key]
        if bucket["quantity"] == 0:
            bucket.update(
                {
                    "key": f"remnant:{msi.material.code}:{msi.warehouse_id or 0}:{msi.length_mm}",
                    "item_type": "remnant",
                    "code": msi.material.code,
                    "name": msi.material.name,
                    "size_mm": msi.length_mm,
                    "warehouse_id": msi.warehouse_id,
                    "warehouse_code": wh.code if wh else None,
                    "warehouse_name": wh.name if wh else None,
                }
            )
        bucket["quantity"] += 1

    return list(buckets.values())
```

- [ ] **Step 4: Run, verify PASS**

```bash
docker compose exec backend uv run pytest apps/inventory/tests/test_stock_query.py -v
```
Expected: 5 PASS

- [ ] **Step 5: Commit**

```bash
git add backend/apps/inventory/tests/test_stock_query.py backend/apps/inventory/services/stock_query.py
git commit -m "feat(inventory): aggregate MaterialStockItem (remnants) in stock_query"
```

---

### Task 1.9: stock_query — warehouse_totals

**Files:**
- Modify: `backend/apps/inventory/tests/test_stock_query.py`
- Modify: `backend/apps/inventory/services/stock_query.py`

- [ ] **Step 1: Failing test**

```python
@pytest.mark.django_db
def test_warehouse_totals_includes_all_pseudo_row():
    from apps.warehouse.tests.factories import WarehouseFactory
    wh1 = WarehouseFactory()
    StockItemFactory(item_kind="part", warehouse=wh1, status="available")
    StockItemFactory(item_kind="part", warehouse=wh1, project=wh1.project, status="available")

    from apps.inventory.services.stock_query import warehouse_totals
    totals = warehouse_totals(item_types=None, search=None)

    assert any(t["warehouse_code"] == "ALL" and t["quantity"] == 2 for t in totals)
    assert any(t["warehouse_id"] == wh1.id and t["quantity"] == 2 for t in totals)
```

- [ ] **Step 2: Run, verify FAIL**

```bash
docker compose exec backend uv run pytest apps/inventory/tests/test_stock_query.py::test_warehouse_totals_includes_all_pseudo_row -v
```
Expected: FAIL (ImportError)

- [ ] **Step 3: Імплементувати `warehouse_totals`**

```python
# backend/apps/inventory/services/stock_query.py (додати функцію)

def warehouse_totals(*, item_types: list[str] | None, search: str | None) -> list[dict]:
    """Сумарна кількість груп per warehouse (для strip-bar chips).

    Кількість тут — `sum(quantity)` по групах того warehouse-у.
    Включає псевдо-рядок `{"warehouse_code": "ALL", warehouse_id: None}` як перший.
    """
    rows = _collect_rows(warehouse_ids=None, item_types=item_types, search=search)
    per_wh: dict[int | None, dict] = {}
    total_all = 0
    for row in rows:
        wh_id = row["warehouse_id"]
        bucket = per_wh.setdefault(
            wh_id,
            {
                "warehouse_id": wh_id,
                "warehouse_code": row["warehouse_code"] or "—",
                "warehouse_name": row["warehouse_name"] or "—",
                "quantity": 0,
            },
        )
        bucket["quantity"] += row["quantity"]
        total_all += row["quantity"]

    totals = [
        {"warehouse_id": None, "warehouse_code": "ALL", "warehouse_name": "Усі", "quantity": total_all}
    ]
    totals.extend(sorted(per_wh.values(), key=lambda t: t["warehouse_code"]))
    return totals
```

- [ ] **Step 4: Run, verify PASS**

```bash
docker compose exec backend uv run pytest apps/inventory/tests/test_stock_query.py -v
```
Expected: 6 PASS

- [ ] **Step 5: Commit**

```bash
git add backend/apps/inventory/tests/test_stock_query.py backend/apps/inventory/services/stock_query.py
git commit -m "feat(inventory): warehouse_totals helper for strip-bar chips"
```

---

### Task 1.10: API endpoint `GET /api/stock`

**Files:**
- Create: `backend/apps/inventory/tests/test_stock_api.py`
- Modify: `backend/apps/inventory/api.py`

- [ ] **Step 1: Failing API test**

```python
# backend/apps/inventory/tests/test_stock_api.py
import pytest
from apps.inventory.tests.factories import StockItemFactory


@pytest.mark.django_db
def test_get_stock_returns_aggregated_items_and_totals(admin_client):
    si = StockItemFactory(item_kind="part", status="available")
    StockItemFactory(
        item_kind="part", part=si.part, warehouse=si.warehouse,
        project=si.project, status="available",
    )

    response = admin_client.get("/api/stock")

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["quantity"] == 2
    assert body["items"][0]["code"] == si.part.code
    assert any(t["warehouse_code"] == "ALL" for t in body["warehouse_totals"])
```

- [ ] **Step 2: Run, verify FAIL (404)**

```bash
docker compose exec backend uv run pytest apps/inventory/tests/test_stock_api.py::test_get_stock_returns_aggregated_items_and_totals -v
```
Expected: FAIL

- [ ] **Step 3: Додати endpoint у `api.py`**

```python
# backend/apps/inventory/api.py — додати імпорти у вершині
from apps.inventory.services.stock_query import query_stock_grouped, warehouse_totals
from apps.inventory.schemas import StockListResponse, StockListItem, WarehouseTotal


# додати endpoint
@router.get("/stock", response=StockListResponse, tags=["stock"])
def list_stock(
    request,
    warehouse_id: list[int] | None = None,
    item_type: list[str] | None = None,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
):
    """Глобальний K1-агрегований stock listing.

    Групує за `(code, warehouse_id, size_mm)`. Фільтри:
    - `warehouse_id` (multi): обмежити лише цими складами;
    - `item_type` (multi): material / remnant / part / assembly;
    - `search`: підрядок у code/name (case-insensitive).
    """
    data = query_stock_grouped(
        warehouse_ids=warehouse_id,
        item_types=item_type,
        search=search,
        limit=limit,
        offset=offset,
    )
    totals = warehouse_totals(item_types=item_type, search=search)
    return {
        "total": data["total"],
        "items": data["items"],
        "warehouse_totals": totals,
    }
```

- [ ] **Step 4: Run, verify PASS**

```bash
docker compose exec backend uv run pytest apps/inventory/tests/test_stock_api.py -v
```
Expected: PASS

- [ ] **Step 5: Verify schema in OpenAPI**

```bash
curl -s http://localhost:8000/api/openapi.json | grep -o "/stock" | head
```
Expected: рядок `/stock` присутній

- [ ] **Step 6: Commit**

```bash
git add backend/apps/inventory/tests/test_stock_api.py backend/apps/inventory/api.py
git commit -m "feat(inventory): GET /api/stock aggregating endpoint"
```

---

### Task 1.11: API — filter params end-to-end

**Files:**
- Modify: `backend/apps/inventory/tests/test_stock_api.py`

- [ ] **Step 1: Failing test — filter warehouse_id**

```python
@pytest.mark.django_db
def test_filter_by_warehouse_id_returns_only_that_warehouse(admin_client):
    from apps.warehouse.tests.factories import WarehouseFactory
    wh1 = WarehouseFactory()
    wh2 = WarehouseFactory(project=wh1.project)
    StockItemFactory(item_kind="part", warehouse=wh1, status="available")
    StockItemFactory(item_kind="part", warehouse=wh2, project=wh1.project, status="available")

    response = admin_client.get(f"/api/stock?warehouse_id={wh1.id}")
    body = response.json()

    assert body["total"] == 1
    assert body["items"][0]["warehouse_id"] == wh1.id


@pytest.mark.django_db
def test_search_matches_code_and_name(admin_client):
    si = StockItemFactory(item_kind="part", status="available")
    StockItemFactory(item_kind="part", status="available")

    response = admin_client.get(f"/api/stock?search={si.part.code}")
    body = response.json()

    assert body["total"] == 1
```

- [ ] **Step 2: Run, verify PASS** (фільтри вже існують у service)

```bash
docker compose exec backend uv run pytest apps/inventory/tests/test_stock_api.py -v
```
Expected: 3 PASS

- [ ] **Step 3: Commit**

```bash
git add backend/apps/inventory/tests/test_stock_api.py
git commit -m "test(inventory): GET /api/stock filter params regression"
```

---

## Phase 2: Backend — origins endpoint

### Task 2.1: stock_origins service — parse key + dispatch

**Files:**
- Create: `backend/apps/inventory/tests/test_stock_origins.py`
- Create: `backend/apps/inventory/services/stock_origins.py`

- [ ] **Step 1: Failing test**

```python
# backend/apps/inventory/tests/test_stock_origins.py
import pytest
from apps.inventory.services.stock_origins import origins_for_key
from apps.inventory.tests.factories import StockItemFactory


@pytest.mark.django_db
def test_origins_for_part_groups_by_source_work_order():
    from apps.workorders.tests.factories import WorkOrderFactory
    wo1 = WorkOrderFactory()
    wo2 = WorkOrderFactory(project=wo1.project)

    si1 = StockItemFactory(
        item_kind="part", origin="work_order",
        project=wo1.project, source_work_order=wo1, status="available",
    )
    StockItemFactory(
        item_kind="part", part=si1.part, warehouse=si1.warehouse,
        project=wo1.project, origin="work_order", source_work_order=wo1, status="available",
    )
    StockItemFactory(
        item_kind="part", part=si1.part, warehouse=si1.warehouse,
        project=wo1.project, origin="work_order", source_work_order=wo2, status="available",
    )

    key = f"part:{si1.part.code}:{si1.warehouse_id}:0"
    result = origins_for_key(key)

    assert len(result["origins"]) == 2
    qty_per_wo = {o["ref_id"]: o["quantity"] for o in result["origins"]}
    assert qty_per_wo == {wo1.id: 2, wo2.id: 1}
```

- [ ] **Step 2: Стаб + run, FAIL**

```python
# backend/apps/inventory/services/stock_origins.py
def origins_for_key(key: str) -> dict:
    raise NotImplementedError
```

```bash
docker compose exec backend uv run pytest apps/inventory/tests/test_stock_origins.py -v
```
Expected: FAIL

- [ ] **Step 3: Імплементувати**

```python
# backend/apps/inventory/services/stock_origins.py
from __future__ import annotations
from collections import defaultdict
from django.db.models import Max
from apps.inventory.models import StockItem, MaterialStockLot, MaterialStockItem


def origins_for_key(key: str) -> dict:
    """Розбити агрегат (`key` з `query_stock_grouped`) по джерелах походження.

    Формат ключа: `<type>:<code>:<warehouse_id>:<size_mm or 0>`. Повертає dict
    {"key": str, "origins": list[{origin, label, ref_kind, ref_id, quantity, latest_at}]}.
    """
    parts = key.split(":")
    if len(parts) != 4:
        raise ValueError(f"Invalid key: {key}")
    item_type, code, wh_id_s, size_s = parts
    wh_id = int(wh_id_s) or None
    size_mm = int(size_s) or None

    if item_type in ("part", "assembly"):
        rows = _origins_for_stock_item(item_type, code, wh_id)
    elif item_type == "material":
        rows = _origins_for_material_lot(code, wh_id, size_mm)
    elif item_type == "remnant":
        rows = _origins_for_remnant(code, wh_id, size_mm)
    else:
        raise ValueError(f"Unknown item_type: {item_type}")

    return {"key": key, "origins": rows}


def _origins_for_stock_item(item_type, code, wh_id):
    qs = StockItem.objects.filter(
        status="available", is_deleted=False, item_kind=item_type, warehouse_id=wh_id,
    )
    if item_type == "part":
        qs = qs.filter(part__code=code).select_related("source_work_order", "receipt_line")
    else:
        qs = qs.filter(assembly__code=code).select_related("source_work_order", "receipt_line")

    buckets: dict[tuple, dict] = defaultdict(lambda: {"quantity": 0, "latest_at": None})
    for si in qs:
        if si.origin == "work_order" and si.source_work_order_id:
            k = ("work_order", si.source_work_order_id)
            label = f"Наряд {si.source_work_order.number}"
            ref_kind, ref_id = "work_order", si.source_work_order_id
        elif si.origin == "receipt" and si.receipt_line_id:
            k = ("receipt", si.receipt_line.receipt_id)
            label = f"Прихідний ордер #{si.receipt_line.receipt_id}"
            ref_kind, ref_id = "stock_receipt", si.receipt_line.receipt_id
        else:
            k = ("adjustment", si.id)  # унікальний per item для adjustment
            label = "Коригування"
            ref_kind, ref_id = None, None

        b = buckets[k]
        if b["quantity"] == 0:
            b.update({"origin": k[0], "label": label, "ref_kind": ref_kind, "ref_id": ref_id})
        b["quantity"] += 1
        if b["latest_at"] is None or si.created_at > b["latest_at"]:
            b["latest_at"] = si.created_at

    return list(buckets.values())


def _origins_for_material_lot(code, wh_id, size_mm):
    qs = MaterialStockLot.objects.filter(
        quantity__gt=0, warehouse_id=wh_id, material__code=code, length_mm=size_mm,
    ).select_related("receipt_line")

    buckets: dict[tuple, dict] = defaultdict(lambda: {"quantity": 0, "latest_at": None})
    for lot in qs:
        if lot.origin == "receipt" and lot.receipt_line_id:
            k = ("receipt", lot.receipt_line.receipt_id)
            label = f"Прихідний ордер #{lot.receipt_line.receipt_id}"
            ref_kind, ref_id = "stock_receipt", lot.receipt_line.receipt_id
        elif lot.origin == "work_order":
            k = ("work_order", lot.id)  # cutter-produced material — рідко
            label = "Виробництво"
            ref_kind, ref_id = None, None
        else:
            k = ("adjustment", lot.id)
            label = "Коригування"
            ref_kind, ref_id = None, None
        b = buckets[k]
        if b["quantity"] == 0:
            b.update({"origin": k[0], "label": label, "ref_kind": ref_kind, "ref_id": ref_id})
        b["quantity"] += lot.quantity
        if b["latest_at"] is None or lot.created_at > b["latest_at"]:
            b["latest_at"] = lot.created_at
    return list(buckets.values())


def _origins_for_remnant(code, wh_id, size_mm):
    qs = MaterialStockItem.objects.filter(
        status="available", warehouse_id=wh_id, material__code=code, length_mm=size_mm,
    ).select_related("source_goods_receipt_line")

    buckets: dict[tuple, dict] = defaultdict(lambda: {"quantity": 0, "latest_at": None})
    for msi in qs:
        gr_line = msi.source_goods_receipt_line
        if gr_line is not None:
            k = ("work_order", gr_line.goods_receipt.work_order_id) if gr_line.goods_receipt.work_order_id else ("receipt", gr_line.goods_receipt_id)
            label = "Виробничий обрізок"
            ref_kind, ref_id = "work_order", gr_line.goods_receipt.work_order_id
        else:
            k = ("adjustment", msi.id)
            label = "Коригування"
            ref_kind, ref_id = None, None
        b = buckets[k]
        if b["quantity"] == 0:
            b.update({"origin": k[0], "label": label, "ref_kind": ref_kind, "ref_id": ref_id})
        b["quantity"] += 1
        if b["latest_at"] is None or msi.created_at > b["latest_at"]:
            b["latest_at"] = msi.created_at
    return list(buckets.values())
```

- [ ] **Step 4: Run, verify PASS**

```bash
docker compose exec backend uv run pytest apps/inventory/tests/test_stock_origins.py -v
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/apps/inventory/tests/test_stock_origins.py backend/apps/inventory/services/stock_origins.py
git commit -m "feat(inventory): origins_for_key service — breakdown per source"
```

---

### Task 2.2: API `GET /api/stock/origins`

**Files:**
- Modify: `backend/apps/inventory/tests/test_stock_api.py`
- Modify: `backend/apps/inventory/api.py`

- [ ] **Step 1: Failing test**

```python
@pytest.mark.django_db
def test_get_stock_origins_returns_breakdown(admin_client):
    from apps.workorders.tests.factories import WorkOrderFactory
    wo = WorkOrderFactory()
    si = StockItemFactory(
        item_kind="part", origin="work_order",
        project=wo.project, source_work_order=wo, status="available",
    )

    key = f"part:{si.part.code}:{si.warehouse_id}:0"
    response = admin_client.get(f"/api/stock/origins?key={key}")

    assert response.status_code == 200
    body = response.json()
    assert body["key"] == key
    assert len(body["origins"]) == 1
    assert body["origins"][0]["ref_id"] == wo.id
```

- [ ] **Step 2: Run, FAIL**

```bash
docker compose exec backend uv run pytest apps/inventory/tests/test_stock_api.py::test_get_stock_origins_returns_breakdown -v
```
Expected: FAIL

- [ ] **Step 3: Endpoint**

```python
# backend/apps/inventory/api.py (додати)
from apps.inventory.services.stock_origins import origins_for_key
from apps.inventory.schemas import StockOriginsResponse


@router.get("/stock/origins", response=StockOriginsResponse, tags=["stock"])
def get_stock_origins(request, key: str):
    """Drill-down breakdown за джерелами для агрегованого ключа.

    Ключ — той самий, що у `StockListItem.key`. Повертає список origin-entries
    (`work_order` / `receipt` / `adjustment`), кожен з сумарною `quantity`.
    """
    try:
        data = origins_for_key(key)
    except ValueError as e:
        from ninja.errors import HttpError
        raise HttpError(400, str(e))
    return data
```

- [ ] **Step 4: Run, PASS**

```bash
docker compose exec backend uv run pytest apps/inventory/tests/test_stock_api.py -v
```
Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add backend/apps/inventory/tests/test_stock_api.py backend/apps/inventory/api.py
git commit -m "feat(inventory): GET /api/stock/origins drill-down endpoint"
```

---

### Task 2.3: Ruff/mypy verification

- [ ] **Step 1: Lint**

```bash
docker compose exec backend uv run ruff check apps/inventory/
docker compose exec backend uv run ruff format --check apps/inventory/
```
Expected: clean

- [ ] **Step 2: Mypy**

```bash
docker compose exec backend uv run mypy apps/inventory/
```
Expected: 0 errors

- [ ] **Step 3: Fix any issues + commit**

```bash
# тільки якщо є зміни
git add -A && git commit -m "chore(inventory): ruff/mypy fixes"
```

---

## Phase 3: Frontend — route + page scaffold

### Task 3.1: TS types

**Files:**
- Create: `frontend/src/features/stock/types.ts`

- [ ] **Step 1: Створити types.ts**

```typescript
// frontend/src/features/stock/types.ts
export type StockItemType = 'material' | 'remnant' | 'part' | 'assembly'

export interface StockListItem {
  key: string
  item_type: StockItemType
  code: string
  name: string
  size_mm: number | null
  warehouse_id: number | null
  warehouse_code: string | null
  warehouse_name: string | null
  quantity: number
}

export interface WarehouseTotal {
  warehouse_id: number | null
  warehouse_code: string
  warehouse_name: string
  quantity: number
}

export interface StockListResponse {
  total: number
  items: StockListItem[]
  warehouse_totals: WarehouseTotal[]
}

export interface StockOriginEntry {
  origin: 'work_order' | 'receipt' | 'adjustment'
  label: string
  ref_kind: 'work_order' | 'stock_receipt' | null
  ref_id: number | null
  quantity: number
  latest_at: string
}

export interface StockOriginsResponse {
  key: string
  origins: StockOriginEntry[]
}
```

- [ ] **Step 2: Commit**

```bash
git add frontend/src/features/stock/types.ts
git commit -m "feat(stock): add TS types for stock listing/origins"
```

---

### Task 3.2: stock-list-query

**Files:**
- Create: `frontend/src/features/stock/queries/stock-list-query.ts`

- [ ] **Step 1: Створити query**

```typescript
// frontend/src/features/stock/queries/stock-list-query.ts
import { apiClient } from '@/lib/api/client'
import { queryOptions } from '@tanstack/react-query'
import type { StockListResponse, StockItemType } from '../types'

interface StockListParams {
  warehouse_ids?: number[]
  item_types?: StockItemType[]
  search?: string
  limit?: number
  offset?: number
}

export function stockListQuery(params: StockListParams = {}) {
  return queryOptions({
    queryKey: ['stock', 'list', params],
    queryFn: async (): Promise<StockListResponse> => {
      const search = new URLSearchParams()
      params.warehouse_ids?.forEach((id) => search.append('warehouse_id', String(id)))
      params.item_types?.forEach((t) => search.append('item_type', t))
      if (params.search) search.set('search', params.search)
      search.set('limit', String(params.limit ?? 50))
      search.set('offset', String(params.offset ?? 0))

      const res = await apiClient.get(`/api/stock?${search.toString()}`)
      return res.data as StockListResponse
    },
  })
}
```

- [ ] **Step 2: Перевірити через існуючу dev-сесію**

```bash
docker compose exec frontend npx tsc --noEmit -p .
```
Expected: 0 errors

- [ ] **Step 3: Commit**

```bash
git add frontend/src/features/stock/queries/stock-list-query.ts
git commit -m "feat(stock): stock-list-query (TanStack Query)"
```

---

### Task 3.3: stock-origins-query

**Files:**
- Create: `frontend/src/features/stock/queries/stock-origins-query.ts`

- [ ] **Step 1: Створити query**

```typescript
// frontend/src/features/stock/queries/stock-origins-query.ts
import { apiClient } from '@/lib/api/client'
import { queryOptions } from '@tanstack/react-query'
import type { StockOriginsResponse } from '../types'

export function stockOriginsQuery(key: string) {
  return queryOptions({
    queryKey: ['stock', 'origins', key],
    queryFn: async (): Promise<StockOriginsResponse> => {
      const res = await apiClient.get(`/api/stock/origins?key=${encodeURIComponent(key)}`)
      return res.data as StockOriginsResponse
    },
    enabled: !!key,
  })
}
```

- [ ] **Step 2: Commit**

```bash
git add frontend/src/features/stock/queries/stock-origins-query.ts
git commit -m "feat(stock): stock-origins-query"
```

---

### Task 3.4: TanStack route + page shell

**Files:**
- Create: `frontend/src/routes/stock.tsx`
- Create: `frontend/src/features/stock/pages/stock-page.tsx`

- [ ] **Step 1: Створити route**

```typescript
// frontend/src/routes/stock.tsx
import { StockPage } from '@/features/stock/pages/stock-page'
import { createFileRoute } from '@tanstack/react-router'
import { z } from 'zod'

const searchSchema = z.object({
  page: z.coerce.number().int().min(1).catch(1),
  warehouse_ids: z.array(z.coerce.number()).catch([]),
  item_types: z.array(z.enum(['material', 'remnant', 'part', 'assembly'])).catch([]),
  search: z.string().catch(''),
})

export const Route = createFileRoute('/stock')({
  validateSearch: searchSchema,
  component: StockPage,
})
```

- [ ] **Step 2: Створити page shell**

```typescript
// frontend/src/features/stock/pages/stock-page.tsx
import { PageHeader } from '@/components/layout/page-header'
import { messages } from '@/lib/i18n/messages'
import { Route } from '@/routes/stock'
import { Suspense } from 'react'

export function StockPage() {
  return (
    <>
      <PageHeader title={messages.stock.title} subtitle={messages.stock.subtitle} />
      <Suspense fallback={<div>{messages.common.loading}</div>}>
        <StockPageContent />
      </Suspense>
    </>
  )
}

function StockPageContent() {
  const search = Route.useSearch()
  return (
    <div data-test="stock-page-content">
      {/* warehouse strip, filters, table — додамо у наступних tasks */}
      <pre className="text-xs">{JSON.stringify(search, null, 2)}</pre>
    </div>
  )
}
```

- [ ] **Step 3: Додати i18n повідомлення**

```typescript
// frontend/src/lib/i18n/messages.ts (додати в об'єкт `messages`)
stock: {
  title: 'Склад',
  subtitle: 'Запаси на всіх складах системи',
  empty: 'Нічого не знайдено',
  columns: {
    type: 'Тип',
    code: 'Код',
    name: 'Назва',
    size: 'Розмір',
    warehouse: 'Склад',
    quantity: 'Кількість',
  },
  types: {
    material: 'Матеріал',
    remnant: 'Обрізок',
    part: 'Деталь',
    assembly: 'Вузол',
  },
  filters: {
    typeAll: 'Усі типи',
    searchPlaceholder: 'Пошук за кодом або назвою',
    chipAll: 'Усі',
  },
},
```

- [ ] **Step 4: Verify dev server**

```bash
docker compose restart frontend
# Чекати ~10 сек
curl -s http://localhost:5173/stock | grep -o "stock-page-content"
```
Expected: рядок присутній

- [ ] **Step 5: Commit**

```bash
git add frontend/src/routes/stock.tsx frontend/src/features/stock/pages/stock-page.tsx frontend/src/lib/i18n/messages.ts
git commit -m "feat(stock): scaffold /stock route + page shell + i18n"
```

---

### Task 3.5: Sidebar move

**Files:**
- Modify: `frontend/src/components/layout/sidebar.tsx`

- [ ] **Step 1: Видалити з projectNav та lotsListQuery hook**

У `sidebar.tsx` навколо рядка 73 та 209-216:

```typescript
// ВИДАЛИТИ:
// const lots = useQuery({
//   ...lotsListQuery(activeProjectId ?? 0, { limit: 1, offset: 0 }),
//   enabled: !!activeProjectId,
// })

// І ВИДАЛИТИ елемент з projectNav:
// {
//   kind: 'item',
//   item: {
//     to: `/projects/${activeProjectId}/inventory`,
//     label: messages.nav.stockItems,
//     icon: Layers,
//     badge: lots.data?.total,
//   },
// },
```

- [ ] **Step 2: Додати у globalNav після `documentsGroup`**

```typescript
// у globalNav, після `{ kind: 'folder', folder: documentsGroup },`:
{
  kind: 'item',
  item: { to: '/stock', label: messages.nav.stock, icon: Layers, exact: false },
},
```

- [ ] **Step 3: Додати message**

```typescript
// у messages.nav:
stock: 'Склад',
// (видалити `stockItems: 'Склад'` якщо більше ніде не використовується;
// прогнати `grep -r "messages.nav.stockItems" frontend/src/` щоб переконатися)
```

- [ ] **Step 4: Verify build**

```bash
docker compose exec frontend npx biome check
docker compose exec frontend npx tsc --noEmit -p .
```
Expected: 0 errors

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/layout/sidebar.tsx frontend/src/lib/i18n/messages.ts
git commit -m "feat(stock): move «Склад» from project nav to global nav (no badge)"
```

---

## Phase 4: Frontend — table

### Task 4.1: StockTable component (TDD)

**Files:**
- Create: `frontend/src/features/stock/components/stock-table.tsx`
- Create: `frontend/src/features/stock/components/__tests__/stock-table.browser.test.tsx`

- [ ] **Step 1: Failing test**

```typescript
// frontend/src/features/stock/components/__tests__/stock-table.browser.test.tsx
import { render } from 'vitest-browser-react'
import { expect, test } from 'vitest'
import { StockTable } from '../stock-table'
import type { StockListItem } from '../../types'

const items: StockListItem[] = [
  {
    key: 'part:KOZV-DET-256:1:0',
    item_type: 'part',
    code: 'KOZV-DET-256',
    name: 'Деталь 256',
    size_mm: null,
    warehouse_id: 1,
    warehouse_code: 'WH-MAIN',
    warehouse_name: 'Головний',
    quantity: 13,
  },
  {
    key: 'material:MAT-LIST-T6:1:6000',
    item_type: 'material',
    code: 'MAT-LIST-T6',
    name: 'Лист t6 C245',
    size_mm: 6000,
    warehouse_id: 1,
    warehouse_code: 'WH-MAIN',
    warehouse_name: 'Головний',
    quantity: 12,
  },
]

test('renders 6 columns and rows with size_mm shown for material only', async () => {
  const screen = render(<StockTable items={items} onRowExpand={() => {}} />)

  await expect.element(screen.getByText('Тип')).toBeVisible()
  await expect.element(screen.getByText('Код')).toBeVisible()
  await expect.element(screen.getByText('Розмір')).toBeVisible()
  await expect.element(screen.getByText('Кількість')).toBeVisible()

  await expect.element(screen.getByText('Деталь 256')).toBeVisible()
  await expect.element(screen.getByText('Лист t6 C245')).toBeVisible()
  await expect.element(screen.getByText('6000 mm')).toBeVisible()
  await expect.element(screen.getByText('13')).toBeVisible()
  await expect.element(screen.getByText('12')).toBeVisible()
})
```

- [ ] **Step 2: Стаб + run, FAIL**

```typescript
// frontend/src/features/stock/components/stock-table.tsx
import type { StockListItem } from '../types'

export function StockTable(props: { items: StockListItem[]; onRowExpand: (key: string) => void }) {
  return null
}
```

```bash
docker compose exec frontend npx vitest run features/stock/components/__tests__/stock-table.browser.test.tsx
```
Expected: FAIL

- [ ] **Step 3: Імплементувати**

```typescript
// frontend/src/features/stock/components/stock-table.tsx
import { Badge } from '@/components/ui/badge'
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from '@/components/ui/table'
import { formatInteger } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import type { StockListItem } from '../types'

const TYPE_LABEL = messages.stock.types
const TYPE_VARIANT: Record<StockListItem['item_type'], 'default' | 'secondary' | 'outline'> = {
  material: 'outline',
  remnant: 'outline',
  part: 'secondary',
  assembly: 'default',
}

interface Props {
  items: StockListItem[]
  onRowExpand: (key: string) => void
}

export function StockTable({ items, onRowExpand }: Props) {
  return (
    <div className="rounded-md border border-border bg-card">
      <Table>
        <TableHeader className="sticky top-0 bg-secondary">
          <TableRow>
            <TableHead>{messages.stock.columns.type}</TableHead>
            <TableHead>{messages.stock.columns.code}</TableHead>
            <TableHead>{messages.stock.columns.name}</TableHead>
            <TableHead>{messages.stock.columns.size}</TableHead>
            <TableHead>{messages.stock.columns.warehouse}</TableHead>
            <TableHead className="text-right">{messages.stock.columns.quantity}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {items.map((row) => (
            <TableRow
              key={row.key}
              data-stock-row={row.key}
              onClick={() => onRowExpand(row.key)}
              className="cursor-pointer hover:bg-secondary/40"
            >
              <TableCell>
                <Badge variant={TYPE_VARIANT[row.item_type]}>{TYPE_LABEL[row.item_type]}</Badge>
              </TableCell>
              <TableCell className="font-mono text-xs">{row.code}</TableCell>
              <TableCell>{row.name}</TableCell>
              <TableCell className="text-muted-foreground tabular-nums">
                {row.size_mm ? `${row.size_mm} mm` : '—'}
              </TableCell>
              <TableCell>
                <Badge variant="outline" className="font-mono text-xs">
                  {row.warehouse_code ?? '—'}
                </Badge>
              </TableCell>
              <TableCell className="text-right font-mono tabular-nums">
                {formatInteger(row.quantity)}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}
```

- [ ] **Step 4: Run, PASS**

```bash
docker compose exec frontend npx vitest run features/stock/components/__tests__/stock-table.browser.test.tsx
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/features/stock/components/stock-table.tsx frontend/src/features/stock/components/__tests__/stock-table.browser.test.tsx
git commit -m "feat(stock): StockTable with 6 columns + browser test"
```

---

### Task 4.2: Wire table into page

**Files:**
- Modify: `frontend/src/features/stock/pages/stock-page.tsx`

- [ ] **Step 1: Підключити query і таблицю**

```typescript
// frontend/src/features/stock/pages/stock-page.tsx
import { PageHeader } from '@/components/layout/page-header'
import { EmptyState } from '@/components/ui/empty-state'
import { messages } from '@/lib/i18n/messages'
import { Route } from '@/routes/stock'
import { useSuspenseQuery } from '@tanstack/react-query'
import { Layers } from 'lucide-react'
import { Suspense, useState } from 'react'
import { StockTable } from '../components/stock-table'
import { stockListQuery } from '../queries/stock-list-query'

const PAGE_SIZE = 50

export function StockPage() {
  return (
    <>
      <PageHeader title={messages.stock.title} subtitle={messages.stock.subtitle} />
      <Suspense fallback={<div>{messages.common.loading}</div>}>
        <StockPageContent />
      </Suspense>
    </>
  )
}

function StockPageContent() {
  const search = Route.useSearch()
  const [expandedKey, setExpandedKey] = useState<string | null>(null)

  const offset = (search.page - 1) * PAGE_SIZE
  const { data } = useSuspenseQuery(
    stockListQuery({
      warehouse_ids: search.warehouse_ids.length ? search.warehouse_ids : undefined,
      item_types: search.item_types.length ? search.item_types : undefined,
      search: search.search || undefined,
      limit: PAGE_SIZE,
      offset,
    }),
  )

  if (data.items.length === 0) {
    return <EmptyState icon={Layers} title={messages.stock.empty} />
  }

  return (
    <div className="flex flex-col gap-4">
      <StockTable
        items={data.items}
        onRowExpand={(k) => setExpandedKey(k === expandedKey ? null : k)}
      />
      {/* warehouse strip, filters, expand row, pagination — наступні tasks */}
    </div>
  )
}
```

- [ ] **Step 2: Перезавантажити dev-сервер і відкрити в браузері**

```bash
docker compose restart frontend
```
Очікувати ~10 сек, потім:
```bash
curl -s http://localhost:5173/stock | grep -o "stock-row" | head
```
Expected: жодного `stock-row` (якщо БД порожня) АБО хоча б один (якщо є дані)

- [ ] **Step 3: Commit**

```bash
git add frontend/src/features/stock/pages/stock-page.tsx
git commit -m "feat(stock): wire stockListQuery to page + render table"
```

---

## Phase 5: Frontend — filters

### Task 5.1: WarehouseStrip chips component

**Files:**
- Create: `frontend/src/features/stock/components/warehouse-strip.tsx`
- Create: `frontend/src/features/stock/components/__tests__/warehouse-strip.browser.test.tsx`

- [ ] **Step 1: Failing test**

```typescript
// frontend/src/features/stock/components/__tests__/warehouse-strip.browser.test.tsx
import { render } from 'vitest-browser-react'
import { expect, test, vi } from 'vitest'
import { WarehouseStrip } from '../warehouse-strip'
import type { WarehouseTotal } from '../../types'
import userEvent from '@testing-library/user-event'

const totals: WarehouseTotal[] = [
  { warehouse_id: null, warehouse_code: 'ALL', warehouse_name: 'Усі', quantity: 73 },
  { warehouse_id: 1, warehouse_code: 'WH-MAIN', warehouse_name: 'Головний', quantity: 28 },
  { warehouse_id: 2, warehouse_code: 'WH-SCRAP', warehouse_name: 'Обрізки', quantity: 14 },
]

test('renders chip per warehouse with quantity totals', async () => {
  const onChange = vi.fn()
  const screen = render(<WarehouseStrip totals={totals} selected={[]} onChange={onChange} />)

  await expect.element(screen.getByText('Усі')).toBeVisible()
  await expect.element(screen.getByText('73')).toBeVisible()
  await expect.element(screen.getByText('WH-MAIN')).toBeVisible()
  await expect.element(screen.getByText('28')).toBeVisible()
})

test('clicking warehouse chip calls onChange with id', async () => {
  const onChange = vi.fn()
  const screen = render(<WarehouseStrip totals={totals} selected={[]} onChange={onChange} />)

  await userEvent.click(screen.getByText('WH-MAIN').element())

  expect(onChange).toHaveBeenCalledWith([1])
})

test('clicking already-selected chip removes it (toggle)', async () => {
  const onChange = vi.fn()
  const screen = render(<WarehouseStrip totals={totals} selected={[1]} onChange={onChange} />)

  await userEvent.click(screen.getByText('WH-MAIN').element())

  expect(onChange).toHaveBeenCalledWith([])
})

test('clicking ALL clears selection', async () => {
  const onChange = vi.fn()
  const screen = render(<WarehouseStrip totals={totals} selected={[1, 2]} onChange={onChange} />)

  await userEvent.click(screen.getByText('Усі').element())

  expect(onChange).toHaveBeenCalledWith([])
})
```

- [ ] **Step 2: Стаб + run FAIL**

```typescript
// frontend/src/features/stock/components/warehouse-strip.tsx
import type { WarehouseTotal } from '../types'

export function WarehouseStrip(_props: {
  totals: WarehouseTotal[]
  selected: number[]
  onChange: (next: number[]) => void
}) {
  return null
}
```

```bash
docker compose exec frontend npx vitest run features/stock/components/__tests__/warehouse-strip.browser.test.tsx
```
Expected: FAIL

- [ ] **Step 3: Імплементувати**

```typescript
// frontend/src/features/stock/components/warehouse-strip.tsx
import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import type { WarehouseTotal } from '../types'

interface Props {
  totals: WarehouseTotal[]
  selected: number[]
  onChange: (next: number[]) => void
}

export function WarehouseStrip({ totals, selected, onChange }: Props) {
  const isAllActive = selected.length === 0

  const toggle = (id: number | null) => {
    if (id === null) return onChange([])
    if (selected.includes(id)) return onChange(selected.filter((x) => x !== id))
    return onChange([...selected, id])
  }

  return (
    <div className="flex flex-wrap gap-2">
      {totals.map((t) => {
        const isActive = t.warehouse_id === null ? isAllActive : selected.includes(t.warehouse_id)
        return (
          <button
            key={t.warehouse_id ?? 'all'}
            type="button"
            onClick={() => toggle(t.warehouse_id)}
            className={cn(
              'flex items-center gap-2 rounded-full border px-3 py-1 text-xs transition-colors',
              isActive
                ? 'border-primary bg-primary/10 text-primary'
                : 'border-border bg-card text-muted-foreground hover:bg-secondary/60',
            )}
          >
            <span className="font-mono">{t.warehouse_code === 'ALL' ? 'Усі' : t.warehouse_code}</span>
            <Badge variant="secondary" className="font-mono tabular-nums">
              {t.quantity}
            </Badge>
          </button>
        )
      })}
    </div>
  )
}
```

- [ ] **Step 4: Run, PASS**

```bash
docker compose exec frontend npx vitest run features/stock/components/__tests__/warehouse-strip.browser.test.tsx
```
Expected: 4 PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/features/stock/components/warehouse-strip.tsx frontend/src/features/stock/components/__tests__/warehouse-strip.browser.test.tsx
git commit -m "feat(stock): WarehouseStrip multi-select chips with totals"
```

---

### Task 5.2: TypeFilter (multi-chip)

**Files:**
- Create: `frontend/src/features/stock/components/type-filter.tsx`

- [ ] **Step 1: Створити TypeFilter**

```typescript
// frontend/src/features/stock/components/type-filter.tsx
import { cn } from '@/lib/utils'
import { messages } from '@/lib/i18n/messages'
import type { StockItemType } from '../types'

const TYPES: StockItemType[] = ['material', 'remnant', 'part', 'assembly']

interface Props {
  selected: StockItemType[]
  onChange: (next: StockItemType[]) => void
}

export function TypeFilter({ selected, onChange }: Props) {
  const toggle = (t: StockItemType) => {
    if (selected.includes(t)) return onChange(selected.filter((x) => x !== t))
    return onChange([...selected, t])
  }

  return (
    <div className="flex flex-wrap gap-2">
      {TYPES.map((t) => {
        const isActive = selected.includes(t)
        return (
          <button
            key={t}
            type="button"
            onClick={() => toggle(t)}
            className={cn(
              'rounded-full border px-3 py-1 text-xs transition-colors',
              isActive
                ? 'border-primary bg-primary/10 text-primary'
                : 'border-border bg-card text-muted-foreground hover:bg-secondary/60',
            )}
          >
            {messages.stock.types[t]}
          </button>
        )
      })}
    </div>
  )
}
```

- [ ] **Step 2: Commit**

```bash
git add frontend/src/features/stock/components/type-filter.tsx
git commit -m "feat(stock): TypeFilter multi-chip selector"
```

---

### Task 5.3: StockSearch input (debounced)

**Files:**
- Create: `frontend/src/features/stock/components/stock-search.tsx`

- [ ] **Step 1: Створити**

```typescript
// frontend/src/features/stock/components/stock-search.tsx
import { Input } from '@/components/ui/input'
import { messages } from '@/lib/i18n/messages'
import { useEffect, useState } from 'react'

interface Props {
  value: string
  onChange: (next: string) => void
  debounceMs?: number
}

export function StockSearch({ value, onChange, debounceMs = 300 }: Props) {
  const [local, setLocal] = useState(value)

  useEffect(() => setLocal(value), [value])
  useEffect(() => {
    const h = setTimeout(() => {
      if (local !== value) onChange(local)
    }, debounceMs)
    return () => clearTimeout(h)
  }, [local, value, onChange, debounceMs])

  return (
    <Input
      type="search"
      placeholder={messages.stock.filters.searchPlaceholder}
      value={local}
      onChange={(e) => setLocal(e.target.value)}
      className="max-w-xs"
    />
  )
}
```

- [ ] **Step 2: Commit**

```bash
git add frontend/src/features/stock/components/stock-search.tsx
git commit -m "feat(stock): debounced StockSearch input"
```

---

### Task 5.4: Wire filters + warehouse strip to page

**Files:**
- Modify: `frontend/src/features/stock/pages/stock-page.tsx`

- [ ] **Step 1: Інтегрувати усі фільтри**

```typescript
// frontend/src/features/stock/pages/stock-page.tsx
import { PageHeader } from '@/components/layout/page-header'
import { EmptyState } from '@/components/ui/empty-state'
import { messages } from '@/lib/i18n/messages'
import { Route } from '@/routes/stock'
import { useSuspenseQuery } from '@tanstack/react-query'
import { Layers } from 'lucide-react'
import { Suspense, useState } from 'react'
import { StockTable } from '../components/stock-table'
import { StockSearch } from '../components/stock-search'
import { TypeFilter } from '../components/type-filter'
import { WarehouseStrip } from '../components/warehouse-strip'
import { stockListQuery } from '../queries/stock-list-query'
import type { StockItemType } from '../types'

const PAGE_SIZE = 50

export function StockPage() {
  return (
    <>
      <PageHeader title={messages.stock.title} subtitle={messages.stock.subtitle} />
      <Suspense fallback={<div>{messages.common.loading}</div>}>
        <StockPageContent />
      </Suspense>
    </>
  )
}

function StockPageContent() {
  const search = Route.useSearch()
  const navigate = Route.useNavigate()
  const [expandedKey, setExpandedKey] = useState<string | null>(null)

  const offset = (search.page - 1) * PAGE_SIZE
  const { data } = useSuspenseQuery(
    stockListQuery({
      warehouse_ids: search.warehouse_ids.length ? search.warehouse_ids : undefined,
      item_types: search.item_types.length ? search.item_types : undefined,
      search: search.search || undefined,
      limit: PAGE_SIZE,
      offset,
    }),
  )

  const setWarehouseIds = (ids: number[]) =>
    navigate({ search: (p) => ({ ...p, warehouse_ids: ids, page: 1 }) })
  const setItemTypes = (types: StockItemType[]) =>
    navigate({ search: (p) => ({ ...p, item_types: types, page: 1 }) })
  const setSearchText = (s: string) =>
    navigate({ search: (p) => ({ ...p, search: s, page: 1 }) })

  return (
    <div className="flex flex-col gap-4">
      <WarehouseStrip
        totals={data.warehouse_totals}
        selected={search.warehouse_ids}
        onChange={setWarehouseIds}
      />
      <div className="flex items-center gap-4">
        <TypeFilter selected={search.item_types} onChange={setItemTypes} />
        <StockSearch value={search.search} onChange={setSearchText} />
      </div>
      {data.items.length === 0 ? (
        <EmptyState icon={Layers} title={messages.stock.empty} />
      ) : (
        <StockTable
          items={data.items}
          onRowExpand={(k) => setExpandedKey(k === expandedKey ? null : k)}
        />
      )}
    </div>
  )
}
```

- [ ] **Step 2: Verify visually**

```bash
docker compose restart frontend
```
Відкрити `http://localhost:5173/stock` у браузері (через `chrome` MCP), пересвідчитись:
- Strip-bar показує chips з totals
- Клік на chip фільтрує таблицю
- Type-chips фільтрують
- Search фільтрує

- [ ] **Step 3: Commit**

```bash
git add frontend/src/features/stock/pages/stock-page.tsx
git commit -m "feat(stock): wire warehouse strip + type filter + search into page"
```

---

## Phase 6: Frontend — expand row

### Task 6.1: StockRowExpand component

**Files:**
- Create: `frontend/src/features/stock/components/stock-row-expand.tsx`

- [ ] **Step 1: Створити**

```typescript
// frontend/src/features/stock/components/stock-row-expand.tsx
import { Badge } from '@/components/ui/badge'
import { formatDate, formatInteger } from '@/lib/format'
import { useSuspenseQuery } from '@tanstack/react-query'
import { stockOriginsQuery } from '../queries/stock-origins-query'

export function StockRowExpand({ stockKey }: { stockKey: string }) {
  const { data } = useSuspenseQuery(stockOriginsQuery(stockKey))

  if (data.origins.length === 0) {
    return <div className="text-xs text-muted-foreground">Немає історичних джерел</div>
  }

  return (
    <div className="flex flex-col gap-1 rounded border border-border bg-secondary/30 p-3 text-xs">
      <div className="mb-1 font-medium text-muted-foreground">Походження</div>
      {data.origins.map((o, i) => (
        <div key={i} className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Badge variant="outline" className="font-mono">{o.origin}</Badge>
            <span>{o.label}</span>
          </div>
          <div className="flex items-center gap-4 text-muted-foreground tabular-nums">
            <span>{formatInteger(o.quantity)} шт</span>
            <span>{formatDate(new Date(o.latest_at))}</span>
          </div>
        </div>
      ))}
    </div>
  )
}
```

- [ ] **Step 2: Commit**

```bash
git add frontend/src/features/stock/components/stock-row-expand.tsx
git commit -m "feat(stock): StockRowExpand with origin breakdown"
```

---

### Task 6.2: Wire expand row into table

**Files:**
- Modify: `frontend/src/features/stock/components/stock-table.tsx`
- Modify: `frontend/src/features/stock/pages/stock-page.tsx`

- [ ] **Step 1: Розширити StockTable — render expand row нижче активного рядка**

```typescript
// frontend/src/features/stock/components/stock-table.tsx — оновити Props та render
import { Suspense } from 'react'
// ... існуючі імпорти

interface Props {
  items: StockListItem[]
  expandedKey: string | null
  onRowExpand: (key: string) => void
  renderExpand: (key: string) => React.ReactNode
}

export function StockTable({ items, expandedKey, onRowExpand, renderExpand }: Props) {
  return (
    <div className="rounded-md border border-border bg-card">
      <Table>
        <TableHeader className="sticky top-0 bg-secondary">
          {/* ... існуючі заголовки ... */}
        </TableHeader>
        <TableBody>
          {items.map((row) => (
            <>
              <TableRow
                key={row.key}
                data-stock-row={row.key}
                onClick={() => onRowExpand(row.key)}
                className="cursor-pointer hover:bg-secondary/40"
              >
                {/* ... існуючі клітинки ... */}
              </TableRow>
              {expandedKey === row.key && (
                <TableRow key={`${row.key}-expand`}>
                  <TableCell colSpan={6}>
                    <Suspense fallback={<div className="text-xs">Завантаження...</div>}>
                      {renderExpand(row.key)}
                    </Suspense>
                  </TableCell>
                </TableRow>
              )}
            </>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}
```

- [ ] **Step 2: Передати renderExpand з page**

```typescript
// frontend/src/features/stock/pages/stock-page.tsx — замість поточного StockTable виклику:
<StockTable
  items={data.items}
  expandedKey={expandedKey}
  onRowExpand={(k) => setExpandedKey(k === expandedKey ? null : k)}
  renderExpand={(k) => <StockRowExpand stockKey={k} />}
/>
```

Не забути імпорт `StockRowExpand`.

- [ ] **Step 3: Оновити failing test** (бо props змінилися)

```typescript
// frontend/src/features/stock/components/__tests__/stock-table.browser.test.tsx
// у test: render(<StockTable items={items} expandedKey={null} onRowExpand={() => {}} renderExpand={() => null} />)
```

- [ ] **Step 4: Run tests**

```bash
docker compose exec frontend npx vitest run features/stock/
```
Expected: всі PASS

- [ ] **Step 5: Verify в браузері**

Відкрити `/stock`, клікнути на рядок — побачити origin breakdown під ним.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/features/stock/
git commit -m "feat(stock): expand row with origin breakdown drill-down"
```

---

## Phase 7: Cleanup — remove old inventory page

### Task 7.1: Find and update internal links

- [ ] **Step 1: Grep for links to old route**

```bash
grep -rn "/projects/.*/inventory\|features/inventory" frontend/src --include="*.tsx" --include="*.ts" | grep -v node_modules
```
Expected: список файлів, які лінкують на стару сторінку

- [ ] **Step 2: Замінити кожен лінк на `/stock`**

Для кожного знайденого `to={`/projects/${projectId}/inventory`}` або аналогічного — замінити на `to="/stock"`. Виняток: deep-links у документах, що передають `?warehouse_id=X` — у такому разі: `to={`/stock?warehouse_ids=${id}`}` (через TanStack search).

- [ ] **Step 3: Commit**

```bash
git add -A
git commit -m "refactor(stock): redirect internal links from /projects/.../inventory to /stock"
```

---

### Task 7.2: Delete old inventory feature

**Files:**
- Delete: `frontend/src/features/inventory/`
- Delete: `frontend/src/routes/projects/$projectId/_layout/inventory.tsx`

- [ ] **Step 1: Видалити старі файли**

```bash
rm -r frontend/src/features/inventory/
rm frontend/src/routes/projects/\$projectId/_layout/inventory.tsx
```

- [ ] **Step 2: Verify build**

```bash
docker compose exec frontend npx tsc --noEmit -p .
docker compose exec frontend npx biome check
```
Expected: 0 errors. Якщо є undefined імпорти `lotsListQuery` або `LotsTab` — знайти і прибрати їх.

- [ ] **Step 3: Run all frontend tests**

```bash
docker compose exec frontend npx vitest run
```
Expected: всі PASS

- [ ] **Step 4: Commit**

```bash
git add -A
git commit -m "refactor(stock): remove legacy project-scoped inventory feature"
```

---

### Task 7.3: Update e2e tests

**Files:**
- Modify or create: `frontend/tests/e2e/w*-stock-global.spec.ts`

- [ ] **Step 1: Знайти існуючі e2e що чіпають inventory**

```bash
grep -rn "inventory\|Склад" frontend/tests/e2e/ | head
```

- [ ] **Step 2: Створити новий e2e**

```typescript
// frontend/tests/e2e/w5-stock-global.spec.ts
import { test, expect } from '@playwright/test'

test('global stock page loads, shows warehouse strip, filters work', async ({ page }) => {
  await page.goto('http://localhost:5173/stock')
  await expect(page.getByText('Склад')).toBeVisible()
  await expect(page.getByText('Усі')).toBeVisible()
  // Якщо є хоча б один warehouse у БД:
  // await page.getByRole('button', { name: /WH-/ }).first().click()
  // await expect(page).toHaveURL(/warehouse_ids=/)
})
```

- [ ] **Step 3: Видалити старі e2e, що ходять на `/projects/$id/inventory`**

- [ ] **Step 4: Run e2e**

```bash
docker compose exec frontend npx playwright test e2e/w5-stock-global.spec.ts
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/tests/e2e/
git commit -m "test(e2e): global stock page smoke"
```

---

### Task 7.4: Final verification

- [ ] **Step 1: Full test suite**

```bash
./scripts/test.sh
```
Expected: all green

- [ ] **Step 2: Verify dev workflow в браузері**

Через MCP Chrome:
1. Відкрити `http://localhost:5173/stock`
2. Перевірити: warehouse strip має chips з totals
3. Клікнути на warehouse chip → URL отримує `?warehouse_ids=N`, таблиця фільтрується
4. Клікнути на type chip (Матеріал) → URL отримує `?item_types=material`
5. Ввести в search → URL отримує `?search=...`, debounce ~300ms
6. Клікнути на рядок → нижче з'являється origin breakdown
7. Перевірити sidebar: `Склад` тепер у блоці «Глобальне», без count badge
8. Перевірити, що `Поточний проєкт` блок більше не містить «Склад»

- [ ] **Step 3: Verify migration cleanup**

```bash
grep -rn "lotsListQuery\|features/inventory\|/projects/.*/inventory" frontend/src/ | grep -v node_modules
```
Expected: empty output

- [ ] **Step 4: Final commit (тільки якщо є зміни)**

```bash
git status
# якщо є — git add -A && git commit -m "chore(stock): final cleanup"
```

---

## Roll-out notes

- **Reversible:** старий код у git history. Якщо потрібно — `git revert` останніх 4-5 commit-ів і route `/projects/$id/inventory` відновлюється.
- **No data migration:** усе на read-only side, models не зачеплені.
- **Performance:** при ~1000+ AVAILABLE StockItem у БД — endpoint `/api/stock` робить sequential scan по 3 таблицях. Якщо стане повільним — додати covering index `idx_stockitem_status_kind_wh ON inventory_stockitem(status, item_kind, warehouse_id) WHERE is_deleted=false` і аналогічні. Зараз — preпonderously fast тому що `select_related` згортає у `JOIN`.
- **Не зачеплено:** cutter, MIN, GR, ProductionReport, Transfer — їхні existing API + UI працюють як було.

---

## Self-Review Checklist

1. **Spec coverage:**
   - ✅ Truly global page → `/stock` route, no projectId
   - ✅ Sidebar move → Task 3.5
   - ✅ Single unified table → StockTable, no Лоти/Матеріали tabs
   - ✅ No Транзит tab → не додаємо
   - ✅ 6 columns (Тип·Код·Назва·Розмір·Склад·Кількість) → Task 4.1
   - ✅ K1 grouping by `(code, warehouse_id, size_mm)` → Task 1.2-1.8
   - ✅ Origin breakdown in expand → Phase 2 + Phase 6
   - ✅ F1 chips strip warehouse picker → Task 5.1
   - ✅ Type multi-select + search → Tasks 5.2-5.3
   - ✅ New aggregating endpoint → Phase 1
   - ✅ No CONTEXT.md / ADR changes → confirmed

2. **Placeholder scan:** жодних "TBD", "TODO", "implement later" — кожен step містить actual code/command/expected output.

3. **Type consistency:**
   - `StockListItem` shape consistent between backend Pydantic (`schemas.py`) and frontend TS (`types.ts`).
   - `query_stock_grouped` signature kw-only, same usage in all tests + api.
   - `WarehouseStrip` props match between test stubs and final impl.
