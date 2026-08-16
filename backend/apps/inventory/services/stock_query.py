from __future__ import annotations

from collections import defaultdict

from django.db.models import Q

from apps.inventory.models import MaterialStockItem, MaterialStockLot, StockItem


def query_stock_grouped(
    *,
    warehouse_ids: list[int] | None,
    item_types: list[str] | None,
    search: str | None,
    limit: int,
    offset: int,
    sort_by: str = "warehouse",
    sort_dir: str = "asc",
) -> dict:
    """K1-агрегований stock listing.

    Повертає dict {"total": int, "items": list[dict]}, де `items` —
    список груп `(item_type, code, warehouse_id, size_mm)` з сумарною
    кількістю AVAILABLE рядків з кожного з трьох джерел.

    Sort: `sort_by` ∈ {warehouse, code, name, quantity, size}, `sort_dir` ∈ {asc, desc}.
    """
    rows = _collect_rows(
        warehouse_ids=warehouse_ids,
        item_types=item_types,
        search=search,
    )
    sort_key_funcs = {
        "warehouse": lambda r: (
            r["warehouse_code"] or "",
            r["item_type"],
            r["code"],
            r["size_mm"] or 0,
        ),
        "code": lambda r: (r["code"], r["warehouse_code"] or ""),
        "name": lambda r: (r["name"], r["warehouse_code"] or ""),
        "quantity": lambda r: (r["quantity"], r["warehouse_code"] or "", r["code"]),
        "size": lambda r: (r["size_mm"] or 0, r["warehouse_code"] or "", r["code"]),
    }
    key_fn = sort_key_funcs.get(sort_by, sort_key_funcs["warehouse"])
    rows_sorted = sorted(rows, key=key_fn, reverse=(sort_dir == "desc"))
    total = len(rows_sorted)
    return {
        "total": total,
        "items": rows_sorted[offset : offset + limit],
    }


def _collect_rows(*, warehouse_ids, item_types, search) -> list[dict]:
    rows: list[dict] = []
    rows.extend(_stock_item_rows(warehouse_ids=warehouse_ids, item_types=item_types, search=search))
    rows.extend(
        _material_lot_rows(warehouse_ids=warehouse_ids, item_types=item_types, search=search)
    )
    rows.extend(_remnant_rows(warehouse_ids=warehouse_ids, item_types=item_types, search=search))
    return rows


def _stock_item_rows(*, warehouse_ids, item_types, search) -> list[dict]:
    if item_types is not None and not ({"part", "assembly"} & set(item_types)):
        return []
    qs = StockItem.objects.filter(status="available", is_deleted=False).select_related(
        "part", "assembly", "warehouse"
    )
    if warehouse_ids is not None:
        qs = qs.filter(warehouse_id__in=warehouse_ids)
    if item_types is not None:
        qs = qs.filter(item_kind__in=[t for t in item_types if t in ("part", "assembly")])
    if search:
        qs = qs.filter(
            Q(part__code__icontains=search)
            | Q(part__name__icontains=search)
            | Q(assembly__code__icontains=search)
            | Q(assembly__name__icontains=search)
        )

    buckets: dict[tuple, dict] = defaultdict(lambda: {"quantity": 0})
    for si in qs:
        catalog = si.part if si.item_kind == "part" else si.assembly
        if catalog is None:
            continue
        wh = si.warehouse
        key = (si.item_kind, catalog.code, si.warehouse_id, None)
        bucket = buckets[key]
        if bucket["quantity"] == 0:
            bucket.update(
                {
                    "key": f"{si.item_kind}:{catalog.code}:{si.warehouse_id or 0}:0",
                    "item_type": si.item_kind,
                    "code": catalog.code,
                    "name": catalog.name,
                    "size_mm": None,
                    "warehouse_id": si.warehouse_id,
                    "warehouse_code": wh.code if wh else None,
                    "warehouse_name": wh.name if wh else None,
                }
            )
        bucket["quantity"] += 1

    return list(buckets.values())


def _material_lot_rows(*, warehouse_ids, item_types, search) -> list[dict]:
    if item_types is not None and "material" not in item_types:
        return []
    qs = MaterialStockLot.objects.filter(quantity__gt=0).select_related("material", "warehouse")
    if warehouse_ids is not None:
        qs = qs.filter(warehouse_id__in=warehouse_ids)
    if search:
        qs = qs.filter(Q(material__code__icontains=search) | Q(material__name__icontains=search))

    buckets: dict[tuple, dict] = defaultdict(lambda: {"quantity": 0})
    for lot in qs:
        wh = lot.warehouse
        key = ("material", lot.material.code, lot.warehouse_id, lot.length_mm)
        bucket = buckets[key]
        if bucket["quantity"] == 0:
            bucket.update(
                {
                    "key": f"material:{lot.material.code}:{lot.warehouse_id or 0}:{lot.length_mm}",
                    "item_type": "material",
                    "code": lot.material.code,
                    "name": lot.material.name,
                    "size_mm": lot.length_mm,
                    "warehouse_id": lot.warehouse_id,
                    "warehouse_code": wh.code if wh else None,
                    "warehouse_name": wh.name if wh else None,
                }
            )
        bucket["quantity"] += lot.quantity

    return list(buckets.values())


def _remnant_rows(*, warehouse_ids, item_types, search) -> list[dict]:
    if item_types is not None and "remnant" not in item_types:
        return []
    qs = MaterialStockItem.objects.filter(status="available").select_related(
        "material", "warehouse"
    )
    if warehouse_ids is not None:
        qs = qs.filter(warehouse_id__in=warehouse_ids)
    if search:
        qs = qs.filter(Q(material__code__icontains=search) | Q(material__name__icontains=search))

    buckets: dict[tuple, dict] = defaultdict(lambda: {"quantity": 0})
    for msi in qs:
        wh = msi.warehouse
        key = ("remnant", msi.material.code, msi.warehouse_id, msi.length_mm)
        bucket = buckets[key]
        if bucket["quantity"] == 0:
            bucket.update(
                {
                    "key": f"remnant:{msi.material.code}:{msi.warehouse_id or 0}:{msi.length_mm}",
                    "item_type": "remnant",
                    "code": msi.material.code,
                    "name": msi.material.name,
                    "size_mm": msi.length_mm,
                    "warehouse_id": msi.warehouse_id,
                    "warehouse_code": wh.code if wh else None,
                    "warehouse_name": wh.name if wh else None,
                }
            )
        bucket["quantity"] += 1

    return list(buckets.values())


def warehouse_totals(*, item_types: list[str] | None, search: str | None) -> list[dict]:
    """Сумарна кількість на склад (для strip-bar chips).

    Включає псевдо-рядок з warehouse_id=None, warehouse_code="ALL" як перший.
    """
    rows = _collect_rows(warehouse_ids=None, item_types=item_types, search=search)
    per_wh: dict[int | None, dict] = {}
    total_all = 0
    for row in rows:
        wh_id = row["warehouse_id"]
        bucket = per_wh.setdefault(
            wh_id,
            {
                "warehouse_id": wh_id,
                "warehouse_code": row["warehouse_code"] or "—",
                "warehouse_name": row["warehouse_name"] or "—",
                "quantity": 0,
            },
        )
        bucket["quantity"] += row["quantity"]
        total_all += row["quantity"]

    totals = [
        {
            "warehouse_id": None,
            "warehouse_code": "ALL",
            "warehouse_name": "Усі",
            "quantity": total_all,
        }
    ]
    # warehouse_code завжди str (row[...] or "—"); str() — no-op для звуження типу.
    totals.extend(sorted(per_wh.values(), key=lambda t: str(t["warehouse_code"])))
    return totals


def type_totals(*, warehouse_ids: list[int] | None, search: str | None) -> list[dict]:
    """Сумарна кількість на тип позиції (для type-chips counts)."""
    rows = _collect_rows(warehouse_ids=warehouse_ids, item_types=None, search=search)
    per_type: dict[str, dict] = {}
    for row in rows:
        t = row["item_type"]
        bucket = per_type.setdefault(t, {"item_type": t, "quantity": 0, "groups": 0})
        bucket["quantity"] += row["quantity"]
        bucket["groups"] += 1
    # Ensure consistent ordering: material, remnant, part, assembly
    order = ["material", "remnant", "part", "assembly"]
    return sorted(
        per_type.values(),
        key=lambda x: order.index(x["item_type"]) if x["item_type"] in order else 999,
    )


def stock_summary(
    *,
    warehouse_ids: list[int] | None,
    item_types: list[str] | None,
    search: str | None,
) -> dict:
    """KPI summary за поточними filter-ами."""
    rows = _collect_rows(warehouse_ids=warehouse_ids, item_types=item_types, search=search)
    total_quantity = sum(r["quantity"] for r in rows)
    total_groups = len(rows)
    unique_codes = len({r["code"] for r in rows})

    # Biggest warehouse by sum(quantity)
    per_wh: dict[int | None, dict] = {}
    for row in rows:
        wh_id = row["warehouse_id"]
        bucket = per_wh.setdefault(
            wh_id,
            {
                "warehouse_id": wh_id,
                "warehouse_code": row["warehouse_code"] or "—",
                "warehouse_name": row["warehouse_name"] or "—",
                "quantity": 0,
            },
        )
        bucket["quantity"] += row["quantity"]

    biggest = max(per_wh.values(), key=lambda b: b["quantity"]) if per_wh else None

    return {
        "total_quantity": total_quantity,
        "total_groups": total_groups,
        "biggest_warehouse": biggest,
        "unique_codes": unique_codes,
    }
