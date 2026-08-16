import pytest
from django.core.exceptions import ValidationError

from apps.workorders.models import WorkOrderTaskLine


@pytest.mark.django_db
def test_cutter_task_valid(wo_draft_cutter, part, operation_cut):
    line = WorkOrderTaskLine(
        work_order=wo_draft_cutter,
        part=part,
        quantity=5,
        operation=operation_cut,
    )
    line.full_clean()
    line.save()
    assert line.id is not None
    assert line.unit == "шт"


@pytest.mark.django_db
def test_cutter_task_rejects_assembly(wo_draft_cutter, assembly, operation_cut):
    line = WorkOrderTaskLine(
        work_order=wo_draft_cutter,
        assembly=assembly,
        quantity=1,
        operation=operation_cut,
    )
    with pytest.raises(ValidationError):
        line.full_clean()


@pytest.mark.django_db
def test_task_quantity_positive_db_constraint(wo_draft_cutter, part, operation_cut):
    line = WorkOrderTaskLine(
        work_order=wo_draft_cutter,
        part=part,
        quantity=0,
        operation=operation_cut,
    )
    with pytest.raises(ValidationError):
        line.full_clean()


@pytest.mark.django_db
def test_exactly_one_target_xor(wo_draft_cutter, part, assembly, operation_cut):
    line = WorkOrderTaskLine(
        work_order=wo_draft_cutter,
        part=part,
        assembly=assembly,
        quantity=1,
        operation=operation_cut,
    )
    with pytest.raises(ValidationError):
        line.full_clean()


@pytest.mark.django_db
def test_task_project_match(wo_draft_cutter, other_project_part, operation_cut):
    line = WorkOrderTaskLine(
        work_order=wo_draft_cutter,
        part=other_project_part,
        quantity=1,
        operation=operation_cut,
    )
    with pytest.raises(ValidationError):
        line.full_clean()
