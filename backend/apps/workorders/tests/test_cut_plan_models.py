from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.workorders.models import (
    WorkOrderCutPlanLine,
    WorkOrderCutPlanPlacement,
    WorkOrderOutputLine,
    WorkOrderTaskLine,
)


@pytest.mark.django_db
def test_cut_plan_line_create(wo_draft_cutter, msi, part, operation_cut):
    task = WorkOrderTaskLine.objects.create(
        work_order=wo_draft_cutter,
        part=part,
        quantity=1,
        operation=operation_cut,
    )
    output = WorkOrderOutputLine.objects.create(
        work_order=wo_draft_cutter,
        part=part,
        quantity=1,
    )
    cpl = WorkOrderCutPlanLine.objects.create(
        work_order=wo_draft_cutter,
        task_line=task,
        output_line=output,
        source_material_stock_lot=msi,
        source_length_mm=6000,
        segment_length_mm=500,
        kerf_mm=Decimal("3.00"),
        sort_order=0,
    )
    assert cpl.id is not None


@pytest.mark.django_db
def test_cut_plan_line_allows_null_task_for_multi_placement(
    wo_draft_cutter,
    msi,
):
    cpl = WorkOrderCutPlanLine.objects.create(
        work_order=wo_draft_cutter,
        source_material_stock_lot=msi,
        source_length_mm=6000,
        segment_length_mm=1000,
        kerf_mm=Decimal("3.00"),
        sort_order=0,
    )
    assert cpl.task_line is None


@pytest.mark.django_db
def test_cut_plan_placement_create(wo_draft_cutter, msi, part, operation_cut):
    task = WorkOrderTaskLine.objects.create(
        work_order=wo_draft_cutter,
        part=part,
        quantity=2,
        operation=operation_cut,
    )
    output = WorkOrderOutputLine.objects.create(
        work_order=wo_draft_cutter,
        part=part,
        quantity=2,
    )
    cpl = WorkOrderCutPlanLine.objects.create(
        work_order=wo_draft_cutter,
        source_material_stock_lot=msi,
        source_length_mm=6000,
        segment_length_mm=1200,
        kerf_mm=Decimal("3.00"),
        sort_order=0,
    )
    p = WorkOrderCutPlanPlacement.objects.create(
        cut_plan_line=cpl,
        task_line=task,
        output_line=output,
        part=part,
        part_code_snapshot=part.code,
        part_length_mm=600,
        sort_order=0,
    )
    assert p.id is not None


@pytest.mark.django_db
def test_placement_cascade_on_cpl_delete(wo_draft_cutter, msi, part, operation_cut):
    task = WorkOrderTaskLine.objects.create(
        work_order=wo_draft_cutter,
        part=part,
        quantity=1,
        operation=operation_cut,
    )
    output = WorkOrderOutputLine.objects.create(
        work_order=wo_draft_cutter,
        part=part,
        quantity=1,
    )
    cpl = WorkOrderCutPlanLine.objects.create(
        work_order=wo_draft_cutter,
        source_material_stock_lot=msi,
        source_length_mm=6000,
        segment_length_mm=500,
        kerf_mm=Decimal("3.00"),
        sort_order=0,
    )
    p = WorkOrderCutPlanPlacement.objects.create(
        cut_plan_line=cpl,
        task_line=task,
        output_line=output,
        part=part,
        part_code_snapshot="P",
        part_length_mm=500,
        sort_order=0,
    )
    cpl.delete()
    assert not WorkOrderCutPlanPlacement.objects.filter(id=p.id).exists()


@pytest.mark.django_db
def test_cpl_i2_source_length_at_least_segment(wo_draft_cutter, msi):
    cpl = WorkOrderCutPlanLine(
        work_order=wo_draft_cutter,
        source_material_stock_lot=msi,
        source_length_mm=500,
        segment_length_mm=1000,
        kerf_mm=Decimal("3.00"),
        sort_order=0,
    )
    with pytest.raises(ValidationError) as exc:
        cpl.full_clean()
    assert "source_length_mm" in exc.value.message_dict


@pytest.mark.django_db
def test_cpl_i3_remnant_and_scrap_mutually_exclusive(wo_draft_cutter, msi):
    cpl = WorkOrderCutPlanLine(
        work_order=wo_draft_cutter,
        source_material_stock_lot=msi,
        source_length_mm=6000,
        segment_length_mm=1000,
        kerf_mm=Decimal("3.00"),
        remnant_length_mm=4000,
        scrap_length_mm=500,
        sort_order=0,
    )
    with pytest.raises(ValidationError) as exc:
        cpl.full_clean()
    assert (
        "remnant_length_mm" in exc.value.message_dict or "scrap_length_mm" in exc.value.message_dict
    )


@pytest.mark.django_db
def test_cpl_i4_task_null_forces_output_null(wo_draft_cutter, msi, part, operation_cut):
    from apps.workorders.models import WorkOrderOutputLine, WorkOrderTaskLine

    WorkOrderTaskLine.objects.create(
        work_order=wo_draft_cutter,
        part=part,
        operation=operation_cut,
        quantity=1,
        norm_hours_per_unit=Decimal("1.00"),
    )
    ol = WorkOrderOutputLine.objects.create(work_order=wo_draft_cutter, part=part, quantity=1)
    cpl = WorkOrderCutPlanLine(
        work_order=wo_draft_cutter,
        source_material_stock_lot=msi,
        source_length_mm=6000,
        segment_length_mm=1000,
        kerf_mm=Decimal("3.00"),
        task_line=None,
        output_line=ol,  # violates I4
        sort_order=0,
    )
    with pytest.raises(ValidationError) as exc:
        cpl.full_clean()
    assert "output_line" in exc.value.message_dict


@pytest.mark.django_db
def test_placement_i5_material_must_match(
    wo_draft_cutter, msi, part, operation_cut, project, other_project_part
):
    from apps.workorders.models import WorkOrderOutputLine, WorkOrderTaskLine

    tl = WorkOrderTaskLine.objects.create(
        work_order=wo_draft_cutter,
        part=part,
        operation=operation_cut,
        quantity=1,
        norm_hours_per_unit=Decimal("1.00"),
    )
    ol = WorkOrderOutputLine.objects.create(work_order=wo_draft_cutter, part=part, quantity=1)
    cpl = WorkOrderCutPlanLine.objects.create(
        work_order=wo_draft_cutter,
        source_material_stock_lot=msi,
        source_length_mm=6000,
        segment_length_mm=1000,
        kerf_mm=Decimal("3.00"),
        task_line=tl,
        output_line=ol,
        sort_order=0,
    )
    placement = WorkOrderCutPlanPlacement(
        cut_plan_line=cpl,
        task_line=tl,
        output_line=ol,
        part=other_project_part,  # different material
        part_code_snapshot="P-X",
        part_length_mm=1000,
        sort_order=0,
    )
    with pytest.raises(ValidationError) as exc:
        placement.full_clean()
    assert "part" in exc.value.message_dict
