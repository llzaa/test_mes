from __future__ import annotations

from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from apps.inventory.models import MaterialStockItem, StockItem

if TYPE_CHECKING:
    from apps.workorders.models import (
        WorkOrder,
        WorkOrderIssueLine,
    )


def compute_issue_snapshot(line: WorkOrderIssueLine) -> dict[str, int]:
    """Live-compute required/available/deficit for an IssueLine.

    Без `StockReservation` (ADR-0001): доступність читається напряму з
    джерела (lot.quantity / item.status / stock_item.quantity). Конфлікт
    між WO виявляється на `MaterialIssueNote.post`, не тут.
    """
    required = line.quantity

    if line.material_stock_lot_id is not None:
        mat_lot = line.material_stock_lot
        assert mat_lot is not None  # material_stock_lot_id != None implies FK exists
        available = 0 if mat_lot.is_deleted else mat_lot.quantity
    elif line.material_stock_item_id is not None:
        msi = line.material_stock_item
        assert msi is not None  # material_stock_item_id != None implies FK exists
        available = (
            1 if (msi.status == MaterialStockItem.Status.AVAILABLE and not msi.is_deleted) else 0
        )
    elif line.stock_item_id is not None:
        stk_lot = line.stock_item
        assert stk_lot is not None
        # Per-piece: 1 if AVAILABLE && !is_deleted, else 0.
        available = (
            1 if (stk_lot.status == StockItem.Status.AVAILABLE and not stk_lot.is_deleted) else 0
        )
    else:
        # Welder: part-level plan (Деталь+кількість). Available = count of AVAILABLE
        # per-piece StockItem(part) across all warehouses (catalog-locked project;
        # warehouse-agnostic per ADR-0006). Конкретні штуки беруться у MIN (FIFO).
        assert line.part_id is not None  # constraint guarantees exactly one target is set
        available = StockItem.objects.filter(
            item_kind=StockItem.ItemKind.PART,
            part_id=line.part_id,
            status=StockItem.Status.AVAILABLE,
            is_deleted=False,
        ).count()

    deficit = max(0, required - available)
    return {"required": required, "available": available, "deficit": deficit}


def validate_can_issue(wo: WorkOrder) -> None:
    """Перевірити можливість issue. Raises ValidationError на дефіцит.

    Без StockReservation немає cross-WO conflict detection: інший WO може
    мати issue lines на той самий лот, але доступність обчислюється з
    фактичного `lot.quantity` (зменшеного попередніми posted MIN-ами). Якщо
    конфлікт реально виникне — він виявиться на `MaterialIssueNote.post`.

    Cutter-only тепер — welder/fitter видалені. Cutter має власну
    валідацію в `cutter_validators`; ця функція покриває лише дефіцит.
    """
    deficits: list[dict] = []

    for il in wo.issue_lines.select_related(
        "material_stock_lot__material",
        "material_stock_item__material",
        "stock_item",
        "part",
    ):
        snap = compute_issue_snapshot(il)
        if snap["deficit"] > 0:
            target_name = ""
            if il.material_stock_lot_id:
                assert il.material_stock_lot is not None  # FK implies row exists
                target_name = il.material_stock_lot.material.code
            elif il.material_stock_item_id:
                assert il.material_stock_item is not None  # FK implies row exists
                target_name = il.material_stock_item.material.code
            elif il.part_id:
                assert il.part is not None  # FK implies row exists
                target_name = il.part.code
            deficits.append(
                {
                    "line_id": il.id,
                    "required": snap["required"],
                    "available": snap["available"],
                    "deficit": snap["deficit"],
                    "material_name": target_name,
                }
            )

    if deficits:
        raise ValidationError(
            {
                "non_field_errors": [_("Не вистачає матеріалу на складі.")],
                "deficits": deficits,
            }
        )
