"""Source-FK coherent constraint tests (Phase 11.5).

Post-Phase 11.5:
- `MaterialStockItem` (remnants only) — origin must be `work_order` or `adjustment`.
- `MaterialStockLot` (raw, aggregated) — origin must be `receipt` or `adjustment`.
- `StockItem` (parts/assemblies) — unchanged: receipt/work_order/adjustment.
"""

from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.bom.models import Project
from apps.catalog.models import Material
from apps.core.models import User
from apps.inventory.models import (
    MaterialStockItem,
    MaterialStockLot,
    StockItem,
    StockReceipt,
    StockReceiptLine,
)
from apps.workorders.models import WorkOrder


@pytest.fixture
def project_and_user(db):
    p = Project.objects.create(code="OR", name="Test")
    u = User.objects.create_superuser(
        tab_no="A001",
        email="inv@mes.local",
        password="pw",
        last_name="Адмін",
    )
    return p, u


@pytest.fixture
def project(project_and_user):
    return project_and_user[0]


@pytest.fixture
def admin_user(project_and_user):
    return project_and_user[1]


@pytest.fixture
def material(project):
    return Material.objects.create(code="M-001", name="M-001")


@pytest.fixture
def posted_receipt(project, admin_user):
    return StockReceipt.objects.create(
        project=project,
        title="T",
        status="posted",
        created_by=admin_user,
    )


@pytest.fixture
def receipt_line_material(posted_receipt, material):
    return StockReceiptLine.objects.create(
        receipt=posted_receipt,
        material=material,
        quantity=1,
    )


@pytest.fixture
def wo_cutter(project, admin_user):
    return WorkOrder.objects.create(
        project=project,
        number="OR-C-100",
        work_order_type="cutter",
        status="draft",
        work_date=date(2026, 5, 1),
        created_by=admin_user,
        kerf_mm=Decimal("3.00"),
        remnant_threshold_mm=200,
        allow_join_from_two=False,
    )


@pytest.fixture
def part(project, material):
    from apps.bom.models import Part

    return Part.objects.create(project=project, material=material, code="P-100", name="Test")


# ----- MaterialStockLot (raw, aggregated) -----


@pytest.mark.django_db
def test_msl_origin_receipt(project, material, receipt_line_material, default_warehouse):
    lot = MaterialStockLot.objects.create(
        project=project,
        material=material,
        warehouse=default_warehouse,
        quantity=5,
        length_mm=6000,
        origin="receipt",
        receipt_line=receipt_line_material,
    )
    assert lot.quantity == 5


@pytest.mark.django_db
def test_msl_origin_adjustment(project, material, default_warehouse):
    lot = MaterialStockLot.objects.create(
        project=project,
        material=material,
        warehouse=default_warehouse,
        quantity=3,
        length_mm=6000,
        origin="adjustment",
        notes="manual add",
    )
    assert lot.receipt_line is None


@pytest.mark.django_db
def test_msl_receipt_requires_receipt_line(project, material, default_warehouse):
    with pytest.raises(ValidationError):
        MaterialStockLot.objects.create(
            project=project,
            material=material,
            warehouse=default_warehouse,
            quantity=1,
            length_mm=6000,
            origin="receipt",
            receipt_line=None,
        )


@pytest.mark.django_db
def test_msl_adjustment_rejects_receipt_line(
    project, material, receipt_line_material, default_warehouse
):
    with pytest.raises(ValidationError):
        MaterialStockLot.objects.create(
            project=project,
            material=material,
            warehouse=default_warehouse,
            quantity=1,
            length_mm=6000,
            origin="adjustment",
            receipt_line=receipt_line_material,
            notes="x",
        )


# ----- MaterialStockItem (remnants only) -----


@pytest.mark.django_db
def test_msi_origin_adjustment(project, material, default_warehouse):
    msi = MaterialStockItem.objects.create(
        project=project,
        material=material,
        warehouse=default_warehouse,
        origin="adjustment",
        length_mm=1500,
        notes="manual remnant",
    )
    assert msi.source_work_order is None


@pytest.mark.django_db
def test_msi_origin_work_order_requires_wo_fk(project, material):
    msi = MaterialStockItem(
        project=project,
        material=material,
        origin="work_order",
        length_mm=1500,
    )
    with pytest.raises(ValidationError) as exc:
        msi.full_clean()
    assert "source_work_order" in exc.value.message_dict


# ----- StockItem (parts/assemblies — без змін у Phase 11.5) -----


@pytest.mark.django_db
def test_stocklot_work_order_requires_wo_fk(project, part):
    lot = StockItem(
        project=project,
        item_kind="part",
        part=part,
        origin="work_order",
    )
    with pytest.raises(ValidationError):
        lot.full_clean()
