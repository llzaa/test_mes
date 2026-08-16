"""Per-project stock availability for Part/Assembly target dropdowns.

Two read-only computations used by the WO task-line add/edit UI:

  - `parts_availability(project_id, exclude_wo_id)` — for each Part in the
    project, sum available material lengths (mm). The pool has TWO sources:
      • `MaterialStockLot` (raw) — `quantity × length_mm`;
      • `MaterialStockItem` (remnants, status=available) — `length_mm` each.

  - `assemblies_availability(project_id, exclude_wo_id)` — for each Assembly,
    walk its (flat) BOM and compute `floor(min(stock_count / required_qty))`
    across components. Returns `null` for assemblies whose BOM contains a
    sub-assembly.

Без `StockReservation` (ADR-0001) — `exclude_wo_id` лишається в сигнатурі
для зворотної сумісності API, але реально не використовується. Stock-pool
просто читається напряму без віднімання резервацій.
"""

from __future__ import annotations

from django.db.models import Count, F, Sum

from apps.bom.models import Assembly, Part
from apps.inventory.models import (
    MaterialStockItem,
    MaterialStockLot,
    StockItem,
)


def parts_availability(project_id: int, *, exclude_wo_id: int | None = None) -> list[dict]:
    """Returns [{part_id, available_material_mm}, ...].

    Aggregates per-material across BOTH raw `MaterialStockLot` (qty × length)
    AND remnant `MaterialStockItem` (1 × length).
    """
    del exclude_wo_id  # noqa: ARG (kept for API compatibility)

    # 1. Raw lots — quantity × length_mm
    lot_totals = (
        MaterialStockLot.objects.filter(
            project_id=project_id,
            is_deleted=False,
            quantity__gt=0,
        )
        .values("material_id")
        .annotate(total_mm=Sum(F("quantity") * F("length_mm")))
    )

    # 2. Remnants — 1 × length_mm
    msi_totals = (
        MaterialStockItem.objects.filter(
            project_id=project_id,
            status=MaterialStockItem.Status.AVAILABLE,
            is_deleted=False,
        )
        .values("material_id")
        .annotate(total_mm=Sum("length_mm"))
    )

    by_material: dict[int, int] = {}
    for row in lot_totals:
        by_material[row["material_id"]] = by_material.get(row["material_id"], 0) + (
            row["total_mm"] or 0
        )
    for row in msi_totals:
        by_material[row["material_id"]] = by_material.get(row["material_id"], 0) + (
            row["total_mm"] or 0
        )

    # 3. Project to per-part view.
    parts = Part.objects.filter(project_id=project_id).values("id", "material_id")
    return [
        {
            "part_id": p["id"],
            "available_material_mm": by_material.get(p["material_id"], 0),
        }
        for p in parts
    ]


def parts_stock_by_warehouse(project_id: int) -> list[dict]:
    """Returns [{part_id, warehouses: [{warehouse_id, warehouse_code,
    warehouse_name, qty}, ...]}, ...].

    Доступні per-piece `StockItem(part)` проєкту, згруповані по складах — для
    колонки «Склад» у плані видачі наряду зварювальника (звідки FIFO візьме
    штуки на розхідний ордер). `warehouse` на StockItem NOT NULL.
    """
    rows = (
        StockItem.objects.filter(
            project_id=project_id,
            item_kind=StockItem.ItemKind.PART,
            is_deleted=False,
            status=StockItem.Status.AVAILABLE,
        )
        .values("part_id", "warehouse_id", "warehouse__code", "warehouse__name")
        .annotate(qty=Count("id"))
        .order_by("part_id", "warehouse__code")
    )
    by_part: dict[int, list[dict]] = {}
    for r in rows:
        by_part.setdefault(r["part_id"], []).append(
            {
                "warehouse_id": r["warehouse_id"],
                "warehouse_code": r["warehouse__code"],
                "warehouse_name": r["warehouse__name"],
                "qty": r["qty"],
            }
        )
    return [{"part_id": pid, "warehouses": whs} for pid, whs in by_part.items()]


def assemblies_availability(project_id: int, *, exclude_wo_id: int | None = None) -> list[dict]:
    """Returns [{assembly_id, max_buildable: int | None}, ...].

    `max_buildable=None` signals "BOM contains nested assembly — feature not
    supported, can't compute". `max_buildable=0` means BOM components have no
    free stock (or BOM is empty).
    """
    del exclude_wo_id  # noqa: ARG (kept for API compatibility)

    # 1. Per-piece: Count available pieces per part_id (single query).
    part_totals = (
        StockItem.objects.filter(
            project_id=project_id,
            item_kind=StockItem.ItemKind.PART,
            is_deleted=False,
            status=StockItem.Status.AVAILABLE,
        )
        .values("part_id")
        .annotate(total_qty=Count("id"))
    )
    by_part: dict[int, int] = {row["part_id"]: row["total_qty"] or 0 for row in part_totals}

    # 2. Walk each assembly's BOM.
    assemblies = Assembly.objects.filter(project_id=project_id).prefetch_related("components")
    out: list[dict] = []
    for asm in assemblies:
        components = list(asm.components.all())
        if any(c.component_assembly_id is not None for c in components):
            out.append({"assembly_id": asm.id, "max_buildable": None})
            continue
        if not components:
            out.append({"assembly_id": asm.id, "max_buildable": 0})
            continue
        per_unit = []
        for c in components:
            if c.component_part_id is None:
                continue
            stock = by_part.get(c.component_part_id, 0)
            per_unit.append(stock // c.quantity)
        out.append({"assembly_id": asm.id, "max_buildable": min(per_unit)})
    return out
