"""T6: StockReceipt.destination_warehouse FK behaviour.

Locks in:
- SR має header-level `destination_warehouse` FK (nullable у DRAFT).
- `post_receipt` raises ValidationError якщо `destination_warehouse` is None.
- Усі створювані MSL / StockItem(part/assembly) отримують
  `warehouse=sr.destination_warehouse` (замість W-TEST fallback).
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.bom.models import Assembly, Part, Project
from apps.catalog.models import Material
from apps.core.models import User
from apps.inventory.models import (
    MaterialStockLot,
    StockItem,
    StockReceipt,
    StockReceiptLine,
)
from apps.inventory.services.receipts import post_receipt
from apps.warehouse.factories import WarehouseFactory


@pytest.fixture
def user(db):
    return User.objects.create_user(tab_no="A1", email="a1@mes.local", password="pw")


@pytest.fixture
def project(db):
    return Project.objects.create(code="WH-PRJ", name="Test")


@pytest.fixture
def material(project):
    return Material.objects.create(code="M-WH", name="M-WH")


@pytest.fixture
def part(project, material):
    return Part.objects.create(project=project, material=material, code="P-WH", name="X")


@pytest.fixture
def assembly(project):
    return Assembly.objects.create(project=project, code="A-WH", name="Y")


# ──────────────────────────── post requires destination ──────────────────────


@pytest.mark.django_db
def test_stock_receipt_requires_destination_warehouse_on_post(project, material, user):
    """post_receipt без `destination_warehouse` → ValidationError."""
    sr = StockReceipt.objects.create(project=project, title="R", created_by=user)
    StockReceiptLine.objects.create(receipt=sr, material=material, quantity=2, length_mm=6000)
    assert sr.destination_warehouse_id is None
    with pytest.raises(ValidationError) as exc:
        post_receipt(sr, user)
    assert "destination_warehouse" in str(exc.value).lower()


@pytest.mark.django_db
def test_stock_receipt_draft_allows_null_destination_warehouse(project, user):
    """DRAFT можна створювати без destination_warehouse (nullable)."""
    sr = StockReceipt.objects.create(project=project, title="R", created_by=user)
    assert sr.destination_warehouse_id is None  # OK у DRAFT


# ─────────────────────────── post puts MSL у destination ─────────────────────


@pytest.mark.django_db
def test_stock_receipt_post_creates_msl_in_destination_warehouse(project, material, user):
    """post створює MSL у sr.destination_warehouse, а не W-TEST."""
    dest = WarehouseFactory()
    sr = StockReceipt.objects.create(
        project=project,
        title="R",
        created_by=user,
        destination_warehouse=dest,
    )
    StockReceiptLine.objects.create(
        receipt=sr,
        material=material,
        quantity=3,
        length_mm=6000,
        weight_kg=Decimal("12.5"),
    )
    post_receipt(sr, user)
    lot = MaterialStockLot.objects.get()
    assert lot.warehouse_id == dest.id


@pytest.mark.django_db
def test_stock_receipt_post_creates_part_stock_items_in_destination(project, part, user):
    """post створює per-piece StockItem у sr.destination_warehouse."""
    dest = WarehouseFactory()
    sr = StockReceipt.objects.create(
        project=project,
        title="R",
        created_by=user,
        destination_warehouse=dest,
    )
    StockReceiptLine.objects.create(receipt=sr, part=part, quantity=4)
    post_receipt(sr, user)
    items = list(StockItem.objects.all())
    assert len(items) == 4
    assert {si.warehouse_id for si in items} == {dest.id}


@pytest.mark.django_db
def test_stock_receipt_post_creates_assembly_stock_items_in_destination(project, assembly, user):
    """post створює per-piece assembly StockItem у sr.destination_warehouse."""
    dest = WarehouseFactory()
    sr = StockReceipt.objects.create(
        project=project,
        title="R",
        created_by=user,
        destination_warehouse=dest,
    )
    StockReceiptLine.objects.create(receipt=sr, assembly=assembly, quantity=2)
    post_receipt(sr, user)
    items = list(StockItem.objects.all())
    assert len(items) == 2
    assert {si.warehouse_id for si in items} == {dest.id}


@pytest.mark.django_db
def test_stock_receipt_global_warehouse_allowed(project, material, user):
    """Material у глобальному warehouse (project=None) — OK."""
    dest_global = WarehouseFactory()
    sr = StockReceipt.objects.create(
        project=project,
        title="R",
        created_by=user,
        destination_warehouse=dest_global,
    )
    StockReceiptLine.objects.create(receipt=sr, material=material, quantity=1, length_mm=6000)
    post_receipt(sr, user)
    lot = MaterialStockLot.objects.get()
    assert lot.warehouse_id == dest_global.id


# ───────────── ADR-0006: any warehouse allowed on post ──────────────────────


@pytest.mark.django_db
def test_stock_receipt_post_any_warehouse_for_part_lines(project, part, user):
    """ADR-0006: part lines можуть лягти у будь-який склад; StockItem отримує
    `project = sr.project`.
    """
    w = WarehouseFactory()
    sr = StockReceipt.objects.create(
        project=project,
        title="R",
        created_by=user,
        destination_warehouse=w,
    )
    StockReceiptLine.objects.create(receipt=sr, part=part, quantity=1)
    post_receipt(sr, user)
    si = StockItem.objects.get(part=part)
    assert si.warehouse_id == w.id
    assert si.project_id == project.id


@pytest.mark.django_db
def test_stock_receipt_post_any_warehouse_for_assembly_lines(project, assembly, user):
    """ADR-0006: assembly lines можуть лягти у будь-який склад."""
    w = WarehouseFactory()
    sr = StockReceipt.objects.create(
        project=project,
        title="R",
        created_by=user,
        destination_warehouse=w,
    )
    StockReceiptLine.objects.create(receipt=sr, assembly=assembly, quantity=1)
    post_receipt(sr, user)
    si = StockItem.objects.get(assembly=assembly)
    assert si.warehouse_id == w.id
    assert si.project_id == project.id


@pytest.mark.django_db
def test_stock_receipt_material_any_warehouse(project, material, user):
    """Material lines — теж будь-який склад; MSL отримує `project = sr.project`."""
    w = WarehouseFactory()
    sr = StockReceipt.objects.create(
        project=project,
        title="R",
        created_by=user,
        destination_warehouse=w,
    )
    StockReceiptLine.objects.create(receipt=sr, material=material, quantity=2, length_mm=6000)
    post_receipt(sr, user)
    lot = MaterialStockLot.objects.get()
    assert lot.warehouse_id == w.id
    assert lot.project_id == project.id
