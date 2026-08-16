from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from apps.bom.models import NomenclatureGroup
from apps.bom.tests.factories import NomenclatureGroupFactory, ProjectFactory


@pytest.mark.django_db
class TestNomenclatureGroup:
    def test_create_root_and_child(self):
        proj = ProjectFactory()
        root = NomenclatureGroup.objects.create(project=proj, code="metal", name="Метал")
        child = NomenclatureGroup.objects.create(
            project=proj, parent=root, code="black", name="Чорний"
        )
        assert child.parent == root
        assert child.depth == 1
        assert root.depth == 0

    def test_unique_within_parent(self):
        proj = ProjectFactory()
        NomenclatureGroup.objects.create(project=proj, code="metal", name="Метал")
        with pytest.raises(ValidationError):
            NomenclatureGroup.objects.create(project=proj, code="metal", name="Дублікат")

    def test_cycle_detection(self):
        proj = ProjectFactory()
        a = NomenclatureGroup.objects.create(project=proj, code="a", name="A")
        b = NomenclatureGroup.objects.create(project=proj, parent=a, code="b", name="B")
        # Try to make A child of B (cycle).
        a.parent = b
        with pytest.raises(ValidationError):
            a.full_clean()

    def test_cross_project_parent_raises(self):
        p1 = ProjectFactory()
        p2 = ProjectFactory()
        root_p1 = NomenclatureGroup.objects.create(project=p1, code="r", name="R")
        ng = NomenclatureGroup(project=p2, parent=root_p1, code="x", name="X")
        with pytest.raises(ValidationError):
            ng.full_clean()

    def test_str_representation(self):
        proj = ProjectFactory()
        g = NomenclatureGroup.objects.create(project=proj, code="metal", name="Метал")
        assert "metal" in str(g)


# ---------------------------------------------------------------------------
# Phase 14 — nullable project (global catalog folders)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_global_group_can_be_created_with_project_null():
    g = NomenclatureGroup.objects.create(project=None, code="global-root", name="Метал")
    assert g.pk is not None
    assert g.project_id is None


@pytest.mark.django_db
def test_global_group_child_under_global_parent_ok():
    parent = NomenclatureGroup.objects.create(project=None, code="metal", name="Метал")
    child = NomenclatureGroup.objects.create(
        project=None, parent=parent, code="profiles", name="Профілі"
    )
    assert child.parent_id == parent.pk
    assert child.project_id is None


@pytest.mark.django_db
def test_global_group_under_project_parent_blocked():
    proj = ProjectFactory()
    parent = NomenclatureGroupFactory(project=proj, code="proj-root")
    g = NomenclatureGroup(project=None, parent=parent, code="bad", name="Bad")
    with pytest.raises(ValidationError) as exc:
        g.full_clean()
    assert "parent" in exc.value.message_dict


@pytest.mark.django_db
def test_project_group_under_global_parent_blocked():
    proj = ProjectFactory()
    parent = NomenclatureGroup.objects.create(project=None, code="g-root", name="Glob")
    g = NomenclatureGroup(project=proj, parent=parent, code="bad", name="Bad")
    with pytest.raises(ValidationError) as exc:
        g.full_clean()
    assert "parent" in exc.value.message_dict


@pytest.mark.django_db
def test_unique_root_global_group_codes():
    NomenclatureGroup.objects.create(project=None, code="metal", name="Метал")
    g = NomenclatureGroup(project=None, code="metal", name="Інший")
    with pytest.raises(ValidationError) as exc:
        g.full_clean()
    assert "code" in exc.value.message_dict


@pytest.mark.django_db
def test_root_global_and_root_project_can_share_code():
    """Global root and project root are isolated namespaces."""
    proj = ProjectFactory()
    NomenclatureGroupFactory(project=proj, code="metal", name="Метал у проекті")
    g = NomenclatureGroup.objects.create(project=None, code="metal", name="Метал глобал")
    assert g.pk is not None


@pytest.mark.django_db
def test_existing_project_group_still_validates():
    """Regression: existing tests use project-scoped groups; verify still works."""
    proj = ProjectFactory()
    g = NomenclatureGroupFactory(project=proj, code="root")
    child = NomenclatureGroupFactory(project=proj, parent=g, code="child")
    assert child.full_clean() is None
