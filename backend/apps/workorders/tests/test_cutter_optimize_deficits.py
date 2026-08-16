import contextlib

import pytest
from django.core.exceptions import ValidationError

from apps.inventory.models import StockReceiptLine
from apps.workorders.services.cutter import optimize


@pytest.mark.django_db
def test_no_stock_at_all(wo_draft_cutter_ready, admin_user):
    wo_draft_cutter_ready.project.material_stock_lots.all().delete()
    with pytest.raises(ValidationError) as exc:
        optimize(wo_draft_cutter_ready, admin_user)
    assert "deficits" in exc.value.message_dict


@pytest.mark.django_db
def test_partial_stock(
    wo_draft_cutter_ready,
    admin_user,
    material,
    posted_receipt,
):
    """6000mm stock, 7 parts x 1000mm needed -> only 5 fit (5 * 1003 = 5015), 2 deficit."""
    wo_draft_cutter_ready.task_lines.update(quantity=7)
    with pytest.raises(ValidationError) as exc:
        optimize(wo_draft_cutter_ready, admin_user)
    # One material with deficit → one structured entry + one human-readable message.
    assert len(exc.value.deficits) == 1
    assert len(exc.value.message_dict["deficits"]) == 1


@pytest.mark.django_db
def test_deficit_payload_structure(wo_draft_cutter_ready, admin_user):
    wo_draft_cutter_ready.project.material_stock_lots.all().delete()
    with pytest.raises(ValidationError) as exc:
        optimize(wo_draft_cutter_ready, admin_user)
    # Structured payload lives on the OptimizeDeficitError instance; message_dict
    # keeps human-readable Ukrainian strings so existing HTTP 409 routing stays.
    deficits = exc.value.deficits
    d = deficits[0]
    assert "material_id" in d
    assert "material_code" in d
    assert "missing_length_mm" in d
    assert "parts" in d
    assert isinstance(d["parts"], list)
    assert "part_id" in d["parts"][0]
    assert "part_code" in d["parts"][0]
    assert "quantity" in d["parts"][0]


@pytest.mark.django_db
def test_deficit_rolls_back_partial_state(wo_draft_cutter_ready, admin_user):
    """Deficit during optimize → DB state unchanged."""
    wo_draft_cutter_ready.project.material_stock_lots.all().delete()
    with contextlib.suppress(ValidationError):
        optimize(wo_draft_cutter_ready, admin_user)
    assert wo_draft_cutter_ready.issue_lines.count() == 0
    assert wo_draft_cutter_ready.cut_plan_lines.count() == 0
    assert wo_draft_cutter_ready.output_lines.count() == 0


@pytest.mark.django_db
def test_deficit_multiple_materials(wo_draft_cutter_multi_material, admin_user):
    """Both materials have insufficient stock → deficits[] contains 2 entries."""
    wo_draft_cutter_multi_material.project.material_stock_lots.all().delete()
    with pytest.raises(ValidationError) as exc:
        optimize(wo_draft_cutter_multi_material, admin_user)
    # Use structured .deficits; message_dict["deficits"] has one message per
    # material too, but structured list is the canonical programmatic surface.
    assert len(exc.value.deficits) == 2


@pytest.mark.django_db
def test_deficit_includes_join_failure(
    wo_draft_cutter_ready,
    admin_user,
    material,
    posted_receipt,
    default_warehouse,
):
    """3 x 2000mm MSIs, need 5000mm, allow_join=True (max 2) -> deficit."""
    from apps.inventory.models import MaterialStockLot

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
def test_deficit_no_change_to_lines(
    wo_draft_cutter_ready,
    admin_user,
    part_with_length,
    operation_cut,
):
    """Existing lines (e.g. from prior run) must rollback cleanly on deficit."""
    # Prime: create manual IssueLine referencing an MSI.
    from apps.workorders.models import WorkOrderIssueLine

    msi = wo_draft_cutter_ready.project.material_stock_lots.first()
    existing_il = WorkOrderIssueLine.objects.create(
        work_order=wo_draft_cutter_ready,
        material_stock_lot=msi,
        quantity=1,
    )
    # Force deficit by zeroing lots' quantity — deleting would hit PROTECT FK guard.
    from django.utils import timezone

    wo_draft_cutter_ready.project.material_stock_lots.all().update(
        quantity=0,
        is_deleted=True,
        deleted_at=timezone.now(),
    )
    with contextlib.suppress(ValidationError):
        optimize(wo_draft_cutter_ready, admin_user)
    # The delete+recreate happens in optimize — the old IssueLine IS deleted (Q3=A full replace),
    # but if optimize rolls back, the IssueLine should be restored.
    # Since optimize is @transaction.atomic and raises ValidationError on deficit →
    # the delete is rolled back too → IssueLine still exists.
    assert WorkOrderIssueLine.objects.filter(id=existing_il.id).exists()
