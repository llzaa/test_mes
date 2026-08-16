"""Concurrency tests for state transitions under race conditions.

Uses @pytest.mark.django_db(transaction=True) to allow real commits between
threads (default @pytest.mark.django_db wraps in single transaction which
blocks concurrent visibility).

Note: transaction=True tests use TRUNCATE-based cleanup, which removes
migration-seeded data (Operations). Local fixture overrides use
get_or_create so catalog rows exist regardless of cleanup order.

ADR-0004: WorkOrder лише {DRAFT, POSTED}. Старий issue+cancel race
(`test_concurrent_cancel_and_issue_exclusive`) видалено — у 2-state моделі
немає cancel-flow.
"""

from concurrent.futures import ThreadPoolExecutor

import pytest
from django.core.exceptions import ValidationError
from django.db import connections

from apps.workorders.models import WorkOrder, WorkOrderStatus
from apps.workorders.services.state import post_work_order

# ---------------------------------------------------------------------------
# Local fixture overrides for transaction=True isolation
# The parent conftest uses Operation.objects.get() which fails after TRUNCATE.
# These overrides use get_or_create so catalog rows exist in every test.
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
def test_concurrent_post_same_wo_idempotent_or_one_wins(
    wo_draft_cutter, msi, admin_user, part, operation_cut
):
    """Concurrent post attempts on the SAME WO — only one succeeds; other gets
    'wrong status' ValidationError.

    (Not deadlock; select_for_update serializes; second waits then sees status=posted.)
    """
    from apps.workorders.models import (
        WorkOrderIssueLine,
        WorkOrderOutputLine,
        WorkOrderTaskLine,
    )

    WorkOrderTaskLine.objects.create(
        work_order=wo_draft_cutter,
        part=part,
        operation=operation_cut,
        quantity=3,
    )
    WorkOrderIssueLine.objects.create(
        work_order=wo_draft_cutter,
        material_stock_lot=msi,
        quantity=1,
    )
    WorkOrderOutputLine.objects.create(
        work_order=wo_draft_cutter,
        part=part,
        quantity=3,
    )

    results: dict = {"a": None, "b": None}
    errors: dict = {"a": None, "b": None}

    def do_post(key):
        try:
            wo = WorkOrder.objects.get(pk=wo_draft_cutter.id)
            results[key] = post_work_order(
                wo,
                admin_user,
                allow_deviation=True,
                deviation_reason="race",
            )
        except ValidationError as e:
            errors[key] = e
        except Exception as e:
            errors[key] = e
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as ex:
        fa = ex.submit(do_post, "a")
        fb = ex.submit(do_post, "b")
        fa.result()
        fb.result()

    succ = sum(1 for r in results.values() if r is not None)
    err = sum(1 for e in errors.values() if e is not None)
    assert succ == 1
    assert err == 1
    # Verify WO is in POSTED state
    wo_draft_cutter.refresh_from_db()
    assert wo_draft_cutter.status == WorkOrderStatus.POSTED
