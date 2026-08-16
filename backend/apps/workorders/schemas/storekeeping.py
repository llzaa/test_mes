"""Ninja-схеми для черги комірника (Phase 12)."""

from __future__ import annotations

from datetime import date

from ninja import Schema


class PendingWOOut(Schema):
    work_order_id: int
    work_order_number: str
    project_id: int
    project_name: str
    work_date: date
    lines_count: int
    remaining_qty: int
