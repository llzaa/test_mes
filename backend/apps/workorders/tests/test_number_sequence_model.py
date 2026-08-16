import pytest
from django.db import IntegrityError

from apps.workorders.models import WorkOrderNumberSequence


@pytest.mark.django_db
def test_sequence_default_next_number_is_1(project):
    seq = WorkOrderNumberSequence.objects.create(
        project=project,
        work_order_type="cutter",
    )
    assert seq.next_number == 1


@pytest.mark.django_db
def test_sequence_unique_per_project_and_type(project):
    WorkOrderNumberSequence.objects.create(
        project=project,
        work_order_type="cutter",
    )
    with pytest.raises(IntegrityError):
        WorkOrderNumberSequence.objects.create(
            project=project,
            work_order_type="cutter",
        )
