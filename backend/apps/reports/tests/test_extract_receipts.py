from datetime import date
from decimal import Decimal

import pytest
from freezegun import freeze_time

from apps.inventory.models import StockReceipt, StockReceiptLine
from apps.inventory.services.receipts import post_receipt
from apps.reports.services.movements_source import extract_stockreceipt_movements


@pytest.mark.django_db
def test_posted_stock_receipt_produces_one_positive_event(
    project_a, material_sheet, warehouse_main, admin_user, default_warehouse
):
    sr = StockReceipt.objects.create(
        project=project_a,
        destination_warehouse=warehouse_main,
        title="Test SR",
        created_by=admin_user,
    )
    StockReceiptLine.objects.create(
        receipt=sr,
        material=material_sheet,
        quantity=5,
        length_mm=6000,
        weight_kg=Decimal("70.650"),
    )
    post_receipt(sr, admin_user)
    sr.refresh_from_db()

    events = extract_stockreceipt_movements(
        period_from=date(2026, 1, 1),
        period_to=date(2026, 12, 31),
    )
    assert len(events) == 1
    ev = events[0]
    assert ev.warehouse_id == warehouse_main.id
    assert ev.project_id == project_a.id
    assert ev.item_kind == "material_raw"
    assert ev.item_id == material_sheet.id
    assert ev.qty_delta == 5
    assert ev.document_type == "StockReceipt"
    assert ev.document_id == sr.id


@pytest.mark.django_db
def test_draft_stock_receipt_is_skipped(
    project_a, material_sheet, warehouse_main, admin_user, default_warehouse
):
    sr = StockReceipt.objects.create(
        project=project_a,
        destination_warehouse=warehouse_main,
        title="Test SR",
        created_by=admin_user,
    )
    StockReceiptLine.objects.create(
        receipt=sr,
        material=material_sheet,
        quantity=5,
        length_mm=6000,
    )
    # NOT posted

    events = extract_stockreceipt_movements(
        period_from=date(2026, 1, 1),
        period_to=date(2026, 12, 31),
    )
    assert events == []


@pytest.mark.django_db
@freeze_time("2025-12-01")
def test_posted_outside_period_skipped(
    project_a, material_sheet, warehouse_main, admin_user, default_warehouse
):
    sr = StockReceipt.objects.create(
        project=project_a,
        destination_warehouse=warehouse_main,
        title="Test SR",
        created_by=admin_user,
    )
    StockReceiptLine.objects.create(
        receipt=sr,
        material=material_sheet,
        quantity=5,
        length_mm=6000,
    )
    post_receipt(sr, admin_user)

    events = extract_stockreceipt_movements(
        period_from=date(2026, 1, 1),
        period_to=date(2026, 12, 31),
    )
    assert events == []
