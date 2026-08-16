"""Tests for transfer service (Task 9 — warehouse-model plan).

Coverage:
- post_transfer: MSL find-or-create / merge / insufficient source / empty
- post_transfer: MSI move + status guard
- unpost_transfer: MSL / MSI reversal + target-insufficient guard
- numbering: per-(warehouse, year) sequencing
"""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from apps.bom.tests.factories import ProjectFactory
from apps.catalog.tests.factories import MaterialFactory
from apps.core.tests.factories import UserFactory
from apps.inventory.models import MaterialStockLot
from apps.inventory.tests.factories import (
    MaterialStockItemFactory,
    MaterialStockLotFactory,
)
from apps.warehouse.factories import TransferFactory, WarehouseFactory
from apps.warehouse.models import Transfer, TransferLine
from apps.warehouse.services.numbering import allocate_transfer_number
from apps.warehouse.services.transfer import post_transfer, unpost_transfer

pytestmark = pytest.mark.django_db


# --- Helpers ---------------------------------------------------------------


def _make_transfer(source, dest, target_project=None):
    return TransferFactory(
        source_warehouse=source,
        destination_warehouse=dest,
        target_project=target_project,
    )


# --- post_transfer: MSL ---------------------------------------------------


def test_post_transfer_msl_find_or_create() -> None:
    """No existing destination MSL → create new lot у dest з skype полів src."""
    project = ProjectFactory()
    material = MaterialFactory()
    src_wh = WarehouseFactory()
    dest_wh = WarehouseFactory()
    src_lot = MaterialStockLotFactory(
        project=project,
        material=material,
        warehouse=src_wh,
        quantity=10,
        length_mm=6000,
    )
    t = _make_transfer(src_wh, dest_wh)
    TransferLine.objects.create(transfer=t, material_stock_lot=src_lot, quantity=3)

    user = UserFactory()
    post_transfer(t.id, posted_by_id=user.id)

    src_lot.refresh_from_db()
    assert src_lot.quantity == 7
    dest_lots = MaterialStockLot.objects.filter(warehouse=dest_wh, material=material)
    assert dest_lots.count() == 1
    assert dest_lots.first().quantity == 3


def test_post_transfer_msl_merges_existing() -> None:
    """Existing destination MSL with matching key → quantity merged."""
    project = ProjectFactory()
    material = MaterialFactory()
    src_wh = WarehouseFactory()
    dest_wh = WarehouseFactory()
    src_lot = MaterialStockLotFactory(
        project=project,
        material=material,
        warehouse=src_wh,
        quantity=10,
        length_mm=6000,
    )
    target_lot = MaterialStockLotFactory(
        project=project,
        material=material,
        warehouse=dest_wh,
        quantity=5,
        length_mm=6000,
        origin=src_lot.origin,
    )
    t = _make_transfer(src_wh, dest_wh, target_project=project)
    TransferLine.objects.create(transfer=t, material_stock_lot=src_lot, quantity=4)

    user = UserFactory()
    post_transfer(t.id, posted_by_id=user.id)

    src_lot.refresh_from_db()
    target_lot.refresh_from_db()
    assert src_lot.quantity == 6
    assert target_lot.quantity == 9
    # no new lot created
    assert MaterialStockLot.objects.filter(warehouse=dest_wh, material=material).count() == 1


def test_post_transfer_msl_insufficient_source_blocks() -> None:
    project = ProjectFactory()
    material = MaterialFactory()
    src_wh = WarehouseFactory()
    dest_wh = WarehouseFactory()
    src_lot = MaterialStockLotFactory(
        project=project,
        material=material,
        warehouse=src_wh,
        quantity=2,
        length_mm=6000,
    )
    t = _make_transfer(src_wh, dest_wh)
    TransferLine.objects.create(transfer=t, material_stock_lot=src_lot, quantity=5)

    user = UserFactory()
    with pytest.raises(ValidationError):
        post_transfer(t.id, posted_by_id=user.id)


def test_post_transfer_empty_blocks() -> None:
    src_wh = WarehouseFactory()
    dest_wh = WarehouseFactory()
    t = _make_transfer(src_wh, dest_wh)
    user = UserFactory()
    with pytest.raises(ValidationError):
        post_transfer(t.id, posted_by_id=user.id)


# --- post_transfer: MSI ---------------------------------------------------


def test_post_transfer_msi_moves_warehouse() -> None:
    project = ProjectFactory()
    src_wh = WarehouseFactory()
    dest_wh = WarehouseFactory()
    msi = MaterialStockItemFactory(project=project, warehouse=src_wh)
    t = _make_transfer(src_wh, dest_wh)
    TransferLine.objects.create(transfer=t, material_stock_item=msi, quantity=1)

    user = UserFactory()
    post_transfer(t.id, posted_by_id=user.id)

    msi.refresh_from_db()
    assert msi.warehouse_id == dest_wh.id


# --- post_transfer: project re-stamp (ADR-0006) ---------------------------


def test_post_transfer_msl_restamps_project() -> None:
    """ADR-0006: Transfer з target_project перепризначає власність MSL."""
    p1 = ProjectFactory()
    p2 = ProjectFactory()
    src_wh = WarehouseFactory()
    dest_wh = WarehouseFactory()
    src_lot = MaterialStockLotFactory(project=p1, warehouse=src_wh, quantity=10, length_mm=6000)
    t = _make_transfer(src_wh, dest_wh, target_project=p2)
    line = TransferLine.objects.create(transfer=t, material_stock_lot=src_lot, quantity=3)

    post_transfer(t.id, posted_by_id=UserFactory().id)

    new_lot = MaterialStockLot.objects.get(warehouse=dest_wh, project=p2)
    assert new_lot.quantity == 3
    line.refresh_from_db()
    assert line.original_project_id == p1.id


def test_post_transfer_msl_restamps_receipt_origin_lot() -> None:
    """ADR-0006 headline: чужий receipt-origin лот заводиться у проєкт через
    Transfer. Новий лот скидає receipt-провенанс (origin=ADJUSTMENT) — інакше
    MSL.clean() заблокував би receipt-line/project coherence."""
    from apps.catalog.tests.factories import MaterialFactory
    from apps.inventory.models import StockReceipt, StockReceiptLine

    p1 = ProjectFactory()
    p2 = ProjectFactory()
    material = MaterialFactory()
    src_wh = WarehouseFactory()
    dest_wh = WarehouseFactory()
    user = UserFactory()
    receipt = StockReceipt.objects.create(
        project=p1, title="R", status=StockReceipt.Status.POSTED, created_by=user
    )
    rl = StockReceiptLine.objects.create(
        receipt=receipt, material=material, quantity=5, length_mm=6000
    )
    src_lot = MaterialStockLot.objects.create(
        project=p1,
        material=material,
        warehouse=src_wh,
        quantity=5,
        length_mm=6000,
        origin=MaterialStockLot.Origin.RECEIPT,
        receipt_line=rl,
    )
    t = _make_transfer(src_wh, dest_wh, target_project=p2)
    TransferLine.objects.create(transfer=t, material_stock_lot=src_lot, quantity=2)

    post_transfer(t.id, posted_by_id=user.id)

    new_lot = MaterialStockLot.objects.get(warehouse=dest_wh, project=p2)
    assert new_lot.quantity == 2
    assert new_lot.origin == MaterialStockLot.Origin.ADJUSTMENT
    assert new_lot.receipt_line_id is None


def test_post_transfer_msi_restamps_project() -> None:
    """ADR-0006: MSI re-stamp project + warehouse rebind; unpost restores."""
    p1 = ProjectFactory()
    p2 = ProjectFactory()
    src_wh = WarehouseFactory()
    dest_wh = WarehouseFactory()
    msi = MaterialStockItemFactory(project=p1, warehouse=src_wh)
    t = _make_transfer(src_wh, dest_wh, target_project=p2)
    line = TransferLine.objects.create(transfer=t, material_stock_item=msi, quantity=1)

    post_transfer(t.id, posted_by_id=UserFactory().id)
    msi.refresh_from_db()
    assert msi.warehouse_id == dest_wh.id
    assert msi.project_id == p2.id
    line.refresh_from_db()
    assert line.original_project_id == p1.id

    unpost_transfer(t.id)
    msi.refresh_from_db()
    assert msi.warehouse_id == src_wh.id
    assert msi.project_id == p1.id


# --- post_transfer: StockItem (part/assembly) — catalog-locked -------------


def test_post_transfer_stock_item_moves_warehouse_keeps_project() -> None:
    """ADR-0006: StockItem (деталь/вузол) переміщується у dest; project НЕ
    змінюється (catalog-locked == target_project)."""
    from apps.inventory.models import StockItem
    from apps.inventory.tests.factories import StockItemFactory

    project = ProjectFactory()
    src_wh = WarehouseFactory()
    dest_wh = WarehouseFactory()
    si = StockItemFactory(project=project, warehouse=src_wh, status=StockItem.Status.AVAILABLE)
    t = _make_transfer(src_wh, dest_wh, target_project=project)
    line = TransferLine.objects.create(transfer=t, stock_item=si, quantity=1)

    post_transfer(t.id, posted_by_id=UserFactory().id)
    si.refresh_from_db()
    assert si.warehouse_id == dest_wh.id
    assert si.project_id == project.id
    line.refresh_from_db()
    assert line.original_project_id == project.id

    unpost_transfer(t.id)
    si.refresh_from_db()
    assert si.warehouse_id == src_wh.id
    assert si.project_id == project.id


def test_stock_item_line_target_project_mismatch_rejected() -> None:
    """ADR-0006: StockItem line з target_project != si.project → ValidationError
    (catalog-lock; деталь/вузол не перештампується)."""
    from apps.inventory.tests.factories import StockItemFactory
    from apps.warehouse.services.transfer import update_draft

    p1 = ProjectFactory()
    p2 = ProjectFactory()
    src_wh = WarehouseFactory()
    dest_wh = WarehouseFactory()
    si = StockItemFactory(project=p1, warehouse=src_wh)
    t = _make_transfer(src_wh, dest_wh, target_project=p2)
    from apps.warehouse.services.transfer import TransferLineInput

    with pytest.raises(ValidationError):
        update_draft(transfer=t, lines=[TransferLineInput(quantity=1, stock_item_id=si.id)])


# --- post_transfer: warehouse ownership guard -----------------------------


def test_post_transfer_blocks_msl_from_wrong_warehouse() -> None:
    """MSL прив'язана до іншого warehouse (admin-PATCH trick) → ValidationError.

    Без цієї перевірки адмін через PATCH міг би прив'язати лот зі стороннього
    warehouse B до transfer (source=A, dest=C), і B втратив би stock без
    документального зв'язку.
    """
    project = ProjectFactory()
    src_wh = WarehouseFactory()
    dest_wh = WarehouseFactory()
    other_wh = WarehouseFactory()
    foreign_lot = MaterialStockLotFactory(
        project=project,
        warehouse=other_wh,
        quantity=10,
        length_mm=6000,
    )
    t = _make_transfer(src_wh, dest_wh)
    TransferLine.objects.create(transfer=t, material_stock_lot=foreign_lot, quantity=3)

    user = UserFactory()
    with pytest.raises(ValidationError) as exc:
        post_transfer(t.id, posted_by_id=user.id)
    assert "lines" in exc.value.message_dict


def test_post_transfer_blocks_msi_from_wrong_warehouse() -> None:
    """MSI прив'язана до іншого warehouse → ValidationError за полем 'lines'."""
    project = ProjectFactory()
    src_wh = WarehouseFactory()
    dest_wh = WarehouseFactory()
    other_wh = WarehouseFactory()
    foreign_msi = MaterialStockItemFactory(project=project, warehouse=other_wh)
    t = _make_transfer(src_wh, dest_wh)
    TransferLine.objects.create(transfer=t, material_stock_item=foreign_msi, quantity=1)

    user = UserFactory()
    with pytest.raises(ValidationError) as exc:
        post_transfer(t.id, posted_by_id=user.id)
    assert "lines" in exc.value.message_dict


# --- post_transfer: state + posted_at -------------------------------------


def test_post_transfer_sets_status_and_posted_at() -> None:
    src_wh = WarehouseFactory()
    dest_wh = WarehouseFactory()
    src_lot = MaterialStockLotFactory(warehouse=src_wh, quantity=10)
    t = _make_transfer(src_wh, dest_wh)
    TransferLine.objects.create(transfer=t, material_stock_lot=src_lot, quantity=1)

    user = UserFactory()
    result = post_transfer(t.id, posted_by_id=user.id)
    assert result.status == Transfer.Status.POSTED
    assert result.posted_at is not None


# --- unpost_transfer: MSL -------------------------------------------------


def test_unpost_transfer_msl_reverses() -> None:
    project = ProjectFactory()
    material = MaterialFactory()
    src_wh = WarehouseFactory()
    dest_wh = WarehouseFactory()
    src_lot = MaterialStockLotFactory(
        project=project,
        material=material,
        warehouse=src_wh,
        quantity=10,
        length_mm=6000,
    )
    t = _make_transfer(src_wh, dest_wh)
    TransferLine.objects.create(transfer=t, material_stock_lot=src_lot, quantity=3)

    user = UserFactory()
    post_transfer(t.id, posted_by_id=user.id)
    src_lot.refresh_from_db()
    assert src_lot.quantity == 7
    dest_lot = MaterialStockLot.objects.get(warehouse=dest_wh, material=material)
    assert dest_lot.quantity == 3

    unpost_transfer(t.id)
    src_lot.refresh_from_db()
    dest_lot.refresh_from_db()
    assert src_lot.quantity == 10
    assert dest_lot.quantity == 0
    t.refresh_from_db()
    assert t.status == Transfer.Status.DRAFT
    assert t.posted_at is None


def test_unpost_transfer_msi_reverses() -> None:
    project = ProjectFactory()
    src_wh = WarehouseFactory()
    dest_wh = WarehouseFactory()
    msi = MaterialStockItemFactory(project=project, warehouse=src_wh)
    t = _make_transfer(src_wh, dest_wh)
    TransferLine.objects.create(transfer=t, material_stock_item=msi, quantity=1)

    user = UserFactory()
    post_transfer(t.id, posted_by_id=user.id)
    msi.refresh_from_db()
    assert msi.warehouse_id == dest_wh.id

    unpost_transfer(t.id)
    msi.refresh_from_db()
    assert msi.warehouse_id == src_wh.id


def test_unpost_transfer_msl_insufficient_target_blocks() -> None:
    """Якщо target MSL у destination було спожито downstream (qty < line.qty) — guard."""
    project = ProjectFactory()
    material = MaterialFactory()
    src_wh = WarehouseFactory()
    dest_wh = WarehouseFactory()
    src_lot = MaterialStockLotFactory(
        project=project,
        material=material,
        warehouse=src_wh,
        quantity=10,
        length_mm=6000,
    )
    t = _make_transfer(src_wh, dest_wh)
    TransferLine.objects.create(transfer=t, material_stock_lot=src_lot, quantity=4)

    user = UserFactory()
    post_transfer(t.id, posted_by_id=user.id)
    # simulate downstream consumption: target.quantity дропаємо
    target = MaterialStockLot.objects.get(warehouse=dest_wh, material=material)
    target.quantity = 1
    target.save(update_fields=["quantity", "updated_at"])

    with pytest.raises(ValidationError):
        unpost_transfer(t.id)


# --- state-guards ---------------------------------------------------------


def test_post_transfer_already_posted_blocks() -> None:
    """Повторний post вже POSTED документа → ValidationError за полем 'status'."""
    src_wh = WarehouseFactory()
    dest_wh = WarehouseFactory()
    src_lot = MaterialStockLotFactory(warehouse=src_wh, quantity=10)
    t = _make_transfer(src_wh, dest_wh)
    TransferLine.objects.create(transfer=t, material_stock_lot=src_lot, quantity=1)

    user = UserFactory()
    post_transfer(t.id, posted_by_id=user.id)

    with pytest.raises(ValidationError) as exc:
        post_transfer(t.id, posted_by_id=user.id)
    assert "status" in exc.value.message_dict


def test_unpost_transfer_draft_blocks() -> None:
    """Unpost DRAFT документа → ValidationError за полем 'status'."""
    src_wh = WarehouseFactory()
    dest_wh = WarehouseFactory()
    src_lot = MaterialStockLotFactory(warehouse=src_wh, quantity=10)
    t = _make_transfer(src_wh, dest_wh)
    TransferLine.objects.create(transfer=t, material_stock_lot=src_lot, quantity=1)

    with pytest.raises(ValidationError) as exc:
        unpost_transfer(t.id)
    assert "status" in exc.value.message_dict


def test_post_transfer_msi_status_not_available_blocks() -> None:
    """MSI зі статусом CONSUMED не дозволено переміщати → ValidationError."""
    from apps.inventory.models import MaterialStockItem

    project = ProjectFactory()
    src_wh = WarehouseFactory()
    dest_wh = WarehouseFactory()
    msi = MaterialStockItemFactory(project=project, warehouse=src_wh)
    msi.status = MaterialStockItem.Status.CONSUMED
    msi.save(update_fields=["status", "updated_at"])
    t = _make_transfer(src_wh, dest_wh)
    TransferLine.objects.create(transfer=t, material_stock_item=msi, quantity=1)

    user = UserFactory()
    with pytest.raises(ValidationError) as exc:
        post_transfer(t.id, posted_by_id=user.id)
    assert "material_stock_item" in exc.value.message_dict


def test_unpost_transfer_msi_multi_hop_blocks() -> None:
    """Якщо MSI перенесено далі (warehouse != destination) — unpost блокується."""
    project = ProjectFactory()
    src_wh = WarehouseFactory()
    dest_wh = WarehouseFactory()
    next_wh = WarehouseFactory()
    msi = MaterialStockItemFactory(project=project, warehouse=src_wh)
    t = _make_transfer(src_wh, dest_wh)
    TransferLine.objects.create(transfer=t, material_stock_item=msi, quantity=1)

    user = UserFactory()
    post_transfer(t.id, posted_by_id=user.id)
    msi.refresh_from_db()
    assert msi.warehouse_id == dest_wh.id

    # імітуємо подальше переміщення (другий hop)
    msi.warehouse = next_wh
    msi.save(update_fields=["warehouse", "updated_at"])

    with pytest.raises(ValidationError) as exc:
        unpost_transfer(t.id)
    assert "material_stock_item" in exc.value.message_dict


# --- numbering -----------------------------------------------------------


def test_numbering_per_warehouse_per_year() -> None:
    w1 = WarehouseFactory(code="W-X")
    w2 = WarehouseFactory(code="W-Y")

    n1a = allocate_transfer_number("W-X", w1.id, year=2026)
    n1b = allocate_transfer_number("W-X", w1.id, year=2026)
    n2a = allocate_transfer_number("W-Y", w2.id, year=2026)
    n2b = allocate_transfer_number("W-Y", w2.id, year=2026)
    n1c_2027 = allocate_transfer_number("W-X", w1.id, year=2027)

    assert n1a == "T-W-X-2026-0001"
    assert n1b == "T-W-X-2026-0002"
    assert n2a == "T-W-Y-2026-0001"
    assert n2b == "T-W-Y-2026-0002"
    assert n1c_2027 == "T-W-X-2027-0001"
