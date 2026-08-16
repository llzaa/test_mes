from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.inventory.models import MaterialStockLot, StockReceiptLine
from apps.workorders.services.cutter import optimize


@pytest.mark.django_db
def test_ffd_single_lot_single_part(wo_draft_cutter_ready, admin_user):
    """Part 1000mm x 3, lot piece 6000mm, kerf=3, threshold=200 -> 3 placements, 1 CPL,
    source_length=6000, segments=3*1000=3000, kerfs=3*3=9, tail=2991 -> remnant (>= 200)."""
    result = optimize(wo_draft_cutter_ready, admin_user)

    wo = wo_draft_cutter_ready
    wo.refresh_from_db()
    # Phase 11.5: lot-sourced -> 1 IssueLine per lot, aggregated quantity.
    assert wo.issue_lines.count() == 1
    il = wo.issue_lines.first()
    assert il.material_stock_lot_id is not None
    assert il.material_stock_item_id is None
    assert il.quantity == 1  # 1 piece consumed from a quantity=1 lot
    assert wo.output_lines.count() == 1
    assert wo.cut_plan_lines.count() == 1
    cpl = wo.cut_plan_lines.first()
    # Lot-sourced CPL: source_material_stock_lot set, source_material_stock_item NULL.
    assert cpl.source_material_stock_lot_id is not None
    assert cpl.source_material_stock_item_id is None
    assert cpl.source_length_mm == 6000
    assert cpl.placements.count() == 3
    assert cpl.remnant_length_mm == 2991  # 6000 - 3*1000 - 3*3
    assert cpl.scrap_length_mm is None
    assert result["work_order_id"] == wo.id
    assert result["created"]["issue_lines"] == 1
    assert result["created"]["cut_plan_lines"] == 1
    assert result["created"]["placements"] == 3


@pytest.mark.django_db
def test_ffd_packs_longest_first(
    wo_draft_cutter_ready, admin_user, part_with_length, operation_cut, project
):
    """Part [1000, 500, 500] — longest cut first in placement order."""
    from apps.bom.models import Part
    from apps.workorders.models import WorkOrderTaskLine

    p500 = Part.objects.create(
        project=project,
        material=part_with_length.material,
        code="P-500",
        name="Короткий",
        length_mm=500,
    )
    wo = wo_draft_cutter_ready
    wo.task_lines.update(quantity=1)  # reduce 1000mm to 1
    WorkOrderTaskLine.objects.create(
        work_order=wo,
        part=p500,
        operation=operation_cut,
        quantity=2,
        norm_hours_per_unit="1.00",
    )
    optimize(wo, admin_user)
    cpl = wo.cut_plan_lines.first()
    placements = list(cpl.placements.order_by("sort_order"))
    assert placements[0].part_length_mm == 1000  # longest first
    assert placements[1].part_length_mm == 500


@pytest.mark.django_db
def test_ffd_multiple_lots_same_material(
    wo_draft_cutter_ready,
    admin_user,
    material,
    posted_receipt,
    default_warehouse,
):
    """Extra 6000mm lot (separate from fixture's lot) so 2 lots present.
    Should fill first lot before second; result: 2 CPLs, 2 IssueLines (one per lot)."""
    line = StockReceiptLine.objects.create(receipt=posted_receipt, material=material, quantity=1)
    MaterialStockLot.objects.create(
        project=wo_draft_cutter_ready.project,
        material=material,
        warehouse=default_warehouse,
        quantity=1,
        length_mm=6000,
        origin=MaterialStockLot.Origin.RECEIPT,
        receipt_line=line,
    )
    wo_draft_cutter_ready.task_lines.update(quantity=10)  # 10 * 1000mm
    optimize(wo_draft_cutter_ready, admin_user)
    # 6000 - n*1003 — first lot fits 5 parts, second fits 5 parts.
    assert wo_draft_cutter_ready.cut_plan_lines.count() == 2
    assert wo_draft_cutter_ready.issue_lines.count() == 2


@pytest.mark.django_db
def test_ffd_remnants_first_then_shortest(
    wo_draft_cutter_ready,
    admin_user,
    material,
    posted_receipt,
    wo_draft_cutter,
    default_warehouse,
):
    """Source sort order: remnant MSI 1200mm first, then raw lot 3000mm, last raw lot 6000mm (from fixture)."""
    from apps.inventory.models import MaterialStockItem

    # Remnant MSI (post-Phase 11.5: origin=work_order requires source_work_order).
    MaterialStockItem.objects.create(
        project=wo_draft_cutter_ready.project,
        material=material,
        warehouse=default_warehouse,
        origin=MaterialStockItem.Origin.WORK_ORDER,
        source_work_order=wo_draft_cutter,
        length_mm=1200,
        status=MaterialStockItem.Status.AVAILABLE,
    )
    # Extra raw lot of length 3000.
    line = StockReceiptLine.objects.create(receipt=posted_receipt, material=material, quantity=1)
    MaterialStockLot.objects.create(
        project=wo_draft_cutter_ready.project,
        material=material,
        warehouse=default_warehouse,
        quantity=1,
        length_mm=3000,
        origin=MaterialStockLot.Origin.RECEIPT,
        receipt_line=line,
    )
    # 3 x 1000mm parts (fixture default).
    # Sort order: remnant 1200 first (1 part fits, tail 197 < threshold -> scrap),
    # then raw 3000 (next 1000 fits, tail 1997 -> remnant),
    # 6000 remains unused.
    # FFD packs greedily; assert that the remnant MSI is consumed.
    optimize(wo_draft_cutter_ready, admin_user)
    used_msi_ids = [
        il.material_stock_item_id
        for il in wo_draft_cutter_ready.issue_lines.all()
        if il.material_stock_item_id is not None
    ]
    assert used_msi_ids, "Remnant MSI should be consumed before raw lots"


@pytest.mark.django_db
def test_ffd_tie_break_by_id(
    wo_draft_cutter_ready,
    admin_user,
    material,
    posted_receipt,
    default_warehouse,
):
    """Two raw lots identical (length=6000, quantity=1) → lower id used first.

    Sort within tier: (length_mm ASC, id ASC). With identical length the lot.id
    decides; existing fixture lot has lower id, so the new lot should remain unused
    when only 3 parts are needed (single lot suffices).
    """
    line = StockReceiptLine.objects.create(receipt=posted_receipt, material=material, quantity=1)
    new_lot = MaterialStockLot.objects.create(
        project=wo_draft_cutter_ready.project,
        material=material,
        warehouse=default_warehouse,
        quantity=1,
        length_mm=6000,
        origin=MaterialStockLot.Origin.RECEIPT,
        receipt_line=line,
    )
    optimize(wo_draft_cutter_ready, admin_user)
    used_lot_ids = sorted(
        wo_draft_cutter_ready.issue_lines.values_list("material_stock_lot_id", flat=True)
    )
    # Exactly one lot used (fixture's), lower id; new_lot untouched.
    assert new_lot.id not in used_lot_ids
    assert used_lot_ids[0] < new_lot.id


@pytest.mark.django_db
def test_material_grouping_isolation(wo_draft_cutter_multi_material, admin_user):
    """WO with 2 materials → each material planned independently, no cross-material FK violations."""
    optimize(wo_draft_cutter_multi_material, admin_user)
    wo_draft_cutter_multi_material.refresh_from_db()
    assert wo_draft_cutter_multi_material.cut_plan_lines.count() == 2  # one per material
    # Each placement's part material matches CPL source lot material.
    for cpl in wo_draft_cutter_multi_material.cut_plan_lines.all():
        if cpl.source_material_stock_lot_id is not None:
            cpl_material_id = cpl.source_material_stock_lot.material_id
        else:
            cpl_material_id = cpl.source_material_stock_item.material_id
        for p in cpl.placements.all():
            assert p.part.material_id == cpl_material_id


@pytest.mark.django_db
def test_material_grouping_deterministic_order(wo_draft_cutter_multi_material, admin_user):
    """CPLs created in material_id ASC order (sort_order 0 = smallest material_id)."""
    optimize(wo_draft_cutter_multi_material, admin_user)
    cpls = list(wo_draft_cutter_multi_material.cut_plan_lines.order_by("sort_order"))
    mat_ids = []
    for c in cpls:
        if c.source_material_stock_lot_id is not None:
            mat_ids.append(c.source_material_stock_lot.material_id)
        else:
            mat_ids.append(c.source_material_stock_item.material_id)
    assert mat_ids == sorted(mat_ids)


@pytest.mark.django_db
def test_filter_soft_deleted_lot(wo_draft_cutter_ready, admin_user):
    """Soft-deleted lot must be excluded from candidate sources."""
    from django.utils import timezone

    lot = wo_draft_cutter_ready.project.material_stock_lots.first()
    lot.is_deleted = True
    lot.deleted_at = timezone.now()
    lot.save(update_fields=["is_deleted", "deleted_at"])
    with pytest.raises(ValidationError) as exc:
        optimize(wo_draft_cutter_ready, admin_user)
    assert "deficits" in exc.value.message_dict


@pytest.mark.django_db
def test_filter_consumed_remnant_msi(
    wo_draft_cutter_ready,
    admin_user,
    material,
    wo_draft_cutter,
    default_warehouse,
):
    """Remnant MSI with status=CONSUMED must be excluded.

    Setup: delete fixture lot so only the (consumed) remnant exists → deficit.
    """
    from apps.inventory.models import MaterialStockItem

    wo_draft_cutter_ready.project.material_stock_lots.all().delete()
    MaterialStockItem.objects.create(
        project=wo_draft_cutter_ready.project,
        material=material,
        warehouse=default_warehouse,
        origin=MaterialStockItem.Origin.WORK_ORDER,
        source_work_order=wo_draft_cutter,
        length_mm=2500,
        status=MaterialStockItem.Status.CONSUMED,
    )
    with pytest.raises(ValidationError) as exc:
        optimize(wo_draft_cutter_ready, admin_user)
    assert "deficits" in exc.value.message_dict


@pytest.mark.django_db
def test_filter_remnant_of_other_project(
    wo_draft_cutter_ready,
    other_project_msi,
    admin_user,
):
    """Lot in another project must be invisible to optimize."""
    # other_project_msi (now a MaterialStockLot) belongs to other_project.
    optimize(wo_draft_cutter_ready, admin_user)
    used_lot_ids = set(
        wo_draft_cutter_ready.issue_lines.values_list("material_stock_lot_id", flat=True)
    )
    assert other_project_msi.id not in used_lot_ids


@pytest.mark.django_db
def test_empty_task_lines_fails(wo_draft_cutter, admin_user):
    with pytest.raises(ValidationError) as exc:
        optimize(wo_draft_cutter, admin_user)
    assert "task_lines" in exc.value.message_dict


@pytest.mark.django_db
def test_single_part_longer_than_any_lot_without_join(
    wo_draft_cutter_ready,
    admin_user,
):
    tl = wo_draft_cutter_ready.task_lines.first()
    tl.part.length_mm = 7000  # > 6000 lot piece available
    tl.part.save(update_fields=["length_mm"])
    with pytest.raises(ValidationError) as exc:
        optimize(wo_draft_cutter_ready, admin_user)
    assert "deficits" in exc.value.message_dict


@pytest.mark.django_db
def test_single_part_longer_than_any_lot_with_join(
    wo_draft_cutter_ready,
    admin_user,
    material,
    posted_receipt,
    default_warehouse,
):
    """Part 7000mm, single 6000mm + extra 4000mm lots, allow_join → 2 join pieces."""
    line = StockReceiptLine.objects.create(receipt=posted_receipt, material=material, quantity=1)
    MaterialStockLot.objects.create(
        project=wo_draft_cutter_ready.project,
        material=material,
        warehouse=default_warehouse,
        quantity=1,
        length_mm=4000,
        origin=MaterialStockLot.Origin.RECEIPT,
        receipt_line=line,
    )
    wo_draft_cutter_ready.allow_join_from_two = True
    wo_draft_cutter_ready.save(update_fields=["allow_join_from_two"])
    tl = wo_draft_cutter_ready.task_lines.first()
    tl.part.length_mm = 7000
    tl.part.save(update_fields=["length_mm"])
    tl.quantity = 1
    tl.save(update_fields=["quantity"])
    optimize(wo_draft_cutter_ready, admin_user)
    placements = [p for c in wo_draft_cutter_ready.cut_plan_lines.all() for p in c.placements.all()]
    assert sum(1 for p in placements if p.is_join_segment) == 2  # exactly 2 join pieces


@pytest.mark.django_db
def test_zero_kerf_special_case(wo_draft_cutter_ready, admin_user):
    wo_draft_cutter_ready.kerf_mm = Decimal("0.00")
    wo_draft_cutter_ready.save(update_fields=["kerf_mm"])
    optimize(wo_draft_cutter_ready, admin_user)
    # 6 x 1000mm fits exactly (6*1000 = 6000)
    # Task quantity was 3 in fixture; so only 3 used
    cpl = wo_draft_cutter_ready.cut_plan_lines.first()
    assert cpl.placements.count() == 3
