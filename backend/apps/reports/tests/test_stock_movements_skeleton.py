"""Skeleton tests for stock movements query."""

from datetime import date

import pytest

from apps.reports.services.movements_source import MovementEvent
from apps.reports.services.stock_movements import query_movements


@pytest.mark.django_db
def test_query_movements_empty_database_returns_empty_list(period_year_2026):
    period_from, period_to = period_year_2026
    events = query_movements(
        period_from=period_from,
        period_to=period_to,
    )
    assert events == []


def test_movement_event_has_expected_fields():
    ev = MovementEvent(
        warehouse_id=1,
        project_id=2,
        item_kind="material_raw",
        item_id=3,
        group_id=None,
        unit_code="м²",
        posted_at=None,
        qty_delta=10,
        document_type="StockReceipt",
        document_id=5,
        document_number="KOZA-SR-0001",
        document_date=date(2026, 3, 1),
    )
    assert ev.qty_delta == 10
