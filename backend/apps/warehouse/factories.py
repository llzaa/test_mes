"""Factory_boy factories for ``apps.warehouse`` models.

Lives at app root (not under ``tests/``) so cross-app tests can import it
via ``factory.SubFactory("apps.warehouse.factories.WarehouseFactory")``
(see Task 4 у плану warehouse-model).
"""

from __future__ import annotations

from datetime import date

import factory
from factory.django import DjangoModelFactory

from apps.core.tests.factories import UserFactory
from apps.warehouse.models import Transfer, Warehouse


class WarehouseFactory(DjangoModelFactory):
    class Meta:
        model = Warehouse

    code = factory.Sequence(lambda n: f"W-{n:03d}")
    name = factory.Sequence(lambda n: f"Склад {n}")
    responsible = factory.SubFactory(UserFactory)
    is_active = True


class TransferFactory(DjangoModelFactory):
    class Meta:
        model = Transfer

    number = factory.Sequence(lambda n: f"T-W-{n:04d}")
    source_warehouse = factory.SubFactory(WarehouseFactory)
    destination_warehouse = factory.SubFactory(WarehouseFactory)
    transfer_date = factory.LazyFunction(lambda: date(2026, 5, 22))
    created_by = factory.SubFactory(UserFactory)
