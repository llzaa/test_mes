"""Tests for extract_goodsreceipt_movements."""

from datetime import date

import pytest

from apps.reports.services.movements_source import extract_goodsreceipt_movements
from apps.warehouse.models import GoodsReceipt, GoodsReceiptLine
from apps.warehouse.services.goods_receipt import post


@pytest.mark.django_db
def test_posted_gr_material_remnant_produces_remnant_event(
    project_a, material_sheet, warehouse_main, admin_user
):
    gr = GoodsReceipt.objects.create(
        number="GR-TEST-001",
        receipt_date=date(2026, 3, 15),
        project=project_a,
        storekeeper=admin_user,
        destination_warehouse=warehouse_main,
        created_by=admin_user,
    )
    GoodsReceiptLine.objects.create(
        receipt=gr,
        material=material_sheet,
        qty=2,
        length_mm=1500,
        is_remnant=True,
    )
    post(receipt=gr, user=admin_user)

    events = extract_goodsreceipt_movements(
        period_from=date(2026, 1, 1),
        period_to=date(2026, 12, 31),
    )
    assert len(events) == 1
    ev = events[0]
    assert ev.item_kind == "material_remnant"
    assert ev.qty_delta == 2
    assert ev.warehouse_id == warehouse_main.id


@pytest.mark.django_db
def test_posted_gr_material_whole_produces_raw_event(
    project_a, material_sheet, warehouse_main, admin_user
):
    gr = GoodsReceipt.objects.create(
        number="GR-TEST-002",
        receipt_date=date(2026, 3, 15),
        project=project_a,
        storekeeper=admin_user,
        destination_warehouse=warehouse_main,
        created_by=admin_user,
    )
    GoodsReceiptLine.objects.create(
        receipt=gr,
        material=material_sheet,
        qty=3,
        length_mm=6000,
        is_remnant=False,
    )
    post(receipt=gr, user=admin_user)

    events = extract_goodsreceipt_movements(
        period_from=date(2026, 1, 1),
        period_to=date(2026, 12, 31),
    )
    assert len(events) == 1
    assert events[0].item_kind == "material_raw"
    assert events[0].qty_delta == 3


@pytest.mark.django_db
def test_draft_gr_skipped(project_a, material_sheet, warehouse_main, admin_user):
    gr = GoodsReceipt.objects.create(
        number="GR-TEST-003",
        receipt_date=date(2026, 3, 15),
        project=project_a,
        storekeeper=admin_user,
        destination_warehouse=warehouse_main,
        created_by=admin_user,
    )
    GoodsReceiptLine.objects.create(
        receipt=gr,
        material=material_sheet,
        qty=2,
        length_mm=1500,
        is_remnant=True,
    )
    # NOT posted

    events = extract_goodsreceipt_movements(
        period_from=date(2026, 1, 1),
        period_to=date(2026, 12, 31),
    )
    assert events == []


@pytest.mark.django_db
def test_gr_assembly_receive_only_emits_only_positive_assembly_movement(
    project_a, material_sheet, warehouse_main, admin_user
):
    """ADR-0007: GR(assembly) — receive-only. Дає ЛИШЕ позитивний рух вузла;
    жодного негативного руху складових (вибуття деталей живе на MIN, не GR).
    Після unpost рух вузла зникає."""
    from apps.bom.models import Assembly, AssemblyComponent, Part
    from apps.inventory.models import StockItem
    from apps.warehouse.services.goods_receipt import unpost

    asm = Assembly.objects.create(project=project_a, code="A-R6", name="Asm R6")
    prt = Part.objects.create(
        project=project_a, material=material_sheet, code="P-R6", name="Part R6"
    )
    AssemblyComponent.objects.create(
        project=project_a, parent_assembly=asm, component_part=prt, quantity=2
    )
    for _ in range(2):
        StockItem.objects.create(
            project=project_a,
            item_kind=StockItem.ItemKind.PART,
            part=prt,
            warehouse=warehouse_main,
            origin=StockItem.Origin.ADJUSTMENT,
            status=StockItem.Status.AVAILABLE,
            notes="seed",
        )

    gr = GoodsReceipt.objects.create(
        number="GR-R6-001",
        receipt_date=date(2026, 3, 15),
        project=project_a,
        storekeeper=admin_user,
        destination_warehouse=warehouse_main,
        created_by=admin_user,
    )
    GoodsReceiptLine.objects.create(receipt=gr, assembly=asm, qty=1)
    gr = post(receipt=gr, user=admin_user)

    events = extract_goodsreceipt_movements(
        period_from=date(2026, 1, 1), period_to=date(2026, 12, 31)
    )
    by_kind = {(e.item_kind, e.item_id): e.qty_delta for e in events}
    assert by_kind[("assembly", asm.id)] == 1  # вузол прибув
    # Жодного негативного руху деталі — прихідний нічого не списує (ADR-0007).
    assert all(not (e.item_kind == "part" and e.item_id == prt.id) for e in events)

    # Після unpost — рух вузла зникає.
    unpost(receipt=gr, user=admin_user)
    events_after = extract_goodsreceipt_movements(
        period_from=date(2026, 1, 1), period_to=date(2026, 12, 31)
    )
    assert all(not (e.item_kind == "assembly" and e.item_id == asm.id) for e in events_after)
