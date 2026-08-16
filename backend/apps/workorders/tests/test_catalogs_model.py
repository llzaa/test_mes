import pytest
from django.db import IntegrityError

from apps.workorders.models import Operation


@pytest.mark.django_db
def test_operation_create_with_types():
    op = Operation.objects.create(
        code="TEST_OP",
        name="Тест",
        work_order_types=["cutter"],
    )
    assert op.id is not None
    assert op.is_active is True
    assert op.work_order_types == ["cutter"]


@pytest.mark.django_db
def test_operation_code_unique():
    Operation.objects.create(
        code="X",
        name="X1",
        work_order_types=["cutter"],
    )
    with pytest.raises(IntegrityError):
        Operation.objects.create(
            code="X",
            name="X2",
            work_order_types=["cutter"],
        )
