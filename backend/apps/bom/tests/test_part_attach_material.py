from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from apps.bom.services.parts import attach_material
from apps.bom.tests.factories import PartFactory, ProjectFactory
from apps.catalog.tests.factories import MaterialFactory


@pytest.mark.django_db
def test_attach_material_swaps_fk():
    project = ProjectFactory()
    old = MaterialFactory()
    new = MaterialFactory()
    part = PartFactory(project=project, material=old)

    result = attach_material(part=part, material=new)

    part.refresh_from_db()
    assert part.material_id == new.id
    assert result.material_id == new.id


@pytest.mark.django_db
def test_attach_inactive_material_raises():
    project = ProjectFactory()
    inactive = MaterialFactory(is_active=False)
    part = PartFactory(project=project)

    with pytest.raises(ValidationError, match="неактивний"):
        attach_material(part=part, material=inactive)
