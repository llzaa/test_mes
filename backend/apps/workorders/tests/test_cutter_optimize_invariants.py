import pytest

from apps.workorders.services.cutter import optimize


@pytest.mark.django_db
def test_invariant_c1_length_conservation(wo_draft_cutter_ready, admin_user):
    optimize(wo_draft_cutter_ready, admin_user)
    for cpl in wo_draft_cutter_ready.cut_plan_lines.all():
        segs_sum = sum(p.part_length_mm for p in cpl.placements.all())
        kerf = int(cpl.kerf_mm)
        n = cpl.placements.count()
        remnant = cpl.remnant_length_mm or 0
        scrap = cpl.scrap_length_mm or 0
        assert cpl.source_length_mm == segs_sum + kerf * n + remnant + scrap


@pytest.mark.django_db
def test_invariant_c2_multi_placement_task_fk(
    wo_draft_cutter_ready,
    admin_user,
    operation_cut,
    part_with_length,
    project,
):
    from apps.bom.models import Part
    from apps.workorders.models import WorkOrderTaskLine

    p2 = Part.objects.create(
        project=project,
        material=part_with_length.material,
        code="P-B",
        name="B",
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
    if cpl.placements.values("task_line_id").distinct().count() > 1:
        assert cpl.task_line_id is None
    else:
        assert cpl.task_line_id is not None


@pytest.mark.django_db
def test_invariant_c3_multi_placement_output_fk(
    wo_draft_cutter_ready,
    admin_user,
    operation_cut,
    part_with_length,
    project,
):
    from apps.bom.models import Part
    from apps.workorders.models import WorkOrderTaskLine

    p2 = Part.objects.create(
        project=project,
        material=part_with_length.material,
        code="P-B",
        name="B",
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
    if cpl.placements.values("output_line_id").distinct().count() > 1:
        assert cpl.output_line_id is None


@pytest.mark.django_db
def test_invariant_c4_issue_line_unique_msi(wo_draft_cutter_ready, admin_user):
    optimize(wo_draft_cutter_ready, admin_user)
    msi_ids = [il.material_stock_item_id for il in wo_draft_cutter_ready.issue_lines.all()]
    assert len(msi_ids) == len(set(msi_ids))


@pytest.mark.django_db
def test_invariant_c5_task_fulfillment(wo_draft_cutter_ready, admin_user):
    optimize(wo_draft_cutter_ready, admin_user)
    for tl in wo_draft_cutter_ready.task_lines.all():
        total_len = sum(
            p.part_length_mm
            for cpl in wo_draft_cutter_ready.cut_plan_lines.all()
            for p in cpl.placements.filter(task_line=tl)
        )
        assert total_len == tl.part.length_mm * tl.quantity


@pytest.mark.django_db
def test_invariant_c6_output_planned_quantity(wo_draft_cutter_ready, admin_user):
    optimize(wo_draft_cutter_ready, admin_user)
    for ol in wo_draft_cutter_ready.output_lines.all():
        total_len = sum(
            p.part_length_mm
            for cpl in wo_draft_cutter_ready.cut_plan_lines.all()
            for p in cpl.placements.filter(output_line=ol)
        )
        assert total_len == ol.part.length_mm * ol.quantity


@pytest.mark.django_db
def test_invariant_c7_placement_sort_order_contiguous(wo_draft_cutter_ready, admin_user):
    optimize(wo_draft_cutter_ready, admin_user)
    for cpl in wo_draft_cutter_ready.cut_plan_lines.all():
        orders = sorted(p.sort_order for p in cpl.placements.all())
        assert orders == list(range(len(orders)))


@pytest.mark.django_db
def test_invariant_c8_join_pair_exists(
    wo_draft_cutter_ready,
    admin_user,
    material,
    posted_receipt,
    default_warehouse,
):
    from apps.inventory.models import MaterialStockLot, StockReceiptLine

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
    from apps.workorders.models import WorkOrderCutPlanPlacement

    joins = WorkOrderCutPlanPlacement.objects.filter(
        cut_plan_line__work_order=wo_draft_cutter_ready,
        is_join_segment=True,
    )
    for j in joins:
        pair = (
            joins.filter(
                output_line=j.output_line,
                task_line=j.task_line,
            )
            .exclude(id=j.id)
            .exclude(cut_plan_line=j.cut_plan_line)
        )
        assert pair.exists()


@pytest.mark.django_db
def test_invariant_c9_cpl_sort_order_contiguous(wo_draft_cutter_multi_material, admin_user):
    optimize(wo_draft_cutter_multi_material, admin_user)
    orders = sorted(c.sort_order for c in wo_draft_cutter_multi_material.cut_plan_lines.all())
    assert orders == list(range(len(orders)))
