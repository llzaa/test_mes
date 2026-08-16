from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import TYPE_CHECKING

from django.db import transaction

from apps.workorders.services.cutter_validators import (
    OptimizeDeficitError,
    SourceCandidate,
    build_deficit_payload,
    compute_available_sources,
    validate_can_optimize,
    validate_optimization_result,
)

if TYPE_CHECKING:
    from apps.core.models import User
    from apps.workorders.models import WorkOrder


# Iter 1 (ADR-0003): `_apply_cutter_post_effects` і `_reverse_cutter_post_effects`
# знесено разом з legacy direct-stock-write-at-WO-post шляхом. Cutter planner
# (`optimize`) і CutPlanLine/Placement моделі лишаються — це planning data,
# не stock effects.


# --- optimize() / planner ---------------------------------------------------
#
# Greenfield FFD cutter planner. Entry point is `optimize(wo, user)`.
# See `docs/superpowers/specs/2026-04-23-phase-8-cutter-planner-design.md`
# for the algorithm and data-flow contract.


@dataclass
class PlannedSegment:
    task_line_id: int
    part_id: int
    part_code_snapshot: str
    part_length_mm: int
    is_join_segment: bool
    sort_order: int


@dataclass
class PlannedCutPlanLine:
    """One CPL = one consumed source piece.

    `source_kind` discriminates 'lot' (raw piece from MaterialStockLot) vs 'msi'
    (remnant). For lot pieces, `virtual_idx` tracks which slot — used for
    deterministic ordering only; persisting just sets `source_material_stock_lot`.
    """

    source_kind: str  # 'lot' or 'msi'
    source_id: int
    virtual_idx: int
    source_length_mm: int
    kerf_mm: Decimal
    segments: list[PlannedSegment]
    remnant_length_mm: int | None
    scrap_length_mm: int | None
    sort_order: int


@dataclass
class Plan:
    # Consumed lot pieces: lot_id → count (aggregated for IssueLine creation).
    issue_lot_pieces: dict[int, int] = field(default_factory=dict)
    # Consumed remnants: msi_id list (one IssueLine per remnant, quantity=1).
    issue_msi_ids: list[int] = field(default_factory=list)
    output_by_task_id: dict[int, int] = field(default_factory=dict)
    cut_plan_lines: list[PlannedCutPlanLine] = field(default_factory=list)
    # Returns (remnants generated): list of (source_kind, source_id, length_mm).
    returns: list[tuple[str, int, int]] = field(default_factory=list)
    joins_used: int = 0
    scrap_total_mm: int = 0
    remnant_total_mm: int = 0
    materials_touched: set[int] = field(default_factory=set)
    parts_cut_by_material: dict[int, int] = field(default_factory=dict)
    # Sources used by material — set of SourceKey-tuples for stats.
    sources_used_by_material: dict[int, set[tuple[str, int, int]]] = field(default_factory=dict)
    scrap_by_material: dict[int, int] = field(default_factory=dict)
    remnant_by_material: dict[int, int] = field(default_factory=dict)
    joins_by_material: dict[int, int] = field(default_factory=dict)


@dataclass
class _DeficitItem:
    material_id: int
    part_id: int
    part_code: str
    quantity: int


@transaction.atomic
def optimize(wo: WorkOrder, user: User) -> dict:
    """Greenfield FFD cutter planner.

    See design spec `docs/superpowers/specs/2026-04-23-phase-8-cutter-planner-design.md`.
    """
    from apps.workorders.models import WorkOrder as WorkOrderModel

    wo = WorkOrderModel.objects.select_for_update().get(pk=wo.pk)
    validate_can_optimize(wo)
    # validate_can_optimize ensures these three fields are non-None.
    assert wo.kerf_mm is not None
    assert wo.remnant_threshold_mm is not None
    assert wo.allow_join_from_two is not None

    # Full replace: any previous planner output is removed before re-planning.
    wo.cut_plan_lines.all().delete()  # CASCADE placements
    wo.issue_lines.all().delete()
    wo.output_lines.all().delete()

    plan = Plan()
    deficits: list[_DeficitItem] = []

    # Group tasks by material, processed in deterministic material_id ASC order.
    groups: dict[int, list] = {}
    for tl in wo.task_lines.select_related("part__material").order_by("id"):
        assert tl.part is not None
        groups.setdefault(tl.part.material_id, []).append(tl)

    for material_id in sorted(groups.keys()):
        tasks = groups[material_id]
        sources = compute_available_sources(wo, material_id)
        material_plan, material_deficits = _plan_material_group(
            tasks,
            sources,
            kerf_mm=int(wo.kerf_mm),
            remnant_threshold_mm=wo.remnant_threshold_mm,
            allow_join_from_two=wo.allow_join_from_two,
            cpl_sort_offset=len(plan.cut_plan_lines),
        )
        _merge_material_plan(plan, material_plan, material_id)
        deficits.extend(material_deficits)

    if deficits:
        grouped: dict[int, dict] = {}
        for d in deficits:
            g = grouped.setdefault(d.material_id, {"parts": {}})
            p = g["parts"].setdefault(
                d.part_id,
                {"part_id": d.part_id, "part_code": d.part_code, "quantity": 0},
            )
            p["quantity"] += d.quantity
        payload = []
        for mid, g in grouped.items():
            parts_list = list(g["parts"].values())
            missing = sum(p["quantity"] * _lookup_part_length(wo, p["part_id"]) for p in parts_list)
            payload.append(
                {
                    "material_id": mid,
                    "material_code": _lookup_material_code(wo, mid),
                    "missing_length_mm": missing,
                    "parts": parts_list,
                }
            )
        raise OptimizeDeficitError(build_deficit_payload(payload))

    _persist_plan(wo, plan, kerf_mm=wo.kerf_mm)
    validate_optimization_result(wo)

    return _build_result(wo, plan)


def _lookup_part_length(wo: WorkOrder, part_id: int) -> int:
    from apps.bom.models import Part

    return Part.objects.values_list("length_mm", flat=True).get(pk=part_id) or 0


def _lookup_material_code(wo: WorkOrder, material_id: int) -> str:
    from apps.catalog.models import Material

    return Material.objects.values_list("code", flat=True).get(pk=material_id)


def _plan_material_group(
    tasks,
    sources: list[SourceCandidate],
    *,
    kerf_mm: int,
    remnant_threshold_mm: int,
    allow_join_from_two: bool,
    cpl_sort_offset: int,
) -> tuple[Plan, list[_DeficitItem]]:
    """FFD within a single material group.

    Works with mixed sources — remnant MSIs + lazy-exploded virtual lot pieces.
    Each `SourceCandidate` is a bin (a physical or virtual piece); FFD packs parts
    into bins. After planning, lot pieces with same `source_id` are aggregated
    into a single `WorkOrderIssueLine(material_stock_lot, quantity=N)` at persist time.
    """
    group_plan = Plan()
    deficits: list[_DeficitItem] = []

    # Expand tasks into a parts queue; FFD = longest part first.
    parts_entries = []
    for tl in tasks:
        for _i in range(tl.quantity):
            parts_entries.append((tl.part, tl))
    parts_entries.sort(key=lambda pe: pe[0].length_mm, reverse=True)

    # Indexed by SourceCandidate.key tuple.
    remaining: dict[tuple[str, int, int], int] = {s.key: s.length_mm for s in sources}
    cuts: dict[tuple[str, int, int], list[PlannedSegment]] = {s.key: [] for s in sources}
    by_key: dict[tuple[str, int, int], SourceCandidate] = {s.key: s for s in sources}

    for part, tl in parts_entries:
        fit_key = _find_first_fit(remaining, part.length_mm, kerf_mm, sources)
        if fit_key is not None:
            seg_sort = len(cuts[fit_key])
            cuts[fit_key].append(
                PlannedSegment(
                    task_line_id=tl.id,
                    part_id=part.id,
                    part_code_snapshot=part.code,
                    part_length_mm=part.length_mm,
                    is_join_segment=False,
                    sort_order=seg_sort,
                )
            )
            remaining[fit_key] -= part.length_mm + kerf_mm
            continue

        if allow_join_from_two:
            join = _try_join_from_two(part.length_mm, remaining, kerf_mm, sources)
            if join is not None:
                a_key, b_key, take_a, take_b = join
                cuts[a_key].append(
                    PlannedSegment(
                        task_line_id=tl.id,
                        part_id=part.id,
                        part_code_snapshot=part.code,
                        part_length_mm=take_a,
                        is_join_segment=True,
                        sort_order=len(cuts[a_key]),
                    )
                )
                cuts[b_key].append(
                    PlannedSegment(
                        task_line_id=tl.id,
                        part_id=part.id,
                        part_code_snapshot=part.code,
                        part_length_mm=take_b,
                        is_join_segment=True,
                        sort_order=len(cuts[b_key]),
                    )
                )
                remaining[a_key] -= take_a + kerf_mm
                remaining[b_key] -= take_b + kerf_mm
                group_plan.joins_used += 1
                continue

        deficits.append(
            _DeficitItem(
                material_id=part.material_id,
                part_id=part.id,
                part_code=part.code,
                quantity=1,
            )
        )

    # Build CPLs only for sources that have at least one cut.
    cpl_sort = cpl_sort_offset
    for src in sources:
        segs = cuts[src.key]
        if not segs:
            continue
        tail = remaining[src.key]
        cpl = PlannedCutPlanLine(
            source_kind=src.kind,
            source_id=src.source_id,
            virtual_idx=src.virtual_idx,
            source_length_mm=src.length_mm,
            kerf_mm=Decimal(kerf_mm),
            segments=segs,
            remnant_length_mm=None,
            scrap_length_mm=None,
            sort_order=cpl_sort,
        )
        cpl_sort += 1
        if tail >= remnant_threshold_mm:
            cpl.remnant_length_mm = tail
            group_plan.returns.append((src.kind, src.source_id, tail))
        elif tail > 0:
            cpl.scrap_length_mm = tail
        group_plan.cut_plan_lines.append(cpl)
        if src.kind == "lot":
            group_plan.issue_lot_pieces[src.source_id] = (
                group_plan.issue_lot_pieces.get(src.source_id, 0) + 1
            )
        else:
            group_plan.issue_msi_ids.append(src.source_id)

    # Planned output per task line (full task quantity when no deficit).
    for tl in tasks:
        group_plan.output_by_task_id[tl.id] = tl.quantity

    # by_key parameter unused; kept for parity with prior _find_first_fit signature.
    _ = by_key

    return group_plan, deficits


def _find_first_fit(
    remaining: dict[tuple[str, int, int], int],
    need_len: int,
    kerf_mm: int,
    sources: list[SourceCandidate],
) -> tuple[str, int, int] | None:
    """Return first source key (in sorted order) with remaining ≥ need_len + kerf_mm."""
    for s in sources:
        if remaining[s.key] >= need_len + kerf_mm:
            return s.key
    return None


def _try_join_from_two(
    need_len: int,
    remaining: dict[tuple[str, int, int], int],
    kerf_mm: int,
    sources: list[SourceCandidate],
) -> tuple[tuple[str, int, int], tuple[str, int, int], int, int] | None:
    """Exactly-2-piece fallback — pick pair with min waste, tie-break (a_key, b_key) ASC."""
    candidates = [(s.key, remaining[s.key]) for s in sources if remaining[s.key] > kerf_mm]
    best: tuple[tuple[str, int, int], tuple[str, int, int], int, int, int] | None = None
    for i in range(len(candidates)):
        for j in range(i + 1, len(candidates)):
            a_key, a_rem = candidates[i]
            b_key, b_rem = candidates[j]
            a_use = a_rem - kerf_mm
            b_use = b_rem - kerf_mm
            if a_use + b_use < need_len:
                continue
            if a_use >= b_use:
                take_a = min(a_use, need_len)
                take_b = need_len - take_a
            else:
                take_b = min(b_use, need_len)
                take_a = need_len - take_b
            waste = (a_use - take_a) + (b_use - take_b)
            if (
                best is None
                or waste < best[4]
                or (waste == best[4] and (a_key, b_key) < (best[0], best[1]))
            ):
                best = (a_key, b_key, take_a, take_b, waste)
    if best is None:
        return None
    return best[0], best[1], best[2], best[3]


def _merge_material_plan(plan: Plan, material_plan: Plan, material_id: int) -> None:
    plan.cut_plan_lines.extend(material_plan.cut_plan_lines)
    # Merge lot piece counts (per lot_id) and remnant msi_id lists.
    for lot_id, cnt in material_plan.issue_lot_pieces.items():
        plan.issue_lot_pieces[lot_id] = plan.issue_lot_pieces.get(lot_id, 0) + cnt
    plan.issue_msi_ids.extend(material_plan.issue_msi_ids)
    plan.output_by_task_id.update(material_plan.output_by_task_id)
    plan.returns.extend(material_plan.returns)
    plan.joins_used += material_plan.joins_used
    plan.materials_touched.add(material_id)
    sources_used: set[tuple[str, int, int]] = set()
    for cpl in material_plan.cut_plan_lines:
        sources_used.add((cpl.source_kind, cpl.source_id, cpl.virtual_idx))
    plan.sources_used_by_material[material_id] = sources_used
    plan.joins_by_material[material_id] = material_plan.joins_used
    parts = 0
    scrap = 0
    remnant = 0
    for cpl in material_plan.cut_plan_lines:
        parts += len(cpl.segments)
        scrap += cpl.scrap_length_mm or 0
        remnant += cpl.remnant_length_mm or 0
    plan.parts_cut_by_material[material_id] = parts
    plan.scrap_by_material[material_id] = scrap
    plan.remnant_by_material[material_id] = remnant
    plan.scrap_total_mm += scrap
    plan.remnant_total_mm += remnant


def _persist_plan(wo: WorkOrder, plan: Plan, *, kerf_mm) -> None:
    """Persist the in-memory plan in FK order.

    Post-Phase 11.5: IssueLines now aggregate by lot (one line per `MaterialStockLot`
    with `quantity=N` pieces consumed), плюс one line per consumed remnant MSI
    (quantity=1). CPLs point to either `source_material_stock_lot` (lot piece)
    or `source_material_stock_item` (remnant).

    ADR-0003 Iter 1: planner лише обчислює predicted remnants у `plan.returns`
    (in-memory) для звітності. Реальні залишки фіксуються окремим документом
    `GoodsReceipt` з рядком `is_remnant=True`, який створює комірник після
    приймання з цеху.

    Uses `full_clean()` in a loop before each `bulk_create` so invariants
    are still enforced even though bulk_create bypasses them.
    """
    from apps.workorders.models import (
        WorkOrderCutPlanLine as CPLModel,
    )
    from apps.workorders.models import (
        WorkOrderCutPlanPlacement,
        WorkOrderIssueLine,
        WorkOrderOutputLine,
    )

    # 1. IssueLines — one per (lot, aggregated count) + one per remnant MSI.
    issue_objs = []
    for lot_id, count in plan.issue_lot_pieces.items():
        issue_objs.append(
            WorkOrderIssueLine(work_order=wo, material_stock_lot_id=lot_id, quantity=count)
        )
    for msi_id in plan.issue_msi_ids:
        issue_objs.append(
            WorkOrderIssueLine(work_order=wo, material_stock_item_id=msi_id, quantity=1)
        )
    for issue_obj in issue_objs:
        issue_obj.full_clean()
    WorkOrderIssueLine.objects.bulk_create(issue_objs)

    # 2. OutputLines — one per TaskLine in task-iteration order.
    task_by_id = {tl.id: tl for tl in wo.task_lines.select_related("part").all()}
    tasks_in_order = list(plan.output_by_task_id.keys())
    output_objs = [
        WorkOrderOutputLine(
            work_order=wo,
            part=task_by_id[tl_id].part,
            quantity=plan.output_by_task_id[tl_id],
        )
        for tl_id in tasks_in_order
    ]
    for output_obj in output_objs:
        output_obj.full_clean()
    created_outputs = WorkOrderOutputLine.objects.bulk_create(output_objs)
    tl_to_output = {tl_id: created_outputs[i].id for i, tl_id in enumerate(tasks_in_order)}

    # 3. CutPlanLines — source FK depends on `cpl.source_kind`.
    cpl_objs = []
    for cpl in plan.cut_plan_lines:
        distinct_tasks = {s.task_line_id for s in cpl.segments}
        distinct_outputs = {tl_to_output[tid] for tid in distinct_tasks}
        task_fk = cpl.segments[0].task_line_id if len(distinct_tasks) == 1 else None
        output_fk = (
            tl_to_output[cpl.segments[0].task_line_id] if len(distinct_outputs) == 1 else None
        )
        total_seg = sum(s.part_length_mm for s in cpl.segments)
        cpl_objs.append(
            CPLModel(
                work_order=wo,
                source_material_stock_lot_id=(cpl.source_id if cpl.source_kind == "lot" else None),
                source_material_stock_item_id=(cpl.source_id if cpl.source_kind == "msi" else None),
                task_line_id=task_fk,
                output_line_id=output_fk,
                source_length_mm=cpl.source_length_mm,
                segment_length_mm=total_seg,
                kerf_mm=kerf_mm,
                remnant_length_mm=cpl.remnant_length_mm,
                scrap_length_mm=cpl.scrap_length_mm,
                sort_order=cpl.sort_order,
            )
        )
    for cpl_obj in cpl_objs:
        cpl_obj.full_clean()
    created_cpls = CPLModel.objects.bulk_create(cpl_objs)

    # 4. Placements — iterate in matching order with created CPLs.
    placement_objs = []
    for cpl, created_cpl in zip(plan.cut_plan_lines, created_cpls, strict=True):
        for seg in cpl.segments:
            placement_objs.append(
                WorkOrderCutPlanPlacement(
                    cut_plan_line_id=created_cpl.id,
                    task_line_id=seg.task_line_id,
                    output_line_id=tl_to_output[seg.task_line_id],
                    part_id=seg.part_id,
                    part_code_snapshot=seg.part_code_snapshot,
                    part_length_mm=seg.part_length_mm,
                    is_join_segment=seg.is_join_segment,
                    sort_order=seg.sort_order,
                )
            )
    for placement_obj in placement_objs:
        placement_obj.full_clean()
    WorkOrderCutPlanPlacement.objects.bulk_create(placement_objs)

    # ADR-0003 Iter 1: predicted remnants не персистуються — лише `plan.returns`
    # (in-memory). Реальні залишки приходять через `GoodsReceipt` (is_remnant=True).


def _build_result(wo: WorkOrder, plan: Plan) -> dict:
    wo.refresh_from_db()
    materials = []
    for material_id in sorted(plan.materials_touched):
        materials.append(
            {
                "material_id": material_id,
                "material_code": _lookup_material_code(wo, material_id),
                "sources_used": len(plan.sources_used_by_material.get(material_id, set())),
                "parts_cut": plan.parts_cut_by_material.get(material_id, 0),
                "scrap_total_mm": plan.scrap_by_material.get(material_id, 0),
                "remnant_total_mm": plan.remnant_by_material.get(material_id, 0),
                "joins_used": plan.joins_by_material.get(material_id, 0),
            }
        )
    return {
        "work_order_id": wo.id,
        "created": {
            "issue_lines": wo.issue_lines.count(),
            "output_lines": wo.output_lines.count(),
            "cut_plan_lines": wo.cut_plan_lines.count(),
            "placements": sum(c.placements.count() for c in wo.cut_plan_lines.all()),
        },
        "stats": {
            "materials_planned": materials,
            "total_scrap_mm": plan.scrap_total_mm,
            "total_remnant_mm": plan.remnant_total_mm,
            "total_joins_used": plan.joins_used,
        },
    }
