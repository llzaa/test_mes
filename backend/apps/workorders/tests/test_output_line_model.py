import pytest
from django.core.exceptions import ValidationError

from apps.workorders.models import WorkOrderOutputLine


@pytest.mark.django_db
def test_cutter_output_valid(wo_draft_cutter, part):
    line = WorkOrderOutputLine(
        work_order=wo_draft_cutter,
        part=part,
        quantity=10,
    )
    line.full_clean()
    line.save()
    assert line.id is not None


@pytest.mark.django_db
def test_output_xor_targets(wo_draft_cutter, part, assembly):
    line = WorkOrderOutputLine(
        work_order=wo_draft_cutter,
        part=part,
        assembly=assembly,
        quantity=1,
    )
    with pytest.raises(ValidationError):
        line.full_clean()


@pytest.mark.django_db
def test_output_quantity_positive(wo_draft_cutter, part):
    line = WorkOrderOutputLine(
        work_order=wo_draft_cutter,
        part=part,
        quantity=0,
    )
    with pytest.raises(ValidationError):
        line.full_clean()


@pytest.mark.django_db
def test_output_storekeeper_nullable(wo_draft_cutter, part, employee_worker):
    line = WorkOrderOutputLine(
        work_order=wo_draft_cutter,
        part=part,
        quantity=5,
        storekeeper=employee_worker,
    )
    line.full_clean()
    line.save()
    assert line.storekeeper_id == employee_worker.id
