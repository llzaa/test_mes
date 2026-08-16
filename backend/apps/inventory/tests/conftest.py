"""Shared fixtures for inventory tests."""

from datetime import date
from decimal import Decimal

import pytest

from apps.bom.models import Part, Project
from apps.catalog.models import Material
from apps.core.models import User
from apps.inventory.models import MaterialStockItem, StockReceipt, StockReceiptLine
from apps.workorders.models import WorkOrder, WorkOrderStatus, WorkOrderType


@pytest.fixture(autouse=True)
def _ensure_w_test(default_warehouse):
    """Autouse: запитати fixture з /apps/conftest.py для всіх inventory tests.

    Після T6-T8 W-TEST уже не fallback — це звичайний default demo/test
    warehouse, на який тести посилаються або через `default_warehouse` fixture,
    або напряму через `Warehouse.objects.get(code="W-TEST")` (наприклад
    `test_concurrency.py` — там autouse не виконується через `transaction=True`,
    тому W-TEST створюється вручну). Autouse гарантує що inventory-тести які
    непрямо інстансують MSL/MSI через services + посилаються на W-TEST за code
    отримають його у DB без додаткового injection."""
    return default_warehouse


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser(
        tab_no="A001",
        email="admin@mail.com",
        password="pw",
        last_name="Адмін",
    )


@pytest.fixture
def project(db):
    return Project.objects.create(code="ОР", name="Ocean Plaza")


@pytest.fixture
def employee_a(db):
    return User.objects.create_user(
        tab_no="001",
        last_name="Бригадир",
        first_name="Іванович",
    )


@pytest.fixture
def material(project):
    return Material.objects.create(code="M-001", name="M-001")


@pytest.fixture
def part(project, material):
    return Part.objects.create(
        project=project,
        material=material,
        code="P-001",
        name="Кронштейн",
    )


@pytest.fixture
def posted_receipt(project, admin_user):
    r = StockReceipt.objects.create(
        project=project,
        title="Test",
        status="posted",
        created_by=admin_user,
    )
    return r


@pytest.fixture
def receipt_line_material(posted_receipt, material):
    return StockReceiptLine.objects.create(
        receipt=posted_receipt,
        material=material,
        quantity=1,
    )


@pytest.fixture
def msi(project, material, default_warehouse):
    """Per-piece remnant MSI (post-Phase 11.5: remnants only)."""
    return MaterialStockItem.objects.create(
        project=project,
        material=material,
        warehouse=default_warehouse,
        origin=MaterialStockItem.Origin.ADJUSTMENT,
        length_mm=1500,
        notes="seed remnant",
    )


@pytest.fixture
def material_stock_lot(project, material, receipt_line_material, default_warehouse):
    """Aggregated raw lot from receipt (post-Phase 11.5)."""
    from apps.inventory.models import MaterialStockLot

    return MaterialStockLot.objects.create(
        project=project,
        material=material,
        warehouse=default_warehouse,
        quantity=10,
        length_mm=6000,
        origin=MaterialStockLot.Origin.RECEIPT,
        receipt_line=receipt_line_material,
    )


@pytest.fixture
def wo_draft_cutter(project, employee_a, admin_user):
    return WorkOrder.objects.create(
        project=project,
        number="ОР-C-001",
        work_order_type=WorkOrderType.CUTTER,
        status=WorkOrderStatus.DRAFT,
        work_date=date(2026, 5, 1),
        created_by=admin_user,
        kerf_mm=Decimal("3.00"),
        remnant_threshold_mm=200,
        allow_join_from_two=False,
    )


@pytest.fixture
def wo_draft_cutter_other(project, employee_a, admin_user):
    return WorkOrder.objects.create(
        project=project,
        number="ОР-C-002",
        work_order_type=WorkOrderType.CUTTER,
        status=WorkOrderStatus.DRAFT,
        work_date=date(2026, 5, 1),
        created_by=admin_user,
        kerf_mm=Decimal("3.00"),
        remnant_threshold_mm=200,
        allow_join_from_two=False,
    )


@pytest.fixture
def assembly(project):
    from apps.bom.models import Assembly

    return Assembly.objects.create(project=project, code="A-001", name="Вузол")


@pytest.fixture
def receipt_line_part(posted_receipt, part):
    return StockReceiptLine.objects.create(
        receipt=posted_receipt,
        part=part,
        quantity=5,
    )


@pytest.fixture
def stock_lot_part(project, part, receipt_line_part, default_warehouse):
    from apps.inventory.models import StockItem

    return StockItem.objects.create(
        project=project,
        item_kind="part",
        part=part,
        warehouse=default_warehouse,
        origin="receipt",
        receipt_line=receipt_line_part,
    )


@pytest.fixture
def other_project(db):
    return Project.objects.create(code="IV", name="Iveco")


@pytest.fixture
def other_project_msi(other_project, admin_user, default_warehouse):
    """Remnant MSI у іншому проєкті (post-Phase 11.5: remnants only)."""
    from apps.catalog.models import Material

    other_material = Material.objects.create(code="M-OTHER", name="M-OTHER")
    return MaterialStockItem.objects.create(
        project=other_project,
        material=other_material,
        warehouse=default_warehouse,
        origin=MaterialStockItem.Origin.ADJUSTMENT,
        length_mm=1500,
        notes="other project remnant",
        status=MaterialStockItem.Status.AVAILABLE,
    )


# Note: `issued_wo_cutter_factory` removed under ADR-0004 (WorkOrder is 2-state
# {DRAFT, POSTED}; no `issue` transition). No inventory test referenced it.
