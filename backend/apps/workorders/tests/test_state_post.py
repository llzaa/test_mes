"""ADR-0004 — `post_work_order` ({DRAFT} → {POSTED}) cleanup.

Об'єднує колишні issue + post сценарії:
- DRAFT→POSTED transition + snapshot fields seeded
- work_date guard
- deficit validation (raises на нестачу матеріалу)
- plan-coverage validation: overproduction blocked, underproduction
  blocked unless `allow_deviation=True` with reason
- output actuals auto-seeded from planned
"""

from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from freezegun import freeze_time

from apps.workorders.models import (
    ProductionReport,
    ProductionReportLine,
    WorkOrderIssueLine,
    WorkOrderOutputLine,
    WorkOrderStatus,
    WorkOrderTaskLine,
)
from apps.workorders.services.state import post_work_order

# ---------- Happy path: DRAFT → POSTED -------------------------------------


@pytest.mark.django_db
def test_post_draft_to_posted_without_pr_needs_deviation(
    wo_draft_cutter, msi, admin_user, part, operation_cut
):
    """No production reports → total_actual=0 < total_planned=3 → потрібна deviation."""
    WorkOrderTaskLine.objects.create(
        work_order=wo_draft_cutter,
        part=part,
        operation=operation_cut,
        quantity=3,
        norm_hours_per_unit="1.5",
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

    with freeze_time("2026-04-23T10:00:00Z"):
        posted = post_work_order(
            wo_draft_cutter,
            user=admin_user,
            allow_deviation=True,
            deviation_reason="без виробництва — unit-test",
        )

    assert posted.status == WorkOrderStatus.POSTED
    assert posted.posted_at.isoformat().startswith("2026-04-23T10:00:00")
    assert "deviation" in posted.notes.lower()


@pytest.mark.django_db
def test_post_writes_snapshot_fields(wo_draft_cutter, msi, admin_user, part, operation_cut):
    """`*_snapshot` filled at post — required/available/deficit заморожуються."""
    WorkOrderTaskLine.objects.create(
        work_order=wo_draft_cutter,
        part=part,
        operation=operation_cut,
        quantity=3,
    )
    il = WorkOrderIssueLine.objects.create(
        work_order=wo_draft_cutter,
        material_stock_lot=msi,
        quantity=1,
    )
    WorkOrderOutputLine.objects.create(
        work_order=wo_draft_cutter,
        part=part,
        quantity=3,
    )
    post_work_order(
        wo_draft_cutter,
        user=admin_user,
        allow_deviation=True,
        deviation_reason="setup",
    )
    il.refresh_from_db()
    assert il.required_quantity_snapshot == 1
    assert il.available_quantity_snapshot == 1
    assert il.deficit_quantity_snapshot == 0


@pytest.mark.django_db
def test_post_seeds_actuals_from_planned(wo_draft_cutter, msi, admin_user, part, operation_cut):
    """`actual_*` fields pre-filled from planned values on post.

    IssueLine actual is seeded from `quantity` regardless. OutputLine actual
    comes from POSTED PR net (upsert step) — we need a matching PR else
    the stale OL is deleted (state.py:184-192).
    """
    task = WorkOrderTaskLine.objects.create(
        work_order=wo_draft_cutter,
        part=part,
        operation=operation_cut,
        quantity=3,
    )
    il = WorkOrderIssueLine.objects.create(
        work_order=wo_draft_cutter,
        material_stock_lot=msi,
        quantity=1,
    )
    WorkOrderOutputLine.objects.create(
        work_order=wo_draft_cutter,
        part=part,
        quantity=3,
    )
    report = ProductionReport.objects.create(
        number=f"ЗВ-SEED-{wo_draft_cutter.id}",
        work_order=wo_draft_cutter,
        shift_date=date(2026, 5, 12),
        created_by=admin_user,
        status=ProductionReport.Status.POSTED,
    )
    ProductionReportLine.objects.create(
        report=report,
        task_line=task,
        produced_qty=3,
        hours_spent=Decimal("4.00"),
        material_consumed_qty=1,
    )

    post_work_order(wo_draft_cutter, user=admin_user)

    il.refresh_from_db()
    assert il.actual_quantity == 1
    # OL was upserted with actual_quantity=3 from the PR's produced_qty
    ol = wo_draft_cutter.output_lines.get(part=part)
    assert ol.actual_quantity == 3


@pytest.mark.django_db
def test_post_preserves_pre_set_actuals(wo_draft_cutter, msi, admin_user, part, operation_cut):
    """Defensive: if non-admin pre-set actual_quantity in draft (uncommon but
    possible via direct edit), don't overwrite it on post."""
    WorkOrderTaskLine.objects.create(
        work_order=wo_draft_cutter,
        part=part,
        operation=operation_cut,
        quantity=3,
    )
    il = WorkOrderIssueLine.objects.create(
        work_order=wo_draft_cutter,
        material_stock_lot=msi,
        quantity=1,
        actual_quantity=1,  # already set
    )
    WorkOrderOutputLine.objects.create(
        work_order=wo_draft_cutter,
        part=part,
        quantity=3,
    )
    post_work_order(
        wo_draft_cutter,
        user=admin_user,
        allow_deviation=True,
        deviation_reason="setup",
    )
    il.refresh_from_db()
    assert il.actual_quantity == 1  # unchanged


# ---------- Guards: status / work_date / deficits --------------------------


@pytest.mark.django_db
def test_post_rejects_non_draft(wo_draft_cutter, msi, admin_user, part, operation_cut):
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
    post_work_order(
        wo_draft_cutter,
        user=admin_user,
        allow_deviation=True,
        deviation_reason="setup",
    )
    wo_draft_cutter.refresh_from_db()

    with pytest.raises(ValidationError) as exc:
        post_work_order(
            wo_draft_cutter,
            user=admin_user,
            allow_deviation=True,
            deviation_reason="setup",
        )
    assert "status" in exc.value.message_dict


@pytest.mark.django_db
def test_post_rejects_missing_work_date(wo_draft_cutter, msi, admin_user):
    # work_date is NOT NULL at DB level; the guard is defense-in-depth —
    # exercise it directly because the public service re-fetches via
    # select_for_update().get(), which returns the committed (non-null) value.
    from apps.workorders.services.state import _assert_work_date_set

    wo_draft_cutter.work_date = None
    with pytest.raises(ValidationError) as exc:
        _assert_work_date_set(wo_draft_cutter)
    assert "work_date" in exc.value.message_dict


@pytest.mark.django_db
def test_post_rejects_on_deficit(wo_draft_cutter, msi, admin_user, part, operation_cut):
    """Drain lot quantity to create a deficit (lot.quantity=0 → unavailable)."""
    from django.utils import timezone

    WorkOrderTaskLine.objects.create(
        work_order=wo_draft_cutter,
        part=part,
        operation=operation_cut,
        quantity=3,
    )
    msi.quantity = 0
    msi.is_deleted = True
    msi.deleted_at = timezone.now()
    msi.save(update_fields=["quantity", "is_deleted", "deleted_at"])
    WorkOrderIssueLine.objects.create(
        work_order=wo_draft_cutter,
        material_stock_lot=msi,
        quantity=1,
    )
    with pytest.raises(ValidationError) as exc:
        post_work_order(wo_draft_cutter, user=admin_user)
    assert "deficits" in exc.value.message_dict


@pytest.mark.django_db
def test_post_rejects_no_task_lines(wo_draft_cutter, msi, admin_user, part):
    """Наряд без TaskLine не може проводитись (нема плану)."""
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
    with pytest.raises(ValidationError) as exc:
        post_work_order(wo_draft_cutter, user=admin_user)
    assert "non_field_errors" in exc.value.message_dict


# ---------- Plan-coverage: over/under production ---------------------------


def _build_wo_with_pr(wo_draft_cutter, msi, admin_user, part, operation_cut, produced_qty: int):
    """Helper: WO з 1 TaskLine(qty=3) + 1 POSTED PR(produced_qty=X)."""
    task = WorkOrderTaskLine.objects.create(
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
    report = ProductionReport.objects.create(
        number=f"ЗВ-POST-{wo_draft_cutter.id}",
        work_order=wo_draft_cutter,
        shift_date=date(2026, 5, 12),
        created_by=admin_user,
        status=ProductionReport.Status.POSTED,
    )
    ProductionReportLine.objects.create(
        report=report,
        task_line=task,
        produced_qty=produced_qty,
        hours_spent=Decimal("4.00"),
        material_consumed_qty=1,
    )
    return wo_draft_cutter


@pytest.mark.django_db
def test_post_overproduction_blocked(wo_draft_cutter, msi, admin_user, part, operation_cut):
    """produced (5) > planned (3) → Перевиконання → ValidationError."""
    wo = _build_wo_with_pr(wo_draft_cutter, msi, admin_user, part, operation_cut, produced_qty=5)
    with pytest.raises(ValidationError) as exc:
        post_work_order(wo, user=admin_user)
    assert "Перевиконання" in str(exc.value)


@pytest.mark.django_db
def test_post_underproduction_blocked_without_deviation(
    wo_draft_cutter, msi, admin_user, part, operation_cut
):
    """produced (2) < planned (3) без allow_deviation → Недосдача → ValidationError."""
    wo = _build_wo_with_pr(wo_draft_cutter, msi, admin_user, part, operation_cut, produced_qty=2)
    with pytest.raises(ValidationError) as exc:
        post_work_order(wo, user=admin_user)
    assert "Недосдача" in str(exc.value)


@pytest.mark.django_db
def test_post_underproduction_allowed_with_deviation(
    wo_draft_cutter, msi, admin_user, part, operation_cut
):
    """produced (2) < planned (3) з allow_deviation + reason → POSTED + audit-note."""
    wo = _build_wo_with_pr(wo_draft_cutter, msi, admin_user, part, operation_cut, produced_qty=2)
    posted = post_work_order(
        wo,
        user=admin_user,
        allow_deviation=True,
        deviation_reason="перерва на ремонт",
    )
    assert posted.status == WorkOrderStatus.POSTED
    assert "deviation" in posted.notes.lower()
    assert "перерва на ремонт" in posted.notes


@pytest.mark.django_db
def test_post_underproduction_rejects_empty_deviation_reason(
    wo_draft_cutter, msi, admin_user, part, operation_cut
):
    """allow_deviation=True АЛЕ deviation_reason пустий → ValidationError."""
    wo = _build_wo_with_pr(wo_draft_cutter, msi, admin_user, part, operation_cut, produced_qty=2)
    with pytest.raises(ValidationError) as exc:
        post_work_order(
            wo,
            user=admin_user,
            allow_deviation=True,
            deviation_reason="   ",  # whitespace-only
        )
    assert "deviation_reason" in exc.value.message_dict


@pytest.mark.django_db
def test_post_exact_match_no_deviation_needed(
    wo_draft_cutter, msi, admin_user, part, operation_cut
):
    """produced (3) == planned (3) → no deviation needed → POSTED."""
    wo = _build_wo_with_pr(wo_draft_cutter, msi, admin_user, part, operation_cut, produced_qty=3)
    posted = post_work_order(wo, user=admin_user)
    assert posted.status == WorkOrderStatus.POSTED
