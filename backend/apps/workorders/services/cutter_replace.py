"""Atomic replace service for cutter cut plan (Phase 2).

Mirror of `services.cutter.optimize` but with a user-built payload instead of
FFD output. Same wipe-and-replace pattern: clear CPL/Placement/IssueLine/
OutputLine, persist new plan, recompute TaskLine.quantity (auto-sync).
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import TYPE_CHECKING

from django.db import transaction

from apps.workorders.services.cutter_replace_validators import (
    validate_can_replace,
    validate_replace_payload,
)

if TYPE_CHECKING:
    from apps.core.models import User
    from apps.workorders.models import WorkOrder


def _part_count(placements: list[dict]) -> int:
    """Count physical parts: regular placements + (join_segments // 2).

    A welded join is 2 placements with `is_join_segment=True` sharing the same
    task_line_id (or part_id, for auto-create path) — they represent ONE
    physical part, not two.
    """
    join_count = sum(1 for p in placements if p.get("is_join_segment"))
    regular = len(placements) - join_count
    return regular + join_count // 2


@transaction.atomic
def replace_cut_plan(wo: WorkOrder, *, user: User, payload: dict) -> dict:
    """Atomic replace of WO's cut plan with user-supplied payload.

    Steps:
      1. Lock WO (select_for_update) + validate status/kind.
      2. Validate payload holistically (см. cutter_replace_validators).
      3. Persist kerf_mm to WO if provided.
      4. Wipe existing CPL/Placement/IssueLine/OutputLine (same teardown as optimize).
      5. Auto-sync: for each task_line_id present у placements — recompute
         task.quantity. For placements з task_line_id=None — auto-create TaskLine.
      6. OutputLines створюються лише для тасків, на які є placement.
      7. Persist CPL + Placement + IssueLine + OutputLine via bulk_create після full_clean.
      8. Return result dict (shape mirrors `cutter.optimize`).
    """
    from apps.workorders.models import (
        WorkOrder as WorkOrderModel,
    )
    from apps.workorders.models import (
        WorkOrderCutPlanLine,
        WorkOrderCutPlanPlacement,
        WorkOrderIssueLine,
        WorkOrderOutputLine,
        WorkOrderTaskLine,
    )

    wo = WorkOrderModel.objects.select_for_update().get(pk=wo.pk)
    validate_can_replace(wo)
    validate_replace_payload(wo, payload)

    # Persist kerf override if provided.
    if payload.get("kerf_mm") is not None and payload["kerf_mm"] != wo.kerf_mm:
        wo.kerf_mm = payload["kerf_mm"]
        wo.full_clean()
        wo.save(update_fields=["kerf_mm"])

    kerf_mm: Decimal = wo.kerf_mm or Decimal("0")

    # Group placements by TaskLine (existing) vs by Part (auto-create needed).
    placements_by_task: dict[int, list[dict]] = defaultdict(list)
    placements_by_part: dict[int, list[dict]] = defaultdict(list)
    for line in payload["lines"]:
        for p in line["placements"]:
            if p.get("task_line_id") is not None:
                placements_by_task[p["task_line_id"]].append(p)
            else:
                placements_by_part[p["part_id"]].append(p)

    # Wipe плану перед перебудовою. PROTECT-FK order: placements → CPL → issue/output.
    WorkOrderCutPlanPlacement.objects.filter(cut_plan_line__work_order=wo).delete()
    WorkOrderCutPlanLine.objects.filter(work_order=wo).delete()
    WorkOrderIssueLine.objects.filter(work_order=wo).delete()
    WorkOrderOutputLine.objects.filter(work_order=wo).delete()

    # Auto-sync existing TaskLines: set quantity = count(placements з цим task_line_id).
    existing_tasks: dict[int, WorkOrderTaskLine] = {
        tl.id: tl for tl in wo.task_lines.select_related("part", "operation").all()
    }
    for tl_id, ps in placements_by_task.items():
        tl = existing_tasks.get(tl_id)
        if tl is None:
            continue
        new_qty = _part_count(ps)
        if tl.quantity != new_qty:
            tl.quantity = new_qty
            tl._change_reason = "cut-plan-edit"  # type: ignore[attr-defined]
            tl.save(update_fields=["quantity"])

    # Auto-create TaskLines for parts present у placements але без TaskLine.
    from apps.workorders.models import Operation

    default_op = (
        Operation.objects.filter(work_order_types__contains=["cutter"]).order_by("id").first()
    )
    if placements_by_part and default_op is None:
        from django.core.exceptions import ValidationError

        raise ValidationError(
            {"lines": ["Жодної операції для cutter — не можу автостворити TaskLine."]}
        )
    new_task_ids_by_part: dict[int, int] = {}
    if placements_by_part:
        from apps.bom.models import Part

        for part_id, ps in placements_by_part.items():
            part_obj = Part.objects.get(pk=part_id)
            tl = WorkOrderTaskLine(
                work_order=wo,
                part=part_obj,
                operation=default_op,
                quantity=_part_count(ps),
                norm_hours_per_unit=Decimal("1.00"),
            )
            tl.full_clean()
            tl._change_reason = "cut-plan-edit-autocreate"  # type: ignore[attr-defined]
            tl.save()
            new_task_ids_by_part[part_id] = tl.id

    # Build IssueLines: aggregate lot pieces by lot_id; one per remnant MSI.
    lot_usage: dict[int, int] = defaultdict(int)
    msi_used: list[int] = []
    for line in payload["lines"]:
        if line.get("source_material_stock_lot_id") is not None:
            lot_usage[line["source_material_stock_lot_id"]] += 1
        else:
            msi_used.append(line["source_material_stock_item_id"])

    issue_objs: list[WorkOrderIssueLine] = []
    for lot_id, count in lot_usage.items():
        issue_objs.append(
            WorkOrderIssueLine(work_order=wo, material_stock_lot_id=lot_id, quantity=count)
        )
    for msi_id in msi_used:
        issue_objs.append(
            WorkOrderIssueLine(work_order=wo, material_stock_item_id=msi_id, quantity=1)
        )
    for issue_obj in issue_objs:
        issue_obj.full_clean()
    WorkOrderIssueLine.objects.bulk_create(issue_objs)

    # Build OutputLines — лише для тасків з принаймні одним placement.
    tasks_in_plan: set[int] = set(placements_by_task.keys()) | set(new_task_ids_by_part.values())
    output_objs: list[WorkOrderOutputLine] = []
    task_line_objs = list(
        wo.task_lines.select_related("part").filter(id__in=tasks_in_plan).order_by("id")
    )
    for tl in task_line_objs:
        output_objs.append(WorkOrderOutputLine(work_order=wo, part=tl.part, quantity=tl.quantity))
    for output_obj in output_objs:
        output_obj.full_clean()
    created_outputs = WorkOrderOutputLine.objects.bulk_create(output_objs)
    output_id_by_task: dict[int, int] = {
        tl.id: created_outputs[i].id for i, tl in enumerate(task_line_objs)
    }

    # Build CPLs.
    cpl_objs: list[WorkOrderCutPlanLine] = []
    for line in payload["lines"]:
        placements = line["placements"]
        distinct_tasks: set[int | None] = set()
        for p in placements:
            placement_tl: int | None = p.get("task_line_id") or new_task_ids_by_part.get(
                p["part_id"]
            )
            distinct_tasks.add(placement_tl)
        task_fk: int | None = (
            next(iter(distinct_tasks))
            if len(distinct_tasks) == 1 and None not in distinct_tasks
            else None
        )
        output_fk: int | None = output_id_by_task.get(task_fk) if task_fk is not None else None
        total_seg = sum(p["length_mm"] for p in placements)
        cpl_objs.append(
            WorkOrderCutPlanLine(
                work_order=wo,
                source_material_stock_lot_id=line.get("source_material_stock_lot_id"),
                source_material_stock_item_id=line.get("source_material_stock_item_id"),
                task_line_id=task_fk,
                output_line_id=output_fk,
                source_length_mm=line["source_length_mm"],
                segment_length_mm=total_seg,
                kerf_mm=kerf_mm,
                remnant_length_mm=line.get("remnant_length_mm"),
                scrap_length_mm=line.get("scrap_length_mm"),
                sort_order=line["sort_order"],
            )
        )
    for cpl_obj in cpl_objs:
        cpl_obj.full_clean()
    created_cpls = WorkOrderCutPlanLine.objects.bulk_create(cpl_objs)

    # Build Placements.
    from apps.bom.models import Part

    placement_objs: list[WorkOrderCutPlanPlacement] = []
    part_ids = {p["part_id"] for line in payload["lines"] for p in line["placements"]}
    parts_cache: dict[int, Part] = {
        p.id: p for p in Part.objects.select_related("material").filter(id__in=part_ids)
    }

    for line, created_cpl in zip(payload["lines"], created_cpls, strict=True):
        for p in line["placements"]:
            tl_id_opt = p.get("task_line_id") or new_task_ids_by_part.get(p["part_id"])
            assert tl_id_opt is not None  # all placements map to a task by here
            tl_id = tl_id_opt
            output_id = output_id_by_task[tl_id]
            part = parts_cache[p["part_id"]]
            placement_objs.append(
                WorkOrderCutPlanPlacement(
                    cut_plan_line_id=created_cpl.id,
                    task_line_id=tl_id,
                    output_line_id=output_id,
                    part_id=p["part_id"],
                    part_code_snapshot=part.code,
                    part_length_mm=p["length_mm"],
                    is_join_segment=p["is_join_segment"],
                    sort_order=p["sort_order"],
                )
            )
    for placement_obj in placement_objs:
        placement_obj.full_clean()
    WorkOrderCutPlanPlacement.objects.bulk_create(placement_objs)

    return _build_result(wo)


def _build_result(wo: WorkOrder) -> dict:
    wo.refresh_from_db()
    total_scrap = 0
    total_remnant = 0
    total_joins = 0
    materials_planned: list[dict] = []
    by_material: dict[int, dict] = defaultdict(
        lambda: {
            "msi_used": 0,
            "parts_cut": 0,
            "scrap_total_mm": 0,
            "remnant_total_mm": 0,
            "joins_used": 0,
        }
    )
    for cpl in (
        wo.cut_plan_lines.select_related(
            "source_material_stock_lot",
            "source_material_stock_item",
        )
        .prefetch_related("placements")
        .all()
    ):
        # Determine material_id from source.
        mat_id: int | None = None
        if cpl.source_material_stock_lot_id is not None:
            assert cpl.source_material_stock_lot is not None  # FK loaded via select_related
            mat_id = cpl.source_material_stock_lot.material_id
        elif cpl.source_material_stock_item_id is not None:
            assert cpl.source_material_stock_item is not None  # FK loaded via select_related
            mat_id = cpl.source_material_stock_item.material_id
        if mat_id is None:
            continue
        agg = by_material[mat_id]
        if cpl.source_material_stock_item_id is not None:
            agg["msi_used"] += 1
        for p in cpl.placements.all():
            agg["parts_cut"] += 1
            if p.is_join_segment:
                agg["joins_used"] += 1
                total_joins += 1
        if cpl.scrap_length_mm:
            agg["scrap_total_mm"] += cpl.scrap_length_mm
            total_scrap += cpl.scrap_length_mm
        if cpl.remnant_length_mm:
            agg["remnant_total_mm"] += cpl.remnant_length_mm
            total_remnant += cpl.remnant_length_mm

    from apps.catalog.models import Material

    code_by_id = {m.id: m.code for m in Material.objects.filter(id__in=by_material.keys())}
    for mid, agg in sorted(by_material.items()):
        materials_planned.append(
            {
                "material_id": mid,
                "material_code": code_by_id.get(mid, ""),
                **agg,
                # `joins_used` per material counts both halves; halve for reporting.
                "joins_used": agg["joins_used"] // 2,
            }
        )

    return {
        "work_order_id": wo.id,
        "created": {
            "issue_lines": wo.issue_lines.count(),
            "output_lines": wo.output_lines.count(),
            "cut_plan_lines": wo.cut_plan_lines.count(),
            "placements": sum(c.placements.count() for c in wo.cut_plan_lines.all()),
            "return_lines": 0,  # Phase 12.5: ReturnLines moved to GoodsReceipt
        },
        "stats": {
            "materials_planned": materials_planned,
            "total_scrap_mm": total_scrap,
            "total_remnant_mm": total_remnant,
            "total_joins_used": total_joins // 2,
        },
    }
