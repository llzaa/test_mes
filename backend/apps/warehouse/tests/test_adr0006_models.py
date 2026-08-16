"""ADR-0006 — additive model slice (Task #1).

Власність stock переїжджає зі складу на сам stock:
- `MaterialStockLot.project` / `MaterialStockItem.project` стають nullable
  (нічийний матеріал — спільний пул).
- `Transfer` отримує `target_project` (перепризначення власності).
- `TransferLine` отримує `stock_item` target (переміщення деталі/вузла) +
  `original_project` (для відновлення на unpost).

Цей модуль — лише additive-частина (нічого не ламає); видалення
`Warehouse.project` і строге споживання — у наступних зрізах.
"""

from __future__ import annotations

import pytest
from django.core.exceptions import FieldDoesNotExist, ValidationError

from apps.inventory.models import MaterialStockItem, MaterialStockLot
from apps.inventory.tests.factories import (
    MaterialStockItemFactory,
    MaterialStockLotFactory,
    StockItemFactory,
)
from apps.warehouse.factories import TransferFactory
from apps.warehouse.models import Transfer, TransferLine

pytestmark = pytest.mark.django_db


def test_material_stock_lot_allows_null_project():
    """Сировина може бути нічийною (спільний пул) — project=None валідний."""
    lot = MaterialStockLotFactory(project=None)
    lot.refresh_from_db()
    assert lot.project_id is None


def test_material_stock_item_allows_null_project():
    """Обрізок може бути нічийним — project=None валідний."""
    msi = MaterialStockItemFactory(project=None)
    msi.refresh_from_db()
    assert msi.project_id is None


def test_material_stock_lot_project_field_is_nullable():
    field = MaterialStockLot._meta.get_field("project")
    assert field.null is True


def test_material_stock_item_project_field_is_nullable():
    field = MaterialStockItem._meta.get_field("project")
    assert field.null is True


def test_transfer_has_nullable_target_project_field():
    """Transfer декларує проект призначення (опційно: проект або 'без проекту')."""
    field = Transfer._meta.get_field("target_project")
    assert field.null is True
    assert field.related_model.__name__ == "Project"


def test_transfer_line_has_stock_item_and_original_project_fields():
    stock_item_field = TransferLine._meta.get_field("stock_item")
    assert stock_item_field.null is True
    assert stock_item_field.related_model.__name__ == "StockItem"

    original_project_field = TransferLine._meta.get_field("original_project")
    assert original_project_field.null is True
    assert original_project_field.related_model.__name__ == "Project"


def test_transfer_line_accepts_stock_item_target():
    """TransferLine тепер polymorphic 3-way: lot | item | stock_item."""
    transfer = TransferFactory()
    stock_item = StockItemFactory()
    line = TransferLine(transfer=transfer, stock_item=stock_item, quantity=1)
    line.full_clean()  # 3-way exactly-one — не має падати
    line.save()
    assert line.stock_item_id == stock_item.id


def test_transfer_line_still_rejects_two_targets():
    """Регресія: 2+ target досі заборонені (тепер серед трьох)."""
    transfer = TransferFactory()
    lot = MaterialStockLotFactory()
    stock_item = StockItemFactory()
    line = TransferLine(
        transfer=transfer, material_stock_lot=lot, stock_item=stock_item, quantity=1
    )
    with pytest.raises(ValidationError):  # від clean()
        line.full_clean()


def test_transfer_line_field_does_not_exist_guard():
    """Санітарний: неіснуюче поле справді кидає FieldDoesNotExist."""
    with pytest.raises(FieldDoesNotExist):
        TransferLine._meta.get_field("nonexistent_field_xyz")
