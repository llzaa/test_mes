from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.db.models.deletion import ProtectedError

from apps.workorders.models import WorkOrder, WorkOrderStatus, WorkOrderType


@pytest.mark.django_db
def test_cutter_valid(project, employee_a, admin_user):
    wo = WorkOrder(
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
    wo.full_clean()
    wo.save()
    assert wo.id is not None


@pytest.mark.django_db
def test_cutter_requires_kerf_mm(project, employee_a, admin_user):
    wo = WorkOrder(
        project=project,
        number="ОР-C-001",
        work_order_type="cutter",
        status="draft",
        work_date=date(2026, 5, 1),
        created_by=admin_user,
        remnant_threshold_mm=200,
        allow_join_from_two=False,
        # kerf_mm missing
    )
    with pytest.raises(ValidationError) as exc:
        wo.full_clean()
    assert "kerf_mm" in exc.value.message_dict


@pytest.mark.django_db
def test_cutter_requires_remnant_threshold(project, employee_a, admin_user):
    wo = WorkOrder(
        project=project,
        number="ОР-C-001",
        work_order_type="cutter",
        status="draft",
        work_date=date(2026, 5, 1),
        created_by=admin_user,
        kerf_mm=Decimal("3.00"),
        allow_join_from_two=False,
    )
    with pytest.raises(ValidationError) as exc:
        wo.full_clean()
    assert "remnant_threshold_mm" in exc.value.message_dict


@pytest.mark.django_db
def test_cutter_requires_allow_join(project, employee_a, admin_user):
    wo = WorkOrder(
        project=project,
        number="ОР-C-001",
        work_order_type="cutter",
        status="draft",
        work_date=date(2026, 5, 1),
        created_by=admin_user,
        kerf_mm=Decimal("3.00"),
        remnant_threshold_mm=200,
    )
    with pytest.raises(ValidationError) as exc:
        wo.full_clean()
    assert "allow_join_from_two" in exc.value.message_dict


@pytest.mark.django_db
def test_number_unique(project, employee_a, admin_user):
    WorkOrder.objects.create(
        project=project,
        number="ОР-C-001",
        work_order_type="cutter",
        status="draft",
        work_date=date(2026, 5, 1),
        created_by=admin_user,
        kerf_mm=Decimal("3.00"),
        remnant_threshold_mm=200,
        allow_join_from_two=False,
    )
    with pytest.raises(IntegrityError):
        WorkOrder.objects.create(
            project=project,
            number="ОР-C-001",
            work_order_type="cutter",
            status="draft",
            work_date=date(2026, 5, 2),
            created_by=admin_user,
            kerf_mm=Decimal("3.00"),
            remnant_threshold_mm=200,
            allow_join_from_two=False,
        )


@pytest.mark.django_db
def test_project_protect(project, employee_a, admin_user):
    WorkOrder.objects.create(
        project=project,
        number="ОР-C-001",
        work_order_type="cutter",
        status="draft",
        work_date=date(2026, 5, 1),
        created_by=admin_user,
        kerf_mm=Decimal("3.00"),
        remnant_threshold_mm=200,
        allow_join_from_two=False,
    )
    with pytest.raises(ProtectedError):
        project.delete()
