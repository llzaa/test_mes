"""Tests for `apps.bom.services.availability`.

Two services driving the WO task-line picker hint:

  - `parts_availability`: per-Part raw-material in mm (sum of unreserved-MSI
    lengths sharing the part's material)
  - `assemblies_availability`: per-Assembly max-buildable from BOM components

Per design `docs/superpowers/specs/2026-04-27-stock-availability-in-task-select-design.md`.
"""

from datetime import date

import pytest

from apps.bom.models import (
    Assembly,
    AssemblyComponent,
    Part,
    Project,
)
from apps.bom.services.availability import (
    assemblies_availability,
    parts_availability,
    parts_stock_by_warehouse,
)
from apps.catalog.models import Material
from apps.core.models import User
from apps.inventory.models import (
    MaterialStockItem,
    StockItem,
    StockReceipt,
    StockReceiptLine,
)
from apps.workorders.models import (
    WorkOrder,
    WorkOrderStatus,
    WorkOrderType,
)


@pytest.fixture
def project(db):
    return Project.objects.create(code="P-1", name="Test")


@pytest.fixture
def admin(db):
    return User.objects.create_superuser(
        tab_no="A001",
        email="a@mes.local",
        password="pw",
        last_name="Admin",
    )


@pytest.fixture
def employee(db):
    return User.objects.create_user(
        tab_no="001",
        last_name="F",
    )


@pytest.fixture
def material(project):
    return Material.objects.create(code="M-001", name="M-001")


@pytest.fixture
def material_other(project):
    return Material.objects.create(code="M-002", name="M-002")


@pytest.fixture
def part(project, material):
    return Part.objects.create(project=project, material=material, code="P-001", name="P1")


@pytest.fixture
def part_same_material(project, material):
    return Part.objects.create(project=project, material=material, code="P-002", name="P2")


@pytest.fixture
def receipt(project, admin):
    return StockReceipt.objects.create(
        project=project, status=StockReceipt.Status.POSTED, created_by=admin
    )


def _make_msi(project, material, length_mm: int, *, status=None):
    from apps.warehouse.models import Warehouse

    rline = StockReceiptLine.objects.create(
        receipt=StockReceipt.objects.filter(project=project).first()
        or StockReceipt.objects.create(
            project=project,
            status=StockReceipt.Status.POSTED,
            created_by=User.objects.first(),
        ),
        material=material,
        quantity=1,
    )
    # Phase 11.5: raw stock moved to MaterialStockLot. Helper now returns a MSL
    # (quantity=1, length=N) so legacy callers like
    # `StockReservation.objects.create(material_stock_lot=msl_a, ...)` work.
    # For the `status=CONSUMED` case (old "raw stock consumed"), we create an
    # already-deleted lot (quantity=0, is_deleted=True) which is excluded from
    # availability aggregation by `parts_availability`.
    from apps.inventory.models import MaterialStockLot

    is_consumed = status == MaterialStockItem.Status.CONSUMED
    # T4: W-TEST warehouse — idempotent (test може не імпортити default_warehouse fixture).
    user = User.objects.first()
    warehouse, _ = Warehouse.objects.get_or_create(
        code="W-TEST",
        defaults={"name": "Тестовий", "responsible": user},
    )
    return MaterialStockLot.objects.create(
        project=project,
        material=material,
        warehouse=warehouse,
        quantity=0 if is_consumed else 1,
        length_mm=length_mm,
        origin=MaterialStockLot.Origin.RECEIPT,
        receipt_line=rline,
        is_deleted=is_consumed,
    )


def _make_lot(project, part, qty: int):
    """Per-piece: створює `qty` рядків StockItem (по 1 штуці кожен).

    Повертає останній створений (для convenience у тестах що очікують single
    object). Якщо тестам треба список — використовувати _make_lots.
    """
    from apps.warehouse.models import Warehouse

    # T5: warehouse=W-TEST idempotent — global (project=None) задовольняє
    # β-constraint для будь-якого part.
    user = User.objects.first()
    warehouse, _ = Warehouse.objects.get_or_create(
        code="W-TEST",
        defaults={"name": "Тестовий", "responsible": user},
    )
    last = None
    for _ in range(qty):
        last = StockItem.objects.create(
            project=project,
            item_kind=StockItem.ItemKind.PART,
            part=part,
            warehouse=warehouse,
            origin=StockItem.Origin.ADJUSTMENT,
        )
    return last


def _make_wo(project, employee, admin, *, status=WorkOrderStatus.POSTED, kind=WorkOrderType.CUTTER):
    return WorkOrder.objects.create(
        project=project,
        number=f"WO-{kind}-{status}",
        work_order_type=kind,
        status=status,
        work_date=date(2026, 5, 1),
        created_by=admin,
    )


# ---------- parts_availability ----------


@pytest.mark.django_db
def test_parts_availability_sums_msi_lengths_per_material(
    project, admin, part, part_same_material, material, receipt
):
    _make_msi(project, material, 4000)
    _make_msi(project, material, 6000)
    result = {
        row["part_id"]: row["available_material_mm"]
        for row in parts_availability(project.id, exclude_wo_id=None)
    }
    # Both parts share the material → both report 10 000.
    assert result[part.id] == 10000
    assert result[part_same_material.id] == 10000


@pytest.mark.django_db
def test_parts_availability_zero_when_no_msi(project, admin, part):
    result = {
        row["part_id"]: row["available_material_mm"]
        for row in parts_availability(project.id, exclude_wo_id=None)
    }
    assert result[part.id] == 0


@pytest.mark.django_db
def test_parts_availability_skips_consumed_msi(project, admin, part, material, receipt):
    _make_msi(project, material, 4000, status=MaterialStockItem.Status.CONSUMED)
    _make_msi(project, material, 6000)  # available
    result = {
        row["part_id"]: row["available_material_mm"]
        for row in parts_availability(project.id, exclude_wo_id=None)
    }
    assert result[part.id] == 6000


# ---------- assemblies_availability ----------


@pytest.mark.django_db
def test_assemblies_availability_floor_min(project, admin, material):
    p1 = Part.objects.create(project=project, material=material, code="P-A", name="A")
    p2 = Part.objects.create(project=project, material=material, code="P-B", name="B")
    asm = Assembly.objects.create(project=project, code="A-1", name="Asm")
    AssemblyComponent.objects.create(
        project=project, parent_assembly=asm, component_part=p1, quantity=2
    )
    AssemblyComponent.objects.create(
        project=project, parent_assembly=asm, component_part=p2, quantity=3
    )
    _make_lot(project, p1, 10)  # 10 / 2 = 5 builds
    _make_lot(project, p2, 12)  # 12 / 3 = 4 builds
    result = {
        row["assembly_id"]: row["max_buildable"]
        for row in assemblies_availability(project.id, exclude_wo_id=None)
    }
    assert result[asm.id] == 4  # min(5, 4)


@pytest.mark.django_db
def test_assemblies_availability_zero_component_stock(project, admin, material):
    p = Part.objects.create(project=project, material=material, code="P-Z", name="Z")
    asm = Assembly.objects.create(project=project, code="A-Z", name="Asm")
    AssemblyComponent.objects.create(
        project=project, parent_assembly=asm, component_part=p, quantity=1
    )
    # No lots for p.
    result = {
        row["assembly_id"]: row["max_buildable"]
        for row in assemblies_availability(project.id, exclude_wo_id=None)
    }
    assert result[asm.id] == 0


@pytest.mark.django_db
def test_assemblies_availability_nested_bom_returns_null(project, admin, material):
    p = Part.objects.create(project=project, material=material, code="P-L", name="Leaf")
    sub = Assembly.objects.create(project=project, code="SUB", name="Sub")
    AssemblyComponent.objects.create(
        project=project, parent_assembly=sub, component_part=p, quantity=1
    )
    parent = Assembly.objects.create(project=project, code="PARENT", name="Parent")
    AssemblyComponent.objects.create(
        project=project, parent_assembly=parent, component_assembly=sub, quantity=1
    )
    _make_lot(project, p, 100)
    result = {
        row["assembly_id"]: row["max_buildable"]
        for row in assemblies_availability(project.id, exclude_wo_id=None)
    }
    # sub: flat → some number; parent: nested → null
    assert result[sub.id] == 100
    assert result[parent.id] is None


@pytest.mark.django_db
def test_assemblies_availability_empty_bom_returns_zero(project):
    asm = Assembly.objects.create(project=project, code="A-E", name="Empty")
    result = {
        row["assembly_id"]: row["max_buildable"]
        for row in assemblies_availability(project.id, exclude_wo_id=None)
    }
    assert result[asm.id] == 0


# ---------- parts_stock_by_warehouse (welder issue-plan «Склад») ----------


def _make_piece(project, part, warehouse, *, status=StockItem.Status.AVAILABLE):
    return StockItem.objects.create(
        project=project,
        item_kind=StockItem.ItemKind.PART,
        part=part,
        warehouse=warehouse,
        origin=StockItem.Origin.ADJUSTMENT,
        status=status,
    )


@pytest.mark.django_db
def test_parts_stock_by_warehouse_groups_available_pieces(project, admin, part):
    from apps.warehouse.models import Warehouse

    w1 = Warehouse.objects.create(code="W-1", name="Склад 1", responsible=admin)
    w2 = Warehouse.objects.create(code="W-2", name="Склад 2", responsible=admin)
    _make_piece(project, part, w1)
    _make_piece(project, part, w1)
    _make_piece(project, part, w2)
    _make_piece(project, part, w2, status=StockItem.Status.CONSUMED)  # виключається

    rows = parts_stock_by_warehouse(project.id)
    by_part = {r["part_id"]: r["warehouses"] for r in rows}
    whs = {w["warehouse_code"]: w["qty"] for w in by_part[part.id]}
    assert whs == {"W-1": 2, "W-2": 1}  # CONSUMED не рахується


@pytest.mark.django_db
def test_parts_stock_by_warehouse_empty_without_pieces(project, part):
    assert parts_stock_by_warehouse(project.id) == []
