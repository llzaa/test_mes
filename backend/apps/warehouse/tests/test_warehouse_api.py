"""Tests for warehouse catalog API (Task 2 — warehouse-model plan)."""

from __future__ import annotations

import pytest
from django.test import Client

from apps.core.models import User
from apps.warehouse.factories import WarehouseFactory
from apps.warehouse.models import Warehouse


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser(
        tab_no="W-ADM",
        email="warehouse-admin@mail.com",
        password="pw",
        last_name="Адмін",
    )


@pytest.fixture
def non_admin_user(db):
    return User.objects.create_user(
        tab_no="W-USR",
        email="warehouse-user@mail.com",
        password="pw",
    )


@pytest.fixture
def admin_client(admin_user):
    c = Client()
    c.force_login(admin_user)
    return c


@pytest.fixture
def non_admin_client(non_admin_user):
    c = Client()
    c.force_login(non_admin_user)
    return c


@pytest.mark.django_db
def test_list_warehouses_returns_all(admin_client):
    WarehouseFactory.create_batch(3)
    r = admin_client.get("/api/catalog/warehouses")
    assert r.status_code == 200, r.content
    assert len(r.json()) == 3


@pytest.mark.django_db
def test_list_warehouses_filter_is_active(admin_client):
    WarehouseFactory(is_active=True)
    WarehouseFactory(is_active=False)
    r = admin_client.get("/api/catalog/warehouses?is_active=true")
    assert r.status_code == 200
    body = r.json()
    assert len(body) == 1
    assert body[0]["is_active"] is True


@pytest.mark.django_db
def test_get_warehouse(admin_client):
    w = WarehouseFactory(code="W-GET", name="GET test")
    r = admin_client.get(f"/api/catalog/warehouses/{w.id}")
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == w.id
    assert body["code"] == "W-GET"
    assert body["name"] == "GET test"


@pytest.mark.django_db
def test_get_warehouse_404(admin_client):
    r = admin_client.get("/api/catalog/warehouses/99999")
    assert r.status_code == 404


@pytest.mark.django_db
def test_create_warehouse_admin_201(admin_client, admin_user):
    r = admin_client.post(
        "/api/catalog/warehouses",
        data={
            "code": "W-NEW",
            "name": "Новий",
            "responsible_id": admin_user.id,
        },
        content_type="application/json",
    )
    assert r.status_code == 201, r.content
    body = r.json()
    assert body["code"] == "W-NEW"
    assert body["name"] == "Новий"
    assert body["responsible_id"] == admin_user.id
    assert Warehouse.objects.filter(code="W-NEW").exists()


@pytest.mark.django_db
def test_create_warehouse_with_notes(admin_client, admin_user):
    """ADR-0006: Warehouse без project — лише фізична локація."""
    r = admin_client.post(
        "/api/catalog/warehouses",
        data={
            "code": "W-PRJ",
            "name": "Звичайний",
            "responsible_id": admin_user.id,
            "notes": "Some notes",
        },
        content_type="application/json",
    )
    assert r.status_code == 201
    body = r.json()
    assert "project_id" not in body
    assert body["notes"] == "Some notes"


@pytest.mark.django_db
def test_create_warehouse_missing_code_422(admin_client, admin_user):
    r = admin_client.post(
        "/api/catalog/warehouses",
        data={
            "name": "No code",
            "responsible_id": admin_user.id,
        },
        content_type="application/json",
    )
    assert r.status_code == 422


@pytest.mark.django_db
def test_create_warehouse_non_admin_403(non_admin_client, non_admin_user):
    r = non_admin_client.post(
        "/api/catalog/warehouses",
        data={
            "code": "W-X",
            "name": "X",
            "responsible_id": non_admin_user.id,
        },
        content_type="application/json",
    )
    assert r.status_code == 403


@pytest.mark.django_db
def test_create_warehouse_duplicate_code_409(admin_client, admin_user):
    WarehouseFactory(code="W-DUP")
    r = admin_client.post(
        "/api/catalog/warehouses",
        data={
            "code": "W-DUP",
            "name": "Dup",
            "responsible_id": admin_user.id,
        },
        content_type="application/json",
    )
    assert r.status_code == 409, r.content
    # Per AGENTS.md Error Response Codes: unique-constraint duplicates → 409.
    # `HttpError(409, ...)` produces Ninja's `{"detail": ...}` envelope. The
    # `map_validation_error_to_http` helper now returns a flat human-readable
    # message (no Python dict repr); we assert on the Ukrainian copy that the
    # unique-constraint validator produces.
    detail = r.json()["detail"]
    assert "вже існує" in detail or "вже" in detail


@pytest.mark.django_db
def test_patch_warehouse_admin(admin_client):
    w = WarehouseFactory(name="Old")
    r = admin_client.patch(
        f"/api/catalog/warehouses/{w.id}",
        data={"name": "New"},
        content_type="application/json",
    )
    assert r.status_code == 200, r.content
    assert r.json()["name"] == "New"
    w.refresh_from_db()
    assert w.name == "New"


@pytest.mark.django_db
def test_patch_warehouse_non_admin_403(non_admin_client):
    w = WarehouseFactory()
    r = non_admin_client.patch(
        f"/api/catalog/warehouses/{w.id}",
        data={"name": "Changed"},
        content_type="application/json",
    )
    assert r.status_code == 403


@pytest.mark.django_db
def test_delete_empty_warehouse_admin_204(admin_client):
    w = WarehouseFactory()
    r = admin_client.delete(f"/api/catalog/warehouses/{w.id}")
    assert r.status_code == 204
    assert not Warehouse.objects.filter(id=w.id).exists()


@pytest.mark.django_db
def test_delete_warehouse_non_admin_403(non_admin_client):
    w = WarehouseFactory()
    r = non_admin_client.delete(f"/api/catalog/warehouses/{w.id}")
    assert r.status_code == 403
