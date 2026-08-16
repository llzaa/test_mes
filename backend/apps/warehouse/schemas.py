"""Pydantic схеми для warehouse документів."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from ninja import Schema
from pydantic import Field


class WarehouseIn(Schema):
    """Body для ``POST /api/catalog/warehouses``."""

    code: str
    name: str
    responsible_id: int
    notes: str = ""
    is_active: bool = True


class WarehouseOut(Schema):
    id: int
    code: str
    name: str
    responsible_id: int
    notes: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class WarehousePatch(Schema):
    """PATCH payload — усі поля опціональні."""

    code: str | None = None
    name: str | None = None
    responsible_id: int | None = None
    notes: str | None = None
    is_active: bool | None = None


class GoodsReceiptLineIn(Schema):
    qty: int = Field(gt=0)
    material_id: int | None = None
    part_id: int | None = None
    assembly_id: int | None = None
    length_mm: int | None = None
    width_mm: int | None = None
    height_mm: int | None = None
    weight_kg: Decimal | None = None
    is_remnant: bool = False
    notes: str = ""


class GoodsReceiptCreateIn(Schema):
    project_id: int
    receipt_date: date
    storekeeper_id: int
    work_order_id: int | None = None
    destination_warehouse_id: int | None = None
    lines: list[GoodsReceiptLineIn] = Field(min_length=1)
    notes: str = ""


class GoodsReceiptUpdateIn(Schema):
    """PATCH payload for GR while in DRAFT.

    Усі поля опціональні. `project_id` / `work_order_id` /
    `destination_warehouse_id` приймають `null` щоб явно очистити FK
    (Pydantic `__fields_set__` розрізняє «не передано» від «явно null»
    для sentinel-семантики).
    """

    receipt_date: date | None = None
    project_id: int | None = None
    work_order_id: int | None = None
    work_order_clear: bool = False
    destination_warehouse_id: int | None = None
    storekeeper_id: int | None = None
    lines: list[GoodsReceiptLineIn] | None = None
    notes: str | None = None


class GoodsReceiptLineOut(Schema):
    id: int
    material_id: int | None
    part_id: int | None
    assembly_id: int | None
    qty: int
    length_mm: int | None
    width_mm: int | None
    height_mm: int | None
    weight_kg: Decimal | None
    is_remnant: bool
    notes: str


class GoodsReceiptOut(Schema):
    id: int
    number: str
    receipt_date: date
    project_id: int | None
    work_order_id: int | None
    destination_warehouse_id: int | None
    storekeeper_id: int
    status: str
    posted_at: datetime | None
    notes: str
    created_by_id: int
    created_at: datetime
    lines: list[GoodsReceiptLineOut]


# ---- Transfer (Task 10 — warehouse-model plan) ---------------------------


class TransferLineIn(Schema):
    """Polymorphic target — рівно один з {material_stock_lot_id,
    material_stock_item_id, stock_item_id}."""

    material_stock_lot_id: int | None = None
    material_stock_item_id: int | None = None
    stock_item_id: int | None = None
    quantity: int = Field(gt=0)
    notes: str = ""


class TransferLineOut(Schema):
    id: int
    material_stock_lot_id: int | None
    material_stock_item_id: int | None
    stock_item_id: int | None
    original_project_id: int | None
    quantity: int
    notes: str


class TransferIn(Schema):
    """Body для ``POST /api/transfers``.

    `source_warehouse_id` обов'язковий — потрібен для алокації номера
    (`T-{warehouse_code}-{year}-NNNN`). `target_project_id` — перепризначення
    власності матеріалу (NULL = нічийний). Lines опційно: draft може бути
    порожнім; `post` валідує що рядки є.
    """

    source_warehouse_id: int
    destination_warehouse_id: int
    target_project_id: int | None = None
    transfer_date: date
    notes: str = ""
    lines: list[TransferLineIn] = Field(default_factory=list)


class TransferPatch(Schema):
    """PATCH payload — усі поля опціональні.

    `source/dest/date` — required для самого документа (null = invalid).
    `target_project_id` — nullable (NULL = нічийний), sentinel через
    `__fields_set__`. `lines` повністю заміщає набір рядків (RHF replace).
    """

    source_warehouse_id: int | None = None
    destination_warehouse_id: int | None = None
    target_project_id: int | None = None
    transfer_date: date | None = None
    notes: str | None = None
    lines: list[TransferLineIn] | None = None


class TransferOut(Schema):
    id: int
    number: str
    source_warehouse_id: int | None
    destination_warehouse_id: int | None
    target_project_id: int | None
    transfer_date: date
    status: str
    posted_at: datetime | None
    notes: str
    created_at: datetime
    created_by_id: int
    lines: list[TransferLineOut]
