from __future__ import annotations

import factory
from django.utils import timezone
from factory.django import DjangoModelFactory

from apps.bom.tests.factories import PartFactory, ProjectFactory
from apps.catalog.tests.factories import MaterialFactory
from apps.inventory.models import (
    MaterialStockItem,
    MaterialStockLot,
    StockItem,
    StockReceipt,
)


class StockReceiptFactory(DjangoModelFactory):
    class Meta:
        model = StockReceipt

    project = factory.SubFactory(ProjectFactory)
    title = factory.Sequence(lambda n: f"Приймання #{n}")
    document_date = factory.LazyFunction(lambda: timezone.now().date())
    # number — auto-allocated via StockReceipt.save() override


class MaterialStockLotFactory(DjangoModelFactory):
    """Aggregated raw-material partia (Phase 11.5)."""

    class Meta:
        model = MaterialStockLot

    project = factory.SubFactory(ProjectFactory)
    material = factory.SubFactory(MaterialFactory)
    warehouse = factory.SubFactory("apps.warehouse.factories.WarehouseFactory")
    quantity = 10
    length_mm = 6000
    origin = MaterialStockLot.Origin.ADJUSTMENT
    notes = "seed"  # обов'язково для origin=adjustment


class MaterialStockItemFactory(DjangoModelFactory):
    """Per-piece remnant (Phase 11.5: remnants only, no raw)."""

    class Meta:
        model = MaterialStockItem

    project = factory.SubFactory(ProjectFactory)
    material = factory.SubFactory(MaterialFactory)
    warehouse = factory.SubFactory("apps.warehouse.factories.WarehouseFactory")
    origin = MaterialStockItem.Origin.ADJUSTMENT
    length_mm = 1500
    notes = "seed"  # обов'язково для origin=adjustment
    status = MaterialStockItem.Status.AVAILABLE


class StockItemFactory(DjangoModelFactory):
    """Per-piece part stock (ADR-0006: warehouse — чиста локація, NOT NULL).

    Деталь/вузол може лежати у будь-якому складі; власність несе
    `StockItem.project` (catalog-locked). За замовчуванням створюється звичайний
    склад через `WarehouseFactory`.
    """

    class Meta:
        model = StockItem

    project = factory.SubFactory(ProjectFactory)
    item_kind = StockItem.ItemKind.PART
    part = factory.SubFactory(PartFactory, project=factory.SelfAttribute("..project"))
    warehouse = factory.SubFactory("apps.warehouse.factories.WarehouseFactory")
    origin = StockItem.Origin.ADJUSTMENT
    status = StockItem.Status.AVAILABLE
