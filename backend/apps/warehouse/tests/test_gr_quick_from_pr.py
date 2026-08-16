"""Tests for one-click GR creation from a posted ProductionReport.

Endpoint: POST /api/warehouse/goods-receipts/drafts/ з
`{ production_report_id, autofill_from_pr: True }`.

Service: apps.warehouse.services.goods_receipt.create_quick_draft_from_pr
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.bom.models import Part, Project
from apps.catalog.models import Material
from apps.core.models import User
from apps.warehouse.models import GoodsReceipt
from apps.warehouse.services.goods_receipt import (
    create_quick_draft_from_pr as gr_quick_from_pr,
)
from apps.workorders.models import (
    Operation,
    ProductionReport,
    WorkOrder,
    WorkOrderStatus,
    WorkOrderTaskLine,
    WorkOrderType,
)
from apps.workorders.services.production_report import (
    ProductionReportLineInput,
)
from apps.workorders.services.production_report import (
    create_draft as pr_create_draft,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def project():
    return Project.objects.create(code="GRQ", name="GR-quick project")


@pytest.fixture
def admin_user():
    return User.objects.create_superuser(
        tab_no="GRQ-A",
        email="grq-admin@mail.com",
        password="pw",
        last_name="GRQ admin",
    )


@pytest.fixture
def material():
    return Material.objects.create(code="GRQ-MAT", name="GRQ matrix")


@pytest.fixture
def part(project, material):
    return Part.objects.create(
        project=project,
        material=material,
        code="GRQ-P-1",
        name="GRQ part 1",
        length_mm=1000,
    )


@pytest.fixture
def operation_cut():
    return Operation.objects.create(
        code="CUT",
        name="Різання",
        work_order_types=[WorkOrderType.CUTTER],
        is_active=True,
    )


@pytest.fixture
def posted_wo(project, admin_user, operation_cut, part):
    """Cutter WO у POSTED з 1 task_line. Bypassing optimize-сід для простоти."""
    wo = WorkOrder.objects.create(
        project=project,
        number="GRQ-C-001",
        work_order_type=WorkOrderType.CUTTER,
        status=WorkOrderStatus.POSTED,
        work_date=date(2026, 5, 20),
        created_by=admin_user,
        kerf_mm=Decimal("3.00"),
        remnant_threshold_mm=200,
        allow_join_from_two=False,
    )
    WorkOrderTaskLine.objects.create(
        work_order=wo,
        part=part,
        operation=operation_cut,
        quantity=3,
    )
    return wo


def _build_posted_pr(wo: WorkOrder, admin_user: User, qty: int = 2) -> ProductionReport:
    task_line = wo.task_lines.first()
    pr = pr_create_draft(
        wo=wo,
        shift_date=wo.work_date,
        created_by=admin_user,
        lines=[
            ProductionReportLineInput(
                task_line_id=task_line.id,
                produced_qty=qty,
                hours_spent=Decimal("0.00"),
            )
        ],
        notes="",
    )
    pr.status = ProductionReport.Status.POSTED
    pr.save(update_fields=["status"])
    return pr


def test_quick_gr_from_posted_pr_creates_part_lines(posted_wo, admin_user):
    pr = _build_posted_pr(posted_wo, admin_user, qty=2)
    gr = gr_quick_from_pr(pr=pr, storekeeper=admin_user)
    assert gr.status == GoodsReceipt.Status.DRAFT
    assert gr.production_report_id == pr.id
    assert gr.project_id == pr.project_id
    assert gr.work_order_id == pr.work_order_id
    assert gr.storekeeper_id == admin_user.id
    lines = list(gr.lines.all())
    assert len(lines) == 1
    assert lines[0].qty == 2
    assert lines[0].part_id == pr.work_order.task_lines.first().part_id


def test_quick_gr_aggregates_multiple_pr_lines_per_part(posted_wo, admin_user):
    task_line = posted_wo.task_lines.first()
    pr = pr_create_draft(
        wo=posted_wo,
        shift_date=posted_wo.work_date,
        created_by=admin_user,
        lines=[
            ProductionReportLineInput(
                task_line_id=task_line.id,
                produced_qty=1,
                hours_spent=Decimal("0.00"),
            ),
            ProductionReportLineInput(
                task_line_id=task_line.id,
                produced_qty=2,
                hours_spent=Decimal("0.00"),
            ),
        ],
        notes="",
    )
    pr.status = ProductionReport.Status.POSTED
    pr.save(update_fields=["status"])

    gr = gr_quick_from_pr(pr=pr, storekeeper=admin_user)
    lines = list(gr.lines.all())
    assert len(lines) == 1
    assert lines[0].qty == 3  # 1 + 2


def test_quick_gr_skips_zero_qty_lines(posted_wo, admin_user):
    pr = _build_posted_pr(posted_wo, admin_user, qty=0)
    with pytest.raises(ValidationError):
        gr_quick_from_pr(pr=pr, storekeeper=admin_user)


def test_quick_gr_rejects_draft_pr(posted_wo, admin_user):
    task_line = posted_wo.task_lines.first()
    pr = pr_create_draft(
        wo=posted_wo,
        shift_date=posted_wo.work_date,
        created_by=admin_user,
        lines=[
            ProductionReportLineInput(
                task_line_id=task_line.id,
                produced_qty=1,
                hours_spent=Decimal("0.00"),
            )
        ],
        notes="",
    )
    # status=DRAFT (default)
    with pytest.raises(ValidationError):
        gr_quick_from_pr(pr=pr, storekeeper=admin_user)


def test_quick_gr_idempotency_409_on_second_call(posted_wo, admin_user):
    pr = _build_posted_pr(posted_wo, admin_user, qty=2)
    gr_quick_from_pr(pr=pr, storekeeper=admin_user)
    with pytest.raises(ValidationError):
        gr_quick_from_pr(pr=pr, storekeeper=admin_user)


def test_quick_gr_endpoint_201(client, posted_wo, admin_user):
    pr = _build_posted_pr(posted_wo, admin_user, qty=2)
    client.force_login(admin_user)
    resp = client.post(
        "/api/warehouse/goods-receipts/drafts/",
        data={"production_report_id": pr.id, "autofill_from_pr": True},
        content_type="application/json",
    )
    assert resp.status_code == 201, resp.content
    body = resp.json()
    assert body["status"] == "draft"
    assert len(body["lines"]) >= 1
    pr.refresh_from_db()
    assert pr.goods_receipt.id == body["id"]


def test_quick_gr_endpoint_no_body_keeps_empty_draft(client, admin_user):
    """Backward-compat: no body → empty draft."""
    client.force_login(admin_user)
    resp = client.post(
        "/api/warehouse/goods-receipts/drafts/",
        content_type="application/json",
    )
    assert resp.status_code == 201, resp.content
    body = resp.json()
    assert body["status"] == "draft"
    assert body["lines"] == []
