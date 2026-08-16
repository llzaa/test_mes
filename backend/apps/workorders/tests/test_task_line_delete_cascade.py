"""DELETE /task-lines/{id} прибирає dependent cut_plan_lines + placements.

Cut plan лежить у DRAFT-стані як optimizer-proposal — видалення task line
має автоматично знести associated cut-plan rows, інакше PROTECT FK блокує.
"""

from __future__ import annotations

import pytest
from django.test import Client

from apps.workorders.models import (
    WorkOrderCutPlanLine,
    WorkOrderCutPlanPlacement,
    WorkOrderTaskLine,
)


@pytest.fixture
def auth_client(admin_user):
    c = Client()
    c.force_login(admin_user)
    return c


@pytest.mark.django_db
def test_delete_task_line_purges_dependent_cut_plan_rows(
    auth_client, wo_draft_cutter, part, operation_cut, msi
):
    """task_line з cut_plan_line + placement → 204, всі рядки прибрано."""
    from apps.bom.models import Part
    from apps.catalog.models import Material
    from apps.workorders.models import WorkOrderOutputLine

    # Setup: WO + task_line + output_line (cut plan placements потребують output_line).
    line = WorkOrderTaskLine.objects.create(
        work_order=wo_draft_cutter,
        part=part,
        operation=operation_cut,
        quantity=3,
    )
    output = WorkOrderOutputLine.objects.create(work_order=wo_draft_cutter, part=part, quantity=3)

    # Cut plan + placement що посилаються на task_line.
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

    # Окремий cut_plan_line іншої task_line — placement з task_line=our_line
    # (моделює join-from-two де placement лежить в плані іншого хлиста).
    other_mat = Material.objects.create(code="M-OTH-DEL", name="Other")
    other_part = Part.objects.create(
        project=wo_draft_cutter.project,
        material=other_mat,
        code="P-OTH-DEL",
        name="Other Part",
    )
    other_line = WorkOrderTaskLine.objects.create(
        work_order=wo_draft_cutter,
        part=other_part,
        operation=operation_cut,
        quantity=1,
    )
    other_cpl = WorkOrderCutPlanLine.objects.create(
        work_order=wo_draft_cutter,
        task_line=other_line,
        source_material_stock_lot=msi,
        source_length_mm=6000,
        segment_length_mm=500,
        kerf_mm="3.00",
        sort_order=1,
    )
    WorkOrderCutPlanPlacement.objects.create(
        cut_plan_line=other_cpl,
        task_line=line,  # ← cross-plan placement для нашої task_line
        output_line=output,
        part=part,
        part_code_snapshot=part.code,
        part_length_mm=500,
        sort_order=0,
    )

    resp = auth_client.delete(f"/api/task-lines/{line.id}")
    assert resp.status_code == 204, resp.content

    assert not WorkOrderTaskLine.objects.filter(pk=line.id).exists()
    assert not WorkOrderCutPlanLine.objects.filter(pk=cpl.id).exists()
    # Other task_line + its cut_plan_line untouched.
    assert WorkOrderTaskLine.objects.filter(pk=other_line.id).exists()
    assert WorkOrderCutPlanLine.objects.filter(pk=other_cpl.id).exists()
    # All placements referring to deleted task_line gone.
    assert not WorkOrderCutPlanPlacement.objects.filter(task_line_id=line.id).exists()
