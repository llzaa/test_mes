"""Tests for extract_min_movements (MaterialIssueNote → negative events)."""

from datetime import date

import pytest

from apps.inventory.models import MaterialStockLot, StockReceipt, StockReceiptLine
from apps.inventory.services.receipts import post_receipt
from apps.reports.services.movements_source import extract_min_movements
from apps.workorders.services.material_issue import (
    MaterialIssueLineInput,
    create_draft,
    post,
)


@pytest.fixture
def msl_for_min(project_a, material_sheet, warehouse_main, admin_user):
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
    )
    post_receipt(sr, admin_user)
    return MaterialStockLot.objects.get(material=material_sheet, warehouse=warehouse_main)


@pytest.mark.django_db
def test_posted_min_produces_negative_event(msl_for_min, project_a, warehouse_main, admin_user):
    min_note = create_draft(
        wo=None,
        project=project_a,
        issue_date=date(2026, 3, 10),
        storekeeper=admin_user,
        recipient=admin_user,
        source_warehouse=warehouse_main,
        lines=[
            MaterialIssueLineInput(
                qty_issued=4,
                material_stock_lot_id=msl_for_min.id,
            )
        ],
    )
    post(note=min_note, user=admin_user)

    events = extract_min_movements(
        period_from=date(2026, 1, 1),
        period_to=date(2026, 12, 31),
    )
    assert len(events) == 1
    ev = events[0]
    assert ev.warehouse_id == warehouse_main.id
    assert ev.qty_delta == -4
    assert ev.item_kind == "material_raw"
    assert ev.document_type == "MaterialIssueNote"


@pytest.mark.django_db
def test_draft_min_skipped(msl_for_min, project_a, warehouse_main, admin_user):
    """DRAFT MIN should not appear in extract_min_movements."""
    create_draft(
        wo=None,
        project=project_a,
        issue_date=date(2026, 3, 10),
        storekeeper=admin_user,
        recipient=admin_user,
        source_warehouse=warehouse_main,
        lines=[
            MaterialIssueLineInput(
                qty_issued=2,
                material_stock_lot_id=msl_for_min.id,
            )
        ],
    )
    # NOT posted

    events = extract_min_movements(
        period_from=date(2026, 1, 1),
        period_to=date(2026, 12, 31),
    )
    assert events == []
