"""Concurrency tests for cutter optimize() — select_for_update sequential execution.

Uses @pytest.mark.django_db(transaction=True) to allow real commits between
threads (default mark wraps in single transaction which blocks concurrent
visibility).

Note: transaction=True tests use TRUNCATE-based cleanup, which removes
migration-seeded data (Operations). The local ``operation_cut`` fixture
override uses ``get_or_create`` so the Operation catalog row exists
regardless of cleanup order.
"""

import threading

import pytest
from django.db import connections

from apps.workorders.models import WorkOrder
from apps.workorders.services.cutter import optimize

# ---------------------------------------------------------------------------
# Local fixture overrides for transaction=True isolation
# The parent conftest uses Operation.objects.get() which fails after TRUNCATE.
# ---------------------------------------------------------------------------


@pytest.fixture
def operation_cut(db):
    from apps.workorders.models import Operation

    op, _ = Operation.objects.get_or_create(
        code="CUT_STEEL",
        defaults={"name": "Різання", "work_order_types": ["cutter"], "is_active": True},
    )
    return op


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_concurrent_optimize_sequential_execution(wo_draft_cutter_ready, admin_user):
    """Two threads calling optimize on the same WO serialize via select_for_update.

    Final state: exactly 1 CPL (latest optimize wins; re-optimize wipes prior plan),
    no errors raised from either thread.
    """
    wo_id = wo_draft_cutter_ready.id
    user_id = admin_user.id
    errors: list[Exception] = []

    def run() -> None:
        try:
            from apps.core.models import User

            wo = WorkOrder.objects.get(pk=wo_id)
            user = User.objects.get(pk=user_id)
            optimize(wo, user)
        except Exception as e:
            errors.append(e)
        finally:
            connections.close_all()

    t1 = threading.Thread(target=run)
    t2 = threading.Thread(target=run)
    t1.start()
    t2.start()
    t1.join(timeout=30)
    t2.join(timeout=30)

    assert errors == [], f"Expected no errors, got {errors!r}"
    wo_draft_cutter_ready.refresh_from_db()
    assert wo_draft_cutter_ready.cut_plan_lines.count() == 1


@pytest.mark.django_db(transaction=True)
def test_optimize_during_issue_of_other_wo(
    wo_draft_cutter_ready,
    wo_draft_cutter_other,
    admin_user,
):
    """wo_A optimize completes; adding task lines to wo_B doesn't corrupt wo_A state."""
    from apps.bom.models import Part
    from apps.workorders.models import WorkOrderTaskLine

    optimize(wo_draft_cutter_ready, admin_user)

    # Create a minimal part to avoid empty-task error in wo_draft_cutter_other — OK to raise deficit
    material = wo_draft_cutter_ready.project.material_stock_lots.first().material
    p = Part.objects.filter(material=material, length_mm__isnull=False).first()
    WorkOrderTaskLine.objects.create(
        work_order=wo_draft_cutter_other,
        part=p,
        operation=wo_draft_cutter_ready.task_lines.first().operation,
        quantity=1,
        norm_hours_per_unit="1.00",
    )

    # wo_A state intact
    wo_draft_cutter_ready.refresh_from_db()
    assert wo_draft_cutter_ready.cut_plan_lines.count() == 1
