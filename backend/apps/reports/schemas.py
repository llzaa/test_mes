from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from ninja import Schema
from pydantic import Field, model_validator

Preset = Literal["by_warehouse", "by_material", "by_project"]
ItemKind = Literal["material_raw", "material_remnant", "part", "assembly"]
GroupType = Literal[
    "warehouse",
    "project",
    "nomenclature_group",
    "material",
    "part",
    "assembly",
    "document",
]


class StockMovementsFilter(Schema):
    period_from: date
    period_to: date
    preset: Preset = "by_warehouse"
    project_ids: list[int] | None = None
    warehouse_ids: list[int] | None = None
    item_kinds: list[ItemKind] | None = None
    group_ids: list[int] | None = None

    @model_validator(mode="after")
    def _check_period_order(self) -> StockMovementsFilter:
        if self.period_to < self.period_from:
            raise ValueError("period_to must be >= period_from")
        return self


class StockMovementsRow(Schema):
    level: int = Field(ge=0)
    group_type: GroupType
    group_id: int | None
    label: str
    unit_code: str | None
    opening_balance: Decimal
    receipt_qty: Decimal
    issue_qty: Decimal
    closing_balance: Decimal
    drill_url: str | None


class PeriodOut(Schema):
    from_: date = Field(alias="from")
    to: date

    class Config:
        populate_by_name = True


class StockMovementsReportOut(Schema):
    period: PeriodOut
    preset: Preset
    rows: list[StockMovementsRow]
    generated_at: datetime
