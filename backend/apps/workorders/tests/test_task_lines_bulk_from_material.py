"""POST /api/work-orders/{wo_id}/task-lines/bulk-from-material — масове
заповнення task lines усіма Parts обраного матеріалу з deficit > 0.

Frontend = source-of-truth для qty (передає у payload). Backend перевіряє Part
приналежність проекту/матеріалу, пропускає вже наявні Parts у task_lines,
все в одній транзакції.
"""

from __future__ import annotations

import pytest
from django.test import Client

from apps.bom.models import Part
from apps.catalog.models import Material
from apps.workorders.models import (
    Operation,
    WorkOrderStatus,
    WorkOrderTaskLine,
)


@pytest.fixture
def auth_client(admin_user):
    c = Client()
    c.force_login(admin_user)
    return c


@pytest.fixture
def material_a(db):
    return Material.objects.create(code="M-BULK-A", name="Smuga 100x3")


@pytest.fixture
def material_b(db):
    return Material.objects.create(code="M-BULK-B", name="Truba 50x50")


@pytest.fixture
def parts_a(project, material_a):
    return [
        Part.objects.create(
            project=project,
            material=material_a,
            code=f"PA-{i}",
            name=f"Part A{i}",
            length_mm=1000 + i * 100,
        )
        for i in range(1, 4)
    ]


@pytest.fixture
def part_b(project, material_b):
    return Part.objects.create(
        project=project,
        material=material_b,
        code="PB-1",
        name="Part B1",
        length_mm=500,
    )


def _url(wo_id: int) -> str:
    return f"/api/work-orders/{wo_id}/task-lines/bulk-from-material"


@pytest.mark.django_db
class TestBulkFromMaterialHappyPath:
    def test_inserts_all_parts_with_deficit_qty(
        self, auth_client, wo_draft_cutter, material_a, parts_a, operation_cut
    ):
        payload = {
            "material_id": material_a.id,
            "part_quantities": [
                {"part_id": parts_a[0].id, "quantity": 2},
                {"part_id": parts_a[1].id, "quantity": 5},
                {"part_id": parts_a[2].id, "quantity": 1},
            ],
        }
        resp = auth_client.post(
            _url(wo_draft_cutter.id), data=payload, content_type="application/json"
        )

        assert resp.status_code == 200, resp.content
        body = resp.json()
        assert len(body["created"]) == 3
        assert body["skipped_part_ids"] == []
        # Verify operation auto-picked
        assert all(item["operation_id"] == operation_cut.id for item in body["created"])
        # Verify qtys persisted
        rows = WorkOrderTaskLine.objects.filter(work_order=wo_draft_cutter).order_by("id")
        assert [r.quantity for r in rows] == [2, 5, 1]
        assert [r.part_id for r in rows] == [parts_a[0].id, parts_a[1].id, parts_a[2].id]


@pytest.mark.django_db
class TestBulkFromMaterialSkipExisting:
    def test_skips_parts_already_in_task_lines(
        self, auth_client, wo_draft_cutter, material_a, parts_a, operation_cut
    ):
        # Pre-existing line for parts_a[0]
        WorkOrderTaskLine.objects.create(
            work_order=wo_draft_cutter,
            part=parts_a[0],
            operation=operation_cut,
            quantity=7,
        )

        payload = {
            "material_id": material_a.id,
            "part_quantities": [
                {"part_id": parts_a[0].id, "quantity": 2},
                {"part_id": parts_a[1].id, "quantity": 5},
            ],
        }
        resp = auth_client.post(
            _url(wo_draft_cutter.id), data=payload, content_type="application/json"
        )

        assert resp.status_code == 200, resp.content
        body = resp.json()
        assert len(body["created"]) == 1
        assert body["created"][0]["part_id"] == parts_a[1].id
        assert body["skipped_part_ids"] == [parts_a[0].id]
        # Existing line unchanged
        existing = WorkOrderTaskLine.objects.get(work_order=wo_draft_cutter, part=parts_a[0])
        assert existing.quantity == 7

    def test_all_existing_returns_zero_created(
        self, auth_client, wo_draft_cutter, material_a, parts_a, operation_cut
    ):
        for p in parts_a:
            WorkOrderTaskLine.objects.create(
                work_order=wo_draft_cutter, part=p, operation=operation_cut, quantity=1
            )
        payload = {
            "material_id": material_a.id,
            "part_quantities": [{"part_id": p.id, "quantity": 3} for p in parts_a],
        }
        resp = auth_client.post(
            _url(wo_draft_cutter.id), data=payload, content_type="application/json"
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["created"] == []
        assert set(body["skipped_part_ids"]) == {p.id for p in parts_a}


@pytest.mark.django_db
class TestBulkFromMaterialValidation:
    def test_rejects_part_from_other_project(
        self, auth_client, wo_draft_cutter, material_a, parts_a, other_project_part, operation_cut
    ):
        payload = {
            "material_id": material_a.id,
            "part_quantities": [
                {"part_id": parts_a[0].id, "quantity": 1},
                {"part_id": other_project_part.id, "quantity": 1},
            ],
        }
        resp = auth_client.post(
            _url(wo_draft_cutter.id), data=payload, content_type="application/json"
        )
        assert resp.status_code == 400
        assert "не належать проекту" in resp.json()["detail"]
        # Жоден рядок не створено (atomic rollback)
        assert WorkOrderTaskLine.objects.filter(work_order=wo_draft_cutter).count() == 0

    def test_rejects_part_with_mismatched_material(
        self, auth_client, wo_draft_cutter, material_a, parts_a, part_b, operation_cut
    ):
        # part_b материал = material_b, але payload каже material_a
        payload = {
            "material_id": material_a.id,
            "part_quantities": [
                {"part_id": parts_a[0].id, "quantity": 1},
                {"part_id": part_b.id, "quantity": 1},
            ],
        }
        resp = auth_client.post(
            _url(wo_draft_cutter.id), data=payload, content_type="application/json"
        )
        assert resp.status_code == 400
        assert WorkOrderTaskLine.objects.filter(work_order=wo_draft_cutter).count() == 0

    def test_rejects_non_draft_wo(
        self,
        auth_client,
        wo_draft_cutter,
        material_a,
        parts_a,
        operation_cut,
        admin_user,
    ):
        wo_draft_cutter.status = WorkOrderStatus.POSTED
        wo_draft_cutter.save(update_fields=["status"])
        payload = {
            "material_id": material_a.id,
            "part_quantities": [{"part_id": parts_a[0].id, "quantity": 1}],
        }
        resp = auth_client.post(
            _url(wo_draft_cutter.id), data=payload, content_type="application/json"
        )
        assert resp.status_code == 409

    def test_rejects_when_no_active_cutter_operation(
        self, auth_client, wo_draft_cutter, material_a, parts_a
    ):
        # Без operation_cut fixture
        Operation.objects.filter(work_order_types__contains=["cutter"]).delete()
        payload = {
            "material_id": material_a.id,
            "part_quantities": [{"part_id": parts_a[0].id, "quantity": 1}],
        }
        resp = auth_client.post(
            _url(wo_draft_cutter.id), data=payload, content_type="application/json"
        )
        assert resp.status_code == 400
        assert "Нема активної операції" in resp.json()["detail"]

    def test_rejects_empty_part_quantities(self, auth_client, wo_draft_cutter, material_a):
        # min_length=1 у схемі → 422 (Ninja validation)
        payload = {"material_id": material_a.id, "part_quantities": []}
        resp = auth_client.post(
            _url(wo_draft_cutter.id), data=payload, content_type="application/json"
        )
        assert resp.status_code == 422


@pytest.mark.django_db
class TestBulkFromMaterialAuth:
    def test_unauthenticated_blocked(self, db, wo_draft_cutter, material_a):
        client = Client()
        resp = client.post(
            _url(wo_draft_cutter.id),
            data={"material_id": material_a.id, "part_quantities": [{"part_id": 1, "quantity": 1}]},
            content_type="application/json",
        )
        assert resp.status_code in (401, 403)
