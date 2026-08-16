from decimal import Decimal

import pytest

from apps.inventory.models import StockReceiptLine
from apps.workorders.services.cutter import optimize


@pytest.mark.django_db
def test_reoptimize_replaces_all_lines(wo_draft_cutter_ready, admin_user):
    optimize(wo_draft_cutter_ready, admin_user)
    cpl_id_1 = wo_draft_cutter_ready.cut_plan_lines.first().id
    issue_id_1 = wo_draft_cutter_ready.issue_lines.first().id

    optimize(wo_draft_cutter_ready, admin_user)
    cpl_id_2 = wo_draft_cutter_ready.cut_plan_lines.first().id
    issue_id_2 = wo_draft_cutter_ready.issue_lines.first().id

    assert cpl_id_1 != cpl_id_2
    assert issue_id_1 != issue_id_2
    assert wo_draft_cutter_ready.cut_plan_lines.count() == 1  # same plan structure
    assert wo_draft_cutter_ready.issue_lines.count() == 1


@pytest.mark.django_db
def test_reoptimize_with_different_kerf(wo_draft_cutter_ready, admin_user):
    optimize(wo_draft_cutter_ready, admin_user)
    remnant_1 = wo_draft_cutter_ready.cut_plan_lines.first().remnant_length_mm

    wo_draft_cutter_ready.kerf_mm = Decimal("5.00")
    wo_draft_cutter_ready.save(update_fields=["kerf_mm"])
    optimize(wo_draft_cutter_ready, admin_user)
    remnant_2 = wo_draft_cutter_ready.cut_plan_lines.first().remnant_length_mm
    assert remnant_2 != remnant_1  # different kerf → different tail


@pytest.mark.django_db
def test_reoptimize_with_different_threshold(wo_draft_cutter_ready, admin_user):
    # tail will be 2991 — remnant with threshold=200
    optimize(wo_draft_cutter_ready, admin_user)
    assert wo_draft_cutter_ready.cut_plan_lines.first().remnant_length_mm == 2991

    wo_draft_cutter_ready.remnant_threshold_mm = 3000  # 2991 < 3000 → scrap
    wo_draft_cutter_ready.save(update_fields=["remnant_threshold_mm"])
    optimize(wo_draft_cutter_ready, admin_user)
    assert wo_draft_cutter_ready.cut_plan_lines.first().remnant_length_mm is None
    assert wo_draft_cutter_ready.cut_plan_lines.first().scrap_length_mm == 2991


@pytest.mark.django_db
def test_reoptimize_after_stock_change(
    wo_draft_cutter_ready,
    admin_user,
    material,
    posted_receipt,
    default_warehouse,
):
    optimize(wo_draft_cutter_ready, admin_user)
    assert wo_draft_cutter_ready.issue_lines.count() == 1

    # Add another raw lot and expand tasks (Phase 11.5: MaterialStockLot).
    from apps.inventory.models import MaterialStockLot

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
    wo_draft_cutter_ready.task_lines.update(quantity=10)  # needs 2 MSIs
    optimize(wo_draft_cutter_ready, admin_user)
    assert wo_draft_cutter_ready.issue_lines.count() == 2


@pytest.mark.django_db
def test_reoptimize_preserves_task_lines(wo_draft_cutter_ready, admin_user):
    tl_id_1 = wo_draft_cutter_ready.task_lines.first().id
    optimize(wo_draft_cutter_ready, admin_user)
    optimize(wo_draft_cutter_ready, admin_user)
    tl_id_2 = wo_draft_cutter_ready.task_lines.first().id
    assert tl_id_1 == tl_id_2  # task_lines untouched
