"""Atomic create-with-parent for Part and Assembly.

Verifies that when ``PartCreate`` / ``AssemblyCreate`` carry a
``parent_assembly_id``, the entity AND the ``AssemblyComponent`` edge are
created in one transaction — and that backend-side cycle / cross-project
violations roll back the whole thing instead of leaving an orphan.
"""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from apps.bom.models import AssemblyComponent, Part
from apps.bom.services.assemblies import create_assembly
from apps.bom.services.parts import create_part
from apps.bom.tests.factories import (
    AssemblyFactory,
    ProjectFactory,
)
from apps.catalog.tests.factories import MaterialFactory


@pytest.fixture
def admin_user(db, django_user_model):
    u = django_user_model.objects.create_user(
        tab_no="adminatomiccreate",
        email="admin-atomic-create@mes.local",
        password="x",
        is_staff=True,
    )
    return u


@pytest.mark.django_db
class TestCreatePartWithParent:
    def test_create_part_with_parent_creates_edge(self, admin_user):
        project = ProjectFactory()
        material = MaterialFactory()
        parent = AssemblyFactory(project=project)
        part = create_part(
            project=project,
            material=material,
            name="Part 1",
            parent_assembly=parent,
            user=admin_user,
        )
        assert part.id is not None
        edges = AssemblyComponent.objects.filter(parent_assembly=parent, component_part=part)
        assert edges.count() == 1
        edge = edges.first()
        assert edge is not None
        assert edge.quantity == 1
        assert edge.project_id == project.id

    def test_create_part_without_parent_no_edge(self, admin_user):
        project = ProjectFactory()
        material = MaterialFactory()
        part = create_part(
            project=project,
            material=material,
            name="Standalone Part",
            user=admin_user,
        )
        assert part.id is not None
        assert not AssemblyComponent.objects.filter(component_part=part).exists()

    def test_create_part_with_parent_from_other_project_rolls_back(self, admin_user):
        proj_a = ProjectFactory()
        proj_b = ProjectFactory()
        asm_b = AssemblyFactory(project=proj_b)
        material = MaterialFactory()

        with pytest.raises(ValidationError):
            create_part(
                project=proj_a,  # Part is in project A...
                material=material,
                name="Cross-Project Part",
                parent_assembly=asm_b,  # ...but parent is in B → reject
                user=admin_user,
            )
        # Full rollback: no leftover Part, no orphan edge.
        assert not Part.objects.filter(name="Cross-Project Part").exists()
        assert not AssemblyComponent.objects.filter(parent_assembly=asm_b).exists()


@pytest.mark.django_db
class TestCreateAssemblyWithParent:
    def test_create_assembly_with_parent_creates_edge(self, admin_user):
        project = ProjectFactory()
        parent = AssemblyFactory(project=project)
        sub = create_assembly(
            project=project,
            name="Sub Asm",
            parent_assembly=parent,
            user=admin_user,
        )
        assert sub.id is not None
        edges = AssemblyComponent.objects.filter(parent_assembly=parent, component_assembly=sub)
        assert edges.count() == 1
        edge = edges.first()
        assert edge is not None
        assert edge.quantity == 1
        assert edge.project_id == project.id

    def test_create_assembly_without_parent_top_level(self, admin_user):
        project = ProjectFactory()
        asm = create_assembly(project=project, name="Top Asm", user=admin_user)
        assert asm.id is not None
        assert not AssemblyComponent.objects.filter(component_assembly=asm).exists()

    def test_create_assembly_in_chain_attaches_correctly(self, admin_user):
        """Verify atomic flow handles multi-level ASM hierarchies correctly.

        Wire P as a child of Q, then create a new Asm "X" under P. P being a
        child of Q does not cycle — the new node is a leaf descendant.
        """
        project = ProjectFactory()
        parent_q = AssemblyFactory(project=project, code="Q")
        parent_p = AssemblyFactory(project=project, code="P")
        AssemblyComponent.objects.create(
            project=project,
            parent_assembly=parent_q,
            component_assembly=parent_p,
            quantity=1,
        )
        sub = create_assembly(project=project, name="X", parent_assembly=parent_p, user=admin_user)
        assert sub.id is not None
        assert AssemblyComponent.objects.filter(
            parent_assembly=parent_p, component_assembly=sub
        ).exists()

    def test_create_assembly_with_parent_from_other_project_rolls_back(self, admin_user):
        proj_a = ProjectFactory()
        proj_b = ProjectFactory()
        asm_b = AssemblyFactory(project=proj_b)

        with pytest.raises(ValidationError):
            create_assembly(
                project=proj_a,
                name="Cross-Project Asm",
                parent_assembly=asm_b,
                user=admin_user,
            )
        # Full rollback.
        from apps.bom.models import Assembly

        assert not Assembly.objects.filter(name="Cross-Project Asm").exists()
        assert not AssemblyComponent.objects.filter(parent_assembly=asm_b).exists()
