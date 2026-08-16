"""Warehouse FK on StockItem (ADR-0006).

Locks in the NEW model:
- `warehouse` FK на per-piece деталі/вузли (StockItem) обов'язковий ЗАВЖДИ
  (NOT NULL, включно зі CONSUMED / historical) — без SET_NULL.
- Жодного β-constraint: деталь/вузол може лежати у БУДЬ-ЯКОМУ warehouse.
  Власність несе `StockItem.project` (catalog-locked == part/assembly.project).
"""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from apps.bom.tests.factories import AssemblyFactory, PartFactory, ProjectFactory
from apps.inventory.models import StockItem
from apps.warehouse.factories import WarehouseFactory

# ──────────────────── no β-constraint: any warehouse allowed ─────────────────


@pytest.mark.django_db
def test_stock_item_part_allows_any_warehouse() -> None:
    """ADR-0006: деталь може лежати у будь-якому warehouse — без rejection."""
    p = ProjectFactory()
    part = PartFactory(project=p)
    w = WarehouseFactory()
    si = StockItem.objects.create(
        project=p,
        item_kind=StockItem.ItemKind.PART,
        part=part,
        warehouse=w,
        origin=StockItem.Origin.ADJUSTMENT,
    )
    assert si.warehouse_id == w.id


@pytest.mark.django_db
def test_stock_item_assembly_allows_any_warehouse() -> None:
    """ADR-0006: вузол може лежати у будь-якому warehouse — без rejection."""
    p = ProjectFactory()
    asm = AssemblyFactory(project=p)
    w = WarehouseFactory()
    si = StockItem.objects.create(
        project=p,
        item_kind=StockItem.ItemKind.ASSEMBLY,
        assembly=asm,
        warehouse=w,
        origin=StockItem.Origin.ADJUSTMENT,
    )
    assert si.warehouse_id == w.id


# ───────────────────── warehouse required (NOT NULL) always ──────────────────


@pytest.mark.django_db
def test_stock_item_warehouse_required_for_available() -> None:
    """AVAILABLE без warehouse — заборонено (NOT NULL)."""
    p = ProjectFactory()
    part = PartFactory(project=p)
    with pytest.raises((IntegrityError, ValidationError)):
        StockItem.objects.create(
            project=p,
            item_kind=StockItem.ItemKind.PART,
            part=part,
            warehouse=None,
            status=StockItem.Status.AVAILABLE,
            origin=StockItem.Origin.ADJUSTMENT,
        )


@pytest.mark.django_db
def test_stock_item_warehouse_required_for_consumed() -> None:
    """ADR-0006: CONSUMED теж зберігає warehouse (NOT NULL завжди, без SET_NULL)."""
    p = ProjectFactory()
    part = PartFactory(project=p)
    with pytest.raises((IntegrityError, ValidationError)):
        StockItem.objects.create(
            project=p,
            item_kind=StockItem.ItemKind.PART,
            part=part,
            warehouse=None,
            status=StockItem.Status.CONSUMED,
            origin=StockItem.Origin.ADJUSTMENT,
        )


@pytest.mark.django_db
def test_stock_item_consumed_keeps_warehouse() -> None:
    """Спожита штука зберігає склад походження (audit)."""
    p = ProjectFactory()
    part = PartFactory(project=p)
    w = WarehouseFactory()
    si = StockItem.objects.create(
        project=p,
        item_kind=StockItem.ItemKind.PART,
        part=part,
        warehouse=w,
        status=StockItem.Status.CONSUMED,
        origin=StockItem.Origin.ADJUSTMENT,
    )
    assert si.warehouse_id == w.id
    assert si.status == StockItem.Status.CONSUMED


# ───────────────── catalog-lock: StockItem.project == target.project ─────────


@pytest.mark.django_db
def test_stock_item_project_must_match_target() -> None:
    """StockItem.project має дорівнювати part/assembly.project (catalog-locked)."""
    p1 = ProjectFactory()
    p2 = ProjectFactory()
    part = PartFactory(project=p1)
    w = WarehouseFactory()
    with pytest.raises(ValidationError) as exc:
        StockItem.objects.create(
            project=p2,  # mismatch with part.project
            item_kind=StockItem.ItemKind.PART,
            part=part,
            warehouse=w,
            origin=StockItem.Origin.ADJUSTMENT,
        )
    assert "part" in exc.value.message_dict
