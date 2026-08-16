"""DELETE /work-orders/{id} прибирає внутрішню структуру WO попри PROTECT-FK.

Subordinate документи (MIN/PR/GR) — блокери, як було. Внутрішні
task_lines / issue_lines / output_lines / cut plan + placements
зачищуються в одній транзакції.
"""

from __future__ import annotations

from datetime import date

import pytest
from django.test import Client

from apps.workorders.models import (
    WorkOrder,
    WorkOrderCutPlanLine,
    WorkOrderCutPlanPlacement,
    WorkOrderOutputLine,
    WorkOrderTaskLine,
)


@pytest.fixture
def auth_client(admin_user):
    c = Client()
    c.force_login(admin_user)
    return c


@pytest.mark.django_db
def test_delete_wo_with_task_lines_and_cut_plan(
    auth_client, wo_draft_cutter, part, operation_cut, msi
):
    """DRAFT WO з task_line + cut_plan_line + placement → 204, все зачищено."""
    line = WorkOrderTaskLine.objects.create(
        work_order=wo_draft_cutter,
        part=part,
        operation=operation_cut,
        quantity=3,
    )
    output = WorkOrderOutputLine.objects.create(work_order=wo_draft_cutter, part=part, quantity=3)
    cpl = WorkOrderCutPlanLine.objects.create(
        work_order=wo_draft_cutter,
        task_line=line,
        source_material_stock_lot=msi,
        source_length_mm=6000,
        segment_length_mm=1000,
        kerf_mm="3.00",
        sort_order=0,
    )
    WorkOrderCutPlanPlacement.objects.create(
        cut_plan_line=cpl,
        task_line=line,
        output_line=output,
        part=part,
        part_code_snapshot=part.code,
        part_length_mm=1000,
        sort_order=0,
    )

    wo_id = wo_draft_cutter.id
    resp = auth_client.delete(f"/api/work-orders/{wo_id}")
    assert resp.status_code == 204, resp.content

    assert not WorkOrder.objects.filter(pk=wo_id).exists()
    assert not WorkOrderTaskLine.objects.filter(work_order_id=wo_id).exists()
    assert not WorkOrderCutPlanLine.objects.filter(work_order_id=wo_id).exists()
    assert not WorkOrderCutPlanPlacement.objects.filter(cut_plan_line__work_order_id=wo_id).exists()


@pytest.mark.django_db
def test_delete_wo_still_blocked_by_min(
    auth_client, wo_draft_cutter, part, operation_cut, admin_user
):
    """Subordinate MIN залишається blocker — повертає 409 + blockers list."""
    from apps.workorders.models import MaterialIssueNote

    MaterialIssueNote.objects.create(
        number="MIN-BLK-001",
        project=wo_draft_cutter.project,
        work_order=wo_draft_cutter,
        issue_date=date(2026, 5, 21),
        storekeeper=admin_user,
        recipient=admin_user,
        created_by=admin_user,
    )
    resp = auth_client.delete(f"/api/work-orders/{wo_draft_cutter.id}")
    assert resp.status_code == 409
    body = resp.json()
    assert any(b["type"] == "material_issue_note" for b in body["blockers"])
    # WO not deleted
    assert WorkOrder.objects.filter(pk=wo_draft_cutter.id).exists()
