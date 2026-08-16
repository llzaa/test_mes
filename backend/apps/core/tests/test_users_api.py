from __future__ import annotations

import pytest
from django.test import Client

from apps.core.models import Position, User


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser(
        tab_no="A001",
        email="admin-test@mes.local",
        password="x",
        last_name="Адмін",
    )


@pytest.fixture
def auth_client(admin_user):
    c = Client()
    c.force_login(admin_user)
    return c


@pytest.mark.django_db
class TestUsersList:
    def test_list_returns_active_users_only_by_default(self, auth_client):
        active = User.objects.create_user(tab_no="E1", last_name="Іваненко")
        User.objects.create_user(tab_no="E2", last_name="Inactive", is_active=False)
        resp = auth_client.get("/api/users/")
        assert resp.status_code == 200
        ids = {r["id"] for r in resp.json()}
        assert active.id in ids
        assert all(r["is_active"] for r in resp.json())

    def test_list_includes_archived_when_requested(self, auth_client):
        archived = User.objects.create_user(tab_no="A2", last_name="Архів", is_active=False)
        resp = auth_client.get("/api/users/?include_archived=true")
        assert resp.status_code == 200
        ids = {r["id"] for r in resp.json()}
        assert archived.id in ids

    def test_list_requires_auth(self, db):
        anon = Client()
        resp = anon.get("/api/users/")
        assert resp.status_code in (401, 403)


@pytest.mark.django_db
class TestUserCreate:
    def test_worker_create_sets_unusable_password(self, auth_client):
        pos = Position.objects.create(code="WLD", name="Зварювальник")
        resp = auth_client.post(
            "/api/users/",
            data={
                "tab_no": "W42",
                "first_name": "Іван",
                "last_name": "Шевченко",
                "patronymic": "Петрович",
                "position_id": pos.id,
            },
            content_type="application/json",
        )
        assert resp.status_code == 200, resp.content
        body = resp.json()
        assert body["tab_no"] == "W42"
        assert body["position_code"] == "WLD"
        assert body["is_staff"] is False
        u = User.objects.get(pk=body["id"])
        assert u.has_usable_password() is False
        assert u.email in (None, "")

    def test_duplicate_tab_no_returns_409(self, auth_client):
        User.objects.create_user(tab_no="DUP", last_name="X")
        resp = auth_client.post(
            "/api/users/",
            data={"tab_no": "DUP", "last_name": "Y"},
            content_type="application/json",
        )
        assert resp.status_code == 409
        assert "tab_no" in resp.json()["errors"]

    def test_inactive_position_rejected(self, auth_client):
        pos = Position.objects.create(code="OLD", name="Стара", is_active=False)
        resp = auth_client.post(
            "/api/users/",
            data={"tab_no": "X1", "position_id": pos.id},
            content_type="application/json",
        )
        assert resp.status_code == 400


@pytest.mark.django_db
class TestUserActiveToggle:
    """is_active toggle живе всередині PATCH /users/{id} (AGENTS.md rule 17 soft-delete)."""

    def test_patch_is_active_false_archives(self, auth_client):
        u = User.objects.create_user(tab_no="ARC1", last_name="X")
        resp = auth_client.patch(
            f"/api/users/{u.id}",
            data={"is_active": False},
            content_type="application/json",
        )
        assert resp.status_code == 200, resp.content
        assert resp.json()["is_active"] is False
        u.refresh_from_db()
        assert u.is_active is False
        assert User.objects.filter(pk=u.pk).exists()  # row preserved for audit

    def test_patch_is_active_true_restores(self, auth_client):
        u = User.objects.create_user(tab_no="ARC2", last_name="X", is_active=False)
        resp = auth_client.patch(
            f"/api/users/{u.id}",
            data={"is_active": True},
            content_type="application/json",
        )
        assert resp.status_code == 200, resp.content
        u.refresh_from_db()
        assert u.is_active is True
