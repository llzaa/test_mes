"""Tests for extract_transfer_movements."""

from datetime import date
from decimal import Decimal

import pytest

from apps.inventory.models import MaterialStockLot, StockReceipt, StockReceiptLine
from apps.inventory.services.receipts import post_receipt
from apps.reports.services.movements_source import extract_transfer_movements
from apps.warehouse.services.transfer import (
    TransferLineInput,
    create_draft,
    post_transfer,
)


@pytest.fixture
def existing_msl(project_a, material_sheet, warehouse_main, admin_user):
    """Seed an MSL by posting a StockReceipt."""
    sr = StockReceipt.objects.create(
        project=project_a,
        destination_warehouse=warehouse_main,
        title="Seed",
        created_by=admin_user,
    )
    StockReceiptLine.objects.create(
        receipt=sr,
        material=material_sheet,
        quantity=10,
        length_mm=6000,
        weight_kg=Decimal("70.650"),
    )
    post_receipt(sr, admin_user)
    return MaterialStockLot.objects.get(material=material_sheet, warehouse=warehouse_main)


@pytest.mark.django_db
def test_posted_transfer_yields_two_events(existing_msl, warehouse_global, admin_user):
    transfer = create_draft(
        source_warehouse=existing_msl.warehouse,
        destination_warehouse=warehouse_global,
        transfer_date=date(2026, 3, 1),
        created_by=admin_user,
        lines=[
            TransferLineInput(
                material_stock_lot_id=existing_msl.id,
                quantity=3,
            )
        ],
    )
    post_transfer(transfer.id, posted_by_id=admin_user.id)

    events = extract_transfer_movements(
        period_from=date(2026, 1, 1),
        period_to=date(2026, 12, 31),
    )
    assert len(events) == 2
    out_event = next(e for e in events if e.qty_delta < 0)
    in_event = next(e for e in events if e.qty_delta > 0)
    assert out_event.warehouse_id == existing_msl.warehouse_id
    assert out_event.qty_delta == -3
    assert in_event.warehouse_id == warehouse_global.id
    assert in_event.qty_delta == 3
    assert out_event.item_kind == "material_raw"
    assert in_event.item_kind == "material_raw"
    assert out_event.document_type == "Transfer"


@pytest.mark.django_db
def test_draft_transfer_skipped(existing_msl, warehouse_global, admin_user):
    create_draft(
        source_warehouse=existing_msl.warehouse,
        destination_warehouse=warehouse_global,
        transfer_date=date(2026, 3, 1),
        created_by=admin_user,
        lines=[
            TransferLineInput(
                material_stock_lot_id=existing_msl.id,
                quantity=3,
            )
        ],
    )
    # NOT posted

    events = extract_transfer_movements(
        period_from=date(2026, 1, 1),
        period_to=date(2026, 12, 31),
    )
    assert events == []
