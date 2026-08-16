import pytest

from apps.workorders.models import WorkOrderStatus
from apps.workorders.services.state import unpost_work_order


@pytest.mark.django_db
def test_unpost_restores_draft(posted_wo_cutter_factory, admin_user):
    wo = posted_wo_cutter_factory()
    wo = unpost_work_order(wo, user=admin_user)
    assert wo.status == WorkOrderStatus.DRAFT
    assert wo.posted_at is None


@pytest.mark.django_db
def test_unpost_clears_actual_quantity_on_output(posted_wo_cutter_factory, admin_user):
    wo = posted_wo_cutter_factory()
    wo.output_lines.update(actual_quantity=5)
    unpost_work_order(wo, user=admin_user)
    assert all(ol.actual_quantity is None for ol in wo.output_lines.all())


@pytest.mark.django_db
def test_unpost_rejects_non_posted(wo_draft_cutter, admin_user):
    from django.core.exceptions import ValidationError

    with pytest.raises(ValidationError) as exc:
        unpost_work_order(wo_draft_cutter, user=admin_user)
    assert "status" in exc.value.message_dict


@pytest.mark.django_db
def test_unpost_blocked_by_draft_min(posted_wo_cutter_factory, admin_user, employee_a):
    """Будь-який DRAFT MIN на наряд блокує unpost — спочатку видалити чернетки."""
    from datetime import date

    from django.core.exceptions import ValidationError

    from apps.workorders.models import MaterialIssueNote

    wo = posted_wo_cutter_factory()
    MaterialIssueNote.objects.create(
        number="НВ-DRAFT-1",
        work_order=wo,
        issue_date=date(2026, 5, 12),
        storekeeper=admin_user,
        recipient=employee_a,
        status=MaterialIssueNote.Status.DRAFT,
        created_by=admin_user,
    )
    with pytest.raises(ValidationError) as exc:
        unpost_work_order(wo, user=admin_user)
    assert "чернетки накладних" in str(exc.value)


@pytest.mark.django_db
def test_unpost_blocked_by_draft_pr(posted_wo_cutter_factory, admin_user):
    """DRAFT ProductionReport блокує unpost — спочатку видалити чернетку звіту."""
    from datetime import date

    from django.core.exceptions import ValidationError

    from apps.workorders.models import ProductionReport

    wo = posted_wo_cutter_factory()
    ProductionReport.objects.create(
        number="ЗВ-DRAFT-1",
        work_order=wo,
        shift_date=date(2026, 5, 12),
        created_by=admin_user,
        status=ProductionReport.Status.DRAFT,
    )
    with pytest.raises(ValidationError) as exc:
        unpost_work_order(wo, user=admin_user)
    assert "чернетки виробничих" in str(exc.value)


@pytest.mark.django_db
def test_unpost_message_for_posted_min_uses_unpost(
    posted_wo_cutter_factory, admin_user, employee_a
):
    """Повідомлення про posted MIN каже «спочатку розпровести (unpost)»."""
    from datetime import date

    from django.core.exceptions import ValidationError

    from apps.workorders.models import MaterialIssueNote

    wo = posted_wo_cutter_factory()
    MaterialIssueNote.objects.create(
        number="НВ-POST-1",
        work_order=wo,
        issue_date=date(2026, 5, 12),
        storekeeper=admin_user,
        recipient=employee_a,
        status=MaterialIssueNote.Status.POSTED,
        created_by=admin_user,
    )
    with pytest.raises(ValidationError) as exc:
        unpost_work_order(wo, user=admin_user)
    assert "unpost" in str(exc.value)
