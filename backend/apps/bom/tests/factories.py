from __future__ import annotations

import factory
from factory.django import DjangoModelFactory

from apps.bom.models import Assembly, NomenclatureGroup, Part, Project


class ProjectFactory(DjangoModelFactory):
    class Meta:
        model = Project

    code = factory.Sequence(lambda n: f"PROJ-{n:04d}")
    name = factory.LazyAttribute(lambda obj: f"Проєкт {obj.code}")


class PartFactory(DjangoModelFactory):
    class Meta:
        model = Part

    project = factory.SubFactory(ProjectFactory)
    material = factory.SubFactory(
        "apps.catalog.tests.factories.MaterialFactory",
    )
    code = factory.Sequence(lambda n: f"P-{n:04d}")
    name = factory.LazyAttribute(lambda obj: f"Деталь {obj.code}")


class AssemblyFactory(DjangoModelFactory):
    class Meta:
        model = Assembly

    project = factory.SubFactory(ProjectFactory)
    code = factory.Sequence(lambda n: f"A-{n:04d}")
    name = factory.LazyAttribute(lambda obj: f"Вузол {obj.code}")
    quantity_planned = 1


class NomenclatureGroupFactory(DjangoModelFactory):
    class Meta:
        model = NomenclatureGroup

    project = factory.SubFactory(ProjectFactory)
    parent = None
    code = factory.Sequence(lambda n: f"grp-{n:04d}")
    name = factory.LazyAttribute(lambda obj: f"Group {obj.code}")
    is_active = True
