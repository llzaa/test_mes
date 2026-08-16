from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from apps.bom.services.nomenclature import (
    create_group,
    delete_group_with_orphan_up,
    rename_group,
)
from apps.bom.tests.factories import (
    AssemblyFactory,
    NomenclatureGroupFactory,
    PartFactory,
    ProjectFactory,
)

User = get_user_model()


@pytest.fixture
def admin_user(db):
    return User.objects.create_user(
        tab_no="creator", email="creator@mes.local", password="x", is_staff=True
    )


@pytest.mark.django_db
class TestCreateGroup:
    def test_duplicate_code_within_same_parent_rejected(self, admin_user):
        root = NomenclatureGroupFactory(code="root")
        create_group(root.project, root, code="x", name="A", user=admin_user)
        with pytest.raises(ValidationError) as exc:
            create_group(root.project, root, code="x", name="B", user=admin_user)
        assert "code" in exc.value.message_dict or "__all__" in exc.value.message_dict

    def test_duplicate_code_in_different_parents_allowed(self, admin_user):
        project = ProjectFactory()
        a = create_group(project, parent=None, code="x", name="A", user=admin_user)
        b = create_group(project, parent=a, code="x", name="B", user=admin_user)
        assert a.pk != b.pk
        assert b.parent == a

    def test_parent_from_different_project_rejected(self, admin_user):
        proj_a = ProjectFactory()
        proj_b_root = NomenclatureGroupFactory()
        with pytest.raises(ValidationError) as exc:
            create_group(proj_a, parent=proj_b_root, code="x", name="X", user=admin_user)
        assert "parent" in exc.value.message_dict


@pytest.mark.django_db
class TestRenameGroup:
    def test_duplicate_code_rejected(self, admin_user):
        project = ProjectFactory()
        NomenclatureGroupFactory(project=project, parent=None, code="a")
        b = NomenclatureGroupFactory(project=project, parent=None, code="b")
        with pytest.raises(ValidationError):
            rename_group(b, code="a", name="conflict", user=admin_user)


@pytest.mark.django_db
class TestDeleteGroupOrphanUp:
    def test_orphans_items_to_parent(self, admin_user):
        project = ProjectFactory()
        root = NomenclatureGroupFactory(project=project, parent=None, code="root")
        child = NomenclatureGroupFactory(project=project, parent=root, code="child")
        # Materials are global; project-scoped tests use Parts.
        m1 = PartFactory(project=project, group=child)
        m2 = PartFactory(project=project, group=child)
        result = delete_group_with_orphan_up(child, user=admin_user)
        m1.refresh_from_db()
        m2.refresh_from_db()
        assert m1.group == root
        assert m2.group == root
        assert result["moved_items"] == 2
        assert result["new_parent_id"] == root.pk
        # Audit: simple_history records the reparent on each item
        assert m1.history.count() >= 2  # initial create + reparent
        assert m2.history.count() >= 2

    def test_orphans_root_group_items_to_none(self, admin_user):
        project = ProjectFactory()
        root = NomenclatureGroupFactory(project=project, parent=None)
        m = PartFactory(project=project, group=root)
        result = delete_group_with_orphan_up(root, user=admin_user)
        m.refresh_from_db()
        assert m.group_id is None
        assert result["new_parent_id"] is None

    def test_orphans_child_groups_to_grandparent(self, admin_user):
        project = ProjectFactory()
        gp = NomenclatureGroupFactory(project=project, parent=None, code="gp")
        p = NomenclatureGroupFactory(project=project, parent=gp, code="p")
        c = NomenclatureGroupFactory(project=project, parent=p, code="c")
        result = delete_group_with_orphan_up(p, user=admin_user)
        c.refresh_from_db()
        assert c.parent == gp
        assert result["moved_groups"] == 1

    def test_handles_all_kinds_simultaneously(self, admin_user):
        # Material is global — only Part/Assembly live in project-scoped groups.
        project = ProjectFactory()
        root = NomenclatureGroupFactory(project=project, parent=None)
        part = PartFactory(project=project, group=root)
        asm = AssemblyFactory(project=project, group=root)
        result = delete_group_with_orphan_up(root, user=admin_user)
        part.refresh_from_db()
        asm.refresh_from_db()
        assert part.group_id is None
        assert asm.group_id is None
        assert result["moved_items"] == 2

    def test_group_is_hard_deleted(self, admin_user):
        """Service hard-deletes (not soft-archives) the group row."""
        from apps.bom.models import NomenclatureGroup

        project = ProjectFactory()
        root = NomenclatureGroupFactory(project=project, parent=None, code="ROOT")
        root_pk = root.pk
        delete_group_with_orphan_up(root, user=admin_user)
        assert not NomenclatureGroup.objects.filter(pk=root_pk).exists()
