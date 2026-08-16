from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from apps.inventory.models import (
    MaterialStockItem,
    MaterialStockLot,
)
from apps.workorders.models import WorkOrderStatus, WorkOrderType

if TYPE_CHECKING:
    from django.utils.functional import Promise

    from apps.workorders.models import WorkOrder


@dataclass(frozen=True)
class SourceCandidate:
    """One bin-packing candidate for cutter FFD — either a raw lot virtual piece
    or a per-piece remnant MSI.

    For `MaterialStockLot` (kind='lot'): lazy-exploded into N candidates with
    indices 0..(available_qty-1). Each candidate represents ONE physical piece
    (length=lot.length_mm). FFD treats them as fungible — the only thing that
    matters is which `lot.id` they came from, so we can later aggregate
    consumed pieces into a single `WorkOrderIssueLine(material_stock_lot, qty=N)`.

    For `MaterialStockItem` (kind='msi'): one candidate, `virtual_idx=0`.
    """

    kind: str  # 'lot' or 'msi'
    source_id: int
    virtual_idx: int  # 0-based; для msi завжди 0
    length_mm: int
    material_id: int

    @property
    def key(self) -> tuple[str, int, int]:
        return (self.kind, self.source_id, self.virtual_idx)


class OptimizeDeficitError(ValidationError):
    """Deficit during optimize — carries structured payload alongside message_dict.

    Django's ``ValidationError`` flattens nested dicts passed as error values, so
    storing the structured deficit list in ``message_dict["deficits"]`` is lossy.
    Tests and API layer access ``exc.deficits`` for the structured list; the
    ``message_dict["deficits"]`` entry still holds human-readable Ukrainian
    messages (one per material) so existing ``_map_validation_error_to_http``
    routing to 409 keeps working without changes.
    """

    def __init__(self, deficits: list[dict]) -> None:
        self.deficits = deficits
        messages = [
            _("Матеріал %(code)s: не вистачає %(mm)dмм.")
            % {"code": d["material_code"], "mm": d["missing_length_mm"]}
            for d in deficits
        ]
        super().__init__({"deficits": messages})


def validate_can_optimize(wo: WorkOrder) -> None:
    """Guard checks before `optimize()` runs.

    Raises ValidationError with key-set that distinguishes 400-vs-409 via
    `_map_validation_error_to_http` (keys 'state' and 'kind' NOT in state_conflict_keys
    set, so api layer uses explicit HttpError(409) for those — see api.py helpers).
    """
    if wo.work_order_type != WorkOrderType.CUTTER:
        raise ValidationError({"kind": [_("Оптимізація доступна лише для нарядів різання.")]})
    if wo.status != WorkOrderStatus.DRAFT:
        raise ValidationError({"state": [_("Наряд не у статусі чернетки.")]})
    missing: dict[str, list[str | Promise]] = {}
    if wo.kerf_mm is None:
        missing["kerf_mm"] = [_("Обов'язково для оптимізації.")]
    if wo.remnant_threshold_mm is None:
        missing["remnant_threshold_mm"] = [_("Обов'язково для оптимізації.")]
    if wo.allow_join_from_two is None:
        missing["allow_join_from_two"] = [_("Обов'язково для оптимізації.")]
    if missing:
        raise ValidationError(missing)
    task_lines = list(wo.task_lines.select_related("part").all())
    if not task_lines:
        raise ValidationError({"task_lines": [_("Наряд не має рядків завдання.")]})
    missing_lengths = [
        tl.part.code for tl in task_lines if tl.part is not None and tl.part.length_mm is None
    ]
    if missing_lengths:
        raise ValidationError(
            {
                "task_lines": [
                    _("Part '%(code)s' не має заповненої length_mm — оптимізація неможлива.")
                    % {"code": code}
                    for code in missing_lengths
                ]
            }
        )


def compute_available_msis(wo: WorkOrder, material_id: int) -> list[MaterialStockItem]:
    """Filter available remnant MSIs for given material: in-project, AVAILABLE,
    not deleted.

    Sort: (length_mm ASC, id ASC) — deterministic tie-break.

    Used by `compute_available_sources` (which combines this with raw lots).
    """
    qs = MaterialStockItem.objects.filter(
        project=wo.project,
        material_id=material_id,
        status=MaterialStockItem.Status.AVAILABLE,
        is_deleted=False,
    )
    return sorted(qs, key=lambda m: (m.length_mm, m.id))


def compute_available_raw_lots(wo: WorkOrder, material_id: int) -> list[MaterialStockLot]:
    """Filter available raw MaterialStockLots for the given material: in-project,
    not deleted, `quantity > 0`. Returns DB rows with `_available` attribute set
    to `quantity` (без віднімання резервацій — їх не існує per ADR-0001).
    """
    qs = MaterialStockLot.objects.filter(
        project=wo.project,
        material_id=material_id,
        is_deleted=False,
        quantity__gt=0,
    )
    out: list[MaterialStockLot] = []
    for lot in qs:
        if lot.length_mm is not None:
            lot._available = lot.quantity
            out.append(lot)
    # Deterministic order: length ASC, then id ASC.
    return sorted(out, key=lambda lt: (lt.length_mm or 0, lt.id))


def compute_available_sources(wo: WorkOrder, material_id: int) -> list[SourceCandidate]:
    """Combined source list for cutter FFD: remnants first, then raw-lot
    virtual pieces (lazy-exploded into N candidates per lot).

    Sort within each tier: length_mm ASC, then (source_id, virtual_idx) ASC —
    deterministic tie-break. Remnants come first because they're typically shorter
    and FFD prefers smallest-fit; this also keeps remnant inventory turning over.
    """
    candidates: list[SourceCandidate] = []
    # 1. Remnants (per-piece MSI).
    for msi in compute_available_msis(wo, material_id):
        candidates.append(
            SourceCandidate(
                kind="msi",
                source_id=msi.id,
                virtual_idx=0,
                length_mm=msi.length_mm,
                material_id=msi.material_id,
            )
        )
    # 2. Raw lot virtual pieces — explode `lot._available` into N candidates.
    for lot in compute_available_raw_lots(wo, material_id):
        available = getattr(lot, "_available", lot.quantity)
        for idx in range(available):
            candidates.append(
                SourceCandidate(
                    kind="lot",
                    source_id=lot.id,
                    virtual_idx=idx,
                    length_mm=lot.length_mm or 0,
                    material_id=lot.material_id,
                )
            )
    return candidates


def build_deficit_payload(
    deficits: list[dict],
) -> list[dict]:
    """Transform in-memory deficit list into JSON-serializable payload.

    Input shape: list of dicts with keys {material_id, material_code, missing_length_mm, parts}
      where parts is list of dicts {part_id, part_code, quantity}.
    Output: same shape (passthrough; placeholder for schema adapter later).
    """
    return deficits


def validate_optimization_result(wo: WorkOrder) -> None:
    """Cross-record invariant check after _persist_plan. Raises ValidationError on violation."""
    from apps.workorders.models import WorkOrderIssueLine  # noqa: F401

    errors: list[str] = []
    for cpl in wo.cut_plan_lines.prefetch_related("placements").all():
        placements = list(cpl.placements.all())
        kerf = int(cpl.kerf_mm)
        segs_sum = sum(p.part_length_mm for p in placements)
        tail = (cpl.remnant_length_mm or 0) + (cpl.scrap_length_mm or 0)
        if cpl.source_length_mm != segs_sum + kerf * len(placements) + tail:
            errors.append(f"C1 violated on CPL {cpl.id}")
        distinct_tasks = {p.task_line_id for p in placements}
        if len(distinct_tasks) > 1 and cpl.task_line_id is not None:
            errors.append(f"C2 violated on CPL {cpl.id}")
        if len(distinct_tasks) == 1 and cpl.task_line_id is None:
            errors.append(f"C2 violated on CPL {cpl.id}")
        distinct_outputs = {p.output_line_id for p in placements}
        if len(distinct_outputs) > 1 and cpl.output_line_id is not None:
            errors.append(f"C3 violated on CPL {cpl.id}")
        orders = sorted(p.sort_order for p in placements)
        if orders != list(range(len(placements))):
            errors.append(f"C7 violated on CPL {cpl.id}")

    # C4: duplicate source in IssueLines — keyed by (kind, id), only for non-NULL targets.
    sources_seen: list[tuple[str, int]] = []
    for il in wo.issue_lines.all():
        if il.material_stock_lot_id is not None:
            sources_seen.append(("lot", il.material_stock_lot_id))
        elif il.material_stock_item_id is not None:
            sources_seen.append(("msi", il.material_stock_item_id))
    if len(sources_seen) != len(set(sources_seen)):
        errors.append("C4 violated: duplicate source in IssueLines")

    cpl_orders = sorted(c.sort_order for c in wo.cut_plan_lines.all())
    if cpl_orders != list(range(len(cpl_orders))):
        errors.append("C9 violated: CPL sort_order not contiguous")

    # Phase 12.5: C10 (ReturnLine source must be present in IssueLines) видалено
    # разом з моделлю WorkOrderReturnLine.

    if errors:
        raise ValidationError({"invariants": errors})
