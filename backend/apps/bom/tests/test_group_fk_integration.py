from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError
from django.db.models import ProtectedError

from apps.bom.models import NomenclatureGroup
from apps.bom.tests.factories import (
    AssemblyFactory,
    PartFactory,
    ProjectFactory,
)
from apps.catalog.models import Material
from apps.catalog.tests.factories import MaterialFactory


@pytest.mark.django_db
class TestGroupFkIntegration:
    def test_material_can_attach_to_global_group(self):
        # Material is global — only global groups (project=None) are valid.
        g = NomenclatureGroup.objects.create(project=None, code="metal", name="Метал")
        m = MaterialFactory(group=g)
        assert m.group_id == g.id

    def test_part_assembly_can_attach_to_group(self):
        proj = ProjectFactory()
        g = NomenclatureGroup.objects.create(project=proj, code="x", name="X")
        p = PartFactory(project=proj, group=g)
        a = AssemblyFactory(project=proj, group=g)
        assert p.group_id == g.id
        assert a.group_id == g.id

    def test_group_protect_on_delete(self):
        g = NomenclatureGroup.objects.create(project=None, code="metal", name="Метал")
        MaterialFactory(group=g)
        with pytest.raises(ProtectedError):
            g.delete()

    def test_material_rejects_project_scoped_group(self):
        # Global material cannot live in a project-scoped group.
        proj = ProjectFactory()
        g_proj = NomenclatureGroup.objects.create(project=proj, code="g", name="G")
        m = Material(group=g_proj, code="GMAT-X", name="X")
        with pytest.raises(ValidationError):
            m.full_clean()
