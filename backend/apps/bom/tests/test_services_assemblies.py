from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from apps.bom.services.assemblies import (
    create_assembly,
    delete_assembly,
)
from apps.bom.tests.factories import (
    AssemblyFactory,
    NomenclatureGroupFactory,
    ProjectFactory,
)


@pytest.fixture
def admin_user(db, django_user_model):
    u = django_user_model.objects.create_user(
        tab_no="adminsvcasm", email="admin-svc-asm@mes.local", password="x", is_staff=True
    )
    return u


@pytest.mark.django_db
class TestCreateAssembly:
    def test_rejects_group_from_other_project(self, admin_user):
        project_a = ProjectFactory()
        group_b = NomenclatureGroupFactory(project=ProjectFactory())
        with pytest.raises(ValidationError):
            create_assembly(
                project=project_a,
                name="X",
                group_id=group_b.pk,
                user=admin_user,
            )


@pytest.mark.django_db
class TestDeleteAssembly:
    def test_blocks_when_used_as_subassembly(self, admin_user):
        from apps.bom.models import Assembly, AssemblyComponent

        sub = AssemblyFactory()
        parent = AssemblyFactory(project=sub.project)
        AssemblyComponent.objects.create(
            project=sub.project,
            parent_assembly=parent,
            component_assembly=sub,
            quantity=1,
        )
        with pytest.raises(ValidationError):
            delete_assembly(sub, user=admin_user)
        assert Assembly.objects.filter(pk=sub.pk).exists()
