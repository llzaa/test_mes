from __future__ import annotations

import pytest
from django.db import IntegrityError

from apps.bom.models import UnitOfMeasure
from apps.catalog.tests.factories import MaterialFactory


@pytest.mark.django_db
class TestUnitOfMeasure:
    @pytest.fixture(autouse=True)
    def _seed_units(self):
        # seed mandatory units for tests
        for code, name, short in [
            ("pcs", "Штука", "шт"),
            ("kg", "Кілограм", "кг"),
            ("m", "Метр", "м"),
            ("m2", "Кв.метр", "м²"),
        ]:
            UnitOfMeasure.objects.update_or_create(
                code=code,
                defaults={"name": name, "short_name": short},
            )

    def test_unit_unique_code(self):
        with pytest.raises(IntegrityError):
            UnitOfMeasure.objects.create(code="pcs", name="Duplicate", short_name="x")

    def test_default_unit_protect_on_delete(self):
        from django.db.models import ProtectedError

        u = UnitOfMeasure.objects.get(code="m")
        MaterialFactory(default_unit=u)
        with pytest.raises(ProtectedError):
            u.delete()
