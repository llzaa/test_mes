"""End-to-end tests for generate_stock_movements_report."""

from datetime import date

import pytest

from apps.inventory.models import StockReceipt, StockReceiptLine
from apps.inventory.services.receipts import post_receipt
from apps.reports.schemas import StockMovementsFilter
from apps.reports.services.stock_movements import generate_stock_movements_report


@pytest.mark.django_db
def test_end_to_end_report_by_warehouse(project_a, material_sheet, warehouse_main, admin_user):
    sr = StockReceipt.objects.create(
        project=project_a,
        destination_warehouse=warehouse_main,
        title="Seed",
        created_by=admin_user,
    )
    StockReceiptLine.objects.create(
        receipt=sr,
        material=material_sheet,
        quantity=5,
        length_mm=6000,
    )
    post_receipt(sr, admin_user)

    out = generate_stock_movements_report(
        StockMovementsFilter(
            period_from=date(2026, 1, 1),
            period_to=date(2026, 12, 31),
            preset="by_warehouse",
        )
    )
    assert out.preset == "by_warehouse"
    assert len(out.rows) >= 1

    wh_row = next(r for r in out.rows if r.group_type == "warehouse")
    assert wh_row.label == warehouse_main.name
    assert wh_row.receipt_qty == 5

    material_row = next(r for r in out.rows if r.group_type == "material")
    assert material_sheet.name in material_row.label


@pytest.mark.django_db
def test_end_to_end_empty_period_returns_zero_rows(admin_user):
    out = generate_stock_movements_report(
        StockMovementsFilter(
            period_from=date(2026, 1, 1),
            period_to=date(2026, 12, 31),
        )
    )
    assert out.rows == []
    assert out.generated_at is not None
