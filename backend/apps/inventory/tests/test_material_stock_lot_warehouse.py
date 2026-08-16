"""Warehouse FK on MaterialStockLot + MaterialStockItem (Task 4).

Locks in:
- `warehouse` FK is required (NOT NULL у моделі + БД).
- На MSL/MSI дозволено лежати у складі будь-якого проекту або глобальному —
  для матеріалу/обрізка не діє per-project barrier (β-constraint у Т5 для StockItem).
"""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from apps.bom.tests.factories import ProjectFactory
from apps.catalog.tests.factories import MaterialFactory
from apps.inventory.models import MaterialStockItem, MaterialStockLot
from apps.warehouse.factories import WarehouseFactory

# ────────────────────────────── MaterialStockLot ─────────────────────────────


@pytest.mark.django_db
def test_msl_requires_warehouse() -> None:
    p = ProjectFactory()
    m = MaterialFactory()
    with pytest.raises((IntegrityError, ValidationError)):
        MaterialStockLot.objects.create(
            project=p,
            material=m,
            quantity=10,
            origin=MaterialStockLot.Origin.ADJUSTMENT,
            notes="test",
        )


@pytest.mark.django_db
def test_msl_with_warehouse_ok() -> None:
    p = ProjectFactory()
    m = MaterialFactory()
    w = WarehouseFactory()
    lot = MaterialStockLot.objects.create(
        project=p,
        material=m,
        quantity=10,
        origin=MaterialStockLot.Origin.ADJUSTMENT,
        warehouse=w,
        notes="test",
    )
    assert lot.warehouse_id == w.id


@pytest.mark.django_db
def test_msl_warehouse_can_be_cross_project() -> None:
    """Material lots can live in any warehouse (ADR-0006: warehouse — чиста локація)."""
    p1 = ProjectFactory()
    w_other = WarehouseFactory()
    m = MaterialFactory()
    lot = MaterialStockLot.objects.create(
        project=p1,
        material=m,
        quantity=10,
        origin=MaterialStockLot.Origin.ADJUSTMENT,
        warehouse=w_other,
        notes="test",
    )
    assert lot.warehouse_id == w_other.id  # cross-project allowed


@pytest.mark.django_db
def test_msl_warehouse_can_be_global() -> None:
    """MSL у глобальному (project=None) складі — теж OK."""
    p = ProjectFactory()
    w_global = WarehouseFactory()
    m = MaterialFactory()
    lot = MaterialStockLot.objects.create(
        project=p,
        material=m,
        quantity=10,
        origin=MaterialStockLot.Origin.ADJUSTMENT,
        warehouse=w_global,
        notes="test",
    )
    assert lot.warehouse_id == w_global.id


# ────────────────────────────── MaterialStockItem ────────────────────────────


@pytest.mark.django_db
def test_msi_requires_warehouse() -> None:
    p = ProjectFactory()
    m = MaterialFactory()
    with pytest.raises((IntegrityError, ValidationError)):
        MaterialStockItem.objects.create(
            project=p,
            material=m,
            origin=MaterialStockItem.Origin.ADJUSTMENT,
            length_mm=1500,
            notes="test",
        )


@pytest.mark.django_db
def test_msi_with_warehouse_ok() -> None:
    p = ProjectFactory()
    m = MaterialFactory()
    w = WarehouseFactory()
    msi = MaterialStockItem.objects.create(
        project=p,
        material=m,
        origin=MaterialStockItem.Origin.ADJUSTMENT,
        length_mm=1500,
        warehouse=w,
        notes="test",
    )
    assert msi.warehouse_id == w.id


@pytest.mark.django_db
def test_msi_warehouse_can_be_cross_project() -> None:
    """Remnant MSI можуть лежати у будь-якому warehouse (ADR-0006)."""
    p1 = ProjectFactory()
    w_other = WarehouseFactory()
    m = MaterialFactory()
    msi = MaterialStockItem.objects.create(
        project=p1,
        material=m,
        origin=MaterialStockItem.Origin.ADJUSTMENT,
        length_mm=1500,
        warehouse=w_other,
        notes="test",
    )
    assert msi.warehouse_id == w_other.id


@pytest.mark.django_db
def test_msi_warehouse_can_be_global() -> None:
    p = ProjectFactory()
    w_global = WarehouseFactory()
    m = MaterialFactory()
    msi = MaterialStockItem.objects.create(
        project=p,
        material=m,
        origin=MaterialStockItem.Origin.ADJUSTMENT,
        length_mm=1500,
        warehouse=w_global,
        notes="test",
    )
    assert msi.warehouse_id == w_global.id
