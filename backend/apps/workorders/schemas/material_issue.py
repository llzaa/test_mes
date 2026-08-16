"""Ninja-схеми для накладної на видачу матеріалу."""

from __future__ import annotations

from datetime import date, datetime

from ninja import Schema
from pydantic import Field


class MaterialIssueLineIn(Schema):
    """Target — рівно один з трьох (`material_stock_lot_id`, `material_stock_item_id`,
    `stock_item_id`). Сервіс перевіряє exactly-one."""

    material_stock_lot_id: int | None = None
    material_stock_item_id: int | None = None
    stock_item_id: int | None = None
    qty_issued: int = Field(gt=0)
    lot_substituted: bool = False
    substitution_reason: str = ""
    notes: str = ""


class MaterialIssueUpdateIn(Schema):
    """Patch for `MaterialIssueNote` while in DRAFT.

    Усі поля опціональні. Якщо `lines` передано — повністю заміщає поточний
    набір (RHF-form replace semantics).

    `project_id`, `work_order_id` та `source_warehouse_id` приймають None щоб
    очистити FK (sentinel `_UNSET`-семантика реалізується через Pydantic
    `__fields_set__` — JSON без ключа → не чіпати, JSON з `null` → очистити).
    """

    issue_date: date | None = None
    recipient_id: int | None = None
    storekeeper_id: int | None = None
    project_id: int | None = None
    work_order_id: int | None = None
    source_warehouse_id: int | None = None
    lines: list[MaterialIssueLineIn] | None = None
    notes: str | None = None


class MaterialIssueLineOut(Schema):
    id: int
    material_stock_lot_id: int | None
    material_stock_item_id: int | None
    stock_item_id: int | None
    qty_issued: int
    lot_substituted: bool
    substitution_reason: str
    notes: str
    # Фактичний склад виданої штуки/лоту/залишку (resolved у _serialize_min).
    warehouse_code: str | None = None
    warehouse_name: str | None = None


class MaterialIssueOut(Schema):
    id: int
    number: str
    project_id: int | None
    work_order_id: int | None
    source_warehouse_id: int | None
    issue_date: date
    storekeeper_id: int
    recipient_id: int
    status: str
    posted_at: datetime | None
    notes: str
    created_at: datetime
    created_by_id: int
    lines: list[MaterialIssueLineOut]
