import pytest
from django.core.exceptions import ValidationError

from apps.bom.tests.factories import NomenclatureGroupFactory, ProjectFactory
from apps.catalog.models import Material
from apps.catalog.tests.factories import MaterialFactory


@pytest.mark.django_db
def test_global_material_code_unique_globally():
    MaterialFactory(code="GMAT-DUP")
    with pytest.raises(ValidationError):
        Material.objects.create(code="GMAT-DUP", name="dup")


@pytest.mark.django_db
def test_global_material_requires_name():
    with pytest.raises(ValidationError):
        Material(code="GMAT-X", name="").full_clean()


@pytest.mark.django_db
def test_global_material_rejects_project_scoped_group():
    proj = ProjectFactory()
    grp = NomenclatureGroupFactory(project=proj, code="proj-grp")
    g = Material(code="GMAT-Y", name="Y", group=grp)
    with pytest.raises(ValidationError) as exc:
        g.full_clean()
    assert "group" in exc.value.message_dict
