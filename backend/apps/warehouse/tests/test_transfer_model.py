"""Tests for the ``Transfer`` + ``TransferLine`` models (Task 9 — warehouse-model plan)."""

from __future__ import annotations

from datetime import date

import pytest
from django.core.exceptions import ValidationError

from apps.bom.tests.factories import ProjectFactory
from apps.core.tests.factories import UserFactory
from apps.inventory.tests.factories import (
    MaterialStockItemFactory,
    MaterialStockLotFactory,
)
from apps.warehouse.factories import TransferFactory, WarehouseFactory
from apps.warehouse.models import Transfer, TransferLine


@pytest.mark.django_db
def test_transfer_create_minimal() -> None:
    u = UserFactory()
    w1 = WarehouseFactory()
    w2 = WarehouseFactory()
    t = Transfer.objects.create(
        number="T-W-001",
        source_warehouse=w1,
        destination_warehouse=w2,
        transfer_date=date(2026, 5, 22),
        created_by=u,
    )
    assert t.status == Transfer.Status.DRAFT
    assert t.posted_at is None
    assert t.notes == ""


@pytest.mark.django_db
def test_transfer_same_warehouse_allowed_when_no_lines_yet() -> None:
    """ADR-0006: same src==dest у DRAFT без рядків — дозволено (post-time guard)."""
    u = UserFactory()
    w = WarehouseFactory()
    t = Transfer(
        number="T-1",
        source_warehouse=w,
        destination_warehouse=w,
        transfer_date=date(2026, 5, 22),
        created_by=u,
    )
    t.full_clean()  # no pk / no lines → no raise
    t.save()
    t.full_clean()  # saved but no lines → still no raise


@pytest.mark.django_db
def test_transfer_same_warehouse_noop_rejected_when_no_project_change() -> None:
    """ADR-0006: same src==dest + жоден рядок не змінює проєкт → no-op → invalid."""
    p = ProjectFactory()
    w = WarehouseFactory()
    t = TransferFactory(source_warehouse=w, destination_warehouse=w, target_project=p)
    msl = MaterialStockLotFactory(warehouse=w, project=p)
    TransferLine.objects.create(transfer=t, material_stock_lot=msl, quantity=1)
    with pytest.raises(ValidationError):
        t.full_clean()


@pytest.mark.django_db
def test_transfer_same_warehouse_allowed_when_project_changes() -> None:
    """ADR-0006: same src==dest дозволено, якщо рядок змінює проєкт (re-stamp)."""
    p1 = ProjectFactory()
    p2 = ProjectFactory()
    w = WarehouseFactory()
    t = TransferFactory(source_warehouse=w, destination_warehouse=w, target_project=p2)
    msl = MaterialStockLotFactory(warehouse=w, project=p1)
    TransferLine.objects.create(transfer=t, material_stock_lot=msl, quantity=1)
    t.full_clean()  # project p1 → p2 differs → no-op guard passes


@pytest.mark.django_db
def test_transfer_line_exactly_one_target() -> None:
    w1 = WarehouseFactory()
    w2 = WarehouseFactory()
    t = TransferFactory(source_warehouse=w1, destination_warehouse=w2)
    msl = MaterialStockLotFactory(warehouse=w1)
    msi = MaterialStockItemFactory(warehouse=w1)
    # both set — invalid
    with pytest.raises(ValidationError):
        TransferLine(
            transfer=t,
            material_stock_lot=msl,
            material_stock_item=msi,
            quantity=1,
        ).full_clean()
    # neither set — invalid
    with pytest.raises(ValidationError):
        TransferLine(transfer=t, quantity=1).full_clean()


@pytest.mark.django_db
def test_transfer_line_quantity_positive() -> None:
    w1 = WarehouseFactory()
    w2 = WarehouseFactory()
    t = TransferFactory(source_warehouse=w1, destination_warehouse=w2)
    msl = MaterialStockLotFactory(warehouse=w1)
    with pytest.raises(ValidationError):
        TransferLine(
            transfer=t,
            material_stock_lot=msl,
            quantity=0,
        ).full_clean()


@pytest.mark.django_db
def test_transfer_line_msi_quantity_must_be_1() -> None:
    """Для MSI-рядка quantity!=1 → ValidationError."""
    w1 = WarehouseFactory()
    w2 = WarehouseFactory()
    t = TransferFactory(source_warehouse=w1, destination_warehouse=w2)
    msi = MaterialStockItemFactory(warehouse=w1)
    with pytest.raises(ValidationError) as exc:
        TransferLine(
            transfer=t,
            material_stock_item=msi,
            quantity=3,
        ).full_clean()
    assert "quantity" in exc.value.message_dict
    # quantity=1 — ок
    TransferLine(
        transfer=t,
        material_stock_item=msi,
        quantity=1,
    ).full_clean()
