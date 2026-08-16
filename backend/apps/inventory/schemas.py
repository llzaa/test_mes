from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from ninja import Schema


class StockReceiptLineCreate(Schema):
    material_id: int | None = None
    part_id: int | None = None
    assembly_id: int | None = None
    quantity: int
    length_mm: int | None = None
    weight_kg: Decimal | None = None
    notes: str = ""


class StockReceiptLineUpdate(Schema):
    quantity: int | None = None
    length_mm: int | None = None
    weight_kg: Decimal | None = None
    notes: str | None = None


class StockReceiptLineOut(Schema):
    id: int
    material_id: int | None
    part_id: int | None
    assembly_id: int | None
    quantity: int
    length_mm: int | None
    weight_kg: Decimal | None
    notes: str


class StockReceiptCreate(Schema):
    title: str
    document_number: str = ""
    notes: str = ""
    destination_warehouse_id: int | None = None


class StockReceiptUpdate(Schema):
    title: str | None = None
    document_number: str | None = None
    notes: str | None = None
    project_id: int | None = None
    destination_warehouse_id: int | None = None


class StockReceiptOut(Schema):
    id: int
    number: str = ""
    project_id: int | None
    destination_warehouse_id: int | None
    title: str
    document_number: str
    notes: str
    status: str
    posted_at: datetime | None
    created_by_id: int | None
    created_at: datetime
    total_weight_kg: Decimal
    lines: list[StockReceiptLineOut]


class MaterialStockItemOut(Schema):
    """Out-schema для обрізків. Post-Phase 11.5: тільки remnants (raw → MaterialStockLot)."""

    id: int
    project_id: int
    material_id: int
    warehouse_id: int | None
    status: str
    origin: str
    length_mm: int
    width_mm: int | None
    height_mm: int | None
    weight_kg: Decimal | None
    notes: str
    is_deleted: bool
    source_work_order_id: int | None
    created_at: datetime


class MaterialStockLotOut(Schema):
    """Out-schema для агрегованої raw-партії (Phase 11.5).

    `lot_project_id` віддзеркалює `lot.project_id` — власника партії (ADR-0006;
    `None` = нічийний). `requires_transfer` обчислюється відносно reference
    project_id (cutter material auto-fill UX): True коли лот не належить
    проєкту-видачі (нічийний АБО чужий) — спершу потрібен Transfer. Для legacy
    callers (без reference) поле залишається `False`.
    """

    id: int
    project_id: int | None
    material_id: int
    warehouse_id: int | None
    lot_project_id: int | None = None
    quantity: int
    length_mm: int | None
    width_mm: int | None
    height_mm: int | None
    weight_kg: Decimal | None
    origin: str
    notes: str
    is_deleted: bool
    receipt_line_id: int | None
    created_at: datetime
    requires_transfer: bool = False


class StockLotOut(Schema):
    id: int
    project_id: int
    warehouse_id: int | None
    item_kind: str
    part_id: int | None
    assembly_id: int | None
    code: str | None
    name: str | None
    origin: str
    quantity: int
    notes: str
    is_deleted: bool
    receipt_line_id: int | None
    receipt_id: int | None
    receipt_title: str | None
    source_work_order_id: int | None
    source_work_order_number: str | None
    created_at: datetime


class PaginatedMaterialStockItems(Schema):
    items: list[MaterialStockItemOut]
    total: int
    limit: int
    offset: int


class PaginatedMaterialStockLots(Schema):
    items: list[MaterialStockLotOut]
    total: int
    limit: int
    offset: int


class PaginatedStockLots(Schema):
    items: list[StockLotOut]
    total: int
    limit: int
    offset: int


class StockItemType(StrEnum):
    MATERIAL = "material"
    REMNANT = "remnant"
    PART = "part"
    ASSEMBLY = "assembly"


class StockListItem(Schema):
    """K1-агрегований рядок: одна група = (code, warehouse_id, item_type, size_mm, AVAILABLE)."""

    key: str
    item_type: StockItemType
    code: str
    name: str
    size_mm: int | None
    warehouse_id: int | None
    warehouse_code: str | None
    warehouse_name: str | None
    quantity: int


class WarehouseTotal(Schema):
    """Для strip-bar chips (включає псевдо-рядок ALL)."""

    warehouse_id: int | None
    warehouse_code: str
    warehouse_name: str
    quantity: int


class StockTypeTotal(Schema):
    item_type: StockItemType
    quantity: int
    groups: int


class StockBiggestWarehouse(Schema):
    warehouse_id: int | None
    warehouse_code: str
    warehouse_name: str
    quantity: int


class StockSummary(Schema):
    total_quantity: int
    total_groups: int
    biggest_warehouse: StockBiggestWarehouse | None
    unique_codes: int


class StockListResponse(Schema):
    total: int
    items: list[StockListItem]
    warehouse_totals: list[WarehouseTotal]
    type_totals: list[StockTypeTotal]
    summary: StockSummary


class StockOriginEntry(Schema):
    origin: str
    label: str
    ref_kind: str | None
    ref_id: int | None
    quantity: int
    latest_at: datetime


class StockOriginsResponse(Schema):
    key: str
    origins: list[StockOriginEntry]
