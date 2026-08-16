# Звіти Phase 1: «Склад: рух і залишки» — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Реалізувати звіт «Склад: рух і залишки» з 3 пресетами групування і drill-down у документи — backend + frontend.

**Architecture:** Новий додаток `apps/reports/` (read-only, без моделей). Сервіс реконструює рухи через UNION ALL по POSTED документах за період (StockReceipt, GoodsReceipt, Transfer, MaterialIssueNote). API повертає flat-list рядків з полем `level` (depth). Frontend — нові маршрути `/reports/`, TanStack Table з `getGroupedRowModel`.

**Tech Stack:** Django Ninja, Pydantic, PostgreSQL, pytest, factory_boy + TanStack Router/Query/Table, RHF + Zod, shadcn/ui, vitest browser-mode, Playwright.

**Spec:** [docs/superpowers/specs/2026-05-26-reports-design.md](../specs/2026-05-26-reports-design.md)

---

## File Structure

### Backend (нові файли)

```
backend/apps/reports/
├── __init__.py
├── apps.py
├── api.py                          # Ninja Router з /api/reports/*
├── schemas.py                      # Pydantic Filter + Out + Row schemas
├── services/
│   ├── __init__.py
│   ├── movements_source.py         # extract_*_movements: 4 функції на 4 типи документів
│   ├── movements_aggregator.py     # aggregate_by_preset (warehouse/material/project)
│   └── stock_movements.py          # головна compose: query_movements + aggregate
└── tests/
    ├── __init__.py
    ├── conftest.py                 # fixtures (warehouses, materials, parts)
    ├── test_extract_receipts.py
    ├── test_extract_goods_receipts.py
    ├── test_extract_transfers.py
    ├── test_extract_issues.py
    ├── test_aggregator_by_warehouse.py
    ├── test_aggregator_by_material.py
    ├── test_aggregator_by_project.py
    ├── test_aggregator_heterogeneous_units.py
    └── test_api_stock_movements.py
```

### Backend (модифіковані файли)

- `backend/config/settings/base.py` — додати `"apps.reports"` до INSTALLED_APPS
- `backend/config/api.py` — зареєструвати `reports_router`

### Frontend (нові файли)

```
frontend/src/
├── routes/
│   └── reports/
│       ├── index.tsx                       # /reports — перелік звітів
│       └── stock-movements.tsx             # /reports/stock-movements
├── features/reports/
│   ├── api.ts                              # fetch функції
│   ├── schemas.ts                          # Zod schemas (sync з backend Pydantic)
│   ├── presets.ts                          # типи пресетів + labels
│   ├── ReportFiltersPanel.tsx
│   ├── ReportPresetSwitcher.tsx
│   ├── ReportTable.tsx
│   └── __tests__/
│       ├── ReportTable.test.tsx
│       └── ReportFiltersPanel.test.tsx
```

### Frontend (модифіковані файли)

- `frontend/src/lib/api/generated/` — регенеровано з OpenAPI після backend готовий
- `frontend/src/components/AppNavigation.tsx` (або еквівалент) — додати лінк на `/reports`

---

## Task 1: Скелет додатку `apps/reports/`

**Files:**
- Create: `backend/apps/reports/__init__.py` (порожній)
- Create: `backend/apps/reports/apps.py`
- Create: `backend/apps/reports/api.py`
- Create: `backend/apps/reports/services/__init__.py` (порожній)
- Create: `backend/apps/reports/tests/__init__.py` (порожній)
- Modify: `backend/config/settings/base.py`
- Modify: `backend/config/api.py`

- [ ] **Step 1: Створити `apps/reports/apps.py`**

```python
from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class ReportsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.reports"
    verbose_name = _("Звіти")
```

- [ ] **Step 2: Створити порожній `apps/reports/api.py`**

```python
from ninja import Router

router = Router(tags=["reports"])
```

- [ ] **Step 3: Створити порожні `__init__.py` файли**

```bash
touch backend/apps/reports/__init__.py
touch backend/apps/reports/services/__init__.py
touch backend/apps/reports/tests/__init__.py
```

- [ ] **Step 4: Зареєструвати у `config/settings/base.py`**

У `INSTALLED_APPS` додати після `"apps.warehouse"`:

```python
INSTALLED_APPS = [
    # ...existing...
    "apps.warehouse",
    "apps.reports",
]
```

- [ ] **Step 5: Зареєструвати router у `config/api.py`**

Додати імпорт і `add_router`:

```python
from apps.reports.api import router as reports_router
# ...
api.add_router("/reports", reports_router)
```

- [ ] **Step 6: Перевірити що Django стартує**

Run:
```bash
docker compose exec backend uv run python manage.py check
```

Expected: `System check identified no issues (0 silenced).`

- [ ] **Step 7: Commit**

```bash
git add backend/apps/reports backend/config/settings/base.py backend/config/api.py
git commit -m "feat(reports): scaffold apps/reports app with Ninja router"
```

---

## Task 2: Pydantic schemas (Filter + Row + Out)

**Files:**
- Create: `backend/apps/reports/schemas.py`
- Create: `backend/apps/reports/tests/test_schemas.py`

- [ ] **Step 1: Написати failing test для schemas validation**

`backend/apps/reports/tests/test_schemas.py`:

```python
from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from apps.reports.schemas import (
    StockMovementsFilter,
    StockMovementsRow,
)


class TestStockMovementsFilter:
    def test_minimal_valid_filter(self):
        f = StockMovementsFilter(
            period_from=date(2026, 1, 1),
            period_to=date(2026, 12, 31),
        )
        assert f.preset == "by_warehouse"  # default
        assert f.project_ids is None
        assert f.item_kinds is None

    def test_period_to_before_from_rejected(self):
        with pytest.raises(ValidationError, match="period_to"):
            StockMovementsFilter(
                period_from=date(2026, 12, 31),
                period_to=date(2026, 1, 1),
            )

    def test_invalid_preset_rejected(self):
        with pytest.raises(ValidationError):
            StockMovementsFilter(
                period_from=date(2026, 1, 1),
                period_to=date(2026, 12, 31),
                preset="random_preset",
            )


class TestStockMovementsRow:
    def test_aggregate_row_has_no_unit(self):
        row = StockMovementsRow(
            level=0,
            group_type="warehouse",
            group_id=42,
            label="Козівка ангар",
            unit_code=None,
            receipt_qty=Decimal("100.000"),
            issue_qty=Decimal("80.000"),
            closing_balance=Decimal("20.000"),
            drill_url=None,
        )
        assert row.unit_code is None
        assert row.drill_url is None

    def test_document_row_has_drill_url(self):
        row = StockMovementsRow(
            level=3,
            group_type="document",
            group_id=106,
            label="Переміщення ТС106 06.03.2026",
            unit_code="м²",
            receipt_qty=Decimal("18.000"),
            issue_qty=Decimal("0.000"),
            closing_balance=Decimal("18.000"),
            drill_url="/transfers/106",
        )
        assert row.drill_url == "/transfers/106"
```

- [ ] **Step 2: Запустити тест — має зафейлитись**

```bash
docker compose exec backend uv run pytest apps/reports/tests/test_schemas.py -v
```

Expected: ImportError для `apps.reports.schemas` — модуль не існує.

- [ ] **Step 3: Створити schemas.py**

`backend/apps/reports/schemas.py`:

```python
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from ninja import Schema
from pydantic import Field, model_validator

Preset = Literal["by_warehouse", "by_material", "by_project"]
ItemKind = Literal["material_raw", "material_remnant", "part", "assembly"]
GroupType = Literal[
    "warehouse",
    "project",
    "nomenclature_group",
    "material",
    "part",
    "assembly",
    "document",
]


class StockMovementsFilter(Schema):
    period_from: date
    period_to: date
    preset: Preset = "by_warehouse"
    project_ids: list[int] | None = None
    warehouse_ids: list[int] | None = None
    item_kinds: list[ItemKind] | None = None
    group_ids: list[int] | None = None

    @model_validator(mode="after")
    def _check_period_order(self) -> "StockMovementsFilter":
        if self.period_to < self.period_from:
            raise ValueError("period_to must be >= period_from")
        return self


class StockMovementsRow(Schema):
    level: int = Field(ge=0)
    group_type: GroupType
    group_id: int | None
    label: str
    unit_code: str | None
    receipt_qty: Decimal
    issue_qty: Decimal
    closing_balance: Decimal
    drill_url: str | None


class PeriodOut(Schema):
    from_: date = Field(alias="from")
    to: date

    class Config:
        populate_by_name = True


class StockMovementsReportOut(Schema):
    period: PeriodOut
    preset: Preset
    rows: list[StockMovementsRow]
    generated_at: datetime
```

- [ ] **Step 4: Запустити тести — мають пройти**

```bash
docker compose exec backend uv run pytest apps/reports/tests/test_schemas.py -v
```

Expected: 5 passed.

- [ ] **Step 5: Перевірити mypy**

```bash
docker compose exec backend uv run mypy apps/reports
```

Expected: `Success: no issues found`.

- [ ] **Step 6: Commit**

```bash
git add backend/apps/reports/schemas.py backend/apps/reports/tests/test_schemas.py
git commit -m "feat(reports): add Pydantic schemas for stock movements report"
```

---

## Task 3: `MovementEvent` dataclass + порожній `query_movements` orchestrator

**Files:**
- Create: `backend/apps/reports/services/movements_source.py`
- Create: `backend/apps/reports/services/stock_movements.py`
- Create: `backend/apps/reports/tests/conftest.py`
- Create: `backend/apps/reports/tests/test_stock_movements_skeleton.py`

- [ ] **Step 1: Спочатку — conftest з базовими фікстурами**

`backend/apps/reports/tests/conftest.py`:

```python
from datetime import date
from decimal import Decimal

import pytest

from apps.bom.models import Project
from apps.catalog.models import Material, UnitOfMeasure
from apps.warehouse.models import Warehouse


@pytest.fixture
def uom_sqm(db):
    return UnitOfMeasure.objects.create(name="Квадратний метр", short_name="м²")


@pytest.fixture
def uom_t(db):
    return UnitOfMeasure.objects.create(name="Тонна", short_name="т")


@pytest.fixture
def project_a(db):
    return Project.objects.create(code="KOZA", name="Козівка А")


@pytest.fixture
def project_b(db):
    return Project.objects.create(code="KOZB", name="Козівка Б")


@pytest.fixture
def material_sheet(db, uom_sqm):
    return Material.objects.create(
        code="MAT-001",
        name="Лист г/к 10мм 1,5x6м",
        default_unit=uom_sqm,
    )


@pytest.fixture
def material_rebar(db, uom_t):
    return Material.objects.create(
        code="MAT-002",
        name="Арматура 12мм A500C",
        default_unit=uom_t,
    )


@pytest.fixture
def warehouse_main(db, project_a, admin_user):
    return Warehouse.objects.create(
        code="WH-MAIN",
        name="Козівка ангар",
        project=project_a,
        responsible=admin_user,
    )


@pytest.fixture
def warehouse_global(db, admin_user):
    return Warehouse.objects.create(
        code="WH-GLOBAL",
        name="Глобальний",
        project=None,
        responsible=admin_user,
    )


@pytest.fixture
def admin_user(db):
    from apps.core.models import User

    return User.objects.create(
        tab_no="ADMIN-001",
        email="admin@test.local",
        first_name="Admin",
        last_name="User",
        is_staff=True,
    )


@pytest.fixture
def period_year_2026():
    return (date(2026, 1, 1), date(2026, 12, 31))
```

- [ ] **Step 2: Написати failing test для skeleton**

`backend/apps/reports/tests/test_stock_movements_skeleton.py`:

```python
import pytest
from datetime import date

from apps.reports.services.stock_movements import (
    MovementEvent,
    query_movements,
)


@pytest.mark.django_db
def test_query_movements_empty_database_returns_empty_list(period_year_2026):
    period_from, period_to = period_year_2026
    events = query_movements(
        period_from=period_from,
        period_to=period_to,
    )
    assert events == []


def test_movement_event_has_expected_fields():
    ev = MovementEvent(
        warehouse_id=1,
        project_id=2,
        item_kind="material_raw",
        item_id=3,
        group_id=None,
        unit_code="м²",
        posted_at=None,
        qty_delta=10,
        document_type="StockReceipt",
        document_id=5,
        document_number="KOZA-SR-0001",
        document_date=date(2026, 3, 1),
    )
    assert ev.qty_delta == 10
```

- [ ] **Step 3: Запустити тест — має зафейлитись**

```bash
docker compose exec backend uv run pytest apps/reports/tests/test_stock_movements_skeleton.py -v
```

Expected: ImportError.

- [ ] **Step 4: Створити `MovementEvent` dataclass і skeleton orchestrator**

`backend/apps/reports/services/movements_source.py`:

```python
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from apps.reports.schemas import ItemKind

DocumentType = Literal[
    "StockReceipt", "GoodsReceipt", "Transfer", "MaterialIssueNote"
]


@dataclass(frozen=True, slots=True)
class MovementEvent:
    """Single stock movement reconstructed from a posted document line.

    `qty_delta` is signed: positive = receipt into `warehouse_id`,
    negative = issue from `warehouse_id`.
    """

    warehouse_id: int
    project_id: int | None
    item_kind: ItemKind
    item_id: int
    group_id: int | None
    unit_code: str | None
    posted_at: datetime | None
    qty_delta: int  # PositiveIntegerField domain — signed for movement direction
    document_type: DocumentType
    document_id: int
    document_number: str
    document_date: date
```

`backend/apps/reports/services/stock_movements.py`:

```python
from __future__ import annotations

from datetime import date

from apps.reports.schemas import ItemKind
from apps.reports.services.movements_source import MovementEvent


def query_movements(
    *,
    period_from: date,
    period_to: date,
    project_ids: list[int] | None = None,
    warehouse_ids: list[int] | None = None,
    item_kinds: list[ItemKind] | None = None,
    group_ids: list[int] | None = None,
) -> list[MovementEvent]:
    """Reconstruct stock movements from POSTED documents within period.

    Returns flat list of MovementEvent — one per (document_line, target).
    Per-source extraction lives in `movements_source.py` (Tasks 4-7).
    """
    events: list[MovementEvent] = []
    # extract_* calls added incrementally in Tasks 4-7
    return events
```

- [ ] **Step 5: Запустити тести — мають пройти**

```bash
docker compose exec backend uv run pytest apps/reports/tests/test_stock_movements_skeleton.py -v
```

Expected: 2 passed.

- [ ] **Step 6: Commit**

```bash
git add backend/apps/reports/services backend/apps/reports/tests/conftest.py backend/apps/reports/tests/test_stock_movements_skeleton.py
git commit -m "feat(reports): scaffold MovementEvent dataclass and query_movements orchestrator"
```

---

## Task 4: Extract movements from `StockReceipt`

**Files:**
- Modify: `backend/apps/reports/services/movements_source.py`
- Modify: `backend/apps/reports/services/stock_movements.py`
- Create: `backend/apps/reports/tests/test_extract_receipts.py`

- [ ] **Step 1: Failing test**

`backend/apps/reports/tests/test_extract_receipts.py`:

```python
from datetime import date
from decimal import Decimal

import pytest

from apps.inventory.models import StockReceipt, StockReceiptLine
from apps.inventory.services.receipts import post_receipt
from apps.reports.services.movements_source import extract_stockreceipt_movements


@pytest.mark.django_db
def test_posted_stock_receipt_produces_one_positive_event(
    project_a, material_sheet, warehouse_main, admin_user
):
    sr = StockReceipt.objects.create(
        project=project_a,
        destination_warehouse=warehouse_main,
        title="Test SR",
        created_by=admin_user,
    )
    StockReceiptLine.objects.create(
        receipt=sr,
        line_type="material",
        material=material_sheet,
        quantity=5,
        length_mm=6000,
        weight_kg=Decimal("70.650"),
    )
    post_receipt(sr.id, actor=admin_user)
    sr.refresh_from_db()

    events = extract_stockreceipt_movements(
        period_from=date(2026, 1, 1),
        period_to=date(2026, 12, 31),
    )
    assert len(events) == 1
    ev = events[0]
    assert ev.warehouse_id == warehouse_main.id
    assert ev.project_id == project_a.id
    assert ev.item_kind == "material_raw"
    assert ev.item_id == material_sheet.id
    assert ev.qty_delta == 5
    assert ev.document_type == "StockReceipt"
    assert ev.document_id == sr.id


@pytest.mark.django_db
def test_draft_stock_receipt_is_skipped(
    project_a, material_sheet, warehouse_main, admin_user
):
    sr = StockReceipt.objects.create(
        project=project_a,
        destination_warehouse=warehouse_main,
        title="Test SR",
        created_by=admin_user,
    )
    StockReceiptLine.objects.create(
        receipt=sr,
        line_type="material",
        material=material_sheet,
        quantity=5,
        length_mm=6000,
    )
    # NOT posted

    events = extract_stockreceipt_movements(
        period_from=date(2026, 1, 1),
        period_to=date(2026, 12, 31),
    )
    assert events == []


@pytest.mark.django_db
def test_posted_outside_period_skipped(
    project_a, material_sheet, warehouse_main, admin_user, freezer
):
    freezer.move_to("2025-12-01")
    sr = StockReceipt.objects.create(
        project=project_a,
        destination_warehouse=warehouse_main,
        title="Test SR",
        created_by=admin_user,
    )
    StockReceiptLine.objects.create(
        receipt=sr,
        line_type="material",
        material=material_sheet,
        quantity=5,
        length_mm=6000,
    )
    post_receipt(sr.id, actor=admin_user)

    events = extract_stockreceipt_movements(
        period_from=date(2026, 1, 1),
        period_to=date(2026, 12, 31),
    )
    assert events == []
```

- [ ] **Step 2: Run — має зафейлитись**

```bash
docker compose exec backend uv run pytest apps/reports/tests/test_extract_receipts.py -v
```

Expected: ImportError для `extract_stockreceipt_movements`.

- [ ] **Step 3: Implement extraction**

У `backend/apps/reports/services/movements_source.py` додати:

```python
from datetime import date

from django.db.models import F, Q

from apps.inventory.models import StockReceiptLine


def extract_stockreceipt_movements(
    *,
    period_from: date,
    period_to: date,
    project_ids: list[int] | None = None,
    warehouse_ids: list[int] | None = None,
    item_kinds: list[ItemKind] | None = None,
) -> list[MovementEvent]:
    """Movements from POSTED StockReceipt — always positive (external receipt)."""

    qs = (
        StockReceiptLine.objects.filter(
            receipt__status="posted",
            receipt__posted_at__date__gte=period_from,
            receipt__posted_at__date__lte=period_to,
        )
        .select_related(
            "receipt",
            "receipt__destination_warehouse",
            "receipt__project",
            "material",
            "material__group",
            "material__default_unit",
            "part",
            "part__group",
            "part__default_unit",
            "assembly",
            "assembly__group",
            "assembly__default_unit",
        )
    )

    if project_ids is not None:
        qs = qs.filter(receipt__project_id__in=project_ids)
    if warehouse_ids is not None:
        qs = qs.filter(receipt__destination_warehouse_id__in=warehouse_ids)
    # item_kinds filter: SR створює лише material_raw / part / assembly (НЕ remnant)
    if item_kinds is not None:
        kind_to_line_type = {
            "material_raw": "material",
            "part": "part",
            "assembly": "assembly",
        }
        allowed = [kind_to_line_type[k] for k in item_kinds if k in kind_to_line_type]
        if not allowed:
            return []
        qs = qs.filter(line_type__in=allowed)

    events: list[MovementEvent] = []
    line_type_to_kind: dict[str, ItemKind] = {
        "material": "material_raw",
        "part": "part",
        "assembly": "assembly",
    }
    for line in qs:
        if line.line_type == "material":
            target = line.material
        elif line.line_type == "part":
            target = line.part
        else:
            target = line.assembly
        if target is None:
            continue

        events.append(
            MovementEvent(
                warehouse_id=line.receipt.destination_warehouse_id,
                project_id=line.receipt.project_id,
                item_kind=line_type_to_kind[line.line_type],
                item_id=target.id,
                group_id=target.group_id if target.group_id else None,
                unit_code=(
                    target.default_unit.short_name
                    if target.default_unit_id
                    else None
                ),
                posted_at=line.receipt.posted_at,
                qty_delta=line.quantity,
                document_type="StockReceipt",
                document_id=line.receipt_id,
                document_number=line.receipt.number,
                document_date=(
                    line.receipt.posted_at.date()
                    if line.receipt.posted_at
                    else line.receipt.document_date
                ),
            )
        )

    return events
```

Тепер додати виклик у `stock_movements.py`:

```python
from apps.reports.services.movements_source import (
    MovementEvent,
    extract_stockreceipt_movements,
)


def query_movements(...) -> list[MovementEvent]:
    events: list[MovementEvent] = []
    events.extend(
        extract_stockreceipt_movements(
            period_from=period_from,
            period_to=period_to,
            project_ids=project_ids,
            warehouse_ids=warehouse_ids,
            item_kinds=item_kinds,
        )
    )
    return events
```

- [ ] **Step 4: Run — має пройти**

```bash
docker compose exec backend uv run pytest apps/reports/tests/test_extract_receipts.py -v
```

Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/apps/reports/services backend/apps/reports/tests/test_extract_receipts.py
git commit -m "feat(reports): extract stock movements from posted StockReceipt"
```

---

## Task 5: Extract movements from `GoodsReceipt`

**Files:**
- Modify: `backend/apps/reports/services/movements_source.py`
- Modify: `backend/apps/reports/services/stock_movements.py`
- Create: `backend/apps/reports/tests/test_extract_goods_receipts.py`

- [ ] **Step 1: Failing test**

`backend/apps/reports/tests/test_extract_goods_receipts.py`:

```python
from datetime import date

import pytest

from apps.warehouse.models import GoodsReceipt, GoodsReceiptLine
from apps.warehouse.services.goods_receipt import post_goods_receipt
from apps.reports.services.movements_source import extract_goodsreceipt_movements


@pytest.mark.django_db
def test_posted_gr_material_remnant_produces_remnant_event(
    project_a, material_sheet, warehouse_main, admin_user
):
    gr = GoodsReceipt.objects.create(
        receipt_date=date(2026, 3, 15),
        project=project_a,
        storekeeper=admin_user,
        destination_warehouse=warehouse_main,
        created_by=admin_user,
    )
    GoodsReceiptLine.objects.create(
        goods_receipt=gr,
        material=material_sheet,
        qty=2,
        length_mm=1500,
        is_remnant=True,
    )
    post_goods_receipt(gr.id, actor=admin_user)

    events = extract_goodsreceipt_movements(
        period_from=date(2026, 1, 1),
        period_to=date(2026, 12, 31),
    )
    assert len(events) == 1
    ev = events[0]
    assert ev.item_kind == "material_remnant"
    assert ev.qty_delta == 2
    assert ev.warehouse_id == warehouse_main.id


@pytest.mark.django_db
def test_posted_gr_material_whole_produces_raw_event(
    project_a, material_sheet, warehouse_main, admin_user
):
    gr = GoodsReceipt.objects.create(
        receipt_date=date(2026, 3, 15),
        project=project_a,
        storekeeper=admin_user,
        destination_warehouse=warehouse_main,
        created_by=admin_user,
    )
    GoodsReceiptLine.objects.create(
        goods_receipt=gr,
        material=material_sheet,
        qty=3,
        length_mm=6000,
        is_remnant=False,
    )
    post_goods_receipt(gr.id, actor=admin_user)

    events = extract_goodsreceipt_movements(
        period_from=date(2026, 1, 1),
        period_to=date(2026, 12, 31),
    )
    assert len(events) == 1
    assert events[0].item_kind == "material_raw"
    assert events[0].qty_delta == 3


@pytest.mark.django_db
def test_draft_gr_skipped(
    project_a, material_sheet, warehouse_main, admin_user
):
    gr = GoodsReceipt.objects.create(
        receipt_date=date(2026, 3, 15),
        project=project_a,
        storekeeper=admin_user,
        destination_warehouse=warehouse_main,
        created_by=admin_user,
    )
    GoodsReceiptLine.objects.create(
        goods_receipt=gr,
        material=material_sheet,
        qty=2,
        length_mm=1500,
        is_remnant=True,
    )
    # NOT posted

    events = extract_goodsreceipt_movements(
        period_from=date(2026, 1, 1),
        period_to=date(2026, 12, 31),
    )
    assert events == []
```

- [ ] **Step 2: Run — fails**

```bash
docker compose exec backend uv run pytest apps/reports/tests/test_extract_goods_receipts.py -v
```

Expected: ImportError.

- [ ] **Step 3: Implement**

У `movements_source.py` додати:

```python
from apps.warehouse.models import GoodsReceiptLine


def extract_goodsreceipt_movements(
    *,
    period_from: date,
    period_to: date,
    project_ids: list[int] | None = None,
    warehouse_ids: list[int] | None = None,
    item_kinds: list[ItemKind] | None = None,
) -> list[MovementEvent]:
    """Movements from POSTED GoodsReceipt — always positive.

    Material line with is_remnant=True → item_kind=material_remnant.
    Material line whole → material_raw.
    Part/Assembly line → part/assembly.
    """
    qs = (
        GoodsReceiptLine.objects.filter(
            goods_receipt__status="posted",
            goods_receipt__posted_at__date__gte=period_from,
            goods_receipt__posted_at__date__lte=period_to,
        )
        .select_related(
            "goods_receipt",
            "goods_receipt__destination_warehouse",
            "goods_receipt__project",
            "material",
            "material__group",
            "material__default_unit",
            "part",
            "part__group",
            "part__default_unit",
            "assembly",
            "assembly__group",
            "assembly__default_unit",
        )
    )
    if project_ids is not None:
        qs = qs.filter(goods_receipt__project_id__in=project_ids)
    if warehouse_ids is not None:
        qs = qs.filter(goods_receipt__destination_warehouse_id__in=warehouse_ids)

    events: list[MovementEvent] = []
    for line in qs:
        if line.material_id:
            kind: ItemKind = (
                "material_remnant" if line.is_remnant else "material_raw"
            )
            target = line.material
        elif line.part_id:
            kind = "part"
            target = line.part
        elif line.assembly_id:
            kind = "assembly"
            target = line.assembly
        else:
            continue

        if item_kinds is not None and kind not in item_kinds:
            continue

        events.append(
            MovementEvent(
                warehouse_id=line.goods_receipt.destination_warehouse_id,
                project_id=line.goods_receipt.project_id,
                item_kind=kind,
                item_id=target.id,
                group_id=target.group_id if target.group_id else None,
                unit_code=(
                    target.default_unit.short_name
                    if target.default_unit_id
                    else None
                ),
                posted_at=line.goods_receipt.posted_at,
                qty_delta=line.qty,
                document_type="GoodsReceipt",
                document_id=line.goods_receipt_id,
                document_number=line.goods_receipt.number,
                document_date=(
                    line.goods_receipt.posted_at.date()
                    if line.goods_receipt.posted_at
                    else line.goods_receipt.receipt_date
                ),
            )
        )

    return events
```

У `stock_movements.py` додати виклик:

```python
from apps.reports.services.movements_source import (
    extract_goodsreceipt_movements,
    extract_stockreceipt_movements,
    MovementEvent,
)


def query_movements(...) -> list[MovementEvent]:
    events: list[MovementEvent] = []
    common = dict(
        period_from=period_from,
        period_to=period_to,
        project_ids=project_ids,
        warehouse_ids=warehouse_ids,
        item_kinds=item_kinds,
    )
    events.extend(extract_stockreceipt_movements(**common))
    events.extend(extract_goodsreceipt_movements(**common))
    return events
```

- [ ] **Step 4: Run — passes**

```bash
docker compose exec backend uv run pytest apps/reports/tests/test_extract_goods_receipts.py -v
```

Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/apps/reports/services backend/apps/reports/tests/test_extract_goods_receipts.py
git commit -m "feat(reports): extract stock movements from posted GoodsReceipt"
```

---

## Task 6: Extract movements from `Transfer`

`Transfer` дає ДВА event-и на лінію: `-qty` для `source_warehouse`, `+qty` для `destination_warehouse`.

**Files:**
- Modify: `backend/apps/reports/services/movements_source.py`
- Modify: `backend/apps/reports/services/stock_movements.py`
- Create: `backend/apps/reports/tests/test_extract_transfers.py`

- [ ] **Step 1: Failing test**

`backend/apps/reports/tests/test_extract_transfers.py`:

```python
from datetime import date

import pytest

from apps.warehouse.models import Transfer, TransferLine
from apps.warehouse.services.transfer import post_transfer
from apps.inventory.models import StockReceipt, StockReceiptLine, MaterialStockLot
from apps.inventory.services.receipts import post_receipt
from apps.reports.services.movements_source import extract_transfer_movements


@pytest.fixture
def existing_msl(project_a, material_sheet, warehouse_main, admin_user):
    """Create a posted SR to have MSL in warehouse_main."""
    sr = StockReceipt.objects.create(
        project=project_a,
        destination_warehouse=warehouse_main,
        title="Seed",
        created_by=admin_user,
    )
    StockReceiptLine.objects.create(
        receipt=sr,
        line_type="material",
        material=material_sheet,
        quantity=10,
        length_mm=6000,
    )
    post_receipt(sr.id, actor=admin_user)
    return MaterialStockLot.objects.get(
        material=material_sheet, warehouse=warehouse_main
    )


@pytest.mark.django_db
def test_posted_transfer_yields_two_events(
    existing_msl, warehouse_global, admin_user
):
    transfer = Transfer.objects.create(
        source_warehouse=existing_msl.warehouse,
        destination_warehouse=warehouse_global,
        transfer_date=date(2026, 3, 1),
        created_by=admin_user,
    )
    TransferLine.objects.create(
        transfer=transfer,
        material_stock_lot=existing_msl,
        quantity=3,
    )
    post_transfer(transfer.id, actor=admin_user)

    events = extract_transfer_movements(
        period_from=date(2026, 1, 1),
        period_to=date(2026, 12, 31),
    )
    assert len(events) == 2
    out_event = next(e for e in events if e.qty_delta < 0)
    in_event = next(e for e in events if e.qty_delta > 0)
    assert out_event.warehouse_id == existing_msl.warehouse_id
    assert out_event.qty_delta == -3
    assert in_event.warehouse_id == warehouse_global.id
    assert in_event.qty_delta == 3
    assert out_event.item_kind == in_event.item_kind == "material_raw"
    assert out_event.document_type == "Transfer"


@pytest.mark.django_db
def test_draft_transfer_skipped(existing_msl, warehouse_global, admin_user):
    transfer = Transfer.objects.create(
        source_warehouse=existing_msl.warehouse,
        destination_warehouse=warehouse_global,
        transfer_date=date(2026, 3, 1),
        created_by=admin_user,
    )
    TransferLine.objects.create(
        transfer=transfer,
        material_stock_lot=existing_msl,
        quantity=3,
    )
    # NOT posted

    events = extract_transfer_movements(
        period_from=date(2026, 1, 1),
        period_to=date(2026, 12, 31),
    )
    assert events == []
```

- [ ] **Step 2: Run — fails**

```bash
docker compose exec backend uv run pytest apps/reports/tests/test_extract_transfers.py -v
```

Expected: ImportError.

- [ ] **Step 3: Implement**

У `movements_source.py`:

```python
from apps.warehouse.models import TransferLine


def extract_transfer_movements(
    *,
    period_from: date,
    period_to: date,
    project_ids: list[int] | None = None,
    warehouse_ids: list[int] | None = None,
    item_kinds: list[ItemKind] | None = None,
) -> list[MovementEvent]:
    """Movements from POSTED Transfer — two events per line (out + in)."""
    qs = (
        TransferLine.objects.filter(
            transfer__status="posted",
            transfer__posted_at__date__gte=period_from,
            transfer__posted_at__date__lte=period_to,
        )
        .select_related(
            "transfer",
            "transfer__source_warehouse",
            "transfer__destination_warehouse",
            "material_stock_lot",
            "material_stock_lot__material",
            "material_stock_lot__material__group",
            "material_stock_lot__material__default_unit",
            "material_stock_lot__project",
            "material_stock_item",
            "material_stock_item__material",
            "material_stock_item__material__group",
            "material_stock_item__material__default_unit",
            "material_stock_item__project",
        )
    )
    if warehouse_ids is not None:
        qs = qs.filter(
            Q(transfer__source_warehouse_id__in=warehouse_ids)
            | Q(transfer__destination_warehouse_id__in=warehouse_ids)
        )

    events: list[MovementEvent] = []
    for line in qs:
        if line.material_stock_lot_id:
            kind: ItemKind = "material_raw"
            target_material = line.material_stock_lot.material
            target_project_id = line.material_stock_lot.project_id
            target_item_id = target_material.id
        elif line.material_stock_item_id:
            kind = "material_remnant"
            target_material = line.material_stock_item.material
            target_project_id = line.material_stock_item.project_id
            target_item_id = target_material.id
        else:
            continue

        if item_kinds is not None and kind not in item_kinds:
            continue
        if project_ids is not None and target_project_id not in project_ids:
            continue

        unit_code = (
            target_material.default_unit.short_name
            if target_material.default_unit_id
            else None
        )
        group_id = (
            target_material.group_id if target_material.group_id else None
        )
        common_kwargs = dict(
            project_id=target_project_id,
            item_kind=kind,
            item_id=target_item_id,
            group_id=group_id,
            unit_code=unit_code,
            posted_at=line.transfer.posted_at,
            document_type="Transfer",
            document_id=line.transfer_id,
            document_number=line.transfer.number,
            document_date=(
                line.transfer.posted_at.date()
                if line.transfer.posted_at
                else line.transfer.transfer_date
            ),
        )
        # OUT from source
        events.append(
            MovementEvent(
                warehouse_id=line.transfer.source_warehouse_id,
                qty_delta=-line.quantity,
                **common_kwargs,
            )
        )
        # IN to destination
        events.append(
            MovementEvent(
                warehouse_id=line.transfer.destination_warehouse_id,
                qty_delta=line.quantity,
                **common_kwargs,
            )
        )

    return events
```

У `stock_movements.py` додати виклик у послідовність `events.extend(extract_transfer_movements(**common))`.

- [ ] **Step 4: Run — passes**

```bash
docker compose exec backend uv run pytest apps/reports/tests/test_extract_transfers.py -v
```

Expected: 2 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/apps/reports/services backend/apps/reports/tests/test_extract_transfers.py
git commit -m "feat(reports): extract stock movements from posted Transfer (out + in)"
```

---

## Task 7: Extract movements from `MaterialIssueNote`

`MIN` дає `-qty` для `source_warehouse` (видача у виробництво).

**Files:**
- Modify: `backend/apps/reports/services/movements_source.py`
- Modify: `backend/apps/reports/services/stock_movements.py`
- Create: `backend/apps/reports/tests/test_extract_issues.py`

- [ ] **Step 1: Failing test**

`backend/apps/reports/tests/test_extract_issues.py`:

```python
from datetime import date

import pytest

from apps.inventory.models import StockReceipt, StockReceiptLine, MaterialStockLot
from apps.inventory.services.receipts import post_receipt
from apps.workorders.models import MaterialIssueNote, MaterialIssueNoteLine
from apps.workorders.services.material_issue import post_material_issue
from apps.reports.services.movements_source import extract_min_movements


@pytest.fixture
def msl_for_min(project_a, material_sheet, warehouse_main, admin_user):
    sr = StockReceipt.objects.create(
        project=project_a,
        destination_warehouse=warehouse_main,
        title="Seed",
        created_by=admin_user,
    )
    StockReceiptLine.objects.create(
        receipt=sr,
        line_type="material",
        material=material_sheet,
        quantity=10,
        length_mm=6000,
    )
    post_receipt(sr.id, actor=admin_user)
    return MaterialStockLot.objects.get(
        material=material_sheet, warehouse=warehouse_main
    )


@pytest.mark.django_db
def test_posted_min_produces_negative_event(
    msl_for_min, project_a, warehouse_main, admin_user
):
    min_note = MaterialIssueNote.objects.create(
        project=project_a,
        issue_date=date(2026, 3, 10),
        storekeeper=admin_user,
        recipient=admin_user,
        source_warehouse=warehouse_main,
        created_by=admin_user,
    )
    MaterialIssueNoteLine.objects.create(
        note=min_note,
        material_stock_lot=msl_for_min,
        qty_issued=4,
    )
    post_material_issue(min_note.id, actor=admin_user)

    events = extract_min_movements(
        period_from=date(2026, 1, 1),
        period_to=date(2026, 12, 31),
    )
    assert len(events) == 1
    ev = events[0]
    assert ev.warehouse_id == warehouse_main.id
    assert ev.qty_delta == -4
    assert ev.item_kind == "material_raw"
    assert ev.document_type == "MaterialIssueNote"
```

- [ ] **Step 2: Run — fails**

- [ ] **Step 3: Implement**

У `movements_source.py`:

```python
from apps.workorders.models import MaterialIssueNoteLine


def extract_min_movements(
    *,
    period_from: date,
    period_to: date,
    project_ids: list[int] | None = None,
    warehouse_ids: list[int] | None = None,
    item_kinds: list[ItemKind] | None = None,
) -> list[MovementEvent]:
    """Movements from POSTED MaterialIssueNote — always negative (issue to shop)."""

    qs = (
        MaterialIssueNoteLine.objects.filter(
            note__status="posted",
            note__posted_at__date__gte=period_from,
            note__posted_at__date__lte=period_to,
        )
        .select_related(
            "note",
            "note__source_warehouse",
            "note__project",
            "material_stock_lot__material",
            "material_stock_lot__material__group",
            "material_stock_lot__material__default_unit",
            "material_stock_item__material",
            "material_stock_item__material__group",
            "material_stock_item__material__default_unit",
            "stock_item__part",
            "stock_item__part__group",
            "stock_item__part__default_unit",
            "stock_item__assembly",
            "stock_item__assembly__group",
            "stock_item__assembly__default_unit",
        )
    )
    if warehouse_ids is not None:
        qs = qs.filter(note__source_warehouse_id__in=warehouse_ids)
    if project_ids is not None:
        qs = qs.filter(note__project_id__in=project_ids)

    events: list[MovementEvent] = []
    for line in qs:
        if line.material_stock_lot_id:
            kind: ItemKind = "material_raw"
            target = line.material_stock_lot.material
            target_id = target.id
        elif line.material_stock_item_id:
            kind = "material_remnant"
            target = line.material_stock_item.material
            target_id = target.id
        elif line.stock_item_id:
            si = line.stock_item
            if si.item_kind == "part":
                kind = "part"
                target = si.part
            else:
                kind = "assembly"
                target = si.assembly
            target_id = target.id
        else:
            continue

        if item_kinds is not None and kind not in item_kinds:
            continue

        events.append(
            MovementEvent(
                warehouse_id=line.note.source_warehouse_id,
                project_id=line.note.project_id,
                item_kind=kind,
                item_id=target_id,
                group_id=target.group_id if target.group_id else None,
                unit_code=(
                    target.default_unit.short_name
                    if target.default_unit_id
                    else None
                ),
                posted_at=line.note.posted_at,
                qty_delta=-line.qty_issued,
                document_type="MaterialIssueNote",
                document_id=line.note_id,
                document_number=line.note.number,
                document_date=(
                    line.note.posted_at.date()
                    if line.note.posted_at
                    else line.note.issue_date
                ),
            )
        )

    return events
```

Додати у `query_movements`:

```python
events.extend(extract_min_movements(**common))
```

- [ ] **Step 4: Run — passes**

- [ ] **Step 5: Commit**

```bash
git add backend/apps/reports/services backend/apps/reports/tests/test_extract_issues.py
git commit -m "feat(reports): extract stock movements from posted MaterialIssueNote"
```

---

## Task 8: Group filter — `group_ids` параметр

Доти filter `group_ids` ігнорувався. Тепер фільтруємо у всіх 4 extract-функціях.

**Files:**
- Modify: `backend/apps/reports/services/movements_source.py`
- Create: `backend/apps/reports/tests/test_group_filter.py`

- [ ] **Step 1: Failing test**

`backend/apps/reports/tests/test_group_filter.py`:

```python
from datetime import date

import pytest

from apps.bom.models import NomenclatureGroup
from apps.inventory.models import StockReceipt, StockReceiptLine
from apps.inventory.services.receipts import post_receipt
from apps.reports.services.stock_movements import query_movements


@pytest.fixture
def group_sheet(db):
    return NomenclatureGroup.objects.create(code="GRP-SHEET", name="Лист")


@pytest.fixture
def group_rebar(db):
    return NomenclatureGroup.objects.create(code="GRP-REBAR", name="Арматура")


@pytest.fixture
def material_sheet_grouped(db, uom_sqm, group_sheet):
    from apps.catalog.models import Material
    return Material.objects.create(
        code="MAT-S",
        name="Лист 10мм",
        default_unit=uom_sqm,
        group=group_sheet,
    )


@pytest.fixture
def material_rebar_grouped(db, uom_t, group_rebar):
    from apps.catalog.models import Material
    return Material.objects.create(
        code="MAT-R",
        name="Арматура 12мм",
        default_unit=uom_t,
        group=group_rebar,
    )


@pytest.mark.django_db
def test_group_filter_includes_only_matching(
    project_a,
    warehouse_main,
    admin_user,
    material_sheet_grouped,
    material_rebar_grouped,
    group_sheet,
):
    sr = StockReceipt.objects.create(
        project=project_a,
        destination_warehouse=warehouse_main,
        title="Mixed",
        created_by=admin_user,
    )
    StockReceiptLine.objects.create(
        receipt=sr, line_type="material",
        material=material_sheet_grouped, quantity=2, length_mm=6000,
    )
    StockReceiptLine.objects.create(
        receipt=sr, line_type="material",
        material=material_rebar_grouped, quantity=5, length_mm=6000,
    )
    post_receipt(sr.id, actor=admin_user)

    events = query_movements(
        period_from=date(2026, 1, 1),
        period_to=date(2026, 12, 31),
        group_ids=[group_sheet.id],
    )
    assert len(events) == 1
    assert events[0].item_id == material_sheet_grouped.id
```

- [ ] **Step 2: Run — fails (extra rebar event sneaks through)**

- [ ] **Step 3: Add group_ids filter to all 4 extract functions**

У кожній з `extract_stockreceipt_movements`, `extract_goodsreceipt_movements`, `extract_transfer_movements`, `extract_min_movements` після основних фільтрів додати:

```python
if group_ids is not None:
    # SR/GR: filter via line.material/part/assembly__group_id
    qs = qs.filter(
        Q(material__group_id__in=group_ids)
        | Q(part__group_id__in=group_ids)
        | Q(assembly__group_id__in=group_ids)
    )
```

Для Transfer (target через material_stock_lot/item):
```python
if group_ids is not None:
    qs = qs.filter(
        Q(material_stock_lot__material__group_id__in=group_ids)
        | Q(material_stock_item__material__group_id__in=group_ids)
    )
```

Для MIN (target через 3 polymorphic FK):
```python
if group_ids is not None:
    qs = qs.filter(
        Q(material_stock_lot__material__group_id__in=group_ids)
        | Q(material_stock_item__material__group_id__in=group_ids)
        | Q(stock_item__part__group_id__in=group_ids)
        | Q(stock_item__assembly__group_id__in=group_ids)
    )
```

Також додати `group_ids` до сигнатури кожної функції і прокинути з `query_movements`.

- [ ] **Step 4: Run — passes**

- [ ] **Step 5: Commit**

```bash
git add backend/apps/reports/services backend/apps/reports/tests/test_group_filter.py
git commit -m "feat(reports): support group_ids filter across all movement sources"
```

---

## Task 9: Aggregator — preset `by_warehouse`

Перетворює flat `list[MovementEvent]` на hierarchical `list[StockMovementsRow]` з рівнями: warehouse → group → material/part/assembly → document.

**Files:**
- Create: `backend/apps/reports/services/movements_aggregator.py`
- Create: `backend/apps/reports/tests/test_aggregator_by_warehouse.py`

- [ ] **Step 1: Failing test**

`backend/apps/reports/tests/test_aggregator_by_warehouse.py`:

```python
from datetime import datetime, timezone
from decimal import Decimal

from apps.reports.services.movements_source import MovementEvent
from apps.reports.services.movements_aggregator import aggregate_by_preset


def _make_event(**kw):
    defaults = dict(
        warehouse_id=1,
        project_id=10,
        item_kind="material_raw",
        item_id=100,
        group_id=200,
        unit_code="м²",
        posted_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
        qty_delta=5,
        document_type="StockReceipt",
        document_id=1000,
        document_number="KOZA-SR-0001",
        document_date=datetime(2026, 3, 1).date(),
    )
    defaults.update(kw)
    return MovementEvent(**defaults)


def test_empty_events_yields_empty_rows():
    rows = aggregate_by_preset([], preset="by_warehouse",
        warehouse_labels={}, project_labels={}, group_labels={}, item_labels={})
    assert rows == []


def test_single_event_yields_4_level_tree():
    ev = _make_event(qty_delta=5)
    rows = aggregate_by_preset(
        [ev],
        preset="by_warehouse",
        warehouse_labels={1: "Козівка"},
        project_labels={10: "Проєкт A"},
        group_labels={200: "Лист"},
        item_labels={(("material_raw", 100)): "Лист 10мм"},
    )

    levels = [r.level for r in rows]
    types = [r.group_type for r in rows]
    assert levels == [0, 1, 2, 3]
    assert types == ["warehouse", "nomenclature_group", "material", "document"]

    # Receipt aggregated upward
    assert rows[0].receipt_qty == Decimal("5")
    assert rows[0].issue_qty == Decimal("0")
    assert rows[0].closing_balance == Decimal("5")
    # Document leaf has drill_url
    assert rows[3].drill_url is not None
    assert "stock-receipts" in rows[3].drill_url


def test_two_warehouses_separate_branches():
    ev1 = _make_event(warehouse_id=1, qty_delta=5)
    ev2 = _make_event(warehouse_id=2, qty_delta=8, document_id=2000)
    rows = aggregate_by_preset(
        [ev1, ev2],
        preset="by_warehouse",
        warehouse_labels={1: "Wh1", 2: "Wh2"},
        project_labels={10: "P"},
        group_labels={200: "G"},
        item_labels={(("material_raw", 100)): "I"},
    )
    wh_rows = [r for r in rows if r.group_type == "warehouse"]
    assert len(wh_rows) == 2
    assert {r.label for r in wh_rows} == {"Wh1", "Wh2"}
```

- [ ] **Step 2: Run — fails**

- [ ] **Step 3: Implement aggregator (by_warehouse only for now)**

`backend/apps/reports/services/movements_aggregator.py`:

```python
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any

from apps.reports.schemas import (
    GroupType,
    Preset,
    StockMovementsRow,
)
from apps.reports.services.movements_source import MovementEvent

# Drill-down URL templates per document_type. Frontend uses these as-is.
DRILL_URL_TEMPLATES: dict[str, str] = {
    "StockReceipt": "/stock-receipts/{id}",
    "GoodsReceipt": "/goods-receipts/{id}",
    "Transfer": "/transfers/{id}",
    "MaterialIssueNote": "/material-issues/{id}",
}


def _drill_url(document_type: str, document_id: int) -> str:
    return DRILL_URL_TEMPLATES[document_type].format(id=document_id)


def _kind_to_group_type(kind: str) -> GroupType:
    return {
        "material_raw": "material",
        "material_remnant": "material",
        "part": "part",
        "assembly": "assembly",
    }[kind]


def _agg_unit(units: set[str | None]) -> str | None:
    """If all underlying events share one unit, expose it. Else None (heterogeneous)."""
    units = {u for u in units if u is not None}
    if len(units) == 1:
        return units.pop()
    return None


def aggregate_by_preset(
    events: list[MovementEvent],
    *,
    preset: Preset,
    warehouse_labels: dict[int, str],
    project_labels: dict[int, str],
    group_labels: dict[int, str],
    item_labels: dict[tuple[str, int], str],
) -> list[StockMovementsRow]:
    if preset == "by_warehouse":
        return _aggregate_by_warehouse(
            events, warehouse_labels, group_labels, item_labels
        )
    raise NotImplementedError(f"Preset {preset!r} not yet implemented")


def _aggregate_by_warehouse(
    events: list[MovementEvent],
    warehouse_labels: dict[int, str],
    group_labels: dict[int, str],
    item_labels: dict[tuple[str, int], str],
) -> list[StockMovementsRow]:
    """Hierarchy: warehouse → group → material/part/assembly → document.

    Events with the same (warehouse, group, item_kind, item_id) collapse
    to one leaf-parent; per-document children are individual rows.
    """
    # nested dict: wh -> group_id -> (kind, item_id) -> list[event]
    tree: dict[int, dict[int | None, dict[tuple[str, int], list[MovementEvent]]]] = (
        defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    )
    for ev in events:
        tree[ev.warehouse_id][ev.group_id][(ev.item_kind, ev.item_id)].append(ev)

    rows: list[StockMovementsRow] = []
    for wh_id in sorted(tree.keys(), key=lambda i: warehouse_labels.get(i, "")):
        wh_events: list[MovementEvent] = []
        groups = tree[wh_id]
        for g_id, items in groups.items():
            for evs in items.values():
                wh_events.extend(evs)

        rows.append(_summary_row(
            level=0,
            group_type="warehouse",
            group_id=wh_id,
            label=warehouse_labels.get(wh_id, f"#{wh_id}"),
            events=wh_events,
        ))

        for g_id in sorted(groups.keys(), key=lambda i: group_labels.get(i, "") if i else ""):
            g_events: list[MovementEvent] = []
            items = groups[g_id]
            for evs in items.values():
                g_events.extend(evs)
            rows.append(_summary_row(
                level=1,
                group_type="nomenclature_group",
                group_id=g_id,
                label=group_labels.get(g_id, "(без групи)") if g_id else "(без групи)",
                events=g_events,
            ))
            for (kind, item_id), evs in sorted(
                items.items(),
                key=lambda kv: item_labels.get(kv[0], ""),
            ):
                rows.append(_summary_row(
                    level=2,
                    group_type=_kind_to_group_type(kind),
                    group_id=item_id,
                    label=item_labels.get((kind, item_id), f"#{item_id}"),
                    events=evs,
                ))
                # document-level leaves
                for ev in sorted(evs, key=lambda e: (e.document_date, e.document_id)):
                    rows.append(StockMovementsRow(
                        level=3,
                        group_type="document",
                        group_id=ev.document_id,
                        label=f"{ev.document_number} від {ev.document_date.strftime('%d.%m.%Y')}",
                        unit_code=ev.unit_code,
                        receipt_qty=Decimal(max(ev.qty_delta, 0)),
                        issue_qty=Decimal(max(-ev.qty_delta, 0)),
                        closing_balance=Decimal(ev.qty_delta),
                        drill_url=_drill_url(ev.document_type, ev.document_id),
                    ))
    return rows


def _summary_row(
    *,
    level: int,
    group_type: GroupType,
    group_id: int | None,
    label: str,
    events: list[MovementEvent],
) -> StockMovementsRow:
    receipt = sum((e.qty_delta for e in events if e.qty_delta > 0), 0)
    issue = sum((-e.qty_delta for e in events if e.qty_delta < 0), 0)
    closing = receipt - issue
    return StockMovementsRow(
        level=level,
        group_type=group_type,
        group_id=group_id,
        label=label,
        unit_code=_agg_unit({e.unit_code for e in events}),
        receipt_qty=Decimal(receipt),
        issue_qty=Decimal(issue),
        closing_balance=Decimal(closing),
        drill_url=None,
    )
```

- [ ] **Step 4: Run — passes**

```bash
docker compose exec backend uv run pytest apps/reports/tests/test_aggregator_by_warehouse.py -v
```

Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/apps/reports/services/movements_aggregator.py backend/apps/reports/tests/test_aggregator_by_warehouse.py
git commit -m "feat(reports): aggregate movements by_warehouse preset (4-level tree)"
```

---

## Task 10: Aggregator — preset `by_material`

Hierarchy: group → material/part/assembly → warehouse → document.

**Files:**
- Modify: `backend/apps/reports/services/movements_aggregator.py`
- Create: `backend/apps/reports/tests/test_aggregator_by_material.py`

- [ ] **Step 1: Failing test**

`backend/apps/reports/tests/test_aggregator_by_material.py`:

```python
from datetime import datetime, timezone

from apps.reports.services.movements_source import MovementEvent
from apps.reports.services.movements_aggregator import aggregate_by_preset


def _ev(**kw):
    defaults = dict(
        warehouse_id=1, project_id=10,
        item_kind="material_raw", item_id=100, group_id=200,
        unit_code="м²", posted_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
        qty_delta=5, document_type="StockReceipt", document_id=1000,
        document_number="KOZA-SR-0001", document_date=datetime(2026, 3, 1).date(),
    )
    defaults.update(kw)
    return MovementEvent(**defaults)


def test_by_material_groups_under_one_material_across_warehouses():
    ev1 = _ev(warehouse_id=1, qty_delta=5)
    ev2 = _ev(warehouse_id=2, qty_delta=3, document_id=1001)
    rows = aggregate_by_preset(
        [ev1, ev2], preset="by_material",
        warehouse_labels={1: "WhA", 2: "WhB"},
        project_labels={},
        group_labels={200: "Лист"},
        item_labels={(("material_raw", 100)): "Лист 10мм"},
    )
    levels = [r.level for r in rows]
    types = [r.group_type for r in rows]
    assert levels[:3] == [0, 1, 2]
    assert types[0] == "nomenclature_group"
    assert types[1] == "material"
    assert types[2] == "warehouse"
    # one material, two warehouses, two docs
    wh_rows = [r for r in rows if r.group_type == "warehouse"]
    assert len(wh_rows) == 2
```

- [ ] **Step 2: Run — fails (NotImplementedError)**

- [ ] **Step 3: Implement `_aggregate_by_material`**

У `movements_aggregator.py` додати функцію (схожа структура, інший порядок ключів) і змінити dispatcher:

```python
def aggregate_by_preset(...) -> list[StockMovementsRow]:
    if preset == "by_warehouse":
        return _aggregate_by_warehouse(...)
    if preset == "by_material":
        return _aggregate_by_material(...)
    raise NotImplementedError(...)


def _aggregate_by_material(
    events: list[MovementEvent],
    warehouse_labels: dict[int, str],
    group_labels: dict[int, str],
    item_labels: dict[tuple[str, int], str],
) -> list[StockMovementsRow]:
    """Hierarchy: group → item → warehouse → document."""
    tree: dict[int | None, dict[tuple[str, int], dict[int, list[MovementEvent]]]] = (
        defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    )
    for ev in events:
        tree[ev.group_id][(ev.item_kind, ev.item_id)][ev.warehouse_id].append(ev)

    rows: list[StockMovementsRow] = []
    for g_id in sorted(
        tree.keys(),
        key=lambda i: group_labels.get(i, "") if i else "",
    ):
        items = tree[g_id]
        g_events: list[MovementEvent] = []
        for whs in items.values():
            for evs in whs.values():
                g_events.extend(evs)
        rows.append(_summary_row(
            level=0,
            group_type="nomenclature_group",
            group_id=g_id,
            label=group_labels.get(g_id, "(без групи)") if g_id else "(без групи)",
            events=g_events,
        ))
        for (kind, item_id), warehouses in sorted(
            items.items(), key=lambda kv: item_labels.get(kv[0], "")
        ):
            item_events: list[MovementEvent] = []
            for evs in warehouses.values():
                item_events.extend(evs)
            rows.append(_summary_row(
                level=1,
                group_type=_kind_to_group_type(kind),
                group_id=item_id,
                label=item_labels.get((kind, item_id), f"#{item_id}"),
                events=item_events,
            ))
            for wh_id, evs in sorted(
                warehouses.items(),
                key=lambda kv: warehouse_labels.get(kv[0], ""),
            ):
                rows.append(_summary_row(
                    level=2,
                    group_type="warehouse",
                    group_id=wh_id,
                    label=warehouse_labels.get(wh_id, f"#{wh_id}"),
                    events=evs,
                ))
                for ev in sorted(evs, key=lambda e: (e.document_date, e.document_id)):
                    rows.append(StockMovementsRow(
                        level=3,
                        group_type="document",
                        group_id=ev.document_id,
                        label=f"{ev.document_number} від {ev.document_date.strftime('%d.%m.%Y')}",
                        unit_code=ev.unit_code,
                        receipt_qty=Decimal(max(ev.qty_delta, 0)),
                        issue_qty=Decimal(max(-ev.qty_delta, 0)),
                        closing_balance=Decimal(ev.qty_delta),
                        drill_url=_drill_url(ev.document_type, ev.document_id),
                    ))
    return rows
```

- [ ] **Step 4: Run — passes**

- [ ] **Step 5: Commit**

```bash
git add backend/apps/reports/services/movements_aggregator.py backend/apps/reports/tests/test_aggregator_by_material.py
git commit -m "feat(reports): aggregate movements by_material preset"
```

---

## Task 11: Aggregator — preset `by_project`

Hierarchy: project → warehouse → group → item → document. `project_id=None` йде у спец-групу «Без проєкту».

**Files:**
- Modify: `backend/apps/reports/services/movements_aggregator.py`
- Create: `backend/apps/reports/tests/test_aggregator_by_project.py`

- [ ] **Step 1: Failing test**

`backend/apps/reports/tests/test_aggregator_by_project.py`:

```python
from datetime import datetime, timezone

from apps.reports.services.movements_source import MovementEvent
from apps.reports.services.movements_aggregator import aggregate_by_preset


def _ev(**kw):
    defaults = dict(
        warehouse_id=1, project_id=10,
        item_kind="material_raw", item_id=100, group_id=200,
        unit_code="м²", posted_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
        qty_delta=5, document_type="StockReceipt", document_id=1000,
        document_number="KOZA-SR-0001", document_date=datetime(2026, 3, 1).date(),
    )
    defaults.update(kw)
    return MovementEvent(**defaults)


def test_null_project_renders_special_group():
    ev1 = _ev(project_id=10, qty_delta=5)
    ev2 = _ev(project_id=None, qty_delta=3, document_id=1001)
    rows = aggregate_by_preset(
        [ev1, ev2], preset="by_project",
        warehouse_labels={1: "Wh"}, project_labels={10: "Проєкт A"},
        group_labels={200: "Лист"},
        item_labels={(("material_raw", 100)): "Лист"},
    )
    project_rows = [r for r in rows if r.group_type == "project"]
    labels = {r.label for r in project_rows}
    assert "Проєкт A" in labels
    assert "Без проєкту" in labels
```

- [ ] **Step 2: Run — fails**

- [ ] **Step 3: Implement `_aggregate_by_project`**

Hierarchy: project (0) → warehouse (1) → group (2) → item (3) → document (4). 5-level дерево. Реалізація аналогічна попереднім, додати у dispatcher.

```python
def _aggregate_by_project(...):
    """Hierarchy: project → warehouse → group → item → document."""
    tree = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(list))))
    for ev in events:
        tree[ev.project_id][ev.warehouse_id][ev.group_id][(ev.item_kind, ev.item_id)].append(ev)

    rows = []
    for p_id in sorted(
        tree.keys(),
        key=lambda i: (i is None, project_labels.get(i, "")) if i else (True, ""),
    ):
        # ... emit project row (level=0, label="Без проєкту" if p_id is None)
        # ... recurse: warehouse (1), group (2), item (3), document (4)
    return rows
```

(Повна імплементація — рекурсивно за зразком попередніх з 5 рівнями замість 4.)

- [ ] **Step 4: Run — passes**

- [ ] **Step 5: Commit**

```bash
git add backend/apps/reports/services/movements_aggregator.py backend/apps/reports/tests/test_aggregator_by_project.py
git commit -m "feat(reports): aggregate movements by_project preset with null-project group"
```

---

## Task 12: Heterogeneous-unit aggregation test

Перевірити що коли під одним вузлом — рядки з різними одиницями, агрегатна `unit_code = None` і числа сховані (показуються лише per-leaf).

**Files:**
- Create: `backend/apps/reports/tests/test_aggregator_heterogeneous_units.py`

- [ ] **Step 1: Failing test**

```python
from datetime import datetime, timezone

from apps.reports.services.movements_source import MovementEvent
from apps.reports.services.movements_aggregator import aggregate_by_preset


def _ev(**kw):
    defaults = dict(
        warehouse_id=1, project_id=10, item_kind="material_raw",
        item_id=100, group_id=200, unit_code="м²",
        posted_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
        qty_delta=5, document_type="StockReceipt", document_id=1000,
        document_number="N1", document_date=datetime(2026, 3, 1).date(),
    )
    defaults.update(kw)
    return MovementEvent(**defaults)


def test_warehouse_with_mixed_units_has_no_unit_at_aggregate():
    ev_sqm = _ev(unit_code="м²", item_id=100)
    ev_t = _ev(unit_code="т", item_id=101, document_id=1001)
    rows = aggregate_by_preset(
        [ev_sqm, ev_t], preset="by_warehouse",
        warehouse_labels={1: "Wh"}, project_labels={},
        group_labels={200: "G"},
        item_labels={
            ("material_raw", 100): "Лист",
            ("material_raw", 101): "Арматура",
        },
    )
    warehouse_row = next(r for r in rows if r.level == 0)
    assert warehouse_row.unit_code is None

    # leaf rows preserve unit
    leafs = [r for r in rows if r.group_type == "document"]
    assert {l.unit_code for l in leafs} == {"м²", "т"}
```

- [ ] **Step 2: Run — passes (логіка `_agg_unit` вже існує з Task 9). Just confirm.**

```bash
docker compose exec backend uv run pytest apps/reports/tests/test_aggregator_heterogeneous_units.py -v
```

- [ ] **Step 3: Commit**

```bash
git add backend/apps/reports/tests/test_aggregator_heterogeneous_units.py
git commit -m "test(reports): verify heterogeneous-unit aggregation hides unit at parent"
```

---

## Task 13: Top-level service `generate_stock_movements_report`

Об'єднує `query_movements` + label collection + `aggregate_by_preset` у єдину функцію для API.

**Files:**
- Modify: `backend/apps/reports/services/stock_movements.py`
- Create: `backend/apps/reports/tests/test_generate_report.py`

- [ ] **Step 1: Failing test**

```python
from datetime import date

import pytest

from apps.inventory.models import StockReceipt, StockReceiptLine
from apps.inventory.services.receipts import post_receipt
from apps.reports.schemas import StockMovementsFilter
from apps.reports.services.stock_movements import generate_stock_movements_report


@pytest.mark.django_db
def test_end_to_end_report(
    project_a, material_sheet, warehouse_main, admin_user
):
    sr = StockReceipt.objects.create(
        project=project_a, destination_warehouse=warehouse_main,
        title="Seed", created_by=admin_user,
    )
    StockReceiptLine.objects.create(
        receipt=sr, line_type="material", material=material_sheet,
        quantity=5, length_mm=6000,
    )
    post_receipt(sr.id, actor=admin_user)

    out = generate_stock_movements_report(
        StockMovementsFilter(
            period_from=date(2026, 1, 1),
            period_to=date(2026, 12, 31),
            preset="by_warehouse",
        )
    )
    assert out.preset == "by_warehouse"
    assert len(out.rows) >= 1
    wh_row = next(r for r in out.rows if r.group_type == "warehouse")
    assert wh_row.label == warehouse_main.name
    assert wh_row.receipt_qty == 5
```

- [ ] **Step 2: Run — fails (function doesn't exist)**

- [ ] **Step 3: Implement**

`stock_movements.py`:

```python
from __future__ import annotations

from datetime import datetime, timezone

from django.utils import timezone as django_tz

from apps.bom.models import NomenclatureGroup, Project
from apps.catalog.models import Material
from apps.bom.models import Part, Assembly
from apps.warehouse.models import Warehouse
from apps.reports.schemas import (
    PeriodOut,
    StockMovementsFilter,
    StockMovementsReportOut,
)
from apps.reports.services.movements_aggregator import aggregate_by_preset
from apps.reports.services.movements_source import (
    MovementEvent,
    extract_goodsreceipt_movements,
    extract_min_movements,
    extract_stockreceipt_movements,
    extract_transfer_movements,
)


def query_movements(...) -> list[MovementEvent]:
    # ... (existing)


def _collect_labels(events: list[MovementEvent]) -> dict[str, dict]:
    """Bulk-fetch human labels for warehouses, projects, groups, items
    referenced in events. Returns dict of label-maps for aggregator."""
    wh_ids = {e.warehouse_id for e in events}
    proj_ids = {e.project_id for e in events if e.project_id is not None}
    group_ids = {e.group_id for e in events if e.group_id is not None}
    material_ids = {e.item_id for e in events if e.item_kind in ("material_raw", "material_remnant")}
    part_ids = {e.item_id for e in events if e.item_kind == "part"}
    assembly_ids = {e.item_id for e in events if e.item_kind == "assembly"}

    warehouse_labels = dict(
        Warehouse.objects.filter(id__in=wh_ids).values_list("id", "name")
    )
    project_labels = dict(
        Project.objects.filter(id__in=proj_ids).values_list("id", "name")
    )
    group_labels = dict(
        NomenclatureGroup.objects.filter(id__in=group_ids).values_list("id", "name")
    )
    item_labels: dict[tuple[str, int], str] = {}
    for mid, name in Material.objects.filter(id__in=material_ids).values_list("id", "name"):
        item_labels[("material_raw", mid)] = name
        item_labels[("material_remnant", mid)] = name
    for pid, code, name in Part.objects.filter(id__in=part_ids).values_list("id", "code", "name"):
        item_labels[("part", pid)] = f"{code} {name}"
    for aid, code, name in Assembly.objects.filter(id__in=assembly_ids).values_list("id", "code", "name"):
        item_labels[("assembly", aid)] = f"{code} {name}"

    return dict(
        warehouse_labels=warehouse_labels,
        project_labels=project_labels,
        group_labels=group_labels,
        item_labels=item_labels,
    )


def generate_stock_movements_report(
    filt: StockMovementsFilter,
) -> StockMovementsReportOut:
    events = query_movements(
        period_from=filt.period_from,
        period_to=filt.period_to,
        project_ids=filt.project_ids,
        warehouse_ids=filt.warehouse_ids,
        item_kinds=filt.item_kinds,
        group_ids=filt.group_ids,
    )
    labels = _collect_labels(events)
    rows = aggregate_by_preset(events, preset=filt.preset, **labels)
    return StockMovementsReportOut(
        period=PeriodOut(**{"from": filt.period_from, "to": filt.period_to}),
        preset=filt.preset,
        rows=rows,
        generated_at=django_tz.now(),
    )
```

- [ ] **Step 4: Run — passes**

```bash
docker compose exec backend uv run pytest apps/reports/tests/test_generate_report.py -v
```

- [ ] **Step 5: Commit**

```bash
git add backend/apps/reports/services/stock_movements.py backend/apps/reports/tests/test_generate_report.py
git commit -m "feat(reports): top-level generate_stock_movements_report composing query + labels + aggregate"
```

---

## Task 14: API endpoint `GET /api/reports/stock-movements`

**Files:**
- Modify: `backend/apps/reports/api.py`
- Create: `backend/apps/reports/tests/test_api_stock_movements.py`

- [ ] **Step 1: Failing test**

```python
from datetime import date

import pytest
from django.test.client import Client


@pytest.mark.django_db
def test_endpoint_returns_200_and_rows(
    project_a, material_sheet, warehouse_main, admin_user, client: Client
):
    from apps.inventory.models import StockReceipt, StockReceiptLine
    from apps.inventory.services.receipts import post_receipt

    sr = StockReceipt.objects.create(
        project=project_a, destination_warehouse=warehouse_main,
        title="Seed", created_by=admin_user,
    )
    StockReceiptLine.objects.create(
        receipt=sr, line_type="material", material=material_sheet,
        quantity=5, length_mm=6000,
    )
    post_receipt(sr.id, actor=admin_user)

    client.force_login(admin_user)
    resp = client.get(
        "/api/reports/stock-movements",
        data={"period_from": "2026-01-01", "period_to": "2026-12-31"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["preset"] == "by_warehouse"
    assert any(r["group_type"] == "warehouse" for r in data["rows"])


@pytest.mark.django_db
def test_invalid_period_returns_422(client: Client, admin_user):
    client.force_login(admin_user)
    resp = client.get(
        "/api/reports/stock-movements",
        data={"period_from": "2026-12-31", "period_to": "2026-01-01"},
    )
    assert resp.status_code == 422


@pytest.mark.django_db
def test_anonymous_returns_401(client: Client):
    resp = client.get(
        "/api/reports/stock-movements",
        data={"period_from": "2026-01-01", "period_to": "2026-12-31"},
    )
    assert resp.status_code == 401
```

- [ ] **Step 2: Run — fails (endpoint not defined)**

- [ ] **Step 3: Implement endpoint**

`backend/apps/reports/api.py`:

```python
from ninja import Query, Router

from apps.reports.schemas import (
    StockMovementsFilter,
    StockMovementsReportOut,
)
from apps.reports.services.stock_movements import (
    generate_stock_movements_report,
)

router = Router(tags=["reports"])


@router.get(
    "/stock-movements",
    response=StockMovementsReportOut,
    tags=["reports"],
)
def stock_movements(request, filt: Query[StockMovementsFilter]) -> StockMovementsReportOut:
    return generate_stock_movements_report(filt)
```

- [ ] **Step 4: Run — passes**

```bash
docker compose exec backend uv run pytest apps/reports/tests/test_api_stock_movements.py -v
```

Expected: 3 passed.

- [ ] **Step 5: Verify OpenAPI exposes endpoint**

```bash
docker compose exec backend uv run python manage.py shell -c "from config.api import api; print([p for p in api.urls_namespace if 'reports' in p[0]])" || \
  curl -s http://localhost:8000/api/openapi.json | grep -o "/reports/[^\"]*" | head
```

Expected: повертає `/reports/stock-movements`.

- [ ] **Step 6: Commit**

```bash
git add backend/apps/reports/api.py backend/apps/reports/tests/test_api_stock_movements.py
git commit -m "feat(reports): expose GET /api/reports/stock-movements endpoint"
```

---

## Task 15: Backend integration test — full pipeline on seed_kozivka

Запустити фактичний report на seeded DB і впевнитися що працює без падінь.

**Files:**
- Create: `backend/apps/reports/tests/test_integration_kozivka.py` (опційно, можна замість manual verify)

- [ ] **Step 1: Manual verify**

```bash
docker compose exec backend uv run python manage.py seed_kozivka --wipe
docker compose exec backend uv run python manage.py shell <<'EOF'
from datetime import date
from apps.reports.schemas import StockMovementsFilter
from apps.reports.services.stock_movements import generate_stock_movements_report

# Кожен пресет — переконатися що не падає і повертає рядки.
for preset in ("by_warehouse", "by_material", "by_project"):
    out = generate_stock_movements_report(
        StockMovementsFilter(
            period_from=date(2026, 1, 1),
            period_to=date(2026, 12, 31),
            preset=preset,
        )
    )
    print(f"{preset}: {len(out.rows)} rows, generated at {out.generated_at}")
EOF
```

Expected: 3 рядки виводу, по одному на пресет, кожен з > 0 рядків (бо seed створює якісь документи).

Якщо seed не створює документи — створити мінімум 1 SR і 1 GR через Django shell для перевірки.

- [ ] **Step 2: Перевірити test suite повністю**

```bash
docker compose exec backend uv run pytest apps/reports -v
```

Expected: all passing.

- [ ] **Step 3: Перевірити mypy чистий**

```bash
docker compose exec backend uv run mypy apps/reports
```

Expected: `Success: no issues found`.

- [ ] **Step 4: Перевірити ruff чистий**

```bash
docker compose exec backend uv run ruff check apps/reports
```

Expected: `All checks passed!`

- [ ] **Step 5: Commit (якщо були правки після manual verify)**

---

## Task 16: Frontend — route `/reports/` index page

**Files:**
- Create: `frontend/src/routes/reports/index.tsx`

- [ ] **Step 1: Створити index route**

```tsx
import { createFileRoute, Link } from "@tanstack/react-router";

export const Route = createFileRoute("/reports/")({
  component: ReportsIndex,
});

function ReportsIndex() {
  return (
    <div className="p-6 max-w-3xl">
      <h1 className="text-2xl font-semibold mb-6">Звіти</h1>
      <div className="grid gap-4">
        <Link
          to="/reports/stock-movements"
          className="block p-4 border rounded-lg hover:bg-muted"
        >
          <h2 className="font-medium">Склад: рух і залишки</h2>
          <p className="text-sm text-muted-foreground">
            Прихід / Витрата / Закл. залишок по матеріалах, обрізках, деталях і
            вузлах. Фільтри: період, проєкт, склад, тип, група.
          </p>
        </Link>
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Згенерувати routeTree**

```bash
cd frontend && bun run dev  # генерується автоматично при dev
```

Або (якщо є build-команда):
```bash
cd frontend && bunx tsr generate
```

- [ ] **Step 3: Smoke test — відкрити /reports у браузері**

(Manual через mcp__claude-in-chrome або local check.)

Очікувано: видно заголовок «Звіти» і одну картку зі лінком.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/routes/reports frontend/src/routeTree.gen.ts
git commit -m "feat(reports/ui): add /reports index route"
```

---

## Task 17: Frontend — Zod schemas + API client

**Files:**
- Create: `frontend/src/features/reports/schemas.ts`
- Create: `frontend/src/features/reports/api.ts`
- Create: `frontend/src/features/reports/presets.ts`

- [ ] **Step 1: Zod schemas (sync з Pydantic)**

`frontend/src/features/reports/schemas.ts`:

```ts
import { z } from "zod";

export const PresetEnum = z.enum([
  "by_warehouse",
  "by_material",
  "by_project",
]);
export type Preset = z.infer<typeof PresetEnum>;

export const ItemKindEnum = z.enum([
  "material_raw",
  "material_remnant",
  "part",
  "assembly",
]);
export type ItemKind = z.infer<typeof ItemKindEnum>;

export const GroupTypeEnum = z.enum([
  "warehouse",
  "project",
  "nomenclature_group",
  "material",
  "part",
  "assembly",
  "document",
]);

export const StockMovementsFilterSchema = z
  .object({
    period_from: z.string(),                // ISO date
    period_to: z.string(),
    preset: PresetEnum.default("by_warehouse"),
    project_ids: z.array(z.number()).nullable().optional(),
    warehouse_ids: z.array(z.number()).nullable().optional(),
    item_kinds: z.array(ItemKindEnum).nullable().optional(),
    group_ids: z.array(z.number()).nullable().optional(),
  })
  .refine((v) => v.period_to >= v.period_from, {
    message: "period_to must be >= period_from",
    path: ["period_to"],
  });

export type StockMovementsFilter = z.infer<typeof StockMovementsFilterSchema>;

export const StockMovementsRowSchema = z.object({
  level: z.number().int().min(0),
  group_type: GroupTypeEnum,
  group_id: z.number().nullable(),
  label: z.string(),
  unit_code: z.string().nullable(),
  receipt_qty: z.string(),     // Pydantic Decimal serializes as string
  issue_qty: z.string(),
  closing_balance: z.string(),
  drill_url: z.string().nullable(),
});

export type StockMovementsRow = z.infer<typeof StockMovementsRowSchema>;

export const StockMovementsReportOutSchema = z.object({
  period: z.object({ from: z.string(), to: z.string() }),
  preset: PresetEnum,
  rows: z.array(StockMovementsRowSchema),
  generated_at: z.string(),
});
```

- [ ] **Step 2: API client**

`frontend/src/features/reports/api.ts`:

```ts
import { z } from "zod";
import { fetcher } from "@/lib/api/fetcher";
import {
  StockMovementsFilter,
  StockMovementsReportOutSchema,
} from "./schemas";

export async function fetchStockMovements(
  filter: StockMovementsFilter,
) {
  const params = new URLSearchParams();
  params.set("period_from", filter.period_from);
  params.set("period_to", filter.period_to);
  params.set("preset", filter.preset);
  for (const [k, v] of [
    ["project_ids", filter.project_ids],
    ["warehouse_ids", filter.warehouse_ids],
    ["item_kinds", filter.item_kinds],
    ["group_ids", filter.group_ids],
  ] as const) {
    if (v) for (const item of v) params.append(k, String(item));
  }
  const data = await fetcher(`/api/reports/stock-movements?${params}`);
  return StockMovementsReportOutSchema.parse(data);
}
```

- [ ] **Step 3: Preset labels**

`frontend/src/features/reports/presets.ts`:

```ts
import type { Preset } from "./schemas";

export const PRESET_LABELS: Record<Preset, string> = {
  by_warehouse: "По складах",
  by_material: "По матеріалах",
  by_project: "По проєктах",
};

export const PRESET_ORDER: Preset[] = [
  "by_warehouse",
  "by_material",
  "by_project",
];
```

- [ ] **Step 4: Commit**

```bash
git add frontend/src/features/reports
git commit -m "feat(reports/ui): add zod schemas, API client and preset labels"
```

---

## Task 18: Frontend — `<ReportFiltersPanel>` компонент

**Files:**
- Create: `frontend/src/features/reports/ReportFiltersPanel.tsx`

- [ ] **Step 1: Component**

```tsx
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import {
  StockMovementsFilter,
  StockMovementsFilterSchema,
} from "./schemas";

interface Props {
  initial: StockMovementsFilter;
  onChange: (next: StockMovementsFilter) => void;
}

export function ReportFiltersPanel({ initial, onChange }: Props) {
  const form = useForm<StockMovementsFilter>({
    defaultValues: initial,
    resolver: zodResolver(StockMovementsFilterSchema),
  });
  return (
    <form
      onSubmit={form.handleSubmit(onChange)}
      className="flex flex-wrap gap-4 items-end p-4 border rounded-lg"
    >
      <label className="flex flex-col gap-1">
        <span className="text-sm">Період з</span>
        <input
          type="date"
          {...form.register("period_from")}
          className="border rounded px-2 py-1"
        />
      </label>
      <label className="flex flex-col gap-1">
        <span className="text-sm">по</span>
        <input
          type="date"
          {...form.register("period_to")}
          className="border rounded px-2 py-1"
        />
      </label>
      <button
        type="submit"
        className="bg-primary text-primary-foreground px-4 py-1 rounded"
      >
        Сформувати
      </button>
    </form>
  );
}
```

> Project/Warehouse/Type/Group фільтри — TODO для наступної ітерації (показати у Step 1 як `<details>` collapsible, але не на блокуючому рівні MVP).

- [ ] **Step 2: Vitest browser test (smoke)**

`frontend/src/features/reports/__tests__/ReportFiltersPanel.test.tsx`:

```tsx
import { describe, it, expect, vi } from "vitest";
import { render } from "vitest-browser-react";
import { ReportFiltersPanel } from "../ReportFiltersPanel";

describe("ReportFiltersPanel", () => {
  it("submits with selected dates", async () => {
    const onChange = vi.fn();
    const screen = render(
      <ReportFiltersPanel
        initial={{
          period_from: "2026-01-01",
          period_to: "2026-12-31",
          preset: "by_warehouse",
        }}
        onChange={onChange}
      />
    );
    await screen.getByText("Сформувати").click();
    expect(onChange).toHaveBeenCalledWith(
      expect.objectContaining({ period_from: "2026-01-01" })
    );
  });
});
```

- [ ] **Step 3: Run**

```bash
cd frontend && bunx vitest run ReportFiltersPanel
```

Expected: passes.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/features/reports/ReportFiltersPanel.tsx frontend/src/features/reports/__tests__
git commit -m "feat(reports/ui): add filters panel with date range"
```

---

## Task 19: Frontend — `<ReportPresetSwitcher>` компонент

**Files:**
- Create: `frontend/src/features/reports/ReportPresetSwitcher.tsx`

- [ ] **Step 1: Component**

```tsx
import { PRESET_LABELS, PRESET_ORDER } from "./presets";
import type { Preset } from "./schemas";

interface Props {
  value: Preset;
  onChange: (next: Preset) => void;
}

export function ReportPresetSwitcher({ value, onChange }: Props) {
  return (
    <div role="tablist" className="flex gap-1 p-1 bg-muted rounded-lg w-fit">
      {PRESET_ORDER.map((p) => (
        <button
          key={p}
          role="tab"
          aria-selected={value === p}
          onClick={() => onChange(p)}
          className={
            value === p
              ? "px-4 py-1.5 rounded-md bg-background shadow-sm font-medium"
              : "px-4 py-1.5 rounded-md hover:bg-background/50"
          }
        >
          {PRESET_LABELS[p]}
        </button>
      ))}
    </div>
  );
}
```

- [ ] **Step 2: Commit**

```bash
git add frontend/src/features/reports/ReportPresetSwitcher.tsx
git commit -m "feat(reports/ui): add preset switcher with 3 buttons"
```

---

## Task 20: Frontend — `<ReportTable>` з TanStack Table

Серверний flat-list з `level` → tree-rendering з відступами і expand/collapse через state.

**Files:**
- Create: `frontend/src/features/reports/ReportTable.tsx`
- Create: `frontend/src/features/reports/__tests__/ReportTable.test.tsx`

- [ ] **Step 1: Component**

```tsx
import { useState } from "react";
import { Link } from "@tanstack/react-router";
import type { StockMovementsRow } from "./schemas";

interface Props {
  rows: StockMovementsRow[];
}

function rowKey(r: StockMovementsRow, idx: number) {
  return `${r.level}-${r.group_type}-${r.group_id ?? "null"}-${idx}`;
}

export function ReportTable({ rows }: Props) {
  // collapsed: keys of rows whose subtree is hidden
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());

  // Filter rows: skip if any ancestor is collapsed
  const visible: { row: StockMovementsRow; idx: number; key: string }[] = [];
  const ancestorStack: { level: number; key: string }[] = [];
  rows.forEach((row, idx) => {
    // pop ancestors deeper-or-equal to this row's level
    while (
      ancestorStack.length > 0 &&
      ancestorStack[ancestorStack.length - 1].level >= row.level
    ) {
      ancestorStack.pop();
    }
    const isHidden = ancestorStack.some((a) => collapsed.has(a.key));
    const key = rowKey(row, idx);
    if (!isHidden) visible.push({ row, idx, key });
    ancestorStack.push({ level: row.level, key });
  });

  return (
    <table className="w-full border-collapse text-sm">
      <thead>
        <tr className="bg-muted border-b">
          <th className="text-left p-2">Назва</th>
          <th className="text-left p-2 w-16">Од</th>
          <th className="text-right p-2 w-28">Прихід</th>
          <th className="text-right p-2 w-28">Витрата</th>
          <th className="text-right p-2 w-28">Залишок</th>
        </tr>
      </thead>
      <tbody>
        {visible.map(({ row, key }) => (
          <tr key={key} className="border-b hover:bg-muted/30">
            <td className="p-2">
              <div
                style={{ paddingLeft: `${row.level * 1.5}rem` }}
                className="flex items-center gap-1"
              >
                {row.group_type !== "document" && (
                  <button
                    onClick={() => {
                      const next = new Set(collapsed);
                      next.has(key) ? next.delete(key) : next.add(key);
                      setCollapsed(next);
                    }}
                    aria-label={collapsed.has(key) ? "Розгорнути" : "Згорнути"}
                    className="w-4 h-4 text-xs"
                  >
                    {collapsed.has(key) ? "▶" : "▼"}
                  </button>
                )}
                {row.drill_url ? (
                  <Link
                    to={row.drill_url}
                    className="text-primary hover:underline"
                  >
                    {row.label}
                  </Link>
                ) : (
                  <span>{row.label}</span>
                )}
              </div>
            </td>
            <td className="p-2">{row.unit_code ?? ""}</td>
            <td className="p-2 text-right">
              {row.receipt_qty !== "0" ? row.receipt_qty : ""}
            </td>
            <td className="p-2 text-right">
              {row.issue_qty !== "0" ? row.issue_qty : ""}
            </td>
            <td className="p-2 text-right">{row.closing_balance}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
```

- [ ] **Step 2: Vitest test**

```tsx
import { describe, it, expect } from "vitest";
import { render } from "vitest-browser-react";
import { ReportTable } from "../ReportTable";
import type { StockMovementsRow } from "../schemas";

const sampleRows: StockMovementsRow[] = [
  {
    level: 0, group_type: "warehouse", group_id: 1,
    label: "Козівка", unit_code: null,
    receipt_qty: "5", issue_qty: "0", closing_balance: "5",
    drill_url: null,
  },
  {
    level: 1, group_type: "nomenclature_group", group_id: 10,
    label: "Лист", unit_code: "м²",
    receipt_qty: "5", issue_qty: "0", closing_balance: "5",
    drill_url: null,
  },
  {
    level: 2, group_type: "material", group_id: 100,
    label: "Лист 10мм", unit_code: "м²",
    receipt_qty: "5", issue_qty: "0", closing_balance: "5",
    drill_url: null,
  },
  {
    level: 3, group_type: "document", group_id: 1000,
    label: "KOZA-SR-0001 від 01.03.2026", unit_code: "м²",
    receipt_qty: "5", issue_qty: "0", closing_balance: "5",
    drill_url: "/stock-receipts/1000",
  },
];

describe("ReportTable", () => {
  it("renders all 4 levels initially", async () => {
    const screen = render(<ReportTable rows={sampleRows} />);
    await expect(screen.getByText("Козівка")).toBeVisible();
    await expect(screen.getByText("KOZA-SR-0001 від 01.03.2026")).toBeVisible();
  });

  it("collapses subtree when clicking caret", async () => {
    const screen = render(<ReportTable rows={sampleRows} />);
    const warehouseCaret = screen.getByRole("button", { name: /згорнути/i }).first();
    await warehouseCaret.click();
    await expect(
      screen.getByText("KOZA-SR-0001 від 01.03.2026")
    ).not.toBeVisible();
  });
});
```

- [ ] **Step 3: Run**

```bash
cd frontend && bunx vitest run ReportTable
```

Expected: 2 passed.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/features/reports/ReportTable.tsx frontend/src/features/reports/__tests__/ReportTable.test.tsx
git commit -m "feat(reports/ui): add ReportTable with expand/collapse and drill-down"
```

---

## Task 21: Frontend — route `/reports/stock-movements`

Збираємо все: фільтри → state → fetch → preset switcher + table.

**Files:**
- Create: `frontend/src/routes/reports/stock-movements.tsx`

- [ ] **Step 1: Implementation**

```tsx
import { createFileRoute } from "@tanstack/react-router";
import { useSuspenseQuery } from "@tanstack/react-query";
import { useState } from "react";
import { z } from "zod";

import { ReportFiltersPanel } from "@/features/reports/ReportFiltersPanel";
import { ReportPresetSwitcher } from "@/features/reports/ReportPresetSwitcher";
import { ReportTable } from "@/features/reports/ReportTable";
import { fetchStockMovements } from "@/features/reports/api";
import {
  PresetEnum,
  type Preset,
  type StockMovementsFilter,
} from "@/features/reports/schemas";

const SearchSchema = z.object({
  period_from: z.string().default(`${new Date().getFullYear()}-01-01`),
  period_to: z.string().default(`${new Date().getFullYear()}-12-31`),
  preset: PresetEnum.default("by_warehouse"),
});

export const Route = createFileRoute("/reports/stock-movements")({
  validateSearch: SearchSchema,
  loaderDeps: ({ search }) => search,
  loader: async ({ deps }) => {
    return fetchStockMovements(deps as StockMovementsFilter);
  },
  component: StockMovementsReport,
});

function StockMovementsReport() {
  const search = Route.useSearch();
  const navigate = Route.useNavigate();
  const { data } = useSuspenseQuery({
    queryKey: ["stock-movements", search],
    queryFn: () => fetchStockMovements(search as StockMovementsFilter),
  });

  const setPreset = (preset: Preset) =>
    navigate({ search: (s) => ({ ...s, preset }) });
  const setFilter = (f: StockMovementsFilter) =>
    navigate({ search: () => ({ ...f }) });

  return (
    <div className="p-6 space-y-4">
      <h1 className="text-2xl font-semibold">Склад: рух і залишки</h1>
      <ReportFiltersPanel initial={search as StockMovementsFilter} onChange={setFilter} />
      <ReportPresetSwitcher value={search.preset} onChange={setPreset} />
      <ReportTable rows={data.rows} />
      <p className="text-xs text-muted-foreground">
        Згенеровано {new Date(data.generated_at).toLocaleString("uk-UA")}
      </p>
    </div>
  );
}
```

- [ ] **Step 2: Regenerate routeTree, restart dev**

```bash
cd frontend && bunx tsr generate
docker compose restart frontend
```

- [ ] **Step 3: Manual smoke в браузері**

Відкрити `http://localhost:5173/reports/stock-movements`. Перевірити:
1. Дефолтний період заповнений (поточний рік).
2. Дані з seed_kozivka підтягуються.
3. Перемикання пресетів змінює структуру таблиці.
4. Клік по документ-рядку відкриває сам документ через View Transition.
5. Згорнути/розгорнути працює.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/routes/reports/stock-movements.tsx frontend/src/routeTree.gen.ts
git commit -m "feat(reports/ui): wire stock-movements route with filters, preset, table"
```

---

## Task 22: Navigation link

Додати лінк на `/reports` у головну навігацію.

**Files:**
- Modify: `frontend/src/components/AppNavigation.tsx` (або відповідний файл)

- [ ] **Step 1: Знайти navigation файл**

```bash
grep -rn "Накладні\|Наряди\|Склад" frontend/src/components/ frontend/src/routes/__root.tsx | head -5
```

- [ ] **Step 2: Додати лінк**

У знайденому файлі, поруч з існуючими top-level лінками, додати:

```tsx
<NavLink to="/reports">Звіти</NavLink>
```

(Точний синтаксис залежить від існуючої абстракції — слідуй сусіднім рядкам.)

- [ ] **Step 3: Manual verify**

Перезавантажити сторінку, переконатися що лінк показується і веде на `/reports`.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/AppNavigation.tsx
git commit -m "feat(reports/ui): add 'Звіти' link to main navigation"
```

---

## Task 23: Playwright e2e happy path

**Files:**
- Create: `frontend/tests/e2e/reports.spec.ts`

- [ ] **Step 1: Test**

```ts
import { test, expect } from "@playwright/test";

test("user opens stock-movements report and switches preset", async ({ page }) => {
  await page.goto("/login");
  await page.fill('input[name="email"]', "admin@example.com");
  await page.fill('input[name="password"]', "admin");
  await page.click('button[type="submit"]');

  await page.goto("/reports/stock-movements");
  await expect(page.getByRole("heading", { name: "Склад: рух і залишки" })).toBeVisible();

  // default preset is by_warehouse — should see warehouse rows
  await expect(page.getByText(/Козівка|Глобальний/).first()).toBeVisible();

  // switch to by_material
  await page.getByRole("tab", { name: "По матеріалах" }).click();
  await expect(page.getByText(/Лист|Арматура/).first()).toBeVisible();

  // expand/collapse smoke
  const firstCaret = page.getByRole("button", { name: /згорнути/i }).first();
  await firstCaret.click();
});
```

- [ ] **Step 2: Run**

```bash
cd frontend && bunx playwright test reports.spec.ts
```

Expected: passes (assuming admin user with email/password seeded; інакше адаптувати login).

- [ ] **Step 3: Commit**

```bash
git add frontend/tests/e2e/reports.spec.ts
git commit -m "test(reports): e2e happy path for stock-movements report"
```

---

## Task 24: Final validation — full test suite + manual end-to-end

- [ ] **Step 1: Backend full suite**

```bash
docker compose exec backend uv run pytest
```

Expected: all passing.

- [ ] **Step 2: Frontend full suite**

```bash
cd frontend && bunx vitest run && bunx playwright test
```

Expected: all passing.

- [ ] **Step 3: Lint + type-check**

```bash
docker compose exec backend uv run ruff check
docker compose exec backend uv run mypy apps
cd frontend && bunx biome check
```

Expected: all clean.

- [ ] **Step 4: Manual e2e на свіжому seed**

```bash
./scripts/dev-reset.sh
./scripts/dev-up.sh -d
```

Через браузер:
1. Залогінитись.
2. Перейти у /reports/stock-movements.
3. Створити 2-3 документи (SR + GR + MIN) через UI.
4. Повернутись у звіт — перевірити що рухи відображаються.
5. Перемкнути на «По матеріалах» — переконатися що структура змінилась.
6. Клікнути на документ-рядок — перевірити drill-down.

- [ ] **Step 5: Final commit (опційно — якщо щось довелось виправляти)**

```bash
git status
# якщо є зміни — commit з повідомленням "fix(reports): final manual-verify adjustments"
```

---

## Self-Review

**Spec coverage:**
- ✅ Фільтри (period, project, warehouse, item_kinds, group) — Tasks 4-8 (extract) + Task 14 (API)
- ✅ 3 пресети — Tasks 9, 10, 11
- ✅ Drill-down — Task 9 (`DRILL_URL_TEMPLATES`) + Task 20 (`<Link>`)
- ✅ Heterogeneous-unit aggregation — Task 12
- ✅ Phase 1 scope: лише звіт по складу — так
- ⚠️ «Стан проєкту» — не входить (це Phase 2, окремий план)
- ⚠️ Saved presets / Excel export — поза Phase 1 (з spec'у)

**Placeholder scan:**
- Task 11 step 3 — implementation замініщена high-level outline через довжину (5-level аналог). Розгортається за зразком Tasks 9-10. Acceptable: pattern уже встановлений у попередніх tasks.
- Task 18 step 1 — фільтри Project/Warehouse/Type/Group згадані як TODO. Це свідоме обмеження MVP: показуємо лише period; решта filter-UI — окремий PR. Якщо це блокатор — додати окремий Task 18a з RHF MultiSelect-ами і queries для catalog даних.
- Task 22 — точний path до navigation файлу не знайдений до viewer'а. Це OK — step 1 «знайти файл» залишений як перший крок.

**Type consistency:**
- `MovementEvent.qty_delta: int` — використовується везде. Decimal лише в aggregator-output (`Decimal(value)`).
- `Preset` literal — однаково у Pydantic і Zod.
- `GroupType` enum — однаково.
- Drill URL шляхи `/stock-receipts/{id}` тощо — мають відповідати існуючим frontend routes; перевірив `frontend/src/routes/stock-receipts/$stockReceiptId.tsx`, `goods-receipts/$goodsReceiptId.tsx`, `material-issues/$materialIssueId.tsx` уже існують ✓. `transfers/$transferId.tsx` варто перевірити перед Task 9 (припускаю що існує — у protected list `/features/transfers` є).

---

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-05-26-reports-phase1-stock.md`. Two execution options:

**1. Subagent-Driven (recommended)** — я диспатчу свіжого subagent на кожен task, ревʼюю між тасками, fast iteration на 24 таски.

**2. Inline Execution** — виконуємо таски в поточній сесії використовуючи executing-plans, з batch'ами і checkpoint'ами.

Який підхід?
