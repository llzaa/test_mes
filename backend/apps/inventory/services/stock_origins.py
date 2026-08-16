from __future__ import annotations

from collections import defaultdict

from django.db.models import Q

from apps.inventory.models import MaterialStockItem, MaterialStockLot, StockItem


def origins_for_key(key: str) -> dict:
    """Розбити агрегат (`key` з `query_stock_grouped`) по джерелах походження.

    Формат ключа: `<type>:<code>:<warehouse_id>:<size_mm or 0>`.
    """
    # Split right-to-left for the two trailing numeric segments so that
    # codes containing ':' do not break the parser.
    try:
        head, wh_id_s, size_s = key.rsplit(":", 2)
        item_type, code = head.split(":", 1)
    except ValueError:
        raise ValueError(f"Invalid key: {key}") from None
    if not code:
        raise ValueError(f"Invalid key: {key}")
    try:
        wh_id = int(wh_id_s) or None
        size_mm = int(size_s) or None
    except ValueError:
        raise ValueError(f"Invalid key: {key}") from None

    if item_type in ("part", "assembly"):
        rows = _origins_for_stock_item(item_type, code, wh_id)
    elif item_type == "material":
        rows = _origins_for_material_lot(code, wh_id, size_mm)
    elif item_type == "remnant":
        rows = _origins_for_remnant(code, wh_id, size_mm)
    else:
        raise ValueError(f"Unknown item_type: {item_type}")

    return {"key": key, "origins": rows}


def _wh_q(wh_id: int | None) -> Q:
    """Q filter matching warehouse_id=wh_id (or NULL when wh_id is None)."""
    return Q(warehouse_id__isnull=True) if wh_id is None else Q(warehouse_id=wh_id)


def _size_q(size_mm: int | None) -> Q:
    """Q filter matching length_mm=size_mm (or NULL when size_mm is None)."""
    return Q(length_mm__isnull=True) if size_mm is None else Q(length_mm=size_mm)


def _origins_for_stock_item(item_type: str, code: str, wh_id: int | None) -> list[dict]:
    qs = StockItem.objects.filter(
        _wh_q(wh_id),
        status="available",
        is_deleted=False,
        item_kind=item_type,
    ).select_related("source_work_order", "receipt_line__receipt")
    qs = qs.filter(part__code=code) if item_type == "part" else qs.filter(assembly__code=code)

    buckets: dict[tuple, dict] = defaultdict(lambda: {"quantity": 0, "latest_at": None})
    for si in qs:
        if si.origin == "work_order" and si.source_work_order_id:
            k: tuple = ("work_order", si.source_work_order_id)
            label = f"Наряд {si.source_work_order.number}"
            ref_kind: str | None = "work_order"
            ref_id: int | None = si.source_work_order_id
        elif si.origin == "receipt" and si.receipt_line_id:
            k = ("receipt", si.receipt_line.receipt_id)
            label = f"Прихідний ордер #{si.receipt_line.receipt_id}"
            ref_kind = "stock_receipt"
            ref_id = si.receipt_line.receipt_id
        else:
            k = ("adjustment", None)
            label = "Коригування"
            ref_kind = None
            ref_id = None

        b = buckets[k]
        if b["quantity"] == 0:
            b.update({"origin": k[0], "label": label, "ref_kind": ref_kind, "ref_id": ref_id})
        b["quantity"] += 1
        if b["latest_at"] is None or si.created_at > b["latest_at"]:
            b["latest_at"] = si.created_at

    return list(buckets.values())


def _origins_for_material_lot(code: str, wh_id: int | None, size_mm: int | None) -> list[dict]:
    qs = MaterialStockLot.objects.filter(
        _wh_q(wh_id),
        _size_q(size_mm),
        quantity__gt=0,
        material__code=code,
    ).select_related("receipt_line__receipt")

    buckets: dict[tuple, dict] = defaultdict(lambda: {"quantity": 0, "latest_at": None})
    for lot in qs:
        if lot.origin == "receipt" and lot.receipt_line_id:
            k: tuple = ("receipt", lot.receipt_line.receipt_id)
            label = f"Прихідний ордер #{lot.receipt_line.receipt_id}"
            ref_kind: str | None = "stock_receipt"
            ref_id: int | None = lot.receipt_line.receipt_id
        else:
            # origin == "adjustment"
            k = ("adjustment", None)
            label = "Коригування"
            ref_kind = None
            ref_id = None

        b = buckets[k]
        if b["quantity"] == 0:
            b.update({"origin": k[0], "label": label, "ref_kind": ref_kind, "ref_id": ref_id})
        b["quantity"] += lot.quantity
        if b["latest_at"] is None or lot.created_at > b["latest_at"]:
            b["latest_at"] = lot.created_at

    return list(buckets.values())


def _origins_for_remnant(code: str, wh_id: int | None, size_mm: int | None) -> list[dict]:
    qs = MaterialStockItem.objects.filter(
        _wh_q(wh_id),
        _size_q(size_mm),
        status="available",
        material__code=code,
    ).select_related("source_work_order", "source_goods_receipt_line__receipt")

    buckets: dict[tuple, dict] = defaultdict(lambda: {"quantity": 0, "latest_at": None})
    for msi in qs:
        # Cutter remnants: source_work_order populated directly (origin=work_order).
        # GR-posted remnants with work_order: also have source_work_order set directly.
        if msi.origin == "work_order" and msi.source_work_order_id:
            k: tuple = ("work_order", msi.source_work_order_id)
            label = "Виробничий обрізок"
            ref_kind: str | None = "work_order"
            ref_id: int | None = msi.source_work_order_id
        elif msi.source_goods_receipt_line_id is not None:
            gr_line = msi.source_goods_receipt_line
            assert gr_line is not None
            k = ("receipt", gr_line.receipt_id)
            label = f"Прийом #{gr_line.receipt_id}"
            ref_kind = "stock_receipt"
            ref_id = gr_line.receipt_id
        else:
            k = ("adjustment", None)
            label = "Коригування"
            ref_kind = None
            ref_id = None

        b = buckets[k]
        if b["quantity"] == 0:
            b.update({"origin": k[0], "label": label, "ref_kind": ref_kind, "ref_id": ref_id})
        b["quantity"] += 1
        if b["latest_at"] is None or msi.created_at > b["latest_at"]:
            b["latest_at"] = msi.created_at

    return list(buckets.values())
