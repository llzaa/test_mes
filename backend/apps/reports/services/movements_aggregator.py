from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

from apps.reports.schemas import GroupType, Preset, StockMovementsRow

if TYPE_CHECKING:
    from collections.abc import Mapping

    from apps.reports.services.movements_source import MovementEvent

# Drill-down URL templates per document_type.
DRILL_URL_TEMPLATES: dict[str, str] = {
    "StockReceipt": "/stock-receipts/{id}",
    "GoodsReceipt": "/goods-receipts/{id}",
    "Transfer": "/transfers/{id}",
    "MaterialIssueNote": "/material-issues/{id}",
}


def _drill_url(document_type: str, document_id: int) -> str:
    return DRILL_URL_TEMPLATES[document_type].format(id=document_id)


_KIND_TO_GROUP_TYPE: dict[str, GroupType] = {
    "material_raw": "material",
    "material_remnant": "material",
    "part": "part",
    "assembly": "assembly",
}


def _kind_to_group_type(kind: str) -> GroupType:
    return _KIND_TO_GROUP_TYPE[kind]


def _collapse_sole_ungrouped(groups: Mapping[int | None, object]) -> bool:
    """True коли єдина група — безгруповий кошик (g_id=None).

    Такий рядок групи лише дублює підсумки батька, тож його пропускаємо й
    піднімаємо елементи на рівень вище. Якщо є хоч одна іменована група —
    «(без групи)» стає осмисленим сусідом і лишається.
    """
    return len(groups) == 1 and None in groups


def _agg_unit(units: set[str | None]) -> str | None:
    """If all underlying events share one unit, expose it. Else None."""
    clean = {u for u in units if u is not None}
    if len(clean) == 1:
        return clean.pop()
    return None


def _closing_for_events(
    events: list[MovementEvent],
    closing_by_item: dict[tuple[str, int, int], int],
) -> int:
    """Sum closing balances for distinct (item_kind, item_id, warehouse_id) keys in events."""
    seen: set[tuple[str, int, int]] = set()
    total = 0
    for e in events:
        key = (e.item_kind, e.item_id, e.warehouse_id)
        if key not in seen:
            seen.add(key)
            total += closing_by_item.get(key, 0)
    return total


def _summary_row(
    *,
    level: int,
    group_type: GroupType,
    group_id: int | None,
    label: str,
    events: list[MovementEvent],
    closing_by_item: dict[tuple[str, int, int], int] | None = None,
    closing_override: int | None = None,
) -> StockMovementsRow:
    receipt = sum((e.qty_delta for e in events if e.qty_delta > 0), 0)
    issue = sum((-e.qty_delta for e in events if e.qty_delta < 0), 0)
    if closing_override is not None:
        closing = closing_override
    elif closing_by_item is not None:
        closing = _closing_for_events(events, closing_by_item)
    else:
        closing = receipt - issue
    # ОСВ-форма: опочаток = закінець − обороти періоду. closing рахується
    # epoch→period_to, turnover = (receipt − issue) у вікні, тож різниця дає
    # залишок на період_from-1 без жодного зайвого запиту.
    opening = closing - (receipt - issue)
    return StockMovementsRow(
        level=level,
        group_type=group_type,
        group_id=group_id,
        label=label,
        unit_code=_agg_unit({e.unit_code for e in events}),
        opening_balance=Decimal(opening),
        receipt_qty=Decimal(receipt),
        issue_qty=Decimal(issue),
        closing_balance=Decimal(closing),
        drill_url=None,
    )


def _document_row(ev: MovementEvent, *, level: int) -> StockMovementsRow:
    return StockMovementsRow(
        level=level,
        group_type="document",
        group_id=ev.document_id,
        label=f"{ev.document_number} від {ev.document_date.strftime('%d.%m.%Y')}",
        unit_code=ev.unit_code,
        opening_balance=Decimal(0),
        receipt_qty=Decimal(max(ev.qty_delta, 0)),
        issue_qty=Decimal(max(-ev.qty_delta, 0)),
        closing_balance=Decimal(ev.qty_delta),
        drill_url=_drill_url(ev.document_type, ev.document_id),
    )


def _build_idle_events(
    preset: Preset,
    period_events: list[MovementEvent],
    closing_by_item: dict[tuple[str, int, int], int] | None,
    closing_by_project_item: dict[tuple[int | None, str, int, int], int] | None,
    closing_events: list[MovementEvent],
) -> list[MovementEvent]:
    """Синтетичні нульові події для позицій із залишком, але БЕЗ руху у вікні.

    ОСВ показує лежачий запас (Опочаток=Закінець, 0 обороту). Дерево будується з
    `period_events`; idle-позиції додаються як qty_delta=0 події (носії залишку),
    щоб summary-рядки й підсумки включали їх. Метадані (group/unit/project) —
    з `closing_events` (рухи epoch→period_to, що вже на руках).
    """
    if not closing_events:
        return []

    by_project = preset == "by_project"
    closing_map = closing_by_project_item if by_project else closing_by_item
    if not closing_map:
        return []

    # Представник на кожен placement-ключ (для group_id/unit/project + doc-полів).
    rep: dict[tuple, MovementEvent] = {}
    period_keys: set[tuple] = set()
    if by_project:
        for e in closing_events:
            rep.setdefault((e.project_id, e.item_kind, e.item_id, e.warehouse_id), e)
        period_keys = {
            (e.project_id, e.item_kind, e.item_id, e.warehouse_id) for e in period_events
        }
    else:
        for e in closing_events:
            rep.setdefault((e.item_kind, e.item_id, e.warehouse_id), e)
        period_keys = {(e.item_kind, e.item_id, e.warehouse_id) for e in period_events}

    idle: list[MovementEvent] = []
    for key, balance in closing_map.items():
        if balance == 0 or key in period_keys:
            continue
        representative = rep.get(key)
        if representative is None:
            continue
        idle.append(replace(representative, qty_delta=0, is_synthetic=True))
    return idle


def aggregate_by_preset(
    events: list[MovementEvent],
    *,
    preset: Preset,
    warehouse_labels: dict[int, str],
    project_labels: dict[int, str],
    group_labels: dict[int | None, str],
    item_labels: dict[tuple[str, int], str],
    closing_by_item: dict[tuple[str, int, int], int] | None = None,
    closing_by_project_item: dict[tuple[int | None, str, int, int], int] | None = None,
    closing_events: list[MovementEvent] | None = None,
) -> list[StockMovementsRow]:
    # Долучаємо idle-stock носії залишку (порожній список → поведінка без них).
    combined = events + _build_idle_events(
        preset, events, closing_by_item, closing_by_project_item, closing_events or []
    )
    if preset == "by_warehouse":
        return _aggregate_by_warehouse(
            combined, warehouse_labels, group_labels, item_labels, closing_by_item
        )
    if preset == "by_material":
        return _aggregate_by_material(
            combined, warehouse_labels, group_labels, item_labels, closing_by_item
        )
    if preset == "by_project":
        return _aggregate_by_project(
            combined,
            warehouse_labels,
            project_labels,
            group_labels,
            item_labels,
            closing_by_item,
            closing_by_project_item,
        )
    raise NotImplementedError(f"Preset {preset!r} not yet implemented")


def _aggregate_by_project(
    events: list[MovementEvent],
    warehouse_labels: dict[int, str],
    project_labels: dict[int, str],
    group_labels: dict[int | None, str],
    item_labels: dict[tuple[str, int], str],
    closing_by_item: dict[tuple[str, int, int], int] | None = None,
    closing_by_project_item: dict[tuple[int | None, str, int, int], int] | None = None,
) -> list[StockMovementsRow]:
    """Hierarchy: project → warehouse → group → item → document.

    `project_id=None` events bucket under "Без проєкту" at the end.

    When `closing_by_project_item` is provided, closing balances are scoped per
    project, preventing double-counting when multiple projects share the same
    material+warehouse pair.
    """
    tree: dict[
        int | None,
        dict[int, dict[int | None, dict[tuple[str, int], list[MovementEvent]]]],
    ] = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(list))))
    for ev in events:
        tree[ev.project_id][ev.warehouse_id][ev.group_id][(ev.item_kind, ev.item_id)].append(ev)

    # Sort projects: None last; named projects alphabetically by label.
    def _proj_sort_key(p: int | None) -> tuple[int, str]:
        if p is None:
            return (1, "")
        return (0, project_labels.get(p, ""))

    rows: list[StockMovementsRow] = []
    for p_id in sorted(tree.keys(), key=_proj_sort_key):
        warehouses = tree[p_id]

        # Compute project-level closing: sum of all item closings under this project.
        p_closing: int | None = None
        if closing_by_project_item is not None:
            p_closing = sum(
                closing_by_project_item.get((p_id, kind, item_id, wh_id), 0)
                for wh_id, groups in warehouses.items()
                for g_items in groups.values()
                for (kind, item_id) in g_items
            )

        p_events: list[MovementEvent] = [
            ev
            for groups in warehouses.values()
            for items in groups.values()
            for evs in items.values()
            for ev in evs
        ]
        rows.append(
            _summary_row(
                level=0,
                group_type="project",
                group_id=p_id,
                label=(project_labels.get(p_id, f"#{p_id}") if p_id is not None else "Без проєкту"),
                events=p_events,
                closing_by_item=closing_by_item if closing_by_project_item is None else None,
                closing_override=p_closing,
            )
        )
        for wh_id in sorted(
            warehouses.keys(),
            key=lambda i: warehouse_labels.get(i, ""),
        ):
            groups = warehouses[wh_id]

            # Compute warehouse-level closing: sum of all item closings in this warehouse.
            wh_closing: int | None = None
            if closing_by_project_item is not None:
                wh_closing = sum(
                    closing_by_project_item.get((p_id, kind, item_id, wh_id), 0)
                    for g_items in groups.values()
                    for (kind, item_id) in g_items
                )

            wh_events: list[MovementEvent] = [
                ev for items in groups.values() for evs in items.values() for ev in evs
            ]
            rows.append(
                _summary_row(
                    level=1,
                    group_type="warehouse",
                    group_id=wh_id,
                    label=warehouse_labels.get(wh_id, f"#{wh_id}"),
                    events=wh_events,
                    closing_by_item=closing_by_item if closing_by_project_item is None else None,
                    closing_override=wh_closing,
                )
            )
            # Згортаємо рівень групи у межах складу, якщо вона єдина і безгрупова.
            collapse_group = _collapse_sole_ungrouped(groups)
            item_level = 2 if collapse_group else 3
            for g_id in sorted(
                groups.keys(),
                key=lambda i: group_labels.get(i, "") if i is not None else "",
            ):
                items = groups[g_id]
                g_events: list[MovementEvent] = [ev for evs in items.values() for ev in evs]

                if not collapse_group:
                    # Compute group-level closing: sum of item closings in this group.
                    g_closing: int | None = None
                    if closing_by_project_item is not None:
                        g_closing = sum(
                            closing_by_project_item.get((p_id, kind, item_id, wh_id), 0)
                            for (kind, item_id) in items
                        )

                    rows.append(
                        _summary_row(
                            level=2,
                            group_type="nomenclature_group",
                            group_id=g_id,
                            label=(
                                group_labels.get(g_id, "(без групи)")
                                if g_id is not None
                                else "(без групи)"
                            ),
                            events=g_events,
                            closing_by_item=closing_by_item
                            if closing_by_project_item is None
                            else None,
                            closing_override=g_closing,
                        )
                    )
                for (kind, item_id), evs in sorted(
                    items.items(), key=lambda kv: item_labels.get(kv[0], "")
                ):
                    # Item-level closing: project-scoped lookup for this specific item.
                    item_closing: int | None = None
                    if closing_by_project_item is not None:
                        item_closing = closing_by_project_item.get((p_id, kind, item_id, wh_id), 0)

                    rows.append(
                        _summary_row(
                            level=item_level,
                            group_type=_kind_to_group_type(kind),
                            group_id=item_id,
                            label=item_labels.get((kind, item_id), f"#{item_id}"),
                            events=evs,
                            closing_by_item=closing_by_item
                            if closing_by_project_item is None
                            else None,
                            closing_override=item_closing,
                        )
                    )
                    for ev in sorted(
                        (e for e in evs if not e.is_synthetic),
                        key=lambda e: (e.document_date, e.document_id),
                    ):
                        rows.append(_document_row(ev, level=item_level + 1))
    return rows


def _aggregate_by_material(
    events: list[MovementEvent],
    warehouse_labels: dict[int, str],
    group_labels: dict[int | None, str],
    item_labels: dict[tuple[str, int], str],
    closing_by_item: dict[tuple[str, int, int], int] | None = None,
) -> list[StockMovementsRow]:
    """Hierarchy: group → item → warehouse → document."""
    tree: dict[int | None, dict[tuple[str, int], dict[int, list[MovementEvent]]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(list))
    )
    for ev in events:
        tree[ev.group_id][(ev.item_kind, ev.item_id)][ev.warehouse_id].append(ev)

    rows: list[StockMovementsRow] = []
    # Згортаємо рівень групи, якщо вона єдина і безгрупова (дублює корінь).
    collapse_group = _collapse_sole_ungrouped(tree)
    item_level = 0 if collapse_group else 1
    for g_id in sorted(
        tree.keys(),
        key=lambda i: group_labels.get(i, "") if i is not None else "",
    ):
        items = tree[g_id]
        g_events: list[MovementEvent] = [
            ev for whs in items.values() for evs in whs.values() for ev in evs
        ]
        if not collapse_group:
            rows.append(
                _summary_row(
                    level=0,
                    group_type="nomenclature_group",
                    group_id=g_id,
                    label=(
                        group_labels.get(g_id, "(без групи)") if g_id is not None else "(без групи)"
                    ),
                    events=g_events,
                    closing_by_item=closing_by_item,
                )
            )
        for (kind, item_id), warehouses in sorted(
            items.items(), key=lambda kv: item_labels.get(kv[0], "")
        ):
            item_events: list[MovementEvent] = [ev for evs in warehouses.values() for ev in evs]
            rows.append(
                _summary_row(
                    level=item_level,
                    group_type=_kind_to_group_type(kind),
                    group_id=item_id,
                    label=item_labels.get((kind, item_id), f"#{item_id}"),
                    events=item_events,
                    closing_by_item=closing_by_item,
                )
            )
            for wh_id, evs in sorted(
                warehouses.items(),
                key=lambda kv: warehouse_labels.get(kv[0], ""),
            ):
                rows.append(
                    _summary_row(
                        level=item_level + 1,
                        group_type="warehouse",
                        group_id=wh_id,
                        label=warehouse_labels.get(wh_id, f"#{wh_id}"),
                        events=evs,
                        closing_by_item=closing_by_item,
                    )
                )
                for ev in sorted(
                    (e for e in evs if not e.is_synthetic),
                    key=lambda e: (e.document_date, e.document_id),
                ):
                    rows.append(_document_row(ev, level=item_level + 2))
    return rows


def _aggregate_by_warehouse(
    events: list[MovementEvent],
    warehouse_labels: dict[int, str],
    group_labels: dict[int | None, str],
    item_labels: dict[tuple[str, int], str],
    closing_by_item: dict[tuple[str, int, int], int] | None = None,
) -> list[StockMovementsRow]:
    """Hierarchy: warehouse → group → material/part/assembly → document."""
    # tree: wh_id -> group_id -> (kind, item_id) -> list[MovementEvent]
    tree: dict[int, dict[int | None, dict[tuple[str, int], list[MovementEvent]]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(list))
    )
    for ev in events:
        tree[ev.warehouse_id][ev.group_id][(ev.item_kind, ev.item_id)].append(ev)

    rows: list[StockMovementsRow] = []
    for wh_id in sorted(tree.keys(), key=lambda i: warehouse_labels.get(i, "")):
        groups = tree[wh_id]
        wh_events: list[MovementEvent] = [
            ev for g in groups.values() for evs in g.values() for ev in evs
        ]
        rows.append(
            _summary_row(
                level=0,
                group_type="warehouse",
                group_id=wh_id,
                label=warehouse_labels.get(wh_id, f"#{wh_id}"),
                events=wh_events,
                closing_by_item=closing_by_item,
            )
        )

        # Згортаємо рівень групи, якщо вона єдина і безгрупова: такий рядок
        # лише дублює підсумки складу. Елементи піднімаються на рівень вище.
        collapse_group = _collapse_sole_ungrouped(groups)
        for g_id in sorted(
            groups.keys(),
            key=lambda i: group_labels.get(i, "") if i is not None else "",
        ):
            items = groups[g_id]
            g_events: list[MovementEvent] = [ev for evs in items.values() for ev in evs]
            if not collapse_group:
                rows.append(
                    _summary_row(
                        level=1,
                        group_type="nomenclature_group",
                        group_id=g_id,
                        label=(
                            group_labels.get(g_id, "(без групи)")
                            if g_id is not None
                            else "(без групи)"
                        ),
                        events=g_events,
                        closing_by_item=closing_by_item,
                    )
                )
            item_level = 1 if collapse_group else 2
            for (kind, item_id), evs in sorted(
                items.items(),
                key=lambda kv: item_labels.get(kv[0], ""),
            ):
                rows.append(
                    _summary_row(
                        level=item_level,
                        group_type=_kind_to_group_type(kind),
                        group_id=item_id,
                        label=item_labels.get((kind, item_id), f"#{item_id}"),
                        events=evs,
                        closing_by_item=closing_by_item,
                    )
                )
                for ev in sorted(
                    (e for e in evs if not e.is_synthetic),
                    key=lambda e: (e.document_date, e.document_id),
                ):
                    rows.append(_document_row(ev, level=item_level + 1))
    return rows
