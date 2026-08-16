"""Регресії для batch-фіксу аудиту: #3 (PR cross-WO), #4 (per-project
нумерація + реалокація temp→real), #7 (status-key → 409)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError as DjangoValidationError

from apps.common.exception_handlers import map_validation_error_to_http
from apps.workorders.models import WorkOrderTaskLine
from apps.workorders.services import material_issue as min_svc
from apps.workorders.services import production_report as pr_svc

pytestmark = pytest.mark.django_db


# ── #4: per-project нумерація MIN/PR з temp-placeholder + реалокацією ──────────


def test_min_empty_draft_temp_then_reallocates_on_project(project, admin_user):
    note = min_svc.create_empty_draft(storekeeper=admin_user)
    assert note.number.startswith("НВ-NEW-")
    note = min_svc.update_draft(note=note, user=admin_user, project=project)
    assert note.number == "НВ-ОР-0001"


def test_min_create_draft_with_project_gets_real_number(project, admin_user):
    note = min_svc.create_draft(
        wo=None,
        project=project,
        issue_date=date(2026, 5, 1),
        recipient=admin_user,
        lines=[],
        storekeeper=admin_user,
    )
    assert note.number == "НВ-ОР-0001"


def test_pr_empty_draft_temp_then_reallocates_on_project(project, admin_user):
    report = pr_svc.create_empty_draft(created_by=admin_user)
    assert report.number.startswith("ЗВ-NEW-")
    report = pr_svc.update_draft(report=report, project=project)
    assert report.number == "ЗВ-ОР-0001"


# ── #3: PR не може писати виробіток у task_line чужого наряду ──────────────────


def test_pr_rejects_task_line_from_other_wo(
    project, admin_user, operation_cut, part, wo_draft_cutter, wo_draft_cutter_other
):
    tl_other = WorkOrderTaskLine.objects.create(
        work_order=wo_draft_cutter_other, part=part, operation=operation_cut, quantity=5
    )
    report = pr_svc.create_empty_draft(created_by=admin_user)
    with pytest.raises(DjangoValidationError):
        pr_svc.update_draft(
            report=report,
            work_order=wo_draft_cutter,  # report belongs to WO-A
            lines=[
                pr_svc.ProductionReportLineInput(
                    task_line_id=tl_other.id,  # but task_line belongs to WO-B
                    produced_qty=1,
                    hours_spent=Decimal("0.00"),
                )
            ],
        )


def test_pr_accepts_task_line_from_own_wo(
    project, admin_user, operation_cut, part, wo_draft_cutter
):
    tl = WorkOrderTaskLine.objects.create(
        work_order=wo_draft_cutter, part=part, operation=operation_cut, quantity=5
    )
    report = pr_svc.create_empty_draft(created_by=admin_user)
    report = pr_svc.update_draft(
        report=report,
        work_order=wo_draft_cutter,
        lines=[
            pr_svc.ProductionReportLineInput(
                task_line_id=tl.id, produced_qty=1, hours_spent=Decimal("0.00")
            )
        ],
    )
    assert report.lines.count() == 1


def test_pr_rejects_lines_without_wo(project, admin_user, operation_cut, part, wo_draft_cutter):
    """Рядки без наряду звіту — неможливо привʼязати task_line."""
    tl = WorkOrderTaskLine.objects.create(
        work_order=wo_draft_cutter, part=part, operation=operation_cut, quantity=5
    )
    report = pr_svc.create_empty_draft(created_by=admin_user)
    with pytest.raises(DjangoValidationError):
        pr_svc.update_draft(
            report=report,  # work_order лишається None
            lines=[
                pr_svc.ProductionReportLineInput(
                    task_line_id=tl.id, produced_qty=1, hours_spent=Decimal("0.00")
                )
            ],
        )


# ── #7: state-conflict (ключ `status`) → 409, business (інший ключ) → 400 ──────


def test_status_key_maps_to_409():
    exc = DjangoValidationError({"status": ["Можна провести лише DRAFT."]})
    assert map_validation_error_to_http(exc, conflict_keys={"status"}).status_code == 409


def test_business_key_stays_400():
    exc = DjangoValidationError({"project_id": ["Оберіть проєкт."]})
    assert map_validation_error_to_http(exc, conflict_keys={"status"}).status_code == 400


def test_cross_project_work_order_id_maps_to_409():
    exc = DjangoValidationError({"work_order_id": ["Наряд з іншого проєкту."]})
    assert (
        map_validation_error_to_http(exc, conflict_keys={"status", "work_order_id"}).status_code
        == 409
    )


def test_min_post_on_posted_raises_under_status_key(project, admin_user):
    """Пінить #7-wiring: state guard сервісу кидає під ключем `status`
    (→ endpoint мапить у 409, а не 400)."""
    from apps.workorders.models import MaterialIssueNote

    note = min_svc.create_draft(
        wo=None,
        project=project,
        issue_date=date(2026, 5, 1),
        recipient=admin_user,
        lines=[],
        storekeeper=admin_user,
    )
    note.status = MaterialIssueNote.Status.POSTED
    note.save(update_fields=["status"])
    with pytest.raises(DjangoValidationError) as exc:
        min_svc.post(note=note, user=admin_user)
    assert "status" in exc.value.message_dict


def test_pr_post_on_posted_raises_under_status_key(project, admin_user):
    from apps.workorders.models import ProductionReport

    report = pr_svc.create_draft(
        wo=None,
        shift_date=date(2026, 5, 1),
        created_by=admin_user,
        lines=[],
        project=project,
    )
    report.status = ProductionReport.Status.POSTED
    report.save(update_fields=["status"])
    with pytest.raises(DjangoValidationError) as exc:
        pr_svc.post(report=report, user=admin_user)
    assert "status" in exc.value.message_dict
