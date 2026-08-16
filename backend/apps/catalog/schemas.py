from __future__ import annotations

from datetime import datetime

from ninja import Schema


class MaterialOut(Schema):
    id: int
    code: str
    name: str
    default_unit_id: int | None = None
    group_id: int | None = None
    group_path: list[str]
    notes: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class MaterialCreate(Schema):
    code: str = ""
    name: str
    default_unit_id: int | None = None
    group_id: int | None = None
    notes: str = ""


class MaterialUpdate(Schema):
    code: str | None = None
    name: str | None = None
    default_unit_id: int | None = None
    group_id: int | None = None
    notes: str | None = None
    is_active: bool | None = None
