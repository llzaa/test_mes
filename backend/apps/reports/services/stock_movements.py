"""Orchestrator for stock movements query."""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.utils import timezone as django_tz

if TYPE_CHECKING:
    from datetime import date

from apps.bom.models import Assembly, NomenclatureGroup, Part, Project
from apps.catalog.models import Material
from apps.reports.schemas import (
    ItemKind,
    PeriodOut,
    StockMovementsFilter,
    StockMovementsReportOut,
)
from apps.reports.services.movements_aggregator import aggregate_by_preset
from apps.reports.services.movements_source import (
    MovementEvent,
    extract_goodsreceipt_movements,
    extract_min_movements,
    extract_stockreceipt_movements,
    extract_transfer_movements,
)
from apps.warehouse.models import Warehouse


def query_movements(
    *,
    period_from: date | None,
    period_to: date,
    project_ids: list[int] | None = None,
    warehouse_ids: list[int] | None = None,
    item_kinds: list[ItemKind] | None = None,
    group_ids: list[int] | None = None,
) -> list[MovementEvent]:
    """Reconstruct stock movements from POSTED documents within period.

    Returns flat list of MovementEvent — one per (document_line, target).
    Per-source extraction will be added incrementally in Tasks 5-7.
    """
    common = {
        "period_from": period_from,
        "period_to": period_to,
        "project_ids": project_ids,
        "warehouse_ids": warehouse_ids,
        "item_kinds": item_kinds,
        "group_ids": group_ids,
    }
    events: list[MovementEvent] = []
    events.extend(
        extract_stockreceipt_movements(
            **common,  # type: ignore[arg-type]
        )
    )
    events.extend(
        extract_goodsreceipt_movements(
            **common,  # type: ignore[arg-type]
        )
    )
    events.extend(
        extract_transfer_movements(
            **common,  # type: ignore[arg-type]
        )
    )
    events.extend(
        extract_min_movements(
            **common,  # type: ignore[arg-type]
        )
    )
    return events


def _collect_labels(events: list[MovementEvent]) -> dict[str, object]:
    """Bulk-fetch human-readable labels for entities referenced in events."""
    wh_ids = {e.warehouse_id for e in events}
    proj_ids = {e.project_id for e in events if e.project_id is not None}
    group_ids_set = {e.group_id for e in events if e.group_id is not None}
    material_ids = {
        e.item_id for e in events if e.item_kind in ("material_raw", "material_remnant")
    }
    part_ids = {e.item_id for e in events if e.item_kind == "part"}
    assembly_ids = {e.item_id for e in events if e.item_kind == "assembly"}

    warehouse_labels: dict[int, str] = dict(
        Warehouse.objects.filter(id__in=wh_ids).values_list("id", "name")
    )
    project_labels: dict[int, str] = dict(
        Project.objects.filter(id__in=proj_ids).values_list("id", "name")
    )
    group_labels: dict[int | None, str] = dict(
        NomenclatureGroup.objects.filter(id__in=group_ids_set).values_list("id", "name")
    )

    item_labels: dict[tuple[str, int], str] = {}
    for mid, name in Material.objects.filter(id__in=material_ids).values_list("id", "name"):
        item_labels[("material_raw", mid)] = name
        item_labels[("material_remnant", mid)] = name
    for pid, code, name in Part.objects.filter(id__in=part_ids).values_list("id", "code", "name"):
        item_labels[("part", pid)] = f"{code} {name}"
    for aid, code, name in Assembly.objects.filter(id__in=assembly_ids).values_list(
        "id", "code", "name"
    ):
        item_labels[("assembly", aid)] = f"{code} {name}"

    return {
        "warehouse_labels": warehouse_labels,
        "project_labels": project_labels,
        "group_labels": group_labels,
        "item_labels": item_labels,
    }


def _closing_by_item(
    events: list[MovementEvent],
) -> dict[tuple[str, int, int], int]:
    """Return net qty_delta per (item_kind, item_id, warehouse_id) for all events.

    Used for full-history closing balance: caller passes all events from epoch
    up to period_to so the result reflects stock on hand at period end.
    """
    acc: dict[tuple[str, int, int], int] = {}
    for e in events:
        key = (e.item_kind, e.item_id, e.warehouse_id)
        acc[key] = acc.get(key, 0) + e.qty_delta
    return acc


def _closing_by_project_item(
    events: list[MovementEvent],
) -> dict[tuple[int | None, str, int, int], int]:
    """Return net qty_delta per (project_id, item_kind, item_id, warehouse_id).

    Used by by_project preset where closing must be scoped per project.
    Without this, multiple projects sharing the same material+warehouse would
    each see the combined closing total instead of their own.
    """
    acc: dict[tuple[int | None, str, int, int], int] = {}
    for e in events:
        key = (e.project_id, e.item_kind, e.item_id, e.warehouse_id)
        acc[key] = acc.get(key, 0) + e.qty_delta
    return acc


def generate_stock_movements_report(
    filt: StockMovementsFilter,
) -> StockMovementsReportOut:
    """Top-level composer: query → collect labels → aggregate → report."""
    period_events = query_movements(
        period_from=filt.period_from,
        period_to=filt.period_to,
        project_ids=filt.project_ids,
        warehouse_ids=filt.warehouse_ids,
        item_kinds=filt.item_kinds,
        group_ids=filt.group_ids,
    )
    closing_events = query_movements(
        period_from=None,
        period_to=filt.period_to,
        project_ids=filt.project_ids,
        warehouse_ids=filt.warehouse_ids,
        item_kinds=filt.item_kinds,
        group_ids=filt.group_ids,
    )
    closing_by_item_map = _closing_by_item(closing_events)
    closing_by_project_item_map = _closing_by_project_item(closing_events)
    # Лейбли з closing_events (надмножина period_events) — щоб idle-stock
    # позиції без руху у вікні теж мали назви складу/групи/номенклатури.
    labels = _collect_labels(closing_events)
    rows = aggregate_by_preset(
        period_events,
        preset=filt.preset,
        closing_by_item=closing_by_item_map,
        closing_by_project_item=closing_by_project_item_map,
        closing_events=closing_events,
        **labels,  # type: ignore[arg-type]
    )
    return StockMovementsReportOut(
        period=PeriodOut(**{"from": filt.period_from, "to": filt.period_to}),
        preset=filt.preset,
        rows=rows,
        generated_at=django_tz.now(),
    )
