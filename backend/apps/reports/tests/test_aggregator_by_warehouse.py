from datetime import UTC, datetime
from decimal import Decimal

from apps.reports.services.movements_aggregator import aggregate_by_preset
from apps.reports.services.movements_source import MovementEvent


def _make_event(**kw):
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
        "document_number": "KOZA-SR-0001",
        "document_date": datetime(2026, 3, 1).date(),
    }
    defaults.update(kw)
    return MovementEvent(**defaults)


def test_empty_events_yields_empty_rows():
    rows = aggregate_by_preset(
        [],
        preset="by_warehouse",
        warehouse_labels={},
        project_labels={},
        group_labels={},
        item_labels={},
    )
    assert rows == []


def test_single_event_yields_4_level_tree():
    ev = _make_event(qty_delta=5)
    rows = aggregate_by_preset(
        [ev],
        preset="by_warehouse",
        warehouse_labels={1: "Козівка"},
        project_labels={10: "Проєкт A"},
        group_labels={200: "Лист"},
        item_labels={("material_raw", 100): "Лист 10мм"},
    )

    assert [r.level for r in rows] == [0, 1, 2, 3]
    assert [r.group_type for r in rows] == [
        "warehouse",
        "nomenclature_group",
        "material",
        "document",
    ]
    assert rows[0].receipt_qty == Decimal("5")
    assert rows[0].issue_qty == Decimal("0")
    assert rows[0].closing_balance == Decimal("5")
    assert rows[3].drill_url is not None
    assert "stock-receipts" in rows[3].drill_url


def test_two_warehouses_separate_branches():
    ev1 = _make_event(warehouse_id=1, qty_delta=5)
    ev2 = _make_event(warehouse_id=2, qty_delta=8, document_id=2000)
    rows = aggregate_by_preset(
        [ev1, ev2],
        preset="by_warehouse",
        warehouse_labels={1: "Wh1", 2: "Wh2"},
        project_labels={10: "P"},
        group_labels={200: "G"},
        item_labels={("material_raw", 100): "I"},
    )
    wh_rows = [r for r in rows if r.group_type == "warehouse"]
    assert len(wh_rows) == 2
    assert {r.label for r in wh_rows} == {"Wh1", "Wh2"}


def test_negative_event_renders_as_issue():
    """A single -qty event should show issue_qty > 0, closing_balance < 0."""
    ev = _make_event(qty_delta=-3, document_type="MaterialIssueNote", document_id=500)
    rows = aggregate_by_preset(
        [ev],
        preset="by_warehouse",
        warehouse_labels={1: "Wh"},
        project_labels={10: "P"},
        group_labels={200: "G"},
        item_labels={("material_raw", 100): "I"},
    )
    doc_row = next(r for r in rows if r.group_type == "document")
    assert doc_row.receipt_qty == Decimal("0")
    assert doc_row.issue_qty == Decimal("3")
    assert doc_row.closing_balance == Decimal("-3")
    assert "material-issues" in doc_row.drill_url
