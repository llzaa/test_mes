from __future__ import annotations

import pytest
from django.test import Client

from apps.bom.tests.factories import PartFactory, ProjectFactory
from apps.core.models import User
from apps.workorders.models import Operation
from apps.workorders.tests.factories import (
    OperationFactory,
    WorkOrderFactory,
    WorkOrderTaskLineFactory,
)


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser(
        tab_no="ADMO",
        email="admin-ops@mes.local",
        password="x",
        last_name="Адмін",
    )


@pytest.fixture
def auth_client(admin_user):
    c = Client()
    c.force_login(admin_user)
    return c


@pytest.mark.django_db
class TestOperationsCRUD:
    def test_create_with_wo_types(self, auth_client):
        resp = auth_client.post(
            "/api/operations",
            data={
                "code": "CUT-01",
                "name": "Лазерне різання",
                "work_order_types": ["cutter"],
            },
            content_type="application/json",
        )
        assert resp.status_code == 200, resp.content
        assert resp.json()["work_order_types"] == ["cutter"]

    def test_create_rejects_unknown_wo_type(self, auth_client):
        resp = auth_client.post(
            "/api/operations",
            data={"code": "X", "name": "Y", "work_order_types": ["bogus"]},
            content_type="application/json",
        )
        assert resp.status_code == 400

    def test_delete_blocked_by_task_line(self, auth_client, admin_user):
        op = OperationFactory()
        project = ProjectFactory()
        wo = WorkOrderFactory(project=project, created_by=admin_user)
        part = PartFactory(project=project)
        WorkOrderTaskLineFactory(work_order=wo, part=part, operation=op)

        resp = auth_client.delete(f"/api/operations/{op.id}")
        assert resp.status_code == 409
        assert wo.number in str(resp.json()["errors"])

    def test_delete_succeeds_when_unreferenced(self, auth_client):
        op = OperationFactory(code="FREE-OP")
        resp = auth_client.delete(f"/api/operations/{op.id}")
        assert resp.status_code == 204
        assert not Operation.objects.filter(pk=op.pk).exists()
