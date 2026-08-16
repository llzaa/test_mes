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
        "document_number": "KOZA-SR-0001",
        "document_date": datetime(2026, 3, 1).date(),
    }
    defaults.update(kw)
    return MovementEvent(**defaults)


def test_by_material_groups_one_item_across_warehouses():
    ev1 = _ev(warehouse_id=1, qty_delta=5)
    ev2 = _ev(warehouse_id=2, qty_delta=3, document_id=1001)
    rows = aggregate_by_preset(
        [ev1, ev2],
        preset="by_material",
        warehouse_labels={1: "WhA", 2: "WhB"},
        project_labels={},
        group_labels={200: "Лист"},
        item_labels={("material_raw", 100): "Лист 10мм"},
    )
    assert [r.level for r in rows[:3]] == [0, 1, 2]
    assert [r.group_type for r in rows[:3]] == [
        "nomenclature_group",
        "material",
        "warehouse",
    ]
    wh_rows = [r for r in rows if r.group_type == "warehouse"]
    assert len(wh_rows) == 2


def test_by_material_two_groups():
    ev_sheet = _ev(item_id=100, group_id=200, unit_code="м²")
    ev_rebar = _ev(item_id=101, group_id=201, unit_code="т", document_id=1001)
    rows = aggregate_by_preset(
        [ev_sheet, ev_rebar],
        preset="by_material",
        warehouse_labels={1: "Wh"},
        project_labels={},
        group_labels={200: "Лист", 201: "Арматура"},
        item_labels={
            ("material_raw", 100): "Лист 10мм",
            ("material_raw", 101): "Арматура 12мм",
        },
    )
    group_rows = [r for r in rows if r.group_type == "nomenclature_group"]
    assert len(group_rows) == 2
    assert {r.label for r in group_rows} == {"Лист", "Арматура"}
