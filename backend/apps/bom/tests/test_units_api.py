from __future__ import annotations

import pytest
from django.test import Client

from apps.bom.models import UnitOfMeasure
from apps.bom.tests.factories import PartFactory
from apps.core.models import User


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser(
        tab_no="ADMU",
        email="admin-units@mes.local",
        password="x",
        last_name="Адмін",
    )


@pytest.fixture
def auth_client(admin_user):
    c = Client()
    c.force_login(admin_user)
    return c


@pytest.mark.django_db
class TestUnitsCRUD:
    def test_create_with_auto_code(self, auth_client):
        resp = auth_client.post(
            "/api/units-of-measure/",
            data={"name": "Метр", "short_name": "м"},
            content_type="application/json",
        )
        assert resp.status_code == 200, resp.content
        body = resp.json()
        assert body["name"] == "Метр"
        assert body["code"].startswith("U-")  # auto-generated

    def test_patch_renames_code(self, auth_client):
        unit = UnitOfMeasure.objects.create(name="Метр", short_name="м")
        original_code = unit.code
        resp = auth_client.patch(
            f"/api/units-of-measure/{unit.id}",
            data={"code": "M"},
            content_type="application/json",
        )
        assert resp.status_code == 200, resp.content
        body = resp.json()
        assert body["code"] == "M"
        assert body["code"] != original_code
        unit.refresh_from_db()
        assert unit.code == "M"

    def test_patch_duplicate_code_rejected(self, auth_client):
        UnitOfMeasure.objects.create(name="Кілограм", short_name="кг", code="KG")
        target = UnitOfMeasure.objects.create(name="Грам", short_name="г")
        resp = auth_client.patch(
            f"/api/units-of-measure/{target.id}",
            data={"code": "KG"},
            content_type="application/json",
        )
        assert resp.status_code in (400, 409)
        assert "code" in str(resp.json()["errors"])

    def test_delete_blocked_by_part(self, auth_client):
        unit = UnitOfMeasure.objects.create(name="Кілограм", short_name="кг")
        PartFactory(default_unit=unit)
        resp = auth_client.delete(f"/api/units-of-measure/{unit.id}")
        assert resp.status_code == 409
        assert "деталі" in str(resp.json()["errors"])

    def test_delete_succeeds_when_unreferenced(self, auth_client):
        unit = UnitOfMeasure.objects.create(name="Літр", short_name="л")
        resp = auth_client.delete(f"/api/units-of-measure/{unit.id}")
        assert resp.status_code == 204
        assert not UnitOfMeasure.objects.filter(pk=unit.pk).exists()
