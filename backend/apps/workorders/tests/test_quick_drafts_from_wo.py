"""Tests for one-click MIN + PR creation from a WO.

Endpoints under test:
- POST /api/material-issues/drafts/  (with `{work_order_id, autofill_from_wo: True}`)
- POST /api/production-reports/drafts/  (with `{work_order_id, autofill_from_wo: True}`)

Services under test:
- apps.workorders.services.material_issue.create_quick_draft_from_wo
- apps.workorders.services.production_report.create_quick_draft_from_wo
"""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from apps.workorders.models import (
    MaterialIssueNote,
    MaterialIssueNoteLine,
    ProductionReport,
    ProductionReportLine,
    WorkOrderStatus,
)
from apps.workorders.services.material_issue import (
    create_quick_draft_from_wo as min_quick,
)
from apps.workorders.services.material_issue import (
    post as min_post,
)
from apps.workorders.services.production_report import (
    create_quick_draft_from_wo as pr_quick,
)

# ----------------------------- MIN quick -----------------------------


@pytest.mark.django_db
def test_min_quick_from_posted_wo_autofills_lines(posted_wo_cutter_factory, admin_user):
    wo = posted_wo_cutter_factory()
    assert wo.status == WorkOrderStatus.POSTED
    note = min_quick(wo=wo, storekeeper=admin_user)
    assert note.status == MaterialIssueNote.Status.DRAFT
    assert note.work_order_id == wo.id
    assert note.project_id == wo.project_id
    assert note.recipient_id == wo.created_by_id
    assert note.storekeeper_id == admin_user.id
    assert note.lines.count() == wo.issue_lines.count()
    # qty_issued mirrors plan when nothing previously issued
    issue_qty = sum(il.quantity for il in wo.issue_lines.all())
    note_qty = sum(ln.qty_issued for ln in note.lines.all())
    assert note_qty == issue_qty


@pytest.mark.django_db
def test_min_quick_subtracts_already_posted(posted_wo_cutter_factory, admin_user):
    wo = posted_wo_cutter_factory()
    first = min_quick(wo=wo, storekeeper=admin_user)
    # Post first MIN to lock-in qty_issued
    min_post(note=first, user=admin_user)
    # Second quick draft should have zero diff → ValidationError
    with pytest.raises(ValidationError) as exc:
        min_quick(wo=wo, storekeeper=admin_user)
    assert "видавати" in str(exc.value).lower() or "видано" in str(exc.value).lower()


@pytest.mark.django_db
def test_min_quick_rejects_draft_wo(wo_draft_cutter, admin_user):
    """Quick path only on POSTED WO."""
    with pytest.raises(ValidationError):
        min_quick(wo=wo_draft_cutter, storekeeper=admin_user)


@pytest.mark.django_db
def test_min_quick_endpoint_201(client, posted_wo_cutter_factory, admin_user):
    wo = posted_wo_cutter_factory()
    client.force_login(admin_user)
    resp = client.post(
        "/api/material-issues/drafts/",
        data={"work_order_id": wo.id, "autofill_from_wo": True},
        content_type="application/json",
    )
    assert resp.status_code == 201, resp.content
    body = resp.json()
    assert body["status"] == "draft"
    assert body["work_order_id"] == wo.id
    assert len(body["lines"]) >= 1


@pytest.mark.django_db
def test_min_endpoint_no_body_keeps_empty_draft_behavior(client, admin_user):
    """Backward-compat: no body → empty draft."""
    client.force_login(admin_user)
    resp = client.post("/api/material-issues/drafts/", content_type="application/json")
    assert resp.status_code == 201, resp.content
    body = resp.json()
    assert body["status"] == "draft"
    assert body["work_order_id"] is None
    assert body["lines"] == []


# ----------------------------- PR quick -----------------------------


@pytest.mark.django_db
def test_pr_quick_from_posted_wo_creates_rows_per_task_line(posted_wo_cutter_factory, admin_user):
    wo = posted_wo_cutter_factory()
    report = pr_quick(wo=wo, created_by=admin_user)
    assert report.status == ProductionReport.Status.DRAFT
    assert report.work_order_id == wo.id
    assert report.project_id == wo.project_id
    assert report.created_by_id == admin_user.id
    assert report.lines.count() == wo.task_lines.count()
    for ln in report.lines.all():
        assert ln.produced_qty == 0
        assert ln.hours_spent == 0
        assert ln.material_consumed_qty == 0


@pytest.mark.django_db
def test_pr_quick_rejects_draft_wo(wo_draft_cutter, admin_user):
    with pytest.raises(ValidationError):
        pr_quick(wo=wo_draft_cutter, created_by=admin_user)


@pytest.mark.django_db
def test_pr_quick_endpoint_201(client, posted_wo_cutter_factory, admin_user):
    wo = posted_wo_cutter_factory()
    client.force_login(admin_user)
    resp = client.post(
        "/api/production-reports/drafts/",
        data={"work_order_id": wo.id, "autofill_from_wo": True},
        content_type="application/json",
    )
    assert resp.status_code == 201, resp.content
    body = resp.json()
    assert body["status"] == "draft"
    assert body["work_order_id"] == wo.id
    assert len(body["lines"]) >= 1


@pytest.mark.django_db
def test_pr_endpoint_no_body_keeps_empty_draft_behavior(client, admin_user):
    client.force_login(admin_user)
    resp = client.post("/api/production-reports/drafts/", content_type="application/json")
    assert resp.status_code == 201, resp.content
    body = resp.json()
    assert body["status"] == "draft"
    assert body["work_order_id"] is None


# Silence unused-import warnings for fixtures used elsewhere.
_ = (MaterialIssueNoteLine, ProductionReportLine)
