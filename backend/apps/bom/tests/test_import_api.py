"""HTTP surface of the JSON BOM import: preview then commit."""

from __future__ import annotations

import pytest
from django.test import Client

from apps.bom.models import Assembly, Part, Project
from apps.core.models import User

pytestmark = pytest.mark.django_db

PREVIEW = "/api/bom-imports/preview"
COMMIT = "/api/bom-imports/commit"


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser(
        tab_no="A700", email="imp@mail.com", password="pw", last_name="Адмін"
    )


@pytest.fixture
def worker(db):
    return User.objects.create_user(tab_no="W700", last_name="Робітник")


@pytest.fixture
def client_admin(admin_user):
    c = Client()
    c.force_login(admin_user)
    return c


def _payload(*, code="TST", parts=None, assemblies=None, materials=None) -> dict:
    return {
        "schema_version": "1.0",
        "project": {"code": code, "name": "Тестовий об'єкт", "customer_name": "", "notes": ""},
        "materials": materials
        if materials is not None
        else [{"code": "Лист t10 C255", "name": "Лист 10 мм"}],
        "parts": parts
        if parts is not None
        else [
            {
                "no": 1,
                "name": "Лист",
                "material_code": "Лист t10 C255",
                "length_mm": 360,
                "qty_total": 2,
                "unit_weight_kg": "4.000",
            }
        ],
        "assemblies": assemblies
        if assemblies is not None
        else [
            {
                "code": "Б/1",
                "name": "Балка",
                "quantity_planned": 1,
                "unit_weight_kg": "8.000",
                "components": [{"part_no": 1, "qty": 2}],
            }
        ],
    }


class TestPreview:
    def test_preview_reports_what_would_be_created_without_writing(self, client_admin):
        resp = client_admin.post(PREVIEW, {"payload": _payload()}, content_type="application/json")
        assert resp.status_code == 200
        body = resp.json()
        assert body["creates_project"] is True
        assert body["new_parts"] == 1
        assert body["new_assemblies"] == 1
        assert body["new_components"] == 1
        assert body["has_errors"] is False
        assert Project.objects.count() == 0

    def test_preview_surfaces_a_quantity_contradiction(self, client_admin):
        payload = _payload(
            parts=[
                {
                    "no": 1,
                    "name": "Лист",
                    "material_code": "Лист t10 C255",
                    "qty_total": 6,
                    "unit_weight_kg": "1.000",
                }
            ],
            assemblies=[
                {
                    "code": "A",
                    "name": "A",
                    "quantity_planned": 6,
                    "unit_weight_kg": "4.000",
                    "components": [{"part_no": 1, "qty": 4}],
                }
            ],
        )
        body = client_admin.post(
            PREVIEW, {"payload": payload}, content_type="application/json"
        ).json()
        assert body["has_errors"] is True
        issue = next(i for i in body["issues"] if i["kind"] == "qty_mismatch")
        assert (issue["expected"], issue["actual"]) == ("6", "24")

    def test_malformed_payload_returns_the_error_envelope(self, client_admin):
        resp = client_admin.post(
            PREVIEW,
            {"payload": {"schema_version": "1.0", "project": {"code": "X"}}},
            content_type="application/json",
        )
        assert resp.status_code == 400
        assert "errors" in resp.json()

    def test_unknown_part_reference_is_rejected_for_a_new_project(self, client_admin):
        payload = _payload(
            parts=[],
            assemblies=[{"code": "A", "name": "A", "components": [{"part_no": 99, "qty": 1}]}],
        )
        resp = client_admin.post(PREVIEW, {"payload": payload}, content_type="application/json")
        assert resp.status_code == 400


class TestCommit:
    def test_commit_creates_the_project_and_its_bom(self, client_admin):
        resp = client_admin.post(COMMIT, {"payload": _payload()}, content_type="application/json")
        assert resp.status_code == 201
        body = resp.json()
        assert body["created_project"] is True
        assert body["created_parts"] == 1
        assert body["created_assemblies"] == 1
        assert body["created_components"] == 1
        assert body["project_has_errors"] is False

        project = Project.objects.get(code="TST")
        assert Part.objects.filter(project=project).count() == 1
        assert Assembly.objects.filter(project=project).count() == 1

    def test_second_payload_extends_the_same_project(self, client_admin):
        first = client_admin.post(
            COMMIT, {"payload": _payload()}, content_type="application/json"
        ).json()
        project_id = first["project_id"]

        # A later chunk: new mark referencing the part the first chunk wrote.
        second_payload = _payload(
            parts=[],
            materials=[],
            assemblies=[
                {
                    "code": "Б/2",
                    "name": "Балка 2",
                    "quantity_planned": 1,
                    "unit_weight_kg": "4.000",
                    "components": [{"part_no": 1, "qty": 1}],
                }
            ],
        )
        resp = client_admin.post(
            COMMIT,
            {"payload": second_payload, "project_id": project_id},
            content_type="application/json",
        )
        assert resp.status_code == 201
        body = resp.json()
        assert body["created_project"] is False
        assert body["created_assemblies"] == 1
        assert Assembly.objects.filter(project_id=project_id).count() == 2

    def test_duplicate_project_code_is_a_conflict(self, client_admin):
        Project.objects.create(code="TST", name="Вже є")
        resp = client_admin.post(COMMIT, {"payload": _payload()}, content_type="application/json")
        assert resp.status_code == 409

    def test_commit_reports_the_assembled_project_verdict(self, client_admin):
        """Errors are reported, not suppressed — the operator decides what to do."""
        payload = _payload(
            parts=[
                {
                    "no": 1,
                    "name": "Лист",
                    "material_code": "Лист t10 C255",
                    "qty_total": 6,
                    "unit_weight_kg": "1.000",
                }
            ],
            assemblies=[
                {
                    "code": "A",
                    "name": "A",
                    "quantity_planned": 6,
                    "unit_weight_kg": "4.000",
                    "components": [{"part_no": 1, "qty": 4}],
                }
            ],
        )
        body = client_admin.post(
            COMMIT, {"payload": payload}, content_type="application/json"
        ).json()
        assert body["project_has_errors"] is True
        assert any(i["kind"] == "qty_mismatch" for i in body["project_issues"])


class TestPermissions:
    def test_anonymous_is_rejected(self, db):
        resp = Client().post(PREVIEW, {"payload": _payload()}, content_type="application/json")
        assert resp.status_code in (401, 403)

    def test_non_admin_is_forbidden(self, worker):
        c = Client()
        c.force_login(worker)
        resp = c.post(PREVIEW, {"payload": _payload()}, content_type="application/json")
        assert resp.status_code == 403
