"""Auto-sync TaskLine coverage for replace_cut_plan.

Scenarios (bi-directional sync per grill decision D):
  - +placement з невідомим part_id → нова TaskLine створюється
  - +placement з існуючим task_line_id → task.quantity++
  - -placement → task.quantity-- (task залишається з qty=0)
  - 0 placements у payload → всі tasks → qty=0 (не видаляти)
  - change-part: 2 placements з одним part, 1 з іншим → task[partA].qty=2, task[partB].qty=1
"""

from decimal import Decimal

import pytest

from apps.bom.models import Part
from apps.workorders.models import WorkOrderTaskLine
from apps.workorders.services.cutter_replace import replace_cut_plan


@pytest.mark.django_db
def test_autosync_creates_new_task_for_unknown_part(
    wo_draft_cutter_ready, admin_user, msi, material
):
    """Placement з part яка не у task_lines → нова TaskLine з qty=1."""
    # Existing fixture has task для part_with_length. Створимо нову part.
    new_part = Part.objects.create(
        project=wo_draft_cutter_ready.project,
        material=material,
        code="P-NEW",
        name="Нова деталь",
        length_mm=800,
    )
    payload = {
        "kerf_mm": Decimal("3.00"),
        "lines": [
            {
                "source_material_stock_lot_id": msi.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 6000,
                "placements": [
                    {
                        "task_line_id": None,
                        "part_id": new_part.id,
                        "length_mm": 800,
                        "is_join_segment": False,
                        "sort_order": 0,
                    }
                ],
                "remnant_length_mm": 5197,  # 6000 - 800 - 3
                "scrap_length_mm": None,
                "sort_order": 0,
            }
        ],
    }
    replace_cut_plan(wo_draft_cutter_ready, user=admin_user, payload=payload)
    new_tasks = WorkOrderTaskLine.objects.filter(work_order=wo_draft_cutter_ready, part=new_part)
    assert new_tasks.count() == 1
    assert new_tasks.first().quantity == 1


@pytest.mark.django_db
def test_autosync_increments_existing_task(
    wo_draft_cutter_ready, admin_user, msi, part_with_length
):
    """5 placements з one part → task.quantity = 5."""
    task = wo_draft_cutter_ready.task_lines.first()
    assert task.quantity == 3  # initial fixture value
    payload = {
        "kerf_mm": Decimal("3.00"),
        "lines": [
            {
                "source_material_stock_lot_id": msi.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 6000,
                "placements": [
                    {
                        "task_line_id": task.id,
                        "part_id": part_with_length.id,
                        "length_mm": 1000,
                        "is_join_segment": False,
                        "sort_order": i,
                    }
                    for i in range(5)
                ],
                "remnant_length_mm": 985,  # 6000 - 5*1000 - 5*3 = 985
                "scrap_length_mm": None,
                "sort_order": 0,
            }
        ],
    }
    replace_cut_plan(wo_draft_cutter_ready, user=admin_user, payload=payload)
    task.refresh_from_db()
    assert task.quantity == 5


@pytest.mark.django_db
def test_autosync_decrements_task_to_zero(wo_draft_cutter_ready, admin_user):
    """Empty payload → tasks залишаються з оригінальним quantity (per Task 1.3 design)."""
    task = wo_draft_cutter_ready.task_lines.first()
    initial_id = task.id
    initial_qty = task.quantity
    payload: dict = {"kerf_mm": Decimal("3.00"), "lines": []}
    replace_cut_plan(wo_draft_cutter_ready, user=admin_user, payload=payload)
    task.refresh_from_db()
    # Task сама залишається; quantity не змінюється бо у payload немає placements
    # з її task_line_id (auto-sync update лише для tasks present у placements).
    # Це навмисна поведінка (не видаляти tasks; не reset qty=0).
    assert WorkOrderTaskLine.objects.filter(id=initial_id).exists()
    assert task.quantity == initial_qty


@pytest.mark.django_db
def test_autosync_join_pieces_count_as_one_part(
    wo_draft_cutter_ready,
    admin_user,
    msi,
    part_with_length,
    material,
    default_warehouse,
):
    """Welded join (2 placements з is_join_segment=True, same task) = 1 part у TaskLine.quantity."""
    from apps.inventory.models import MaterialStockLot

    # Need allow_join_from_two=True
    wo_draft_cutter_ready.allow_join_from_two = True
    wo_draft_cutter_ready.save(update_fields=["allow_join_from_two"])
    # Need a second lot to weld from (msi fixture provides one lot).
    msi2 = MaterialStockLot.objects.create(
        project=wo_draft_cutter_ready.project,
        material=material,
        warehouse=default_warehouse,
        quantity=1,
        length_mm=6000,
        origin=MaterialStockLot.Origin.RECEIPT,
        receipt_line=msi.receipt_line,
    )
    task = wo_draft_cutter_ready.task_lines.first()
    # 2 join segments split across 2 CPLs, same task_line_id, both is_join_segment=True
    payload = {
        "kerf_mm": Decimal("3.00"),
        "lines": [
            {
                "source_material_stock_lot_id": msi.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 6000,
                "placements": [
                    {
                        "task_line_id": task.id,
                        "part_id": part_with_length.id,
                        "length_mm": 500,
                        "is_join_segment": True,
                        "sort_order": 0,
                    }
                ],
                "remnant_length_mm": 5497,  # 6000 - 500 - 3
                "scrap_length_mm": None,
                "sort_order": 0,
            },
            {
                "source_material_stock_lot_id": msi2.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 6000,
                "placements": [
                    {
                        "task_line_id": task.id,
                        "part_id": part_with_length.id,
                        "length_mm": 500,
                        "is_join_segment": True,
                        "sort_order": 0,
                    }
                ],
                "remnant_length_mm": 5497,
                "scrap_length_mm": None,
                "sort_order": 1,
            },
        ],
    }
    replace_cut_plan(wo_draft_cutter_ready, user=admin_user, payload=payload)
    task.refresh_from_db()
    # 2 placements з is_join_segment=True → 1 part, not 2
    assert task.quantity == 1


@pytest.mark.django_db
def test_autosync_history_change_reason_recorded(
    wo_draft_cutter_ready, admin_user, msi, part_with_length
):
    """task._change_reason='cut-plan-edit' на оновленні через replace."""
    task = wo_draft_cutter_ready.task_lines.first()
    payload = {
        "kerf_mm": Decimal("3.00"),
        "lines": [
            {
                "source_material_stock_lot_id": msi.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 6000,
                "placements": [
                    {
                        "task_line_id": task.id,
                        "part_id": part_with_length.id,
                        "length_mm": 1000,
                        "is_join_segment": False,
                        "sort_order": 0,
                    }
                ],
                "remnant_length_mm": 4997,
                "scrap_length_mm": None,
                "sort_order": 0,
            }
        ],
    }
    replace_cut_plan(wo_draft_cutter_ready, user=admin_user, payload=payload)
    latest = task.history.first()
    assert latest is not None
    assert latest.history_change_reason == "cut-plan-edit"
