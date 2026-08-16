from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from apps.bom.services.parts import (
    create_part,
    delete_part,
    update_part,
)
from apps.bom.tests.factories import (
    AssemblyFactory,
    NomenclatureGroupFactory,
    PartFactory,
    ProjectFactory,
)
from apps.catalog.tests.factories import MaterialFactory


@pytest.fixture
def admin_user(db, django_user_model):
    u = django_user_model.objects.create_user(
        tab_no="adminsvcpt", email="admin-svc-pt@mes.local", password="x", is_staff=True
    )
    return u


@pytest.mark.django_db
class TestCreatePart:
    def test_rejects_group_from_other_project(self, admin_user):
        project_a = ProjectFactory()
        project_b = ProjectFactory()
        group_b = NomenclatureGroupFactory(project=project_b)
        with pytest.raises(ValidationError):
            create_part(
                project=project_a,
                material=MaterialFactory(),
                name="X",
                group_id=group_b.pk,
                user=admin_user,
            )


@pytest.mark.django_db
class TestUpdatePart:
    def test_rejects_cross_project_group(self, admin_user):
        part = PartFactory()
        other_group = NomenclatureGroupFactory(project=ProjectFactory())
        with pytest.raises(ValidationError):
            update_part(
                part,
                fields={"group_id": other_group.pk},
                user=admin_user,
            )

    def test_rename_code_succeeds(self, admin_user):
        part = PartFactory(code="OLD-CODE")
        update_part(part, fields={"code": "NEW-CODE"}, user=admin_user)
        part.refresh_from_db()
        assert part.code == "NEW-CODE"

    def test_rename_code_collision_raises(self, admin_user):
        project = ProjectFactory()
        existing = PartFactory(project=project, code="TAKEN")
        other = PartFactory(project=project, code="FREE")
        # Same-project sibling owns "TAKEN". `full_clean()` inside update_part
        # catches the unique-together violation before INSERT, so we get a
        # ValidationError (not the DB-level IntegrityError).
        with pytest.raises(ValidationError) as ctx:
            update_part(other, fields={"code": existing.code}, user=admin_user)
        assert "вже існує" in str(ctx.value).lower()


@pytest.mark.django_db
class TestDeletePart:
    def test_blocks_when_has_refs(self, admin_user):
        from apps.bom.models import AssemblyComponent, Part

        part = PartFactory()
        asm = AssemblyFactory(project=part.project)
        AssemblyComponent.objects.create(
            project=part.project,
            parent_assembly=asm,
            component_part=part,
            quantity=1,
        )
        with pytest.raises(ValidationError) as ctx:
            delete_part(part, user=admin_user)
        assert "використовується" in str(ctx.value).lower()
        assert Part.objects.filter(pk=part.pk).exists()
