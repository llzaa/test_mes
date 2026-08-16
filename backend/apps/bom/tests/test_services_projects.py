from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from apps.bom.services.projects import (
    create_project,
    delete_project,
    update_project,
)
from apps.bom.tests.factories import AssemblyFactory, PartFactory, ProjectFactory


@pytest.fixture
def admin_user(db, django_user_model):
    return django_user_model.objects.create_user(
        tab_no="adminsvcprj",
        email="admin-svc-prj@mes.local",
        password="x",
        is_staff=True,
    )


@pytest.mark.django_db
class TestCreateProject:
    def test_duplicate_code_raises_validation_error(self, admin_user):
        ProjectFactory(code="DUP-1")
        with pytest.raises(ValidationError) as exc:
            create_project(code="DUP-1", name="Other name", user=admin_user)
        assert "code" in exc.value.message_dict or "__all__" in exc.value.message_dict


@pytest.mark.django_db
class TestUpdateProject:
    def test_only_provided_fields_change(self, admin_user):
        proj = ProjectFactory(code="ORIG-1", name="Original", customer_name="A")
        updated = update_project(proj, name="Patched", user=admin_user)
        assert updated.name == "Patched"
        # Unprovided fields preserved
        assert updated.code == "ORIG-1"
        assert updated.customer_name == "A"

    def test_duplicate_code_raises(self, admin_user):
        ProjectFactory(code="EXISTS-1")
        target = ProjectFactory(code="OTHER-1")
        with pytest.raises(ValidationError):
            update_project(target, code="EXISTS-1", user=admin_user)


@pytest.mark.django_db
class TestDeleteProject:
    def test_blocked_when_parts_exist(self, admin_user):
        proj = ProjectFactory()
        PartFactory(project=proj)
        with pytest.raises(ValidationError) as exc:
            delete_project(proj, user=admin_user)
        messages = exc.value.message_dict.get("non_field_errors", [])
        assert any("деталі" in m for m in messages)

    def test_blocked_when_assemblies_exist(self, admin_user):
        proj = ProjectFactory()
        AssemblyFactory(project=proj)
        with pytest.raises(ValidationError) as exc:
            delete_project(proj, user=admin_user)
        messages = exc.value.message_dict.get("non_field_errors", [])
        assert any("вузли" in m for m in messages)

    def test_deletes_when_no_dependents(self, admin_user):
        proj = ProjectFactory()
        pk = proj.pk
        delete_project(proj, user=admin_user)
        from apps.bom.models import Project

        assert not Project.objects.filter(pk=pk).exists()
