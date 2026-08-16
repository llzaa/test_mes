"""Validators for `cutter_replace.replace_cut_plan` payload.

Mirrors `cutter_validators.validate_can_optimize` + adds payload-level
invariants since replace receives a user-built plan (FFD doesn't run).
"""

from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from apps.workorders.models import WorkOrderStatus, WorkOrderType

if TYPE_CHECKING:
    from apps.workorders.models import WorkOrder


def validate_can_replace(wo: WorkOrder) -> None:
    """Status + kind guards. Mirrors `validate_can_optimize` shape."""
    if wo.work_order_type != WorkOrderType.CUTTER:
        raise ValidationError({"kind": [_("Редагування плану доступне лише для нарядів різання.")]})
    if wo.status != WorkOrderStatus.DRAFT:
        raise ValidationError({"state": [_("Наряд не у статусі чернетки.")]})


def validate_replace_payload(wo: WorkOrder, payload: dict) -> None:
    """Holistic payload validation. Raises ValidationError з aggregated errors.

    Checks (per-CPL):
      - Exactly one source (XOR lot/msi).
      - Source actually exists and belongs to wo.project.
      - source_length_mm matches the source's physical length.
      - placement.part.material == source.material; placement.part.project == wo.project.
      - Σ placements.length + N*kerf + remnant + scrap == source_length_mm.
      - remnant + scrap not both set (both null OK).
      - sort_order — contiguous 0..N-1 (placements within CPL; CPLs in payload).
      - placement.is_join_segment=True only allowed when wo.allow_join_from_two.
      - Welded join count(WHERE is_join_segment AND task_line_id=X) == 2 across all CPLs.
      - placement.task_line_id (if non-null) belongs to wo.

    Source reuse:
      - Same source_material_stock_lot_id used in N CPLs → N ≤ MaterialStockLot.quantity.
      - Same source_material_stock_item_id used in only 1 CPL.
    """
    from apps.bom.models import Part
    from apps.inventory.models import MaterialStockItem, MaterialStockLot
    from apps.workorders.models import WorkOrderTaskLine

    errors: dict[str, list[str]] = defaultdict(list)
    lines: list[dict] = payload.get("lines", [])
    kerf_payload = payload.get("kerf_mm")
    kerf_mm = int(kerf_payload) if kerf_payload is not None else int(wo.kerf_mm or 0)
    allow_join = bool(wo.allow_join_from_two)

    # CPL sort_order contiguous 0..N-1.
    cpl_orders = sorted(line.get("sort_order", -1) for line in lines)
    if cpl_orders != list(range(len(lines))):
        errors["lines"].append(
            _("sort_order у CPL має бути 0..N-1 (отримано %(got)s).") % {"got": cpl_orders}
        )

    # Preload sources and parts referenced in payload to avoid N+1 queries.
    lot_ids = {
        line["source_material_stock_lot_id"]
        for line in lines
        if line.get("source_material_stock_lot_id") is not None
    }
    msi_ids = {
        line["source_material_stock_item_id"]
        for line in lines
        if line.get("source_material_stock_item_id") is not None
    }
    part_ids: set[int] = set()
    task_line_ids: set[int] = set()
    for line in lines:
        for p in line.get("placements", []):
            part_ids.add(p["part_id"])
            if p.get("task_line_id") is not None:
                task_line_ids.add(p["task_line_id"])

    lots = {
        lot.id: lot
        for lot in MaterialStockLot.objects.filter(id__in=lot_ids, is_deleted=False, quantity__gt=0)
    }
    msis = {
        msi.id: msi
        for msi in MaterialStockItem.objects.filter(
            id__in=msi_ids,
            is_deleted=False,
            status=MaterialStockItem.Status.AVAILABLE,
        )
    }
    parts = {p.id: p for p in Part.objects.filter(id__in=part_ids).select_related("material")}
    task_lines = {
        tl.id: tl for tl in WorkOrderTaskLine.objects.filter(id__in=task_line_ids, work_order=wo)
    }

    # Source reuse counter.
    lot_usage: dict[int, int] = defaultdict(int)
    msi_usage: dict[int, int] = defaultdict(int)

    # Welded-join group counter: (task_line_id) → count.
    join_groups: dict[int, int] = defaultdict(int)
    # New joins (task_line_id=None, auto-create path) grouped by part_id.
    new_join_groups: dict[int, int] = defaultdict(int)

    for line_idx, line in enumerate(lines):
        ctx = f"CPL[{line_idx}]"
        lot_id = line.get("source_material_stock_lot_id")
        msi_id = line.get("source_material_stock_item_id")

        # Source XOR.
        if (lot_id is None) == (msi_id is None):
            errors["lines"].append(
                _("%(ctx)s: exactly one source (lot або msi) має бути не-NULL.") % {"ctx": ctx}
            )
            continue

        # Resolve source.
        source_material_id: int | None = None
        source_length_actual: int = 0
        if lot_id is not None:
            lot = lots.get(lot_id)
            if lot is None:
                errors["lines"].append(
                    _("%(ctx)s: MaterialStockLot id=%(id)s не знайдено.")
                    % {"ctx": ctx, "id": lot_id}
                )
                continue
            if lot.project_id != wo.project_id:
                errors["lines"].append(
                    _("%(ctx)s: MaterialStockLot з іншого проєкту.") % {"ctx": ctx}
                )
            source_material_id = lot.material_id
            source_length_actual = lot.length_mm or 0
            lot_usage[lot_id] += 1
            if lot_usage[lot_id] > lot.quantity:
                errors["lines"].append(
                    _(
                        "%(ctx)s: MaterialStockLot id=%(id)s використано %(n)s разів, "
                        "а доступно тільки %(q)s."
                    )
                    % {
                        "ctx": ctx,
                        "id": lot_id,
                        "n": lot_usage[lot_id],
                        "q": lot.quantity,
                    }
                )
        else:
            assert msi_id is not None
            msi = msis.get(msi_id)
            if msi is None:
                errors["lines"].append(
                    _("%(ctx)s: MaterialStockItem id=%(id)s не знайдено.")
                    % {"ctx": ctx, "id": msi_id}
                )
                continue
            if msi.project_id != wo.project_id:
                errors["lines"].append(
                    _("%(ctx)s: MaterialStockItem з іншого проєкту.") % {"ctx": ctx}
                )
            source_material_id = msi.material_id
            source_length_actual = msi.length_mm
            msi_usage[msi_id] += 1
            if msi_usage[msi_id] > 1:
                errors["lines"].append(
                    _("%(ctx)s: MaterialStockItem id=%(id)s використано двічі (доступно 1).")
                    % {"ctx": ctx, "id": msi_id}
                )

        # source_length_mm matches.
        if line["source_length_mm"] != source_length_actual:
            errors["lines"].append(
                _("%(ctx)s: source_length_mm=%(p)s не співпадає з фізичним джерелом %(a)s.")
                % {
                    "ctx": ctx,
                    "p": line["source_length_mm"],
                    "a": source_length_actual,
                }
            )

        # remnant XOR scrap (both null OK).
        if line.get("remnant_length_mm") is not None and line.get("scrap_length_mm") is not None:
            errors["lines"].append(_("%(ctx)s: remnant і scrap взаємовиключні.") % {"ctx": ctx})

        # Placement sort_order contiguous.
        placements = line.get("placements", [])
        p_orders = sorted(p.get("sort_order", -1) for p in placements)
        if p_orders != list(range(len(placements))):
            errors["lines"].append(
                _("%(ctx)s: placement sort_order має бути 0..N-1.") % {"ctx": ctx}
            )

        # Per-placement material/project + join counter.
        seg_sum = 0
        for p_idx, p in enumerate(placements):
            p_ctx = f"{ctx}.placement[{p_idx}]"
            seg_sum += p["length_mm"]
            part = parts.get(p["part_id"])
            if part is None:
                errors["lines"].append(
                    _("%(ctx)s: Part id=%(id)s не знайдено.") % {"ctx": p_ctx, "id": p["part_id"]}
                )
                continue
            if source_material_id is not None and part.material_id != source_material_id:
                errors["lines"].append(
                    _("%(ctx)s: part.material id=%(pm)s ≠ source.material id=%(sm)s.")
                    % {
                        "ctx": p_ctx,
                        "pm": part.material_id,
                        "sm": source_material_id,
                    }
                )
            if part.project_id != wo.project_id:
                errors["lines"].append(_("%(ctx)s: part з іншого проєкту.") % {"ctx": p_ctx})
            if p.get("task_line_id") is not None:
                tl = task_lines.get(p["task_line_id"])
                if tl is None:
                    errors["lines"].append(
                        _("%(ctx)s: TaskLine id=%(id)s не належить наряду.")
                        % {"ctx": p_ctx, "id": p["task_line_id"]}
                    )
            if p.get("is_join_segment"):
                if not allow_join:
                    errors["lines"].append(
                        _("%(ctx)s: is_join_segment=True заборонено (allow_join_from_two=False).")
                        % {"ctx": p_ctx}
                    )
                if p.get("task_line_id") is not None:
                    join_groups[p["task_line_id"]] += 1
                else:
                    new_join_groups[p["part_id"]] += 1

        # Length conservation: Σ + N*kerf + remnant + scrap == source_length.
        tail = (line.get("remnant_length_mm") or 0) + (line.get("scrap_length_mm") or 0)
        expected = seg_sum + len(placements) * kerf_mm + tail
        if expected != line["source_length_mm"]:
            errors["lines"].append(
                _(
                    "%(ctx)s: Σplacements(%(s)s) + N*kerf(%(k)s*%(n)s) + tail(%(t)s) "
                    "= %(e)s, а source_length=%(sl)s."
                )
                % {
                    "ctx": ctx,
                    "s": seg_sum,
                    "k": kerf_mm,
                    "n": len(placements),
                    "t": tail,
                    "e": expected,
                    "sl": line["source_length_mm"],
                }
            )

    # Welded join count must be exactly 2 per task_line_id (or 0).
    for task_line_id, count in join_groups.items():
        if count != 2:
            errors["lines"].append(
                _(
                    "Зварене з'єднання task_line=%(tl)s: %(n)s placements з "
                    "is_join_segment=True (має бути рівно 2)."
                )
                % {"tl": task_line_id, "n": count}
            )
    # Same check for new joins (auto-create path, task_line_id=None).
    for part_id, count in new_join_groups.items():
        if count != 2:
            errors["lines"].append(
                _(
                    "Зварене з'єднання (нова деталь part_id=%(pid)s): %(n)s placements з "
                    "is_join_segment=True (має бути рівно 2)."
                )
                % {"pid": part_id, "n": count}
            )

    if errors:
        raise ValidationError(dict(errors))
