"""Ninja routers для warehouse документів (ADR-0003 Ітер 1)."""

from __future__ import annotations

from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from ninja import Router, Schema

from apps.bom.models import Project
from apps.common.exception_handlers import map_validation_error_to_http
from apps.core.models import User
from apps.core.permissions import require_admin
from apps.warehouse.models import GoodsReceipt, Transfer, Warehouse
from apps.warehouse.schemas import (
    GoodsReceiptCreateIn,
    GoodsReceiptOut,
    GoodsReceiptUpdateIn,
    TransferIn,
    TransferOut,
    TransferPatch,
    WarehouseIn,
    WarehouseOut,
    WarehousePatch,
)
from apps.warehouse.services.goods_receipt import (
    GoodsReceiptLineInput,
    create_draft,
    create_empty_draft,
    create_quick_draft_from_pr,
    delete_draft,
    post,
    unpost,
    update_draft,
)
from apps.warehouse.services.transfer import (
    TransferLineInput,
    post_transfer,
    unpost_transfer,
)
from apps.warehouse.services.transfer import (
    create_draft as transfer_create_draft,
)
from apps.warehouse.services.transfer import (
    create_empty_draft as transfer_create_empty_draft,
)
from apps.warehouse.services.transfer import (
    delete_draft as transfer_delete_draft,
)
from apps.warehouse.services.transfer import (
    update_draft as transfer_update_draft,
)
from apps.warehouse.services.warehouse_service import (
    create_warehouse as create_warehouse_service,
)
from apps.warehouse.services.warehouse_service import (
    delete_warehouse as delete_warehouse_service,
)
from apps.warehouse.services.warehouse_service import (
    update_warehouse as update_warehouse_service,
)
from apps.workorders.models import ProductionReport, WorkOrder

router = Router(tags=["warehouse"])


def _serialize_warehouse(w: Warehouse) -> dict:
    return {
        "id": w.id,
        "code": w.code,
        "name": w.name,
        "responsible_id": w.responsible_id,
        "notes": w.notes,
        "is_active": w.is_active,
        "created_at": w.created_at,
        "updated_at": w.updated_at,
    }


# Warehouse catalog endpoints — mounted under `/api/catalog/warehouses`.
# (Router itself is registered with empty prefix at `config/api.py`; the path
# carries the `/catalog/` segment per task-2 plan.)


@router.get("/catalog/warehouses", response=list[WarehouseOut])
def list_warehouses(
    request,
    is_active: bool | None = None,
):
    qs = Warehouse.objects.all()
    if is_active is not None:
        qs = qs.filter(is_active=is_active)
    return [_serialize_warehouse(w) for w in qs]


@router.get("/catalog/warehouses/{warehouse_id}", response=WarehouseOut)
def get_warehouse(request, warehouse_id: int):
    return _serialize_warehouse(get_object_or_404(Warehouse, pk=warehouse_id))


@router.post("/catalog/warehouses", response={201: WarehouseOut})
def create_warehouse_endpoint(request, payload: WarehouseIn):
    require_admin(request.user)
    # Duplicate `code` (unique constraint) → 409 per AGENTS.md Error Response
    # Codes. Other field-level ValidationErrors stay 400 via the helper default.
    try:
        w = create_warehouse_service(**payload.dict())
    except DjangoValidationError as exc:
        raise map_validation_error_to_http(exc, conflict_keys={"code"}) from exc
    return 201, _serialize_warehouse(w)


@router.patch("/catalog/warehouses/{warehouse_id}", response=WarehouseOut)
def patch_warehouse(request, warehouse_id: int, payload: WarehousePatch):
    require_admin(request.user)
    get_object_or_404(Warehouse, pk=warehouse_id)
    data = payload.dict(exclude_unset=True)
    try:
        w = update_warehouse_service(warehouse_id, **data)
    except DjangoValidationError as exc:
        raise map_validation_error_to_http(exc, conflict_keys={"code"}) from exc
    return _serialize_warehouse(w)


@router.delete("/catalog/warehouses/{warehouse_id}", response={204: None})
def delete_warehouse_endpoint(request, warehouse_id: int):
    require_admin(request.user)
    get_object_or_404(Warehouse, pk=warehouse_id)
    delete_warehouse_service(warehouse_id)
    return 204, None


def _serialize(gr: GoodsReceipt) -> dict:
    return {
        "id": gr.id,
        "number": gr.number,
        "receipt_date": gr.receipt_date,
        "project_id": gr.project_id,
        "work_order_id": gr.work_order_id,
        "destination_warehouse_id": gr.destination_warehouse_id,
        "storekeeper_id": gr.storekeeper_id,
        "status": gr.status,
        "posted_at": gr.posted_at,
        "notes": gr.notes,
        "created_by_id": gr.created_by_id,
        "created_at": gr.created_at,
        "lines": [
            {
                "id": ln.id,
                "material_id": ln.material_id,
                "part_id": ln.part_id,
                "assembly_id": ln.assembly_id,
                "qty": ln.qty,
                "length_mm": ln.length_mm,
                "width_mm": ln.width_mm,
                "height_mm": ln.height_mm,
                "weight_kg": ln.weight_kg,
                "is_remnant": ln.is_remnant,
                "notes": ln.notes,
            }
            for ln in gr.lines.all().order_by("id")
        ],
    }


def _to_line_inputs(lines_in) -> list[GoodsReceiptLineInput]:
    return [
        GoodsReceiptLineInput(
            qty=ln.qty,
            material_id=ln.material_id,
            part_id=ln.part_id,
            assembly_id=ln.assembly_id,
            length_mm=ln.length_mm,
            width_mm=ln.width_mm,
            height_mm=ln.height_mm,
            weight_kg=ln.weight_kg,
            is_remnant=ln.is_remnant,
            notes=ln.notes,
        )
        for ln in lines_in
    ]


@router.get("/warehouse/goods-receipts/", response=list[GoodsReceiptOut])
def list_goods_receipts(
    request,
    project_id: int | None = None,
    work_order_id: int | None = None,
    status: str | None = None,
):
    qs = GoodsReceipt.objects.all().order_by("-receipt_date", "-id")
    if project_id is not None:
        qs = qs.filter(project_id=project_id)
    if work_order_id is not None:
        qs = qs.filter(work_order_id=work_order_id)
    if status is not None:
        qs = qs.filter(status=status)
    return [_serialize(gr) for gr in qs.prefetch_related("lines")]


class GoodsReceiptDraftCreateIn(Schema):
    """Optional body for `POST /warehouse/goods-receipts/drafts/`.

    `production_report_id` + `autofill_from_pr=True` → backend створює GR з
    auto-fill рядками per `PR.lines.produced_qty` (parts/assemblies).
    """

    production_report_id: int | None = None
    autofill_from_pr: bool = False


@router.post("/warehouse/goods-receipts/drafts/", response={201: GoodsReceiptOut})
def create_goods_receipt_empty_draft(request, payload: GoodsReceiptDraftCreateIn | None = None):
    """Створює GR draft. Без body — порожній (legacy). З
    `{production_report_id, autofill_from_pr:true}` — quick auto-fill з PR.

    Має бути зареєстрований **перед** `/warehouse/goods-receipts/{goods_receipt_id}/`,
    інакше Django-Ninja матчить `drafts` як `goods_receipt_id` і повертає 405.
    """
    require_admin(request.user)
    try:
        if payload and payload.autofill_from_pr and payload.production_report_id is not None:
            pr = get_object_or_404(ProductionReport, pk=payload.production_report_id)
            gr = create_quick_draft_from_pr(pr=pr, storekeeper=request.user)
        else:
            gr = create_empty_draft(storekeeper=request.user)
    except DjangoValidationError as exc:
        # business validation → flat 400 (без Python dict-repr).
        raise map_validation_error_to_http(exc) from exc
    return 201, _serialize(gr)


@router.get("/warehouse/goods-receipts/{goods_receipt_id}/", response=GoodsReceiptOut)
def get_goods_receipt(request, goods_receipt_id: int):
    gr = get_object_or_404(GoodsReceipt.objects.prefetch_related("lines"), pk=goods_receipt_id)
    return _serialize(gr)


@router.post("/warehouse/goods-receipts/", response={201: GoodsReceiptOut})
def create_goods_receipt(request, payload: GoodsReceiptCreateIn):
    require_admin(request.user)
    project = get_object_or_404(Project, pk=payload.project_id)
    storekeeper = get_object_or_404(User, pk=payload.storekeeper_id)
    work_order = None
    if payload.work_order_id is not None:
        work_order = get_object_or_404(WorkOrder, pk=payload.work_order_id)
    destination_warehouse = None
    if payload.destination_warehouse_id is not None:
        destination_warehouse = get_object_or_404(Warehouse, pk=payload.destination_warehouse_id)
    try:
        gr = create_draft(
            project=project,
            receipt_date=payload.receipt_date,
            storekeeper=storekeeper,
            created_by=request.user,
            lines=_to_line_inputs(payload.lines),
            work_order=work_order,
            destination_warehouse=destination_warehouse,
            notes=payload.notes,
        )
    except DjangoValidationError as exc:
        raise map_validation_error_to_http(exc, conflict_keys={"status", "work_order_id"}) from exc
    return 201, _serialize(gr)


@router.patch("/warehouse/goods-receipts/{goods_receipt_id}/", response=GoodsReceiptOut)
def update_goods_receipt(request, goods_receipt_id: int, payload: GoodsReceiptUpdateIn):
    require_admin(request.user)
    gr = get_object_or_404(GoodsReceipt, pk=goods_receipt_id)
    from apps.warehouse.services.goods_receipt import _UNSET

    fields_set = payload.__fields_set__
    # work_order: `work_order_clear=True` → set None; explicit id → load; otherwise sentinel.
    if payload.work_order_clear:
        wo_arg: object | None = None
    elif "work_order_id" in fields_set:
        wo_arg = (
            get_object_or_404(WorkOrder, pk=payload.work_order_id)
            if payload.work_order_id is not None
            else None
        )
    else:
        wo_arg = _UNSET

    # project: explicit `project_id` (incl. null) → set; otherwise sentinel.
    if "project_id" in fields_set:
        proj_arg: object | None = (
            get_object_or_404(Project, pk=payload.project_id)
            if payload.project_id is not None
            else None
        )
    else:
        proj_arg = _UNSET

    # destination_warehouse: explicit `destination_warehouse_id` (incl. null)
    # → set; otherwise sentinel.
    if "destination_warehouse_id" in fields_set:
        wh_arg: object | None = (
            get_object_or_404(Warehouse, pk=payload.destination_warehouse_id)
            if payload.destination_warehouse_id is not None
            else None
        )
    else:
        wh_arg = _UNSET

    storekeeper = (
        get_object_or_404(User, pk=payload.storekeeper_id)
        if payload.storekeeper_id is not None
        else None
    )

    try:
        gr = update_draft(
            receipt=gr,
            receipt_date=payload.receipt_date,
            work_order=wo_arg,
            project=proj_arg,
            destination_warehouse=wh_arg,
            storekeeper=storekeeper,
            lines=_to_line_inputs(payload.lines) if payload.lines is not None else None,
            notes=payload.notes,
        )
    except DjangoValidationError as exc:
        raise map_validation_error_to_http(exc, conflict_keys={"status", "work_order_id"}) from exc
    return _serialize(gr)


@router.post("/warehouse/goods-receipts/{goods_receipt_id}/post/", response=GoodsReceiptOut)
def post_goods_receipt(request, goods_receipt_id: int):
    require_admin(request.user)
    gr = get_object_or_404(GoodsReceipt, pk=goods_receipt_id)
    try:
        gr = post(receipt=gr, user=request.user)
    except DjangoValidationError as exc:
        # status/cross-project → 409; missing project/warehouse/lines → 400.
        raise map_validation_error_to_http(exc, conflict_keys={"status", "work_order_id"}) from exc
    return _serialize(gr)


@router.post("/warehouse/goods-receipts/{goods_receipt_id}/unpost/", response=GoodsReceiptOut)
def unpost_goods_receipt(request, goods_receipt_id: int):
    require_admin(request.user)
    gr = get_object_or_404(GoodsReceipt, pk=goods_receipt_id)
    try:
        gr = unpost(receipt=gr, user=request.user)
    except DjangoValidationError as exc:
        raise map_validation_error_to_http(
            exc, conflict_keys={"status", "work_order_id", "non_field_errors"}
        ) from exc
    return _serialize(gr)


@router.delete("/warehouse/goods-receipts/{goods_receipt_id}/", response={204: None})
def delete_goods_receipt(request, goods_receipt_id: int):
    require_admin(request.user)
    gr = get_object_or_404(GoodsReceipt, pk=goods_receipt_id)
    try:
        delete_draft(receipt=gr, user=request.user)
    except DjangoValidationError as exc:
        raise map_validation_error_to_http(exc, conflict_keys={"status"}) from exc
    return 204, None


# ---- Transfer endpoints (Task 10 — warehouse-model plan) -----------------


def _serialize_transfer(t: Transfer) -> dict:
    return {
        "id": t.id,
        "number": t.number,
        "source_warehouse_id": t.source_warehouse_id,
        "destination_warehouse_id": t.destination_warehouse_id,
        "target_project_id": t.target_project_id,
        "transfer_date": t.transfer_date,
        "status": t.status,
        "posted_at": t.posted_at,
        "notes": t.notes,
        "created_at": t.created_at,
        "created_by_id": t.created_by_id,
        "lines": [
            {
                "id": ln.id,
                "material_stock_lot_id": ln.material_stock_lot_id,
                "material_stock_item_id": ln.material_stock_item_id,
                "stock_item_id": ln.stock_item_id,
                "original_project_id": ln.original_project_id,
                "quantity": ln.quantity,
                "notes": ln.notes,
            }
            for ln in t.lines.all().order_by("id")
        ],
    }


def _to_transfer_line_inputs(lines_in) -> list[TransferLineInput]:
    return [
        TransferLineInput(
            quantity=ln.quantity,
            material_stock_lot_id=ln.material_stock_lot_id,
            material_stock_item_id=ln.material_stock_item_id,
            stock_item_id=ln.stock_item_id,
            notes=ln.notes,
        )
        for ln in lines_in
    ]


@router.get("/transfers", response=list[TransferOut])
def list_transfers(
    request,
    source_warehouse_id: int | None = None,
    destination_warehouse_id: int | None = None,
    status: str | None = None,
    project_id: int | None = None,
):
    """Cross-warehouse Transfer list.

    `project_id` фільтр — через ``target_project_id`` (ADR-0006: власність
    несе сам stock / документ, не склад).
    """
    qs = Transfer.objects.select_related(
        "source_warehouse",
        "destination_warehouse",
    ).prefetch_related("lines")
    if source_warehouse_id is not None:
        qs = qs.filter(source_warehouse_id=source_warehouse_id)
    if destination_warehouse_id is not None:
        qs = qs.filter(destination_warehouse_id=destination_warehouse_id)
    if status is not None:
        qs = qs.filter(status=status)
    if project_id is not None:
        qs = qs.filter(target_project_id=project_id)
    return [_serialize_transfer(t) for t in qs.order_by("-transfer_date", "-id")]


@router.post("/transfers/drafts/", response={201: TransferOut})
def create_transfer_empty_draft(request):
    """Створює порожній DRAFT переміщення (одноекранний flow, як MIN/GR).

    Склади/проєкт/рядки заповнюються у детальному редакторі. Реєструється
    **перед** `/transfers/{transfer_id}` щоб `drafts` не матчилось як id.
    """
    require_admin(request.user)
    try:
        t = transfer_create_empty_draft(created_by=request.user)
    except DjangoValidationError as exc:
        raise map_validation_error_to_http(exc) from exc
    return 201, _serialize_transfer(t)


@router.post("/transfers", response={201: TransferOut})
def create_transfer(request, payload: TransferIn):
    require_admin(request.user)
    source = get_object_or_404(Warehouse, pk=payload.source_warehouse_id)
    dest = get_object_or_404(Warehouse, pk=payload.destination_warehouse_id)
    target_project = (
        get_object_or_404(Project, pk=payload.target_project_id)
        if payload.target_project_id is not None
        else None
    )
    try:
        t = transfer_create_draft(
            source_warehouse=source,
            destination_warehouse=dest,
            target_project=target_project,
            transfer_date=payload.transfer_date,
            created_by=request.user,
            lines=_to_transfer_line_inputs(payload.lines),
            notes=payload.notes,
        )
    except DjangoValidationError as exc:
        raise map_validation_error_to_http(exc) from exc
    return 201, _serialize_transfer(t)


@router.get("/transfers/{transfer_id}", response=TransferOut)
def get_transfer(request, transfer_id: int):
    t = get_object_or_404(
        Transfer.objects.select_related(
            "source_warehouse",
            "destination_warehouse",
        ).prefetch_related("lines"),
        pk=transfer_id,
    )
    return _serialize_transfer(t)


@router.patch("/transfers/{transfer_id}", response=TransferOut)
def patch_transfer(request, transfer_id: int, payload: TransferPatch):
    require_admin(request.user)
    t = get_object_or_404(Transfer, pk=transfer_id)
    fields_set = payload.__fields_set__

    kwargs: dict = {"transfer": t}
    try:
        # Required (non-nullable) FK — explicit null = invalid input → 400.
        if "source_warehouse_id" in fields_set:
            if payload.source_warehouse_id is None:
                raise DjangoValidationError(
                    {"source_warehouse_id": ["Поле обов'язкове, не може бути null."]}
                )
            kwargs["source_warehouse"] = get_object_or_404(
                Warehouse,
                pk=payload.source_warehouse_id,
            )
        if "destination_warehouse_id" in fields_set:
            if payload.destination_warehouse_id is None:
                raise DjangoValidationError(
                    {"destination_warehouse_id": ["Поле обов'язкове, не може бути null."]}
                )
            kwargs["destination_warehouse"] = get_object_or_404(
                Warehouse,
                pk=payload.destination_warehouse_id,
            )
        if "target_project_id" in fields_set:
            kwargs["target_project"] = (
                get_object_or_404(Project, pk=payload.target_project_id)
                if payload.target_project_id is not None
                else None
            )
        if "transfer_date" in fields_set and payload.transfer_date is not None:
            kwargs["transfer_date"] = payload.transfer_date
        if "notes" in fields_set and payload.notes is not None:
            kwargs["notes"] = payload.notes
        if "lines" in fields_set and payload.lines is not None:
            kwargs["lines"] = _to_transfer_line_inputs(payload.lines)

        t = transfer_update_draft(**kwargs)
    except DjangoValidationError as exc:
        raise map_validation_error_to_http(exc, conflict_keys={"status"}) from exc
    return _serialize_transfer(t)


@router.delete("/transfers/{transfer_id}", response={204: None})
def delete_transfer(request, transfer_id: int):
    require_admin(request.user)
    t = get_object_or_404(Transfer, pk=transfer_id)
    try:
        transfer_delete_draft(transfer=t)
    except DjangoValidationError as exc:
        raise map_validation_error_to_http(exc, conflict_keys={"status"}) from exc
    return 204, None


@router.post("/transfers/{transfer_id}/post", response=TransferOut)
def post_transfer_endpoint(request, transfer_id: int):
    require_admin(request.user)
    t = get_object_or_404(Transfer, pk=transfer_id)
    try:
        t = post_transfer(t.id, posted_by_id=request.user.id)
    except DjangoValidationError as exc:
        raise map_validation_error_to_http(exc, conflict_keys={"status"}) from exc
    return _serialize_transfer(t)


@router.post("/transfers/{transfer_id}/unpost", response=TransferOut)
def unpost_transfer_endpoint(request, transfer_id: int):
    require_admin(request.user)
    t = get_object_or_404(Transfer, pk=transfer_id)
    try:
        t = unpost_transfer(t.id)
    except DjangoValidationError as exc:
        # `material_stock_item` — multi-hop guard (subordinate document still
        # holds the MSI at another warehouse). `quantity` — downstream
        # consumption guard. Both are state conflicts → 409.
        raise map_validation_error_to_http(
            exc,
            conflict_keys={"status", "material_stock_item", "quantity"},
        ) from exc
    return _serialize_transfer(t)
