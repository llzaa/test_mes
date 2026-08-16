from datetime import date
from decimal import Decimal

import pytest

from apps.workorders.models import (
    Operation,
    ProductionReport,
    ProductionReportLine,
    WorkOrder,
    WorkOrderStatus,
    WorkOrderTaskLine,
    WorkOrderType,
)


@pytest.mark.django_db
def test_production_report_creation(project, admin_user, employee_a):
    wo = WorkOrder.objects.create(
        project=project,
        number="ОР-C-001",
        work_order_type="cutter",
        status=WorkOrderStatus.POSTED,
        work_date=date(2026, 5, 1),
        created_by=admin_user,
        kerf_mm=Decimal("3.00"),
        remnant_threshold_mm=200,
        allow_join_from_two=False,
    )
    report = ProductionReport.objects.create(
        number="ЗВ-0001",
        work_order=wo,
        shift_date=date(2026, 5, 12),
        created_by=admin_user,
        status=ProductionReport.Status.DRAFT,
    )
    assert report.pk is not None
    assert report.status == "draft"
    assert report.posted_at is None
    assert report.reversal_of_id is None


@pytest.mark.django_db
def test_production_report_can_reverse_itself(project, admin_user):
    wo = WorkOrder.objects.create(
        project=project,
        number="ОР-C-002",
        work_order_type="cutter",
        status=WorkOrderStatus.POSTED,
        work_date=date(2026, 5, 1),
        created_by=admin_user,
        kerf_mm=Decimal("3.00"),
        remnant_threshold_mm=200,
        allow_join_from_two=False,
    )
    orig = ProductionReport.objects.create(
        number="ЗВ-0010",
        work_order=wo,
        shift_date=date(2026, 5, 12),
        created_by=admin_user,
        status=ProductionReport.Status.POSTED,
    )
    reverse = ProductionReport.objects.create(
        number="ЗВ-0011",
        work_order=wo,
        shift_date=date(2026, 5, 13),
        created_by=admin_user,
        status=ProductionReport.Status.POSTED,
        reversal_of=orig,
    )
    assert reverse.reversal_of == orig


@pytest.mark.django_db
def test_production_report_line_creation(project, admin_user, part):
    """Минимальный smoke-тест: Line модель створюється коректно."""
    wo = WorkOrder.objects.create(
        project=project,
        number="ОР-C-003",
        work_order_type="cutter",
        status=WorkOrderStatus.POSTED,
        work_date=date(2026, 5, 1),
        created_by=admin_user,
        kerf_mm=Decimal("3.00"),
        remnant_threshold_mm=200,
        allow_join_from_two=False,
    )
    operation = Operation.objects.create(
        code="OP-CUT-1",
        name="Різання",
        work_order_types=[WorkOrderType.CUTTER.value],
    )
    task_line = WorkOrderTaskLine.objects.create(
        work_order=wo,
        part=part,
        quantity=10,
        operation=operation,
    )
    report = ProductionReport.objects.create(
        number="ЗВ-0020",
        work_order=wo,
        shift_date=date(2026, 5, 12),
        created_by=admin_user,
        status=ProductionReport.Status.DRAFT,
    )
    line = ProductionReportLine.objects.create(
        report=report,
        task_line=task_line,
        produced_qty=5,
        hours_spent=Decimal("2.50"),
        material_consumed_qty=120,
    )
    assert line.pk is not None
    assert line.produced_qty == 5
    assert line.hours_spent == Decimal("2.50")
    assert line.material_consumed_qty == 120
