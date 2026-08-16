"""Контракт дат звіту руху (1С-семантика) + ОСВ-опочаток.

1. Звіт ключиться на **облікову дату** (`document_date`), а не на `posted_at`.
   Документ, датований минулим місяцем, але проведений пізніше, потрапляє у
   період своєї облікової дати — як «заднім числом» у 1С.
2. `opening_balance` = `closing − (receipt − issue)` → повна ОСВ-форма
   (Опочаток | Прихід | Видаток | Закінець) для довільного минулого вікна.
"""

from datetime import date
from decimal import Decimal

import pytest
from freezegun import freeze_time

from apps.inventory.models import StockReceipt, StockReceiptLine
from apps.inventory.services.receipts import post_receipt
from apps.reports.schemas import StockMovementsFilter
from apps.reports.services.stock_movements import generate_stock_movements_report

pytestmark = pytest.mark.django_db


def _receipt_dated(*, project, material, warehouse, user, qty, document_date):
    """Створює і проводить StockReceipt із заданою обліковою датою."""
    sr = StockReceipt.objects.create(
        project=project,
        destination_warehouse=warehouse,
        title="Test SR",
        document_date=document_date,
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


def _material_row(report):
    return next((r for r in report.rows if r.group_type == "material"), None)


@freeze_time("2026-06-15")
def test_sole_ungrouped_group_level_collapsed(
    project_a, material_sheet, warehouse_main, admin_user
):
    """Коли під складом єдина група — безгрупова (дублює підсумки складу),
    рівень групи згортається: рядка nomenclature_group немає, а матеріал
    стоїть прямо під складом (level 1, а не 2)."""
    _receipt_dated(
        project=project_a,
        material=material_sheet,
        warehouse=warehouse_main,
        user=admin_user,
        qty=5,
        document_date=date(2026, 6, 1),
    )
    report = generate_stock_movements_report(
        StockMovementsFilter(
            period_from=date(2026, 6, 1),
            period_to=date(2026, 6, 30),
            preset="by_warehouse",
        )
    )
    assert not [r for r in report.rows if r.group_type == "nomenclature_group"]
    wh = next(r for r in report.rows if r.group_type == "warehouse")
    assert wh.level == 0
    mat = _material_row(report)
    assert mat is not None
    assert mat.level == 1


@freeze_time("2026-06-15")
def test_backdated_document_lands_in_business_date_period_not_post_time(
    project_a, material_sheet, warehouse_main, admin_user
):
    """Облікова дата = травень, проведено фактично у червні → рух у травні."""
    sr = _receipt_dated(
        project=project_a,
        material=material_sheet,
        warehouse=warehouse_main,
        user=admin_user,
        qty=12,
        document_date=date(2025, 5, 20),  # рік тому
    )
    sr.refresh_from_db()
    # posted_at — реальний червень 2026 (read-only аудит), не травень 2025.
    assert sr.posted_at.date() == date(2026, 6, 15)

    # Травневе вікно рік тому — рух є як оборот-прихід.
    may = generate_stock_movements_report(
        StockMovementsFilter(
            period_from=date(2025, 5, 1),
            period_to=date(2025, 5, 31),
            preset="by_warehouse",
        )
    )
    may_row = _material_row(may)
    assert may_row is not None
    assert may_row.receipt_qty == Decimal("12")
    assert may_row.closing_balance == Decimal("12")


@freeze_time("2026-06-15")
def test_opening_balance_equals_closing_minus_turnover(
    project_a, material_sheet, warehouse_main, admin_user
):
    """ОСВ: опочаток(10) + прихід(4) − видаток(0) = закінець(14)."""
    _receipt_dated(
        project=project_a,
        material=material_sheet,
        warehouse=warehouse_main,
        user=admin_user,
        qty=10,
        document_date=date(2026, 1, 1),  # до періоду
    )
    _receipt_dated(
        project=project_a,
        material=material_sheet,
        warehouse=warehouse_main,
        user=admin_user,
        qty=4,
        document_date=date(2026, 5, 5),  # у періоді
    )

    report = generate_stock_movements_report(
        StockMovementsFilter(
            period_from=date(2026, 5, 1),
            period_to=date(2026, 5, 31),
            preset="by_warehouse",
        )
    )
    row = _material_row(report)
    assert row is not None
    assert row.opening_balance == Decimal("10")
    assert row.receipt_qty == Decimal("4")
    assert row.issue_qty == Decimal("0")
    assert row.closing_balance == Decimal("14")
    # Інваріант ОСВ.
    assert row.opening_balance == row.closing_balance - (row.receipt_qty - row.issue_qty)


@freeze_time("2026-06-15")
def test_idle_stock_shows_opening_only_row(project_a, material_sheet, warehouse_main, admin_user):
    """Прихід у січні, жодного руху у травні → травневий звіт показує рядок
    матеріалу з opening=closing=10, нуль обороту (як 1С-ОСВ для лежачого запасу)."""
    _receipt_dated(
        project=project_a,
        material=material_sheet,
        warehouse=warehouse_main,
        user=admin_user,
        qty=10,
        document_date=date(2026, 1, 10),
    )

    report = generate_stock_movements_report(
        StockMovementsFilter(
            period_from=date(2026, 5, 1),
            period_to=date(2026, 5, 31),
            preset="by_warehouse",
        )
    )
    row = _material_row(report)
    assert row is not None
    assert row.opening_balance == Decimal("10")
    assert row.receipt_qty == Decimal("0")
    assert row.issue_qty == Decimal("0")
    assert row.closing_balance == Decimal("10")

    # Idle-позиція не має document-дочірніх рядків (рухів у вікні немає).
    assert not [r for r in report.rows if r.group_type == "document"]
    # Підсумок по складу теж включає лежачий запас.
    wh_row = next((r for r in report.rows if r.group_type == "warehouse"), None)
    assert wh_row is not None
    assert wh_row.closing_balance == Decimal("10")


@freeze_time("2026-06-15")
def test_partial_warehouse_total_includes_idle_stock(
    project_a, material_sheet, material_rebar, warehouse_main, admin_user
):
    """Один матеріал рухається у вікні, інший лежить → склад показує обидва,
    а підсумок закінця = сума (а не лише по тому, що рухався)."""
    # Лежить: лист, прихід у січні, нуль руху в травні.
    _receipt_dated(
        project=project_a,
        material=material_sheet,
        warehouse=warehouse_main,
        user=admin_user,
        qty=10,
        document_date=date(2026, 1, 10),
    )
    # Рухається: арматура, прихід у травні.
    _receipt_dated(
        project=project_a,
        material=material_rebar,
        warehouse=warehouse_main,
        user=admin_user,
        qty=4,
        document_date=date(2026, 5, 5),
    )

    report = generate_stock_movements_report(
        StockMovementsFilter(
            period_from=date(2026, 5, 1),
            period_to=date(2026, 5, 31),
            preset="by_warehouse",
        )
    )
    material_rows = [r for r in report.rows if r.group_type == "material"]
    assert len(material_rows) == 2  # і лежачий, і рухомий

    wh_row = next((r for r in report.rows if r.group_type == "warehouse"), None)
    assert wh_row is not None
    # Закінець складу = 10 (лежить) + 4 (прийнято) = 14, не лише 4.
    assert wh_row.closing_balance == Decimal("14")
    assert wh_row.opening_balance == Decimal("10")  # лише лежачий запас на початок
    assert wh_row.receipt_qty == Decimal("4")


@freeze_time("2026-06-15")
def test_idle_stock_by_project_is_project_scoped(
    project_a, project_b, material_sheet, warehouse_main, admin_user
):
    """by_project: лежачий запас проєкту A (той самий матеріал+склад, що рухомий
    запас B) показується під A зі своїм залишком, без contamination від B."""
    # Проєкт A: прихід у січні, лежить у травні.
    _receipt_dated(
        project=project_a,
        material=material_sheet,
        warehouse=warehouse_main,
        user=admin_user,
        qty=10,
        document_date=date(2026, 1, 10),
    )
    # Проєкт B: той самий матеріал/склад, але рух у травні.
    _receipt_dated(
        project=project_b,
        material=material_sheet,
        warehouse=warehouse_main,
        user=admin_user,
        qty=4,
        document_date=date(2026, 5, 5),
    )

    report = generate_stock_movements_report(
        StockMovementsFilter(
            period_from=date(2026, 5, 1),
            period_to=date(2026, 5, 31),
            preset="by_project",
        )
    )

    # Material-рядки per проєкт (трекаємо поточний проєкт зверху-вниз).
    rows_by_project: dict[str, object] = {}
    current: str | None = None
    for r in report.rows:
        if r.group_type == "project":
            current = r.label
        if r.group_type == "material" and current is not None:
            rows_by_project[current] = r

    a_row = rows_by_project.get("Козівка А")
    b_row = rows_by_project.get("Козівка Б")
    assert a_row is not None, "Лежачий запас проєкту A має дати idle-рядок"
    assert b_row is not None

    # A — лежить: opening=closing=10, нуль обороту; НЕ забруднено 14.
    assert a_row.opening_balance == Decimal("10")  # type: ignore[union-attr]
    assert a_row.receipt_qty == Decimal("0")  # type: ignore[union-attr]
    assert a_row.closing_balance == Decimal("10")  # type: ignore[union-attr]
    # B — рух: прихід 4, закінець 4; НЕ забруднено залишком A.
    assert b_row.receipt_qty == Decimal("4")  # type: ignore[union-attr]
    assert b_row.closing_balance == Decimal("4")  # type: ignore[union-attr]

    # Project-summary теж scoped.
    a_sum = next(
        (r for r in report.rows if r.group_type == "project" and r.label == "Козівка А"), None
    )
    b_sum = next(
        (r for r in report.rows if r.group_type == "project" and r.label == "Козівка Б"), None
    )
    assert a_sum is not None and b_sum is not None
    assert a_sum.closing_balance == Decimal("10")
    assert b_sum.closing_balance == Decimal("4")
