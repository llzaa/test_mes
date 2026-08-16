"""HTTP integration tests for POST /api/work-orders/{id}/cut-plan/replace.

Mirror of `test_cutter_optimize_api.py` structure. Tests focus on status codes,
permission gating, payload mapping (ninja schema → service), and error shape.
"""

import pytest

from apps.workorders.models import WorkOrderStatus


@pytest.fixture
def admin_client(client, admin_user):
    client.force_login(admin_user)
    return client


@pytest.fixture
def non_admin_client(client, non_admin_user):
    client.force_login(non_admin_user)
    return client


@pytest.mark.django_db
def test_post_replace_admin_ok(admin_client, wo_draft_cutter_ready, msi, part_with_length):
    task = wo_draft_cutter_ready.task_lines.first()
    payload = {
        "kerf_mm": "3.00",
        "lines": [
            {
                "source_material_stock_lot_id": msi.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 6000,
                "placements": [
                    {
                        "task_line_id": task.id,
                        "part_id": part_with_length.id,
                        "length_mm": 1000,
                        "is_join_segment": False,
                        "sort_order": 0,
                    }
                ],
                "remnant_length_mm": 4997,
                "scrap_length_mm": None,
                "sort_order": 0,
            }
        ],
    }
    r = admin_client.post(
        f"/api/work-orders/{wo_draft_cutter_ready.id}/cut-plan/replace",
        data=payload,
        content_type="application/json",
    )
    assert r.status_code == 200, r.content
    data = r.json()
    assert data["work_order_id"] == wo_draft_cutter_ready.id
    assert data["created"]["cut_plan_lines"] == 1
    assert data["created"]["placements"] == 1
    assert "stats" in data
    assert "materials_planned" in data["stats"]
    assert "total_scrap_mm" in data["stats"]


@pytest.mark.django_db
def test_post_replace_non_admin_ok(non_admin_client, wo_draft_cutter_ready, msi, part_with_length):
    """Non-admin user може редагувати план (no require_admin gate)."""
    task = wo_draft_cutter_ready.task_lines.first()
    payload = {
        "kerf_mm": "3.00",
        "lines": [
            {
                "source_material_stock_lot_id": msi.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 6000,
                "placements": [
                    {
                        "task_line_id": task.id,
                        "part_id": part_with_length.id,
                        "length_mm": 1000,
                        "is_join_segment": False,
                        "sort_order": 0,
                    }
                ],
                "remnant_length_mm": 4997,
                "scrap_length_mm": None,
                "sort_order": 0,
            }
        ],
    }
    r = non_admin_client.post(
        f"/api/work-orders/{wo_draft_cutter_ready.id}/cut-plan/replace",
        data=payload,
        content_type="application/json",
    )
    assert r.status_code == 200


@pytest.mark.django_db
def test_post_replace_wrong_state_409(admin_client, wo_draft_cutter_ready):
    wo_draft_cutter_ready.status = WorkOrderStatus.POSTED
    wo_draft_cutter_ready.save(update_fields=["status"])
    r = admin_client.post(
        f"/api/work-orders/{wo_draft_cutter_ready.id}/cut-plan/replace",
        data={"kerf_mm": "3.00", "lines": []},
        content_type="application/json",
    )
    assert r.status_code == 409


@pytest.mark.django_db
def test_post_replace_payload_validation_400(
    admin_client, wo_draft_cutter_ready, msi, part_with_length
):
    """Invalid payload (e.g. wrong source_length_mm) → 400."""
    task = wo_draft_cutter_ready.task_lines.first()
    payload = {
        "kerf_mm": "3.00",
        "lines": [
            {
                "source_material_stock_lot_id": msi.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 9999,  # actual MSL is 6000
                "placements": [
                    {
                        "task_line_id": task.id,
                        "part_id": part_with_length.id,
                        "length_mm": 1000,
                        "is_join_segment": False,
                        "sort_order": 0,
                    }
                ],
                "remnant_length_mm": 8996,
                "scrap_length_mm": None,
                "sort_order": 0,
            }
        ],
    }
    r = admin_client.post(
        f"/api/work-orders/{wo_draft_cutter_ready.id}/cut-plan/replace",
        data=payload,
        content_type="application/json",
    )
    assert r.status_code == 400
    body = r.json()
    assert "errors" in body
    assert "lines" in body["errors"]  # validator raises {"lines": [...]}


@pytest.mark.django_db
def test_post_replace_empty_payload_clears_plan(admin_client, wo_draft_cutter_ready, admin_user):
    """Empty `lines` → wipe всього CPL/Placement/IssueLine/OutputLine."""
    from apps.workorders.models import WorkOrderCutPlanLine
    from apps.workorders.services.cutter import optimize

    optimize(wo_draft_cutter_ready, user=admin_user)
    assert WorkOrderCutPlanLine.objects.filter(work_order=wo_draft_cutter_ready).count() > 0
    r = admin_client.post(
        f"/api/work-orders/{wo_draft_cutter_ready.id}/cut-plan/replace",
        data={"kerf_mm": "3.00", "lines": []},
        content_type="application/json",
    )
    assert r.status_code == 200
    assert WorkOrderCutPlanLine.objects.filter(work_order=wo_draft_cutter_ready).count() == 0
    from apps.workorders.models import (
        WorkOrderCutPlanPlacement,
        WorkOrderIssueLine,
        WorkOrderOutputLine,
    )

    assert (
        WorkOrderCutPlanPlacement.objects.filter(
            cut_plan_line__work_order=wo_draft_cutter_ready
        ).count()
        == 0
    )
    assert WorkOrderIssueLine.objects.filter(work_order=wo_draft_cutter_ready).count() == 0
    assert WorkOrderOutputLine.objects.filter(work_order=wo_draft_cutter_ready).count() == 0


@pytest.mark.django_db
def test_post_replace_unauthenticated_401(client, wo_draft_cutter_ready):
    r = client.post(
        f"/api/work-orders/{wo_draft_cutter_ready.id}/cut-plan/replace",
        data={"kerf_mm": "3.00", "lines": []},
        content_type="application/json",
    )
    assert r.status_code in (401, 403)


@pytest.mark.django_db
def test_get_sources_returns_lot_and_msi(admin_client, wo_draft_cutter_ready, msi):
    """Endpoint повертає всі lots+remnant msis для materials з task_lines."""
    r = admin_client.get(f"/api/work-orders/{wo_draft_cutter_ready.id}/cut-plan/sources")
    assert r.status_code == 200
    data = r.json()
    assert any(o["kind"] == "lot" and o["source_id"] == msi.id for o in data)


@pytest.mark.django_db
def test_get_sources_empty_when_no_task_lines(admin_client, wo_draft_cutter):
    """wo_draft_cutter fixture не має task_lines → 0 sources."""
    r = admin_client.get(f"/api/work-orders/{wo_draft_cutter.id}/cut-plan/sources")
    assert r.status_code == 200
    assert r.json() == []
