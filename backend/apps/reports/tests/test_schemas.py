from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from apps.reports.schemas import (
    StockMovementsFilter,
    StockMovementsRow,
)


class TestStockMovementsFilter:
    def test_minimal_valid_filter(self):
        f = StockMovementsFilter(
            period_from=date(2026, 1, 1),
            period_to=date(2026, 12, 31),
        )
        assert f.preset == "by_warehouse"  # default
        assert f.project_ids is None
        assert f.item_kinds is None

    def test_period_to_before_from_rejected(self):
        with pytest.raises(ValidationError, match="period_to"):
            StockMovementsFilter(
                period_from=date(2026, 12, 31),
                period_to=date(2026, 1, 1),
            )

    def test_invalid_preset_rejected(self):
        with pytest.raises(ValidationError):
            StockMovementsFilter(
                period_from=date(2026, 1, 1),
                period_to=date(2026, 12, 31),
                preset="random_preset",
            )


class TestStockMovementsRow:
    def test_aggregate_row_has_no_unit(self):
        row = StockMovementsRow(
            level=0,
            group_type="warehouse",
            group_id=42,
            label="Козівка ангар",
            unit_code=None,
            opening_balance=Decimal("0.000"),
            receipt_qty=Decimal("100.000"),
            issue_qty=Decimal("80.000"),
            closing_balance=Decimal("20.000"),
            drill_url=None,
        )
        assert row.unit_code is None
        assert row.drill_url is None

    def test_document_row_has_drill_url(self):
        row = StockMovementsRow(
            level=3,
            group_type="document",
            group_id=106,
            label="Переміщення ТС106 06.03.2026",
            unit_code="м²",
            opening_balance=Decimal("0.000"),
            receipt_qty=Decimal("18.000"),
            issue_qty=Decimal("0.000"),
            closing_balance=Decimal("18.000"),
            drill_url="/transfers/106",
        )
        assert row.drill_url == "/transfers/106"
