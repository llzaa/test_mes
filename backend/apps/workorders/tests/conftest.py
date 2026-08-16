from datetime import date
from decimal import Decimal

import pytest

from apps.bom.models import Assembly, Part, Project
from apps.catalog.models import Material
from apps.core.models import User
from apps.inventory.models import (
    MaterialStockItem,
    MaterialStockLot,
    StockItem,
    StockReceipt,
    StockReceiptLine,
)
from apps.workorders.models import (
    Operation,
    WorkOrder,
    WorkOrderStatus,
    WorkOrderType,
)


@pytest.fixture(autouse=True)
def _ensure_w_test(default_warehouse):
    """Autouse: workorders тести часто залежно від MSL/MSI/post-services які
    шукають W-TEST у DB. Витягуємо apps/conftest.py `default_warehouse`."""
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
def non_admin_user(db):
    """Authenticated user without ``is_staff`` — для тестів permission-gates."""
    return User.objects.create_user(
        tab_no="U001",
        email="user@mail.com",
        password="pw",
        last_name="Користувач",
    )


@pytest.fixture
def project(db):
    return Project.objects.create(code="ОР", name="Ocean Plaza")


@pytest.fixture
def employee_a(db):
    return User.objects.create_user(
        tab_no="001",
        last_name="Працівник",
        first_name="Іванович",
    )


@pytest.fixture
def employee_worker(db):
    return User.objects.create_user(
        tab_no="002",
        last_name="Робочий",
        first_name="Петрович",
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
def operation_cut(db):
    op, _ = Operation.objects.get_or_create(
        code="CUT_STEEL",
        defaults={"name": "Різання", "work_order_types": ["cutter"]},
    )
    return op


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
def assembly(project):
    return Assembly.objects.create(project=project, code="A-001", name="Вузол")


@pytest.fixture
def other_project(db):
    return Project.objects.create(code="IV", name="Iveco")


@pytest.fixture
def other_project_part(other_project):
    material = Material.objects.create(code="M-X", name="M-X")
    return Part.objects.create(
        project=other_project,
        material=material,
        code="P-X",
        name="Other",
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
def receipt_line_part(posted_receipt, part):
    return StockReceiptLine.objects.create(
        receipt=posted_receipt,
        part=part,
        quantity=5,
    )


@pytest.fixture
def msi(project, material, receipt_line_material, default_warehouse):
    """Phase 11.5: `msi` fixture is now a `MaterialStockLot` (raw aggregated stock).

    Kept name `msi` for minimal churn — the previous `MaterialStockItem(stock_type=raw)`
    moved to `MaterialStockLot`. Tests that previously passed `material_stock_item=msi`
    must switch to `material_stock_lot=msi` (the WorkOrderIssueLine model supports both
    via the 3-target FK group). For true remnant MSI use `remnant_msi` fixture.
    """
    return MaterialStockLot.objects.create(
        project=project,
        material=material,
        warehouse=default_warehouse,
        quantity=1,
        length_mm=6000,
        origin=MaterialStockLot.Origin.RECEIPT,
        receipt_line=receipt_line_material,
    )


@pytest.fixture
def remnant_msi(project, material, wo_draft_cutter, default_warehouse):
    """True per-piece remnant MSI (post-Phase 11.5): origin=work_order, length required."""
    return MaterialStockItem.objects.create(
        project=project,
        material=material,
        warehouse=default_warehouse,
        origin=MaterialStockItem.Origin.WORK_ORDER,
        source_work_order=wo_draft_cutter,
        length_mm=2000,
        status=MaterialStockItem.Status.AVAILABLE,
    )


@pytest.fixture
def stock_lot_part(project, part, receipt_line_part, default_warehouse):
    return StockItem.objects.create(
        project=project,
        item_kind="part",
        part=part,
        warehouse=default_warehouse,
        origin="receipt",
        receipt_line=receipt_line_part,
    )


@pytest.fixture
def msi_not_in_wo(project, material, posted_receipt, receipt_line_material, default_warehouse):
    """MaterialStockLot in same project as wo_draft_cutter but NOT in any of its IssueLines.

    Phase 11.5: this fixture now returns a `MaterialStockLot` instead of `MaterialStockItem`.
    """
    return MaterialStockLot.objects.create(
        project=project,
        material=material,
        warehouse=default_warehouse,
        quantity=1,
        length_mm=6000,
        origin=MaterialStockLot.Origin.RECEIPT,
        receipt_line=receipt_line_material,
    )


@pytest.fixture
def other_project_msi(other_project, admin_user, default_warehouse):
    """MaterialStockLot in a different project (Phase 11.5)."""
    other_material = Material.objects.create(code="M-OTHER", name="M-OTHER")
    receipt = StockReceipt.objects.create(
        project=other_project,
        status=StockReceipt.Status.POSTED,
        created_by=admin_user,
    )
    line = StockReceiptLine.objects.create(
        receipt=receipt,
        material=other_material,
        quantity=1,
        length_mm=6000,
    )
    return MaterialStockLot.objects.create(
        project=other_project,
        material=other_material,
        warehouse=default_warehouse,
        quantity=1,
        length_mm=6000,
        origin=MaterialStockLot.Origin.RECEIPT,
        receipt_line=line,
    )


@pytest.fixture
def issue_line_for_wo(wo_draft_cutter, msi):
    from apps.workorders.models import WorkOrderIssueLine

    return WorkOrderIssueLine.objects.create(
        work_order=wo_draft_cutter,
        material_stock_lot=msi,
        quantity=1,
    )


@pytest.fixture
def posted_wo_cutter_factory(
    project, non_admin_user, admin_user, employee_a, msi, part, material, operation_cut
):
    """Factory that produces a POSTED cutter WO with one TaskLine + IssueLine + OutputLine.

    ADR-0004: WorkOrder лише {DRAFT, POSTED}. `post_work_order` сидить через
    `allow_deviation=True` (бо без PR `total_actual=0 < total_planned=3`).

    Usage: wo = posted_wo_cutter_factory()
    """
    from apps.workorders.tests.factories import (
        WorkOrderFactory,
        WorkOrderIssueLineFactory,
        WorkOrderOutputLineFactory,
        WorkOrderTaskLineFactory,
    )

    def _make():
        from apps.workorders.services.state import post_work_order

        wo = WorkOrderFactory(
            project=project,
            created_by=admin_user,
            work_order_type="cutter",
        )
        WorkOrderTaskLineFactory(
            work_order=wo,
            part=part,
            operation=operation_cut,
            quantity=3,
        )
        WorkOrderIssueLineFactory(
            work_order=wo,
            material_stock_lot=msi,
            quantity=1,
        )
        WorkOrderOutputLineFactory(
            work_order=wo,
            part=part,
            quantity=3,
        )
        return post_work_order(
            wo,
            user=admin_user,
            allow_deviation=True,
            deviation_reason="factory_boy seed",
        )

    return _make


@pytest.fixture
def part_with_length(project, material):
    """Part with length_mm populated — required for optimize."""
    return Part.objects.create(
        project=project,
        material=material,
        code="P-1000",
        name="Стержень 1000мм",
        length_mm=1000,
    )


@pytest.fixture
def wo_draft_cutter_ready(
    project,
    employee_a,
    admin_user,
    operation_cut,
    material,
    part_with_length,
    receipt_line_material,
    posted_receipt,
    default_warehouse,
):
    """Draft cutter WO with 1 TaskLine (part_with_length x 3) + 1 MSI 6000mm of the same material."""
    wo = WorkOrder.objects.create(
        project=project,
        number="ОР-C-OPT-001",
        work_order_type=WorkOrderType.CUTTER,
        status=WorkOrderStatus.DRAFT,
        work_date=date(2026, 5, 1),
        created_by=admin_user,
        kerf_mm=Decimal("3.00"),
        remnant_threshold_mm=200,
        allow_join_from_two=False,
    )
    from apps.workorders.models import WorkOrderTaskLine

    WorkOrderTaskLine.objects.create(
        work_order=wo,
        part=part_with_length,
        operation=operation_cut,
        quantity=3,
        norm_hours_per_unit=Decimal("1.00"),
    )
    MaterialStockLot.objects.create(
        project=project,
        material=material,
        warehouse=default_warehouse,
        quantity=1,
        length_mm=6000,
        origin=MaterialStockLot.Origin.RECEIPT,
        receipt_line=receipt_line_material,
    )
    return wo


@pytest.fixture
def wo_draft_cutter_multi_material(
    project,
    employee_a,
    admin_user,
    operation_cut,
    material,
    part_with_length,
    posted_receipt,
    default_warehouse,
):
    """Draft cutter WO with 2 TaskLines of 2 different materials + matching MSI stock for each."""
    mat_b = Material.objects.create(code="M-B", name="M-B")
    part_b = Part.objects.create(
        project=project,
        material=mat_b,
        code="P-B",
        name="Труба 800мм",
        length_mm=800,
    )
    wo = WorkOrder.objects.create(
        project=project,
        number="ОР-C-OPT-MM-001",
        work_order_type=WorkOrderType.CUTTER,
        status=WorkOrderStatus.DRAFT,
        work_date=date(2026, 5, 1),
        created_by=admin_user,
        kerf_mm=Decimal("3.00"),
        remnant_threshold_mm=200,
        allow_join_from_two=False,
    )
    from apps.workorders.models import WorkOrderTaskLine

    WorkOrderTaskLine.objects.create(
        work_order=wo,
        part=part_with_length,
        operation=operation_cut,
        quantity=2,
        norm_hours_per_unit=Decimal("1.00"),
    )
    WorkOrderTaskLine.objects.create(
        work_order=wo,
        part=part_b,
        operation=operation_cut,
        quantity=2,
        norm_hours_per_unit=Decimal("1.00"),
    )
    line_a = StockReceiptLine.objects.create(receipt=posted_receipt, material=material, quantity=1)
    line_b = StockReceiptLine.objects.create(receipt=posted_receipt, material=mat_b, quantity=1)
    MaterialStockLot.objects.create(
        project=project,
        material=material,
        warehouse=default_warehouse,
        quantity=1,
        length_mm=6000,
        origin=MaterialStockLot.Origin.RECEIPT,
        receipt_line=line_a,
    )
    MaterialStockLot.objects.create(
        project=project,
        material=mat_b,
        warehouse=default_warehouse,
        quantity=1,
        length_mm=4000,
        origin=MaterialStockLot.Origin.RECEIPT,
        receipt_line=line_b,
    )
    return wo
