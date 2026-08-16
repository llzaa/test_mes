import pytest
from django.core.exceptions import ValidationError

from apps.bom.models import Part
from apps.inventory.models import MaterialStockLot, StockReceiptLine
from apps.workorders.models import WorkOrderTaskLine
from apps.workorders.services.cutter import optimize


@pytest.mark.django_db
def test_multi_placement_mixed_tasks_on_single_lot(
    wo_draft_cutter_ready,
    admin_user,
    operation_cut,
    part_with_length,
):
    """Two different parts (same material) both fit on 1 lot piece → CPL.task_line=NULL, .output_line=NULL."""
    p2 = Part.objects.create(
        project=wo_draft_cutter_ready.project,
        material=part_with_length.material,
        code="P-1500",
        name="1500мм part",
        length_mm=1500,
    )
    WorkOrderTaskLine.objects.create(
        work_order=wo_draft_cutter_ready,
        part=p2,
        operation=operation_cut,
        quantity=1,
        norm_hours_per_unit="1.00",
    )
    wo_draft_cutter_ready.task_lines.filter(part=part_with_length).update(quantity=1)
    optimize(wo_draft_cutter_ready, admin_user)
    cpl = wo_draft_cutter_ready.cut_plan_lines.first()
    assert cpl.task_line_id is None
    assert cpl.output_line_id is None
    assert cpl.placements.count() == 2


@pytest.mark.django_db
def test_multi_placement_same_task_on_single_lot(wo_draft_cutter_ready, admin_user):
    """One TaskLine x 3 on 1 lot piece -> CPL.task_line = the task, .output_line = the output."""
    optimize(wo_draft_cutter_ready, admin_user)
    cpl = wo_draft_cutter_ready.cut_plan_lines.first()
    assert cpl.task_line_id is not None
    assert cpl.output_line_id is not None
    assert cpl.placements.count() == 3


@pytest.mark.django_db
def test_kerf_accumulation_within_cpl(wo_draft_cutter_ready, admin_user):
    """3 cuts on single lot piece -> 3 x kerf_mm subtracted from source."""
    optimize(wo_draft_cutter_ready, admin_user)
    cpl = wo_draft_cutter_ready.cut_plan_lines.first()
    kerf = int(cpl.kerf_mm)
    segments_sum = sum(p.part_length_mm for p in cpl.placements.all())
    remnant = cpl.remnant_length_mm or 0
    scrap = cpl.scrap_length_mm or 0
    # source_length = segments + kerf * n + remnant/scrap
    assert cpl.source_length_mm == segments_sum + kerf * cpl.placements.count() + remnant + scrap


@pytest.mark.django_db
def test_kerf_counted_once_per_cut(wo_draft_cutter_ready, admin_user):
    """For a 1-cut scenario -> 1 x kerf."""
    wo_draft_cutter_ready.task_lines.update(quantity=1)
    optimize(wo_draft_cutter_ready, admin_user)
    cpl = wo_draft_cutter_ready.cut_plan_lines.first()
    assert cpl.placements.count() == 1
    kerf = int(cpl.kerf_mm)
    segment = cpl.placements.first().part_length_mm
    remnant = cpl.remnant_length_mm or 0
    scrap = cpl.scrap_length_mm or 0
    assert cpl.source_length_mm == segment + kerf + remnant + scrap


@pytest.mark.django_db
def test_remnant_threshold_boundary_equals(wo_draft_cutter_ready, admin_user):
    """Tail exactly == threshold → classified as remnant (≥ semantic)."""
    tl = wo_draft_cutter_ready.task_lines.first()
    tl.part.length_mm = 5797  # 6000 - 3 - 5797 = 200 exact
    tl.part.save(update_fields=["length_mm"])
    tl.quantity = 1
    tl.save(update_fields=["quantity"])
    optimize(wo_draft_cutter_ready, admin_user)
    cpl = wo_draft_cutter_ready.cut_plan_lines.first()
    assert cpl.remnant_length_mm == 200
    assert cpl.scrap_length_mm is None


@pytest.mark.django_db
def test_remnant_threshold_boundary_below(wo_draft_cutter_ready, admin_user):
    """Tail == threshold - 1 → scrap."""
    tl = wo_draft_cutter_ready.task_lines.first()
    tl.part.length_mm = 5798  # 6000 - 3 - 5798 = 199 < 200 → scrap
    tl.part.save(update_fields=["length_mm"])
    tl.quantity = 1
    tl.save(update_fields=["quantity"])
    optimize(wo_draft_cutter_ready, admin_user)
    cpl = wo_draft_cutter_ready.cut_plan_lines.first()
    assert cpl.remnant_length_mm is None
    assert cpl.scrap_length_mm == 199


@pytest.mark.django_db
def test_remnant_threshold_zero_tail(wo_draft_cutter_ready, admin_user):
    """Perfect cut → tail == 0 → both remnant/scrap NULL, no ReturnLine."""
    tl = wo_draft_cutter_ready.task_lines.first()
    tl.part.length_mm = 5997  # 6000 - 3 - 5997 = 0
    tl.part.save(update_fields=["length_mm"])
    tl.quantity = 1
    tl.save(update_fields=["quantity"])
    optimize(wo_draft_cutter_ready, admin_user)
    cpl = wo_draft_cutter_ready.cut_plan_lines.first()
    assert cpl.remnant_length_mm is None
    assert cpl.scrap_length_mm is None


@pytest.mark.django_db
def test_join_from_two_exact_fallback(
    wo_draft_cutter_ready,
    admin_user,
    material,
    posted_receipt,
    default_warehouse,
):
    """Part 7000mm, single 6000mm lot + extra 4000mm lot → join 2 pieces."""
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
    join_placements = [
        p
        for c in wo_draft_cutter_ready.cut_plan_lines.all()
        for p in c.placements.all()
        if p.is_join_segment
    ]
    assert len(join_placements) == 2
    assert sum(p.part_length_mm for p in join_placements) == 7000


@pytest.mark.django_db
def test_join_from_two_prefers_single_when_possible(
    wo_draft_cutter_ready,
    admin_user,
    material,
    posted_receipt,
):
    """Part 2000mm fits in single 6000mm lot piece — don't use join even with flag=True."""
    wo_draft_cutter_ready.allow_join_from_two = True
    wo_draft_cutter_ready.save(update_fields=["allow_join_from_two"])
    tl = wo_draft_cutter_ready.task_lines.first()
    tl.part.length_mm = 2000
    tl.part.save(update_fields=["length_mm"])
    tl.quantity = 1
    tl.save(update_fields=["quantity"])
    optimize(wo_draft_cutter_ready, admin_user)
    join_placements = [
        p
        for c in wo_draft_cutter_ready.cut_plan_lines.all()
        for p in c.placements.all()
        if p.is_join_segment
    ]
    assert len(join_placements) == 0


@pytest.mark.django_db
def test_join_from_two_needs_3_fails(
    wo_draft_cutter_ready,
    admin_user,
    material,
    posted_receipt,
    default_warehouse,
):
    """Part 5000mm, 3 x 2000mm lots (no single bar fits), allow_join=True -> deficit."""
    wo_draft_cutter_ready.project.material_stock_lots.all().delete()
    for _ in range(3):
        line = StockReceiptLine.objects.create(
            receipt=posted_receipt, material=material, quantity=1
        )
        MaterialStockLot.objects.create(
            project=wo_draft_cutter_ready.project,
            material=material,
            warehouse=default_warehouse,
            quantity=1,
            length_mm=2000,
            origin=MaterialStockLot.Origin.RECEIPT,
            receipt_line=line,
        )
    wo_draft_cutter_ready.allow_join_from_two = True
    wo_draft_cutter_ready.save(update_fields=["allow_join_from_two"])
    tl = wo_draft_cutter_ready.task_lines.first()
    tl.part.length_mm = 5000
    tl.part.save(update_fields=["length_mm"])
    tl.quantity = 1
    tl.save(update_fields=["quantity"])
    with pytest.raises(ValidationError) as exc:
        optimize(wo_draft_cutter_ready, admin_user)
    assert "deficits" in exc.value.message_dict


@pytest.mark.django_db
def test_join_kerf_on_both_pieces(
    wo_draft_cutter_ready,
    admin_user,
    material,
    posted_receipt,
    default_warehouse,
):
    """Join cut → kerf on each source lot piece (both pieces cost kerf)."""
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
    # Each CPL with a join placement should have its kerf counted for that placement
    for cpl in wo_draft_cutter_ready.cut_plan_lines.all():
        segs = sum(p.part_length_mm for p in cpl.placements.all())
        kerf = int(cpl.kerf_mm)
        remnant = cpl.remnant_length_mm or 0
        scrap = cpl.scrap_length_mm or 0
        assert cpl.source_length_mm == segs + kerf * cpl.placements.count() + remnant + scrap


@pytest.mark.django_db
def test_join_minimizes_waste(
    wo_draft_cutter_ready,
    admin_user,
    material,
    posted_receipt,
    default_warehouse,
):
    """Multiple valid pairs for join → pair with least waste chosen."""
    # Part needs 5000mm. Lots: 4000, 3500, 3000 — pairs: (4000+3500=7500, waste=2500),
    # (4000+3000=7000, waste=2000), (3500+3000=6500, waste=1500). Choose (3500, 3000).
    wo_draft_cutter_ready.project.material_stock_lots.all().delete()
    for length in (4000, 3500, 3000):
        line = StockReceiptLine.objects.create(
            receipt=posted_receipt, material=material, quantity=1
        )
        MaterialStockLot.objects.create(
            project=wo_draft_cutter_ready.project,
            material=material,
            warehouse=default_warehouse,
            quantity=1,
            length_mm=length,
            origin=MaterialStockLot.Origin.RECEIPT,
            receipt_line=line,
        )
    wo_draft_cutter_ready.allow_join_from_two = True
    wo_draft_cutter_ready.save(update_fields=["allow_join_from_two"])
    tl = wo_draft_cutter_ready.task_lines.first()
    tl.part.length_mm = 5000
    tl.part.save(update_fields=["length_mm"])
    tl.quantity = 1
    tl.save(update_fields=["quantity"])
    optimize(wo_draft_cutter_ready, admin_user)
    used_lot_lengths = sorted(
        [
            il.material_stock_lot.length_mm
            for il in wo_draft_cutter_ready.issue_lines.select_related("material_stock_lot")
            if il.material_stock_lot_id is not None
        ]
    )
    # 4000 should remain unused; 3500 + 3000 used
    assert 4000 not in used_lot_lengths
