"""Tests for warehouse catalog service (Task 2/T5 — warehouse-model plan)."""

from __future__ import annotations

from datetime import date

import pytest
from django.core.exceptions import ValidationError

from apps.bom.tests.factories import PartFactory, ProjectFactory
from apps.core.tests.factories import UserFactory
from apps.inventory.models import MaterialStockItem, StockItem
from apps.inventory.tests.factories import (
    MaterialStockItemFactory,
    MaterialStockLotFactory,
    StockItemFactory,
    StockReceiptFactory,
)
from apps.warehouse.factories import WarehouseFactory
from apps.warehouse.models import GoodsReceipt, Transfer, Warehouse
from apps.warehouse.services.warehouse_service import (
    _assert_no_references,
    create_warehouse,
    delete_warehouse,
    update_warehouse,
)
from apps.workorders.models import MaterialIssueNote


@pytest.mark.django_db
def test_create_warehouse_minimal() -> None:
    user = UserFactory()
    w = create_warehouse(code="W-1", name="Test", responsible_id=user.id)
    assert w.id is not None
    assert w.code == "W-1"
    assert w.notes == ""
    assert w.is_active is True


@pytest.mark.django_db
def test_create_warehouse_with_notes() -> None:
    """ADR-0006: Warehouse не має project — лише фізична локація."""
    user = UserFactory()
    w = create_warehouse(
        code="W-KOZV",
        name="Склад KOZV",
        responsible_id=user.id,
        notes="Some notes",
        is_active=False,
    )
    assert w.notes == "Some notes"
    assert w.is_active is False
    assert not hasattr(w, "project_id")


@pytest.mark.django_db
def test_create_warehouse_duplicate_code_raises() -> None:
    user = UserFactory()
    create_warehouse(code="W-DUP", name="A", responsible_id=user.id)
    with pytest.raises(ValidationError):
        create_warehouse(code="W-DUP", name="B", responsible_id=user.id)


@pytest.mark.django_db
def test_update_warehouse_changes_allowed_fields() -> None:
    w = WarehouseFactory(code="W-OLD", name="Old name")
    new_user = UserFactory()
    updated = update_warehouse(
        w.id,
        code="W-NEW",
        name="New name",
        responsible_id=new_user.id,
        notes="Updated",
        is_active=False,
    )
    assert updated.code == "W-NEW"
    assert updated.name == "New name"
    assert updated.responsible_id == new_user.id
    assert updated.notes == "Updated"
    assert updated.is_active is False


@pytest.mark.django_db
def test_update_warehouse_ignores_unknown_fields() -> None:
    w = WarehouseFactory(name="Original")
    updated = update_warehouse(w.id, name="Renamed", bogus_field="ignored")
    assert updated.name == "Renamed"


@pytest.mark.django_db
def test_assert_no_references_passes_on_truly_empty_warehouse() -> None:
    """Без жодного посилання — silent pass."""
    w = WarehouseFactory()
    _assert_no_references(w.id)


@pytest.mark.django_db
def test_delete_warehouse_when_empty_succeeds() -> None:
    w = WarehouseFactory()
    delete_warehouse(w.id)
    assert not Warehouse.objects.filter(id=w.id).exists()


@pytest.mark.django_db
def test_delete_warehouse_blocked_by_available_lot() -> None:
    """MSL з quantity>0 у warehouse блокує delete."""
    w = WarehouseFactory()
    MaterialStockLotFactory(warehouse=w, quantity=5)
    with pytest.raises(ValidationError) as exc:
        delete_warehouse(w.id)
    assert "warehouse" in str(exc.value).lower()
    assert Warehouse.objects.filter(id=w.id).exists()


@pytest.mark.django_db
def test_delete_warehouse_blocked_by_available_msi() -> None:
    """AVAILABLE MSI у warehouse блокує delete."""
    w = WarehouseFactory()
    MaterialStockItemFactory(warehouse=w, status=MaterialStockItem.Status.AVAILABLE)
    with pytest.raises(ValidationError) as exc:
        delete_warehouse(w.id)
    assert "warehouse" in str(exc.value).lower()
    assert Warehouse.objects.filter(id=w.id).exists()


@pytest.mark.django_db
def test_delete_warehouse_blocked_by_available_stock_item() -> None:
    """AVAILABLE StockItem (per-piece деталь/вузол) у warehouse блокує delete."""
    project = ProjectFactory()
    part = PartFactory(project=project)
    w = WarehouseFactory()
    StockItemFactory(
        project=project,
        part=part,
        warehouse=w,
        status=StockItem.Status.AVAILABLE,
    )
    with pytest.raises(ValidationError) as exc:
        delete_warehouse(w.id)
    assert "warehouse" in str(exc.value).lower()
    assert Warehouse.objects.filter(id=w.id).exists()


@pytest.mark.django_db
def test_delete_warehouse_blocked_by_historical_consumed_stock() -> None:
    """ADR-0006: warehouse NOT NULL завжди (без SET_NULL). Тому навіть лише
    історичні / spent рядки (quantity=0 / CONSUMED) блокують hard-delete —
    залишається тільки is_active=False (архівування)."""
    w = WarehouseFactory()
    # Спустошений лот (quantity=0) — БЛОКУЄ (warehouse NOT NULL, зберігається).
    MaterialStockLotFactory(warehouse=w, quantity=0, is_deleted=True)

    with pytest.raises(ValidationError) as exc:
        delete_warehouse(w.id)
    assert "warehouse" in str(exc.value).lower()
    assert Warehouse.objects.filter(id=w.id).exists()


@pytest.mark.django_db
def test_delete_warehouse_blocked_by_consumed_msi() -> None:
    """CONSUMED MSI зберігає warehouse → блокує hard-delete."""
    w = WarehouseFactory()
    MaterialStockItemFactory(warehouse=w, status=MaterialStockItem.Status.CONSUMED)
    with pytest.raises(ValidationError):
        delete_warehouse(w.id)
    assert Warehouse.objects.filter(id=w.id).exists()


@pytest.mark.django_db
def test_delete_warehouse_blocked_by_consumed_stock_item() -> None:
    """CONSUMED StockItem зберігає warehouse → блокує hard-delete."""
    project = ProjectFactory()
    part = PartFactory(project=project)
    w = WarehouseFactory()
    StockItemFactory(
        project=project,
        part=part,
        warehouse=w,
        status=StockItem.Status.CONSUMED,
    )
    with pytest.raises(ValidationError):
        delete_warehouse(w.id)
    assert Warehouse.objects.filter(id=w.id).exists()


# === Document FK guards: PROTECT FKs з документів блокують delete ===


@pytest.mark.django_db
def test_delete_warehouse_blocked_by_transfer() -> None:
    """Transfer.source/destination_warehouse — NOT NULL PROTECT FK. Якщо
    warehouse колись був задіяний у Transfer — delete блокується ще на
    _assert_empty (інакше w.delete() → ProtectedError 500)."""
    w1 = WarehouseFactory()
    w2 = WarehouseFactory()
    user = UserFactory()
    Transfer.objects.create(
        number="T-W-DEL-001",
        source_warehouse=w1,
        destination_warehouse=w2,
        transfer_date=date(2026, 5, 22),
        created_by=user,
    )
    with pytest.raises(ValidationError) as exc:
        delete_warehouse(w1.id)
    assert "переміщення" in str(exc.value).lower() or "transfer" in str(exc.value).lower()
    assert Warehouse.objects.filter(id=w1.id).exists()

    # destination guard теж тригериться
    with pytest.raises(ValidationError) as exc2:
        delete_warehouse(w2.id)
    assert "переміщення" in str(exc2.value).lower() or "transfer" in str(exc2.value).lower()
    assert Warehouse.objects.filter(id=w2.id).exists()


@pytest.mark.django_db
def test_delete_warehouse_blocked_by_goods_receipt() -> None:
    """GoodsReceipt.destination_warehouse — nullable PROTECT FK. Існування
    документа блокує hard-delete warehouse."""
    project = ProjectFactory()
    w = WarehouseFactory()
    user = UserFactory()
    GoodsReceipt.objects.create(
        number="GR-DEL-001",
        receipt_date=date(2026, 5, 22),
        project=project,
        storekeeper=user,
        created_by=user,
        destination_warehouse=w,
    )
    with pytest.raises(ValidationError) as exc:
        delete_warehouse(w.id)
    assert "goodsreceipt" in str(exc.value).lower() or "прийом" in str(exc.value).lower()
    assert Warehouse.objects.filter(id=w.id).exists()


@pytest.mark.django_db
def test_delete_warehouse_blocked_by_material_issue_note() -> None:
    """MaterialIssueNote.source_warehouse — nullable PROTECT FK. Існування
    документа блокує hard-delete warehouse."""
    project = ProjectFactory()
    w = WarehouseFactory()
    user = UserFactory()
    MaterialIssueNote.objects.create(
        number="MIN-DEL-001",
        project=project,
        issue_date=date(2026, 5, 22),
        storekeeper=user,
        recipient=user,
        created_by=user,
        source_warehouse=w,
    )
    with pytest.raises(ValidationError) as exc:
        delete_warehouse(w.id)
    assert "materialissuenote" in str(exc.value).lower() or "видач" in str(exc.value).lower()
    assert Warehouse.objects.filter(id=w.id).exists()


@pytest.mark.django_db
def test_delete_warehouse_blocked_by_stock_receipt() -> None:
    """StockReceipt.destination_warehouse — nullable PROTECT FK. Існування
    документа блокує hard-delete warehouse."""
    project = ProjectFactory()
    w = WarehouseFactory()
    StockReceiptFactory(project=project, destination_warehouse=w)
    with pytest.raises(ValidationError) as exc:
        delete_warehouse(w.id)
    assert "stockreceipt" in str(exc.value).lower() or "прихід" in str(exc.value).lower()
    assert Warehouse.objects.filter(id=w.id).exists()
