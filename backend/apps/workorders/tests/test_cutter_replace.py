"""Core service tests for replace_cut_plan.

Tests focus on the side-effects of a successful replace: CPL/Placement/IssueLine/
OutputLine wipe-and-replace, TaskLine auto-sync, deficit reporting.

Mirror of `test_cutter_optimize_algorithm.py` for the manual-edit path.
"""

from decimal import Decimal

import pytest

from apps.workorders.models import (
    WorkOrderCutPlanLine,
    WorkOrderCutPlanPlacement,
    WorkOrderIssueLine,
    WorkOrderOutputLine,
)
from apps.workorders.services.cutter_replace import replace_cut_plan


@pytest.mark.django_db
def test_replace_wipes_existing_plan(wo_draft_cutter_ready, admin_user, msi, part_with_length):
    """Existing CPL/Placement/IssueLine/OutputLine видаляються перед створенням нових."""
    from apps.workorders.services.cutter import optimize

    optimize(wo_draft_cutter_ready, user=admin_user)
    assert WorkOrderCutPlanLine.objects.filter(work_order=wo_draft_cutter_ready).count() > 0
    old_cpl_ids = list(
        WorkOrderCutPlanLine.objects.filter(work_order=wo_draft_cutter_ready).values_list(
            "id", flat=True
        )
    )

    payload = {
        "kerf_mm": Decimal("3.00"),
        "lines": [],  # empty plan
    }
    replace_cut_plan(wo_draft_cutter_ready, user=admin_user, payload=payload)

    # Old CPLs gone.
    assert not WorkOrderCutPlanLine.objects.filter(id__in=old_cpl_ids).exists()
    # All children cleared.
    assert WorkOrderCutPlanLine.objects.filter(work_order=wo_draft_cutter_ready).count() == 0
    assert (
        WorkOrderCutPlanPlacement.objects.filter(
            cut_plan_line__work_order=wo_draft_cutter_ready
        ).count()
        == 0
    )
    assert WorkOrderIssueLine.objects.filter(work_order=wo_draft_cutter_ready).count() == 0
    assert WorkOrderOutputLine.objects.filter(work_order=wo_draft_cutter_ready).count() == 0


@pytest.mark.django_db
def test_replace_creates_cpl_and_placement(
    wo_draft_cutter_ready, admin_user, msi, part_with_length
):
    """Valid payload з 1 placement → 1 CPL + 1 Placement + 1 IssueLine(qty=1) + 1 OutputLine."""
    task_line = wo_draft_cutter_ready.task_lines.first()
    payload = {
        "kerf_mm": Decimal("3.00"),
        "lines": [
            {
                "source_material_stock_lot_id": msi.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 6000,
                "placements": [
                    {
                        "task_line_id": task_line.id,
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
    result = replace_cut_plan(wo_draft_cutter_ready, user=admin_user, payload=payload)
    assert result["created"]["cut_plan_lines"] == 1
    assert result["created"]["placements"] == 1
    assert result["created"]["issue_lines"] == 1
    assert result["created"]["output_lines"] == 1


@pytest.mark.django_db
def test_replace_aggregates_lot_pieces_into_one_issue_line(
    wo_draft_cutter_multi_material, admin_user
):
    """3 CPLs з одного MaterialStockLot → одна IssueLine з quantity=3."""
    from apps.inventory.models import MaterialStockLot

    # Bulk-up the lot quantity so we can take 3 pieces.
    lot = MaterialStockLot.objects.filter(
        project=wo_draft_cutter_multi_material.project,
        length_mm=6000,
    ).first()
    lot.quantity = 5
    lot.save(update_fields=["quantity"])

    task_line = wo_draft_cutter_multi_material.task_lines.first()
    part = task_line.part
    payload = {
        "kerf_mm": Decimal("3.00"),
        "lines": [
            {
                "source_material_stock_lot_id": lot.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 6000,
                "placements": [],
                "remnant_length_mm": 6000,
                "scrap_length_mm": None,
                "sort_order": i,
            }
            for i in range(3)
        ],
    }
    # Place at least one part in each (so the CPL is not all-remnant).
    for line in payload["lines"]:
        line["placements"] = [
            {
                "task_line_id": task_line.id,
                "part_id": part.id,
                "length_mm": 500,
                "is_join_segment": False,
                "sort_order": 0,
            }
        ]
        line["remnant_length_mm"] = 6000 - 500 - 3  # source - part - kerf
        line["scrap_length_mm"] = None

    replace_cut_plan(wo_draft_cutter_multi_material, user=admin_user, payload=payload)
    issue_lines = WorkOrderIssueLine.objects.filter(work_order=wo_draft_cutter_multi_material)
    lot_lines = issue_lines.filter(material_stock_lot=lot)
    assert lot_lines.count() == 1
    assert lot_lines.first().quantity == 3


@pytest.mark.django_db
def test_replace_accepts_all_remnant_cpl(wo_draft_cutter_ready, admin_user, msi):
    """CPL без placements (весь хлист повертається у залишок) — валідний.

    Use-case: майстер додав хлист у план але ще не нарізав. План валідний
    (length_conservation: 0 + 0*kerf + 6000 + 0 = 6000)."""
    payload = {
        "kerf_mm": Decimal("3.00"),
        "lines": [
            {
                "source_material_stock_lot_id": msi.id,
                "source_material_stock_item_id": None,
                "source_length_mm": 6000,
                "placements": [],
                "remnant_length_mm": 6000,
                "scrap_length_mm": None,
                "sort_order": 0,
            }
        ],
    }
    result = replace_cut_plan(wo_draft_cutter_ready, user=admin_user, payload=payload)
    assert result["created"]["cut_plan_lines"] == 1
    assert result["created"]["placements"] == 0
    assert result["created"]["issue_lines"] == 1  # IssueLine з quantity=1 за неконсумований lot
