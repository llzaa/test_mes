from datetime import UTC, datetime

from apps.reports.services.movements_aggregator import aggregate_by_preset
from apps.reports.services.movements_source import MovementEvent


def _ev(**kw):
    defaults = {
        "warehouse_id": 1,
        "project_id": 10,
        "item_kind": "material_raw",
        "item_id": 100,
        "group_id": 200,
        "unit_code": "м²",
        "posted_at": datetime(2026, 3, 1, tzinfo=UTC),
        "qty_delta": 5,
        "document_type": "StockReceipt",
        "document_id": 1000,
        "document_number": "N1",
        "document_date": datetime(2026, 3, 1).date(),
    }
    defaults.update(kw)
    return MovementEvent(**defaults)


def test_warehouse_with_mixed_units_has_none_at_aggregate():
    """When two materials with different units sit in one warehouse,
    the warehouse-level summary row exposes unit_code=None (heterogeneous)
    while leaf document rows keep their actual unit."""
    ev_sqm = _ev(unit_code="м²", item_id=100)
    ev_t = _ev(unit_code="т", item_id=101, document_id=1001)
    rows = aggregate_by_preset(
        [ev_sqm, ev_t],
        preset="by_warehouse",
        warehouse_labels={1: "Wh"},
        project_labels={},
        group_labels={200: "G"},
        item_labels={
            ("material_raw", 100): "Лист",
            ("material_raw", 101): "Арматура",
        },
    )
    warehouse_row = next(r for r in rows if r.level == 0)
    assert warehouse_row.unit_code is None

    leafs = [r for r in rows if r.group_type == "document"]
    assert {leaf.unit_code for leaf in leafs} == {"м²", "т"}


def test_homogeneous_units_exposed_at_aggregate():
    """When all child events share a unit, the aggregate row exposes it."""
    ev1 = _ev(unit_code="м²", item_id=100)
    ev2 = _ev(unit_code="м²", item_id=101, document_id=1001)
    rows = aggregate_by_preset(
        [ev1, ev2],
        preset="by_warehouse",
        warehouse_labels={1: "Wh"},
        project_labels={},
        group_labels={200: "G"},
        item_labels={
            ("material_raw", 100): "Лист 1",
            ("material_raw", 101): "Лист 2",
        },
    )
    warehouse_row = next(r for r in rows if r.level == 0)
    assert warehouse_row.unit_code == "м²"
