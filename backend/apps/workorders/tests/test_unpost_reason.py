import pytest
from django.test import Client


@pytest.fixture
def admin_user_unpost(db):
    from apps.core.models import User

    return User.objects.create_user(
        tab_no="unposttest",
        email="unpost-test@mes.local",
        password="x",
        is_staff=True,
    )


@pytest.fixture
def auth_client(admin_user_unpost):
    c = Client()
    c.force_login(admin_user_unpost)
    c._user = admin_user_unpost
    return c


@pytest.fixture
def auth_client_with_user(admin_user_unpost):
    """Returns (client, user) tuple."""
    c = Client()
    c.force_login(admin_user_unpost)
    return c, admin_user_unpost


@pytest.mark.django_db
class TestUnpostReason:
    def test_unpost_persists_reason(self, auth_client_with_user, posted_wo_cutter_factory):
        client, _user = auth_client_with_user
        wo = posted_wo_cutter_factory()
        resp = client.post(
            f"/api/work-orders/{wo.id}/unpost",
            data='{"reason": "Помилка матеріалу"}',
            content_type="application/json",
        )
        assert resp.status_code in (200, 204), resp.content
        wo.refresh_from_db()
        assert wo.status == "draft"
        # audit log via simple_history captures reason
        history = wo.history.first()
        assert (
            history.history_change_reason and "Помилка матеріалу" in history.history_change_reason
        )

    def test_unpost_without_reason_works(self, auth_client_with_user, posted_wo_cutter_factory):
        client, _user = auth_client_with_user
        wo = posted_wo_cutter_factory()
        resp = client.post(
            f"/api/work-orders/{wo.id}/unpost",
            data="{}",
            content_type="application/json",
        )
        assert resp.status_code in (200, 204), resp.content
        wo.refresh_from_db()
        assert wo.status == "draft"

    def test_unpost_reason_too_short_rejects(self, auth_client_with_user, posted_wo_cutter_factory):
        client, _user = auth_client_with_user
        wo = posted_wo_cutter_factory()
        resp = client.post(
            f"/api/work-orders/{wo.id}/unpost",
            data='{"reason": "ab"}',
            content_type="application/json",
        )
        assert resp.status_code == 422
