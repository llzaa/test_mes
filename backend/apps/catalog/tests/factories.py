from __future__ import annotations

import factory
from factory.django import DjangoModelFactory

from apps.catalog.models import Material


class MaterialFactory(DjangoModelFactory):
    class Meta:
        model = Material

    code = factory.Sequence(lambda n: f"GMAT-{n:04d}")
    name = factory.LazyAttribute(lambda obj: f"Глобальний матеріал {obj.code}")
