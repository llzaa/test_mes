"""Ninja-схеми для виробничого звіту (ADR-0003 Ітер 1: без return_lines)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from ninja import Schema
from pydantic import Field


class ProductionReportLineIn(Schema):
    task_line_id: int
    produced_qty: int = Field(ge=0)
    hours_spent: Decimal = Field(ge=0)
    material_consumed_qty: int = Field(ge=0, default=0)
    consumed_from_lot_id: int | None = None
    notes: str = ""


class ProductionReportUpdateIn(Schema):
    shift_date: date | None = None
    project_id: int | None = None
    work_order_id: int | None = None
    lines: list[ProductionReportLineIn] | None = None
    notes: str | None = None


class ProductionReportLineOut(Schema):
    id: int
    task_line_id: int
    produced_qty: int
    hours_spent: Decimal
    material_consumed_qty: int
    consumed_from_lot_id: int | None
    notes: str


class ProductionReportOut(Schema):
    id: int
    number: str
    project_id: int | None
    work_order_id: int | None
    shift_date: date
    created_by_id: int
    status: str
    posted_at: datetime | None
    reversal_of_id: int | None
    notes: str
    created_at: datetime
    goods_receipt_id: int | None
    lines: list[ProductionReportLineOut]
