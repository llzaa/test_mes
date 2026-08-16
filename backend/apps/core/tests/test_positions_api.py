from __future__ import annotations

import pytest
from django.test import Client

from apps.core.models import Position, User


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser(
        tab_no="ADMP",
        email="admin-pos@mes.local",
        password="x",
        last_name="Адмін",
    )


@pytest.fixture
def auth_client(admin_user):
    c = Client()
    c.force_login(admin_user)
    return c


@pytest.mark.django_db
class TestPositionsCRUD:
    def test_create_and_list(self, auth_client):
        resp = auth_client.post(
            "/api/positions",
            data={"code": "WLD", "name": "Зварювальник"},
            content_type="application/json",
        )
        assert resp.status_code == 200
        assert resp.json()["code"] == "WLD"

        resp_list = auth_client.get("/api/positions")
        assert any(p["code"] == "WLD" for p in resp_list.json())

    def test_duplicate_code_returns_409(self, auth_client):
        Position.objects.create(code="DUP", name="Існує")
        resp = auth_client.post(
            "/api/positions",
            data={"code": "DUP", "name": "Інший"},
            content_type="application/json",
        )
        assert resp.status_code == 409

    def test_delete_blocked_by_user(self, auth_client):
        pos = Position.objects.create(code="USED", name="Використовується")
        User.objects.create_user(tab_no="EMPLPOS", last_name="X", position=pos)
        resp = auth_client.delete(f"/api/positions/{pos.id}")
        assert resp.status_code == 409
        assert "EMPLPOS" in str(resp.json()["errors"])

    def test_delete_succeeds_when_unreferenced(self, auth_client):
        pos = Position.objects.create(code="FREE", name="Вільна")
        resp = auth_client.delete(f"/api/positions/{pos.id}")
        assert resp.status_code == 204
        assert not Position.objects.filter(pk=pos.pk).exists()
