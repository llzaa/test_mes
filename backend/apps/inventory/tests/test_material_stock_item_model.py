"""MaterialStockItem model tests (Phase 11.5: remnant-only).

Post-Phase 11.5, MaterialStockItem stores ONLY per-piece remnants. Raw stock
moved to `MaterialStockLot`. `stock_type` and `parent_item` fields removed.
Allowed origin: `work_order` (from cutter) or `adjustment` (manual).
"""

import pytest
from django.core.exceptions import ValidationError

from apps.bom.models import Project
from apps.catalog.models import Material
from apps.inventory.models import MaterialStockItem
from apps.warehouse.factories import WarehouseFactory


@pytest.fixture
def project(db):
    return Project.objects.create(code="PRJ-001", name="Test")


@pytest.fixture
def material(project):
    return Material.objects.create(code="M1", name="M1")


@pytest.fixture
def warehouse(db):
    return WarehouseFactory()


@pytest.mark.django_db
def test_msi_adjustment_origin_basic(project, material, warehouse):
    msi = MaterialStockItem.objects.create(
        project=project,
        material=material,
        warehouse=warehouse,
        origin=MaterialStockItem.Origin.ADJUSTMENT,
        length_mm=1500,
        notes="manual remnant",
    )
    assert msi.project == project
    assert msi.material == material
    assert msi.origin == "adjustment"
    assert msi.status == MaterialStockItem.Status.AVAILABLE
    assert msi.length_mm == 1500
    assert msi.is_deleted is False
    assert msi.deleted_at is None


@pytest.mark.django_db
def test_msi_adjustment_requires_notes(project, material, warehouse):
    with pytest.raises(ValidationError):
        MaterialStockItem.objects.create(
            project=project,
            material=material,
            warehouse=warehouse,
            origin=MaterialStockItem.Origin.ADJUSTMENT,
            length_mm=1500,
            notes="",
        )


@pytest.mark.django_db
def test_msi_work_order_origin_requires_source_wo(project, material, warehouse):
    with pytest.raises(ValidationError):
        MaterialStockItem.objects.create(
            project=project,
            material=material,
            warehouse=warehouse,
            origin=MaterialStockItem.Origin.WORK_ORDER,
            length_mm=1500,
            source_work_order=None,
        )


@pytest.mark.django_db
def test_msi_default_manager_returns_all(project, material, warehouse):
    MaterialStockItem.objects.create(
        project=project,
        material=material,
        warehouse=warehouse,
        origin="adjustment",
        length_mm=1500,
        notes="a",
    )
    MaterialStockItem.objects.create(
        project=project,
        material=material,
        warehouse=warehouse,
        origin="adjustment",
        length_mm=1200,
        notes="b",
        is_deleted=True,
    )
    assert MaterialStockItem.objects.count() == 2


@pytest.mark.django_db
def test_msi_active_queryset(project, material, warehouse):
    a = MaterialStockItem.objects.create(
        project=project,
        material=material,
        warehouse=warehouse,
        origin="adjustment",
        length_mm=1500,
        notes="a",
    )
    b = MaterialStockItem.objects.create(
        project=project,
        material=material,
        warehouse=warehouse,
        origin="adjustment",
        length_mm=1200,
        notes="b",
        is_deleted=True,
    )
    assert list(MaterialStockItem.objects.active()) == [a]
    assert list(MaterialStockItem.objects.deleted()) == [b]


@pytest.mark.django_db
def test_msi_available_queryset(project, material, warehouse):
    a = MaterialStockItem.objects.create(
        project=project,
        material=material,
        warehouse=warehouse,
        origin="adjustment",
        length_mm=1500,
        notes="a",
    )
    a.status = MaterialStockItem.Status.CONSUMED
    a.save(update_fields=["status"])
    b = MaterialStockItem.objects.create(
        project=project,
        material=material,
        warehouse=warehouse,
        origin="adjustment",
        length_mm=1200,
        notes="b",
    )
    assert list(MaterialStockItem.objects.available()) == [b]
