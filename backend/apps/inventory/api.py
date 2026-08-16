from __future__ import annotations

from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Sum, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from ninja import Query, Router
from ninja.errors import HttpError

from apps.bom.models import Project
from apps.common.exception_handlers import map_validation_error_to_http
from apps.core.permissions import require_admin
from apps.inventory.models import (
    MaterialStockItem,
    MaterialStockLot,
    StockItem,
    StockReceipt,
    StockReceiptLine,
)
from apps.inventory.schemas import (
    PaginatedMaterialStockItems,
    PaginatedMaterialStockLots,
    PaginatedStockLots,
    StockListResponse,
    StockOriginsResponse,
    StockReceiptLineCreate,
    StockReceiptLineOut,
    StockReceiptLineUpdate,
    StockReceiptOut,
    StockReceiptUpdate,
)
from apps.inventory.services import (
    delete_draft_receipt,
    post_receipt,
    unpost_receipt,
)
from apps.inventory.services.stock_origins import origins_for_key
from apps.inventory.services.stock_query import (
    query_stock_grouped,
    stock_summary,
    type_totals,
    warehouse_totals,
)

router = Router(tags=["inventory"])


@router.get("/stock", response=StockListResponse, tags=["stock"])
def list_stock(
    request,
    warehouse_id: list[int] = Query(default=None),
    item_type: list[str] = Query(default=None),
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
    sort_by: str = "warehouse",
    sort_dir: str = "asc",
):
    """Глобальний K1-агрегований stock listing з summary KPIs.

    Групує за `(code, warehouse_id, size_mm)`. Фільтри:
    - `warehouse_id` (multi): обмежити лише цими складами;
    - `item_type` (multi): material / remnant / part / assembly;
    - `search`: підрядок у code/name (case-insensitive).

    Sort: `sort_by` ∈ {warehouse, code, name, quantity, size}, `sort_dir` ∈ {asc, desc}.
    """
    data = query_stock_grouped(
        warehouse_ids=warehouse_id,
        item_types=item_type,
        search=search,
        limit=limit,
        offset=offset,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )
    return {
        "total": data["total"],
        "items": data["items"],
        "warehouse_totals": warehouse_totals(item_types=item_type, search=search),
        "type_totals": type_totals(warehouse_ids=warehouse_id, search=search),
        "summary": stock_summary(
            warehouse_ids=warehouse_id,
            item_types=item_type,
            search=search,
        ),
    }


@router.get("/stock/origins", response=StockOriginsResponse, tags=["stock"])
def get_stock_origins(request, key: str) -> dict:
    """Drill-down breakdown за джерелами для агрегованого ключа."""
    try:
        data = origins_for_key(key)
    except ValueError as e:
        raise HttpError(400, str(e)) from e
    return data


def _annotated_receipts_qs():
    """StockReceipt queryset with total_weight_kg = Coalesce(Sum(lines.weight_kg), 0)."""
    return StockReceipt.objects.annotate(
        total_weight_kg=Coalesce(
            Sum("lines__weight_kg"),
            Value(Decimal("0.00")),
        ),
    )


def _receipt_to_out(r):
    # `total_weight_kg` MUST be present on `r` — callers are responsible for fetching
    # via `_annotated_receipts_qs()` (or `.prefetch_related("lines")` for line access).
    return {
        "id": r.id,
        "number": r.number or "",
        "project_id": r.project_id,
        "destination_warehouse_id": r.destination_warehouse_id,
        "title": r.title,
        "document_number": r.document_number,
        "notes": r.notes,
        "status": r.status,
        "posted_at": r.posted_at,
        "created_by_id": r.created_by_id,
        "created_at": r.created_at,
        "total_weight_kg": r.total_weight_kg,
        "lines": [_line_to_out(line) for line in r.lines.all()],
    }


def _line_to_out(line):
    return {
        "id": line.id,
        "material_id": line.material_id,
        "part_id": line.part_id,
        "assembly_id": line.assembly_id,
        "quantity": line.quantity,
        "length_mm": line.length_mm,
        "weight_kg": line.weight_kg,
        "notes": line.notes,
    }


def _msi_to_out(msi):
    return {
        "id": msi.id,
        "project_id": msi.project_id,
        "material_id": msi.material_id,
        "warehouse_id": msi.warehouse_id,
        "status": msi.status,
        "origin": msi.origin,
        "length_mm": msi.length_mm,
        "width_mm": msi.width_mm,
        "height_mm": msi.height_mm,
        "weight_kg": msi.weight_kg,
        "notes": msi.notes,
        "is_deleted": msi.is_deleted,
        "source_work_order_id": msi.source_work_order_id,
        "created_at": msi.created_at,
    }


def _msl_to_out(lot, *, reference_project_id: int | None = None):
    """Serialize a MaterialStockLot row.

    `reference_project_id` controls the `requires_transfer` flag (ADR-0006):
    when provided, the flag is `True` iff the lot is NOT owned by the reference
    project (`lot.project_id != reference` — нічийний АБО чужий обидва
    потребують Transfer). Default `None` → flag is always `False` (legacy
    callers / listings without project context).
    """
    requires_transfer = bool(
        reference_project_id is not None and lot.project_id != reference_project_id
    )
    return {
        "id": lot.id,
        "project_id": lot.project_id,
        "material_id": lot.material_id,
        "warehouse_id": lot.warehouse_id,
        "lot_project_id": lot.project_id,
        "quantity": lot.quantity,
        "length_mm": lot.length_mm,
        "width_mm": lot.width_mm,
        "height_mm": lot.height_mm,
        "weight_kg": lot.weight_kg,
        "origin": lot.origin,
        "notes": lot.notes,
        "is_deleted": lot.is_deleted,
        "receipt_line_id": lot.receipt_line_id,
        "created_at": lot.created_at,
        "requires_transfer": requires_transfer,
    }


def _lot_to_out(item):
    """Serialise per-piece ``StockItem`` для UI.

    `StockItem` after the per-piece refactor — 1 рядок = 1 фізична штука.
    ``quantity`` як полю більше не існує на моделі; для backward-compat UI
    повертаємо ``1`` (агрегацію штук UI робить на клієнті за part/assembly_id).
    """
    if item.item_kind == StockItem.ItemKind.PART and item.part_id:
        code = item.part.code
        name = item.part.name
    elif item.item_kind == StockItem.ItemKind.ASSEMBLY and item.assembly_id:
        code = item.assembly.code
        name = item.assembly.name
    else:
        code = None
        name = None
    receipt = item.receipt_line.receipt if item.receipt_line_id else None
    return {
        "id": item.id,
        "project_id": item.project_id,
        "warehouse_id": item.warehouse_id,
        "item_kind": item.item_kind,
        "part_id": item.part_id,
        "assembly_id": item.assembly_id,
        "code": code,
        "name": name,
        "origin": item.origin,
        "quantity": 1,
        "notes": item.notes,
        "is_deleted": item.is_deleted,
        "receipt_line_id": item.receipt_line_id,
        "receipt_id": receipt.id if receipt else None,
        "receipt_title": receipt.title if receipt else None,
        "source_work_order_id": item.source_work_order_id,
        "source_work_order_number": (
            item.source_work_order.number if item.source_work_order_id else None
        ),
        "created_at": item.created_at,
    }


@router.get("/stock-receipts", response=list[StockReceiptOut])
def list_receipts_global(
    request,
    project_id: int | None = None,
    status: str | None = None,
):
    """Cross-project StockReceipt list for the global «Прибуткові накладні» sidebar entry (ADR-0003 Iter 2 frontend)."""
    qs = _annotated_receipts_qs().prefetch_related("lines")
    if project_id is not None:
        qs = qs.filter(project_id=project_id)
    if status is not None:
        qs = qs.filter(status=status)
    return [_receipt_to_out(r) for r in qs]


@router.get("/stock-receipts/{stock_receipt_id}", response=StockReceiptOut)
def get_receipt(request, stock_receipt_id: int):
    r = get_object_or_404(
        _annotated_receipts_qs().prefetch_related("lines"),
        pk=stock_receipt_id,
    )
    return _receipt_to_out(r)


@router.post("/stock-receipts/drafts/", response={201: StockReceiptOut})
def create_receipt_empty_draft(request):
    """Створює порожній SR draft із дефолтами: project=None, title='', notes='',
    created_by=current_user. Editor заповнить решту через PUT.
    Project обов'язковий тільки якщо у накладній є part/assembly lines
    (validated на `post()`).
    """
    require_admin(request.user)
    r = StockReceipt.objects.create(
        project=None,
        title="",
        document_number="",
        notes="",
        created_by=request.user,
    )
    r = _annotated_receipts_qs().prefetch_related("lines").get(pk=r.pk)
    return 201, _receipt_to_out(r)


@router.put("/stock-receipts/{stock_receipt_id}", response=StockReceiptOut)
def update_receipt(request, stock_receipt_id: int, payload: StockReceiptUpdate):
    require_admin(request.user)
    r = get_object_or_404(StockReceipt, pk=stock_receipt_id)
    if r.status != StockReceipt.Status.DRAFT:
        raise HttpError(400, "Редагування можливе тільки для чернетки.")
    fields_set = payload.__fields_set__
    # Зібрати усі зміни у memory — потім один save() → один simple_history snapshot.
    for attr in ("title", "document_number", "notes"):
        val = getattr(payload, attr)
        if val is not None:
            setattr(r, attr, val)
    if "project_id" in fields_set:
        r.project = (
            get_object_or_404(Project, pk=payload.project_id)
            if payload.project_id is not None
            else None
        )
    if "destination_warehouse_id" in fields_set:
        from apps.warehouse.models import Warehouse

        r.destination_warehouse = (
            get_object_or_404(Warehouse, pk=payload.destination_warehouse_id)
            if payload.destination_warehouse_id is not None
            else None
        )
    # Один save() — StockReceipt.save() override автоматично виділяє `number`
    # коли project_id вперше встановлено і number ще порожній.
    r.save()
    r = _annotated_receipts_qs().prefetch_related("lines").get(pk=r.pk)
    return _receipt_to_out(r)


@router.delete("/stock-receipts/{stock_receipt_id}", response={204: None})
def delete_receipt(request, stock_receipt_id: int):
    require_admin(request.user)
    r = get_object_or_404(StockReceipt, pk=stock_receipt_id)
    delete_draft_receipt(r, request.user)
    return 204, None


@router.post("/stock-receipts/{stock_receipt_id}/post", response=StockReceiptOut)
def post_receipt_endpoint(request, stock_receipt_id: int):
    require_admin(request.user)
    r = get_object_or_404(StockReceipt, pk=stock_receipt_id)
    try:
        r = post_receipt(r, request.user)
    except DjangoValidationError as exc:
        # state-conflict (wrong status) → 409; business validation → 400.
        raise map_validation_error_to_http(exc, conflict_keys={"status"}) from exc
    r = _annotated_receipts_qs().prefetch_related("lines").get(pk=r.pk)
    return _receipt_to_out(r)


@router.post("/stock-receipts/{stock_receipt_id}/unpost", response=StockReceiptOut)
def unpost_receipt_endpoint(request, stock_receipt_id: int):
    require_admin(request.user)
    r = get_object_or_404(StockReceipt, pk=stock_receipt_id)
    try:
        r = unpost_receipt(r, request.user)
    except DjangoValidationError as exc:
        raise map_validation_error_to_http(exc, conflict_keys={"status"}) from exc
    r = _annotated_receipts_qs().prefetch_related("lines").get(pk=r.pk)
    return _receipt_to_out(r)


@router.post("/stock-receipts/{stock_receipt_id}/lines", response=StockReceiptLineOut)
def add_line(request, stock_receipt_id: int, payload: StockReceiptLineCreate):
    require_admin(request.user)
    receipt = get_object_or_404(StockReceipt, pk=stock_receipt_id)
    if receipt.status != StockReceipt.Status.DRAFT:
        raise HttpError(400, "Додавання рядків можливе тільки у чернетці.")
    line = StockReceiptLine.objects.create(
        receipt=receipt,
        material_id=payload.material_id,
        part_id=payload.part_id,
        assembly_id=payload.assembly_id,
        quantity=payload.quantity,
        length_mm=payload.length_mm,
        weight_kg=payload.weight_kg,
        notes=payload.notes,
    )
    return _line_to_out(line)


@router.put("/stock-receipts/{stock_receipt_id}/lines/{line_id}", response=StockReceiptLineOut)
def update_line(request, stock_receipt_id: int, line_id: int, payload: StockReceiptLineUpdate):
    require_admin(request.user)
    line = get_object_or_404(StockReceiptLine, pk=line_id, stock_receipt_id=stock_receipt_id)
    if line.receipt.status != StockReceipt.Status.DRAFT:
        raise HttpError(400, "Редагування рядків можливе тільки у чернетці.")
    for attr in ("quantity", "length_mm", "weight_kg", "notes"):
        val = getattr(payload, attr)
        if val is not None:
            setattr(line, attr, val)
    line.save()
    return _line_to_out(line)


@router.delete("/stock-receipts/{stock_receipt_id}/lines/{line_id}", response={204: None})
def delete_line(request, stock_receipt_id: int, line_id: int):
    require_admin(request.user)
    line = get_object_or_404(StockReceiptLine, pk=line_id, stock_receipt_id=stock_receipt_id)
    if line.receipt.status != StockReceipt.Status.DRAFT:
        raise HttpError(400, "Видалення рядків можливе тільки у чернетці.")
    line.delete()
    return 204, None


@router.get("/projects/{project_id}/material-stock-items", response=PaginatedMaterialStockItems)
def list_msi(
    request,
    project_id: int,
    status: str | None = None,
    is_deleted: bool | None = None,
    warehouse_id: int | None = None,
    include_cross_project_warehouses: bool = False,
    limit: int = Query(100, le=1000),
    offset: int = 0,
):
    """List remnant MSIs (post-Phase 11.5: all MSIs are remnants).

    `include_cross_project_warehouses=true` (T11 parity) — пропускає фільтр
    `lot.project_id`; повертає MSI на основі `warehouse_id` (та інших фільтрів).
    Use for warehouse-centric flows (Transfer line picker для global warehouse).
    Path `project_id` лишається валідатором (любий існуючий проект).
    """
    get_object_or_404(Project, pk=project_id)
    qs = MaterialStockItem.objects.select_related("warehouse")
    if not include_cross_project_warehouses:
        qs = qs.filter(project_id=project_id)
    if status is not None:
        qs = qs.filter(status=status)
    if warehouse_id is not None:
        qs = qs.filter(warehouse_id=warehouse_id)
    # Soft-delete default: hide is_deleted=True. Pass ?is_deleted=true to inspect.
    qs = qs.filter(is_deleted=is_deleted if is_deleted is not None else False)
    total = qs.count()
    items = [_msi_to_out(m) for m in qs.order_by("-created_at")[offset : offset + limit]]
    return {"items": items, "total": total, "limit": limit, "offset": offset}


# ============ MaterialStockLot (raw aggregated stock — Phase 11.5) ============


@router.get(
    "/projects/{project_id}/material-stock-lots",
    response=PaginatedMaterialStockLots,
)
def list_material_stock_lots(
    request,
    project_id: int,
    material_id: int | None = None,
    origin: str | None = None,
    is_deleted: bool | None = None,
    warehouse_id: int | None = None,
    include_cross_project_warehouses: bool = False,
    limit: int = Query(100, le=1000),
    offset: int = 0,
):
    """List raw material lots for a project. Default hides soft-deleted.

    `include_cross_project_warehouses=true` widens the filter for the cutter
    material auto-fill UX: instead of filtering by `lot.project_id` only, the
    endpoint returns every lot of the material regardless of owner (own project,
    нічийний, foreign). The path's `project_id` becomes a reference point only —
    used to compute `requires_transfer` per lot (`True` when `lot.project_id`
    differs from this project, ADR-0006). Legacy callers (default `false`) keep
    the strict ownership filter.
    """
    get_object_or_404(Project, pk=project_id)
    qs = MaterialStockLot.objects.select_related("warehouse")
    if include_cross_project_warehouses:
        # Treat path project_id as reference (for requires_transfer); do NOT
        # constrain by lot.project_id — caller wants ALL physical inventory of
        # the material across warehouses (own-project, global, foreign-project).
        pass
    else:
        qs = qs.filter(project_id=project_id)
    if material_id is not None:
        qs = qs.filter(material_id=material_id)
    if origin is not None:
        qs = qs.filter(origin=origin)
    if warehouse_id is not None:
        qs = qs.filter(warehouse_id=warehouse_id)
    qs = qs.filter(is_deleted=is_deleted if is_deleted is not None else False)
    total = qs.count()
    ref_pid = project_id if include_cross_project_warehouses else None
    items = [
        _msl_to_out(lot, reference_project_id=ref_pid)
        for lot in qs.order_by("-created_at")[offset : offset + limit]
    ]
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.get("/projects/{project_id}/stock-lots", response=PaginatedStockLots)
def list_lots(
    request,
    project_id: int,
    item_kind: str | None = None,
    part_id: int | None = None,
    assembly_id: int | None = None,
    status: str | None = None,
    is_deleted: bool | None = None,
    warehouse_id: int | None = None,
    limit: int = Query(100, le=1000),
    offset: int = 0,
):
    """List per-piece StockItem rows for a project.

    URL retains legacy `stock-lots` name; underlying model is `StockItem`
    (1 row = 1 фізична штука). Filters enable drill-down: e.g.
    `?item_kind=part&part_id=X&status=available` → all live AVAILABLE pieces
    of part X.
    """
    get_object_or_404(Project, pk=project_id)
    qs = StockItem.objects.filter(project_id=project_id).select_related(
        "part",
        "assembly",
        "source_work_order",
        "receipt_line__receipt",
    )
    if item_kind is not None:
        qs = qs.filter(item_kind=item_kind)
    if part_id is not None:
        qs = qs.filter(part_id=part_id)
    if assembly_id is not None:
        qs = qs.filter(assembly_id=assembly_id)
    if status is not None:
        qs = qs.filter(status=status)
    if warehouse_id is not None:
        qs = qs.filter(warehouse_id=warehouse_id)
    # Soft-delete default: hide is_deleted=True. Pass ?is_deleted=true to inspect.
    qs = qs.filter(is_deleted=is_deleted if is_deleted is not None else False)
    total = qs.count()
    items = [_lot_to_out(lot) for lot in qs.order_by("-created_at")[offset : offset + limit]]
    return {"items": items, "total": total, "limit": limit, "offset": offset}
