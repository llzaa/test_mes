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
def test_post_optimize_admin_ok(admin_client, wo_draft_cutter_ready):
    r = admin_client.post(f"/api/work-orders/{wo_draft_cutter_ready.id}/optimize")
    assert r.status_code == 200
    data = r.json()
    assert data["work_order_id"] == wo_draft_cutter_ready.id
    assert data["created"]["cut_plan_lines"] == 1


@pytest.mark.django_db
def test_post_optimize_non_admin_ok(non_admin_client, wo_draft_cutter_ready):
    r = non_admin_client.post(f"/api/work-orders/{wo_draft_cutter_ready.id}/optimize")
    assert r.status_code == 200


@pytest.mark.django_db
def test_post_optimize_unauthenticated_401(client, wo_draft_cutter_ready):
    r = client.post(f"/api/work-orders/{wo_draft_cutter_ready.id}/optimize")
    assert r.status_code in (401, 403)


@pytest.mark.django_db
def test_post_optimize_wrong_state_409(admin_client, wo_draft_cutter_ready):
    wo_draft_cutter_ready.status = WorkOrderStatus.POSTED
    wo_draft_cutter_ready.save(update_fields=["status"])
    r = admin_client.post(f"/api/work-orders/{wo_draft_cutter_ready.id}/optimize")
    assert r.status_code == 409


@pytest.mark.django_db
def test_post_optimize_missing_kerf_400(admin_client, wo_draft_cutter_ready):
    # bypass DB clean constraint by raw update
    from apps.workorders.models import WorkOrder

    WorkOrder.objects.filter(pk=wo_draft_cutter_ready.pk).update(kerf_mm=None)
    r = admin_client.post(f"/api/work-orders/{wo_draft_cutter_ready.id}/optimize")
    assert r.status_code == 400


@pytest.mark.django_db
def test_post_optimize_no_task_lines_400(admin_client, wo_draft_cutter):
    r = admin_client.post(f"/api/work-orders/{wo_draft_cutter.id}/optimize")
    assert r.status_code == 400


@pytest.mark.django_db
def test_post_optimize_deficit_409(admin_client, wo_draft_cutter_ready):
    """deficits key → 409 via _map_validation_error_to_http."""
    # Phase 11.5: raw stock is in material_stock_lots, not material_stock_items.
    wo_draft_cutter_ready.project.material_stock_lots.all().delete()
    r = admin_client.post(f"/api/work-orders/{wo_draft_cutter_ready.id}/optimize")
    assert r.status_code == 409


@pytest.mark.django_db
def test_post_optimize_response_shape(admin_client, wo_draft_cutter_ready):
    r = admin_client.post(f"/api/work-orders/{wo_draft_cutter_ready.id}/optimize")
    data = r.json()
    assert "work_order_id" in data
    assert "created" in data
    assert "stats" in data
    assert "materials_planned" in data["stats"]
    assert "total_scrap_mm" in data["stats"]


@pytest.mark.django_db
def test_post_optimize_summary_counts_match_db(admin_client, wo_draft_cutter_ready):
    r = admin_client.post(f"/api/work-orders/{wo_draft_cutter_ready.id}/optimize")
    data = r.json()
    wo_draft_cutter_ready.refresh_from_db()
    assert data["created"]["issue_lines"] == wo_draft_cutter_ready.issue_lines.count()
    assert data["created"]["cut_plan_lines"] == wo_draft_cutter_ready.cut_plan_lines.count()


@pytest.mark.django_db
def test_post_optimize_different_project_ok(admin_client, wo_draft_cutter_ready):
    """Admin can optimize WOs of any project."""
    r = admin_client.post(f"/api/work-orders/{wo_draft_cutter_ready.id}/optimize")
    assert r.status_code == 200
