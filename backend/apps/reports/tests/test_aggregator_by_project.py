import datetime

from apps.reports.services.movements_aggregator import aggregate_by_preset
from apps.reports.services.movements_source import MovementEvent


def _ev(**kw):  # type: ignore[no-untyped-def]
    defaults = {
        "warehouse_id": 1,
        "project_id": 10,
        "item_kind": "material_raw",
        "item_id": 100,
        "group_id": 200,
        "unit_code": "м²",
        "posted_at": datetime.datetime(2026, 3, 1, tzinfo=datetime.UTC),
        "qty_delta": 5,
        "document_type": "StockReceipt",
        "document_id": 1000,
        "document_number": "KOZA-SR-0001",
        "document_date": datetime.date(2026, 3, 1),
    }
    defaults.update(kw)
    return MovementEvent(**defaults)


def test_null_project_renders_special_group() -> None:
    ev1 = _ev(project_id=10, qty_delta=5)
    ev2 = _ev(project_id=None, qty_delta=3, document_id=1001)
    rows = aggregate_by_preset(
        [ev1, ev2],
        preset="by_project",
        warehouse_labels={1: "Wh"},
        project_labels={10: "Проєкт A"},
        group_labels={200: "Лист"},
        item_labels={("material_raw", 100): "Лист 10мм"},
    )
    project_rows = [r for r in rows if r.group_type == "project"]
    labels = [r.label for r in project_rows]
    assert "Проєкт A" in labels
    assert "Без проєкту" in labels
    # «Без проєкту» MUST come last
    assert labels[-1] == "Без проєкту"


def test_by_project_5_level_depth() -> None:
    ev = _ev()
    rows = aggregate_by_preset(
        [ev],
        preset="by_project",
        warehouse_labels={1: "Wh"},
        project_labels={10: "Проєкт A"},
        group_labels={200: "Лист"},
        item_labels={("material_raw", 100): "Лист 10мм"},
    )
    assert [r.level for r in rows] == [0, 1, 2, 3, 4]
    assert [r.group_type for r in rows] == [
        "project",
        "warehouse",
        "nomenclature_group",
        "material",
        "document",
    ]
    # leaf row should still have drill_url
    leaf = rows[-1]
    assert leaf.drill_url is not None


def test_by_project_aggregates_correctly() -> None:
    ev1 = _ev(project_id=10, qty_delta=5)
    ev2 = _ev(
        project_id=10,
        qty_delta=-3,
        document_id=1001,
        document_type="MaterialIssueNote",
    )
    rows = aggregate_by_preset(
        [ev1, ev2],
        preset="by_project",
        warehouse_labels={1: "Wh"},
        project_labels={10: "Проєкт A"},
        group_labels={200: "Лист"},
        item_labels={("material_raw", 100): "Лист 10мм"},
    )
    project_row = next(r for r in rows if r.group_type == "project")
    assert project_row.receipt_qty == 5
    assert project_row.issue_qty == 3
    assert project_row.closing_balance == 2
