"""Tests for group_ids filter across all movement sources."""

from datetime import date

import pytest

from apps.bom.models import NomenclatureGroup
from apps.catalog.models import Material
from apps.inventory.models import StockReceipt, StockReceiptLine
from apps.inventory.services.receipts import post_receipt
from apps.reports.services.stock_movements import query_movements


@pytest.fixture
def group_sheet(db):
    return NomenclatureGroup.objects.create(code="GRP-SHEET", name="Лист")


@pytest.fixture
def group_rebar(db):
    return NomenclatureGroup.objects.create(code="GRP-REBAR", name="Арматура")


@pytest.fixture
def material_sheet_grouped(db, uom_sqm, group_sheet):
    return Material.objects.create(
        code="MAT-SHEET",
        name="Лист 10мм",
        default_unit=uom_sqm,
        group=group_sheet,
    )


@pytest.fixture
def material_rebar_grouped(db, uom_t, group_rebar):
    return Material.objects.create(
        code="MAT-REBAR",
        name="Арматура 12мм",
        default_unit=uom_t,
        group=group_rebar,
    )


@pytest.mark.django_db
def test_group_filter_includes_only_matching_group(
    project_a,
    warehouse_main,
    admin_user,
    material_sheet_grouped,
    material_rebar_grouped,
    group_sheet,
):
    sr = StockReceipt.objects.create(
        project=project_a,
        destination_warehouse=warehouse_main,
        title="Mixed",
        created_by=admin_user,
    )
    StockReceiptLine.objects.create(
        receipt=sr,
        material=material_sheet_grouped,
        quantity=2,
        length_mm=6000,
    )
    StockReceiptLine.objects.create(
        receipt=sr,
        material=material_rebar_grouped,
        quantity=5,
        length_mm=6000,
    )
    post_receipt(sr, admin_user)

    events = query_movements(
        period_from=date(2026, 1, 1),
        period_to=date(2026, 12, 31),
        group_ids=[group_sheet.id],
    )
    assert len(events) == 1
    assert events[0].item_id == material_sheet_grouped.id


@pytest.mark.django_db
def test_no_group_filter_returns_all(
    project_a,
    warehouse_main,
    admin_user,
    material_sheet_grouped,
    material_rebar_grouped,
):
    sr = StockReceipt.objects.create(
        project=project_a,
        destination_warehouse=warehouse_main,
        title="Mixed",
        created_by=admin_user,
    )
    StockReceiptLine.objects.create(
        receipt=sr,
        material=material_sheet_grouped,
        quantity=2,
        length_mm=6000,
    )
    StockReceiptLine.objects.create(
        receipt=sr,
        material=material_rebar_grouped,
        quantity=5,
        length_mm=6000,
    )
    post_receipt(sr, admin_user)

    events = query_movements(
        period_from=date(2026, 1, 1),
        period_to=date(2026, 12, 31),
    )
    assert len(events) == 2
