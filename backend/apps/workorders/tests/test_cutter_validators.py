from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.inventory.models import MaterialStockItem, MaterialStockLot, StockReceiptLine
from apps.workorders.models import WorkOrderStatus
from apps.workorders.services.cutter_validators import (
    compute_available_raw_lots,
    compute_available_sources,
    validate_can_optimize,
)


@pytest.mark.django_db
def test_validate_rejects_wrong_state(wo_draft_cutter):
    wo_draft_cutter.status = WorkOrderStatus.POSTED
    wo_draft_cutter.save(update_fields=["status"])
    with pytest.raises(ValidationError) as exc:
        validate_can_optimize(wo_draft_cutter)
    assert "state" in exc.value.message_dict


@pytest.mark.django_db
def test_validate_rejects_missing_kerf(wo_draft_cutter):
    wo_draft_cutter.kerf_mm = None
    wo_draft_cutter.save(update_fields=["kerf_mm"])
    with pytest.raises(ValidationError) as exc:
        validate_can_optimize(wo_draft_cutter)
    assert "kerf_mm" in exc.value.message_dict


@pytest.mark.django_db
def test_validate_rejects_empty_task_lines(wo_draft_cutter):
    with pytest.raises(ValidationError) as exc:
        validate_can_optimize(wo_draft_cutter)
    assert "task_lines" in exc.value.message_dict


@pytest.mark.django_db
def test_validate_rejects_part_without_length_mm(wo_draft_cutter, part, operation_cut):
    from apps.workorders.models import WorkOrderTaskLine

    # part fixture has length_mm=None by default
    WorkOrderTaskLine.objects.create(
        work_order=wo_draft_cutter,
        part=part,
        operation=operation_cut,
        quantity=1,
        norm_hours_per_unit=Decimal("1.00"),
    )
    with pytest.raises(ValidationError) as exc:
        validate_can_optimize(wo_draft_cutter)
    assert "task_lines" in exc.value.message_dict


@pytest.mark.django_db
def test_validate_accepts_ready_wo(wo_draft_cutter_ready):
    validate_can_optimize(wo_draft_cutter_ready)  # no raise


@pytest.mark.django_db
def test_compute_available_includes_unreserved(wo_draft_cutter_ready):
    lot = wo_draft_cutter_ready.project.material_stock_lots.first()
    result = compute_available_raw_lots(wo_draft_cutter_ready, lot.material_id)
    assert lot.id in {lt.id for lt in result}


@pytest.mark.django_db
def test_compute_available_sources_remnants_first_then_lot_pieces(
    wo_draft_cutter,
    material,
    posted_receipt,
    admin_user,
    default_warehouse,
):
    """Phase 11.5: `compute_available_sources` yields remnants (MSIs) before raw-lot
    virtual pieces; within each tier sort by (length, id)."""
    # 2 raw lots — each with one piece.
    line1 = StockReceiptLine.objects.create(receipt=posted_receipt, material=material, quantity=1)
    line2 = StockReceiptLine.objects.create(receipt=posted_receipt, material=material, quantity=1)
    raw_long = MaterialStockLot.objects.create(
        project=wo_draft_cutter.project,
        material=material,
        warehouse=default_warehouse,
        quantity=1,
        length_mm=6000,
        origin=MaterialStockLot.Origin.RECEIPT,
        receipt_line=line1,
    )
    raw_short = MaterialStockLot.objects.create(
        project=wo_draft_cutter.project,
        material=material,
        warehouse=default_warehouse,
        quantity=1,
        length_mm=3000,
        origin=MaterialStockLot.Origin.RECEIPT,
        receipt_line=line2,
    )
    # 1 per-piece remnant MSI.
    remnant = MaterialStockItem.objects.create(
        project=wo_draft_cutter.project,
        material=material,
        warehouse=default_warehouse,
        origin=MaterialStockItem.Origin.WORK_ORDER,
        source_work_order=wo_draft_cutter,
        length_mm=1200,
        status=MaterialStockItem.Status.AVAILABLE,
    )
    candidates = compute_available_sources(wo_draft_cutter, material.id)
    # Remnant first (kind='msi'), then lots (kind='lot') sorted by length.
    kinds = [c.kind for c in candidates]
    assert kinds[0] == "msi"
    # Find positions of the two lots after the remnant.
    lot_short_pos = next(
        i for i, c in enumerate(candidates) if c.kind == "lot" and c.source_id == raw_short.id
    )
    lot_long_pos = next(
        i for i, c in enumerate(candidates) if c.kind == "lot" and c.source_id == raw_long.id
    )
    assert lot_short_pos < lot_long_pos
    # The remnant index
    remnant_pos = next(
        i for i, c in enumerate(candidates) if c.kind == "msi" and c.source_id == remnant.id
    )
    assert remnant_pos < lot_short_pos
