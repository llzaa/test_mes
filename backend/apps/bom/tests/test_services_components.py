from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from apps.bom.services.components import (
    create_component,
    update_component,
)
from apps.bom.tests.factories import AssemblyFactory, PartFactory, ProjectFactory


@pytest.fixture
def admin_user(db, django_user_model):
    u = django_user_model.objects.create_user(
        tab_no="admincmp", email="admin-cmp@mes.local", password="x", is_staff=True
    )
    return u


@pytest.mark.django_db
class TestCreateComponent:
    def test_rejects_part_from_other_project(self, admin_user):
        asm = AssemblyFactory()
        part = PartFactory(project=ProjectFactory())
        with pytest.raises(ValidationError):
            create_component(
                parent_assembly=asm,
                component_kind="DET",
                component_id=part.pk,
                user=admin_user,
            )

    def test_self_referential_assembly_rejected(self, admin_user):
        asm = AssemblyFactory()
        with pytest.raises(ValidationError):
            create_component(
                parent_assembly=asm,
                component_kind="ASM",
                component_id=asm.pk,
                user=admin_user,
            )


@pytest.mark.django_db
class TestCycleDetection:
    def test_indirect_cycle_2_step(self, admin_user):
        # A → B then attempt B → A
        a = AssemblyFactory()
        b = AssemblyFactory(project=a.project)
        create_component(
            parent_assembly=a,
            component_kind="ASM",
            component_id=b.pk,
            user=admin_user,
        )
        with pytest.raises(ValidationError) as ctx:
            create_component(
                parent_assembly=b,
                component_kind="ASM",
                component_id=a.pk,
                user=admin_user,
            )
        assert "цикл" in str(ctx.value).lower()

    def test_deep_cycle_4_step(self, admin_user):
        # A → B → C → D → A
        a = AssemblyFactory()
        b = AssemblyFactory(project=a.project)
        c = AssemblyFactory(project=a.project)
        d = AssemblyFactory(project=a.project)
        create_component(
            parent_assembly=a, component_kind="ASM", component_id=b.pk, user=admin_user
        )
        create_component(
            parent_assembly=b, component_kind="ASM", component_id=c.pk, user=admin_user
        )
        create_component(
            parent_assembly=c, component_kind="ASM", component_id=d.pk, user=admin_user
        )
        with pytest.raises(ValidationError):
            create_component(
                parent_assembly=d,
                component_kind="ASM",
                component_id=a.pk,
                user=admin_user,
            )

    def test_no_cycle_in_disjoint_subtree(self, admin_user):
        a = AssemblyFactory()
        b = AssemblyFactory(project=a.project)
        c = AssemblyFactory(project=a.project)
        # A → B (no cycle)
        create_component(
            parent_assembly=a, component_kind="ASM", component_id=b.pk, user=admin_user
        )
        # B → C (no cycle, C unrelated to A so far)
        c_obj = create_component(
            parent_assembly=b,
            component_kind="ASM",
            component_id=c.pk,
            user=admin_user,
        )
        assert c_obj.pk

    def test_cycle_path_in_validation_error(self, admin_user):
        """Verify _cycle_path is attached to the error for 409 body."""
        a = AssemblyFactory()
        b = AssemblyFactory(project=a.project)
        c = AssemblyFactory(project=a.project)
        create_component(
            parent_assembly=a, component_kind="ASM", component_id=b.pk, user=admin_user
        )
        create_component(
            parent_assembly=b, component_kind="ASM", component_id=c.pk, user=admin_user
        )
        with pytest.raises(ValidationError) as ctx:
            create_component(
                parent_assembly=c,
                component_kind="ASM",
                component_id=a.pk,
                user=admin_user,
            )
        # Verify _cycle_path in message_dict
        md = ctx.value.message_dict
        assert "_cycle_path" in md
        path = md["_cycle_path"]
        assert isinstance(path, list)
        assert len(path) >= 2
        # Path starts and ends with the cycle anchor (a.code)
        assert path[0] == a.code
        assert path[-1] == a.code


@pytest.mark.django_db
class TestUpdateComponent:
    def test_move_creating_cycle_rejected(self, admin_user):
        a = AssemblyFactory()
        b = AssemblyFactory(project=a.project)
        # A → B
        c1 = create_component(
            parent_assembly=a, component_kind="ASM", component_id=b.pk, user=admin_user
        )
        # Try to move c1 (which is "B as child of A") under B → cycle B → B
        with pytest.raises(ValidationError):
            update_component(c1, fields={"parent_assembly_id": b.pk}, user=admin_user)
