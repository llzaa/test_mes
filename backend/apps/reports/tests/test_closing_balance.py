"""Closing-balance support: query_movements with open-start period (period_from=None).

A TRUE closing balance needs every movement from the beginning of time up to
period_to. This test pins the open-start contract: period_from=None means
"no lower bound", so receipts from any earlier date are included.
"""

from datetime import date
from decimal import Decimal

import pytest
from freezegun import freeze_time

from apps.inventory.models import StockReceipt, StockReceiptLine
from apps.inventory.services.receipts import post_receipt
from apps.reports.schemas import StockMovementsFilter
from apps.reports.services.stock_movements import generate_stock_movements_report, query_movements


def _make_posted_receipt(*, project, material, warehouse, user, qty):
    sr = StockReceipt.objects.create(
        project=project,
        destination_warehouse=warehouse,
        title="Test SR",
        created_by=user,
    )
    StockReceiptLine.objects.create(
        receipt=sr,
        material=material,
        quantity=qty,
        length_mm=6000,
        weight_kg=Decimal("70.650"),
    )
    post_receipt(sr, user)
    return sr


@pytest.mark.django_db
def test_open_start_period_includes_whole_history_up_to_period_to(
    project_a, material_sheet, warehouse_main, admin_user, default_warehouse
):
    # Receipt deep in the past (qty 5) and one mid-period (qty 3).
    with freeze_time("2026-01-10"):
        _make_posted_receipt(
            project=project_a,
            material=material_sheet,
            warehouse=warehouse_main,
            user=admin_user,
            qty=5,
        )
    with freeze_time("2026-05-10"):
        _make_posted_receipt(
            project=project_a,
            material=material_sheet,
            warehouse=warehouse_main,
            user=admin_user,
            qty=3,
        )

    events = query_movements(
        period_from=None,
        period_to=date(2026, 5, 31),
    )

    # Both receipts fall before period_to and have no lower bound → both counted.
    assert len(events) == 2
    assert sum(e.qty_delta for e in events) == 8


@pytest.mark.django_db
def test_generate_report_closing_balance_is_full_history_not_period_net(
    project_a, material_sheet, warehouse_main, admin_user
):
    """closing_balance must be Σ(all movements up to period_to), not period net.

    Pre-period receipt:  qty=10  (2026-01-01) — outside filter window
    In-period receipt:   qty=4   (2026-05-05) — inside filter window
    Expected closing:    14      (full history)
    Expected receipt_qty: 4      (period only)
    Wrong (old) value:   closing=4 (period-only net)
    """
    with freeze_time("2026-01-01"):
        _make_posted_receipt(
            project=project_a,
            material=material_sheet,
            warehouse=warehouse_main,
            user=admin_user,
            qty=10,
        )
    with freeze_time("2026-05-05"):
        _make_posted_receipt(
            project=project_a,
            material=material_sheet,
            warehouse=warehouse_main,
            user=admin_user,
            qty=4,
        )

    report = generate_stock_movements_report(
        StockMovementsFilter(
            period_from=date(2026, 5, 1),
            period_to=date(2026, 5, 31),
            preset="by_warehouse",
        )
    )

    material_row = next(
        (r for r in report.rows if r.group_type == "material"),
        None,
    )
    assert material_row is not None, "Expected a 'material' group_type row in report"
    assert material_row.receipt_qty == Decimal("4"), (
        f"receipt_qty should be period-only (4), got {material_row.receipt_qty}"
    )
    assert material_row.closing_balance == Decimal("14"), (
        f"closing_balance should be full-history total (14), got {material_row.closing_balance}"
    )


@pytest.mark.django_db
@freeze_time("2026-06-15")
def test_open_start_period_still_excludes_movements_after_period_to(
    project_a, material_sheet, warehouse_main, admin_user, default_warehouse
):
    # Posted AFTER period_to — must be excluded even with no lower bound.
    _make_posted_receipt(
        project=project_a,
        material=material_sheet,
        warehouse=warehouse_main,
        user=admin_user,
        qty=7,
    )

    events = query_movements(
        period_from=None,
        period_to=date(2026, 5, 31),
    )

    assert events == []


@pytest.mark.django_db
@freeze_time("2026-05-01")
def test_by_project_closing_balance_is_project_scoped(
    project_a, project_b, material_sheet, warehouse_main, admin_user
):
    """Closing balance in by_project preset must be per-project, not shared.

    BUG: _closing_by_item was keyed (item_kind, item_id, warehouse_id) without
    project_id, so when project_a and project_b both have movements for the same
    material+warehouse, both project rows saw the combined total (10+5=15)
    instead of their respective amounts (10 and 5).
    """
    _make_posted_receipt(
        project=project_a,
        material=material_sheet,
        warehouse=warehouse_main,
        user=admin_user,
        qty=10,
    )
    _make_posted_receipt(
        project=project_b,
        material=material_sheet,
        warehouse=warehouse_main,
        user=admin_user,
        qty=5,
    )

    report = generate_stock_movements_report(
        StockMovementsFilter(
            period_from=date(2026, 1, 1),
            period_to=date(2026, 12, 31),
            preset="by_project",
        )
    )

    # Find material-level rows per project
    rows_by_project: dict[str, object] = {}
    current_project_label: str | None = None
    for row in report.rows:
        if row.group_type == "project":
            current_project_label = row.label
        if row.group_type == "material" and current_project_label is not None:
            rows_by_project[current_project_label] = row

    proj_a_row = rows_by_project.get("Козівка А")
    proj_b_row = rows_by_project.get("Козівка Б")

    assert proj_a_row is not None, "Expected a material row under project A"
    assert proj_b_row is not None, "Expected a material row under project B"

    # Project A: only its own 10 units should appear in closing balance
    assert proj_a_row.closing_balance == Decimal("10"), (  # type: ignore[union-attr]
        f"Project A closing balance should be 10, got {proj_a_row.closing_balance}"  # type: ignore[union-attr]
    )
    # Project B: only its own 5 units should appear in closing balance
    assert proj_b_row.closing_balance == Decimal("5"), (  # type: ignore[union-attr]
        f"Project B closing balance should be 5, got {proj_b_row.closing_balance}"  # type: ignore[union-attr]
    )
    # Sanity: they should NOT both report the combined total of 15
    assert proj_a_row.closing_balance != Decimal("15"), "BUG: double-counting across projects"  # type: ignore[union-attr]
    assert proj_b_row.closing_balance != Decimal("15"), "BUG: double-counting across projects"  # type: ignore[union-attr]

    # Project-level summary rows should also have correct closing balances
    proj_a_summary = next(
        (r for r in report.rows if r.group_type == "project" and r.label == "Козівка А"),
        None,
    )
    proj_b_summary = next(
        (r for r in report.rows if r.group_type == "project" and r.label == "Козівка Б"),
        None,
    )

    assert proj_a_summary is not None, "Expected a project-level summary row for Project A"
    assert proj_b_summary is not None, "Expected a project-level summary row for Project B"

    assert proj_a_summary.closing_balance == Decimal("10"), (  # type: ignore[union-attr]
        f"Project A summary closing balance should be 10, got {proj_a_summary.closing_balance}"  # type: ignore[union-attr]
    )
    assert proj_b_summary.closing_balance == Decimal("5"), (  # type: ignore[union-attr]
        f"Project B summary closing balance should be 5, got {proj_b_summary.closing_balance}"  # type: ignore[union-attr]
    )
