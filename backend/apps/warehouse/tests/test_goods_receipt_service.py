"""Tests for goods_receipt service (PR3, ADR-0003)."""

from __future__ import annotations

from datetime import date

import pytest
from django.core.exceptions import ValidationError

from apps.bom.models import Assembly, Part, Project
from apps.catalog.models import Material
from apps.core.models import User
from apps.inventory.models import (
    MaterialStockItem,
    MaterialStockLot,
    StockItem,
)
from apps.warehouse.models import GoodsReceipt
from apps.warehouse.services.goods_receipt import (
    GoodsReceiptLineInput,
    create_draft,
    delete_draft,
    post,
    unpost,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def project():
    return Project.objects.create(code="GR-T", name="GR test project")


@pytest.fixture
def admin_user():
    return User.objects.create_superuser(
        tab_no="GR-A",
        email="gr-admin@mail.com",
        password="pw",
        last_name="ГРАдмін",
    )


@pytest.fixture
def material():
    return Material.objects.create(code="ST-GR", name="Сталь GR")


@pytest.fixture
def part(project, material):
    return Part.objects.create(project=project, material=material, code="P-GR-1", name="P-GR-1")


@pytest.fixture
def assembly(project):
    return Assembly.objects.create(project=project, code="A-GR-1", name="A-GR-1")


def _make_draft(project, admin_user, lines, destination_warehouse=None):
    return create_draft(
        project=project,
        receipt_date=date(2026, 5, 17),
        storekeeper=admin_user,
        created_by=admin_user,
        lines=lines,
        destination_warehouse=destination_warehouse,
    )


def test_create_draft_allocates_number(project, admin_user, material):
    gr = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=2, material_id=material.id, length_mm=6000)],
    )
    assert gr.status == GoodsReceipt.Status.DRAFT
    assert gr.number.startswith(f"GR-{date.today().year}-")


def test_post_material_whole_creates_lot(project, admin_user, material, default_warehouse):
    gr = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=3, material_id=material.id, length_mm=6000)],
        destination_warehouse=default_warehouse,
    )
    gr = post(receipt=gr, user=admin_user)
    gr.refresh_from_db()
    assert gr.status == GoodsReceipt.Status.POSTED
    lots = MaterialStockLot.objects.filter(project=project, material=material)
    assert lots.count() == 1
    assert lots.first().quantity == 3


def test_post_material_remnant_creates_msi(project, admin_user, material, default_warehouse):
    gr = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=2, material_id=material.id, length_mm=500, is_remnant=True)],
        destination_warehouse=default_warehouse,
    )
    gr = post(receipt=gr, user=admin_user)
    msis = MaterialStockItem.objects.filter(material=material, length_mm=500)
    assert msis.count() == 2
    assert all(m.status == MaterialStockItem.Status.AVAILABLE for m in msis)


def test_post_part_creates_per_piece_stocklots(project, admin_user, part, default_warehouse):
    """Per-piece: 1 GR line з qty=5 → 5 окремих StockItem рядків (status=AVAILABLE)."""
    gr = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=5, part_id=part.id)],
        destination_warehouse=default_warehouse,
    )
    gr = post(receipt=gr, user=admin_user)
    lots = StockItem.objects.filter(part=part)
    assert lots.count() == 5
    assert all(lot.status == StockItem.Status.AVAILABLE for lot in lots)


def test_post_assembly_creates_per_piece_stocklots(
    project, admin_user, assembly, default_warehouse
):
    gr = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=1, assembly_id=assembly.id)],
        destination_warehouse=default_warehouse,
    )
    gr = post(receipt=gr, user=admin_user)
    lots = StockItem.objects.filter(assembly=assembly)
    assert lots.count() == 1
    assert lots.first().status == StockItem.Status.AVAILABLE


def test_post_material_whole_merges_into_existing(project, admin_user, material, default_warehouse):
    # Pre-create lot
    MaterialStockLot.objects.create(
        project=project,
        material=material,
        warehouse=default_warehouse,
        quantity=5,
        length_mm=6000,
        origin=MaterialStockLot.Origin.ADJUSTMENT,
        notes="seed",
    )
    gr = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=3, material_id=material.id, length_mm=6000)],
        destination_warehouse=default_warehouse,
    )
    gr = post(receipt=gr, user=admin_user)
    lots = MaterialStockLot.objects.filter(project=project, material=material, length_mm=6000)
    assert lots.count() == 1
    assert lots.first().quantity == 8  # 5 + 3


def test_unpost_reverses_material_whole(project, admin_user, material, default_warehouse):
    gr = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=3, material_id=material.id, length_mm=6000)],
        destination_warehouse=default_warehouse,
    )
    gr = post(receipt=gr, user=admin_user)
    gr = unpost(receipt=gr, user=admin_user)
    assert gr.status == GoodsReceipt.Status.DRAFT
    lots = MaterialStockLot.objects.filter(project=project, material=material, length_mm=6000)
    # find-or-merge created a new lot; after reversal quantity=0 → soft-deleted
    assert lots.count() == 1
    assert lots.first().is_deleted is True


def test_unpost_respects_warehouse_isolation(project, admin_user, material, default_warehouse):
    """Regression: unpost MSL discovery filter повинен містити `warehouse=` —
    інакше при наявності двох лотів з тими ж (project, material, dims) у
    різних складах unpost GR-A може стягнути лот з W-OTHER.

    T8: GR.post тепер використовує gr.destination_warehouse; цей тест явно
    задає `destination_warehouse=default_warehouse` (W-TEST) і потім перевіряє
    isolation: створюємо лот у іншому складі (W-OTHER) і unpost не повинен
    його зачіпати.
    """
    from apps.core.models import User
    from apps.warehouse.models import Warehouse

    # Підготовка: інший склад (W-OTHER) з тим же (project, material, dims).
    other_responsible, _ = User.objects.get_or_create(
        tab_no="W-OTHER-R",
        defaults={"email": "w-other-r@mes.local", "last_name": "Інший"},
    )
    w_other = Warehouse.objects.create(code="W-OTHER", name="Інший", responsible=other_responsible)

    gr = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=3, material_id=material.id, length_mm=6000)],
        destination_warehouse=default_warehouse,
    )
    gr = post(receipt=gr, user=admin_user)
    w_test_lot = MaterialStockLot.objects.get(
        project=project, material=material, warehouse=default_warehouse, length_mm=6000
    )
    assert w_test_lot.quantity == 3

    # Конкуруючий лот у W-OTHER — той самий (project, material, dims), але
    # створений ПІСЛЯ GR.post → newer, тому без warehouse=filter `.first()`
    # ordering=[-created_at,-id] віддасть саме його.
    w_other_lot = MaterialStockLot.objects.create(
        project=project,
        material=material,
        warehouse=w_other,
        quantity=10,
        length_mm=6000,
        origin=MaterialStockLot.Origin.ADJUSTMENT,
        notes="конкуруючий лот у W-OTHER",
    )

    gr = unpost(receipt=gr, user=admin_user)
    assert gr.status == GoodsReceipt.Status.DRAFT

    w_test_lot.refresh_from_db()
    w_other_lot.refresh_from_db()
    # W-TEST лот має бути зведений до 0 і soft-deleted; W-OTHER — недоторканий.
    assert w_test_lot.quantity == 0
    assert w_test_lot.is_deleted is True
    assert w_other_lot.quantity == 10
    assert w_other_lot.is_deleted is False


def test_unpost_blocked_when_lot_already_consumed(project, admin_user, material, default_warehouse):
    gr = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=3, material_id=material.id, length_mm=6000)],
        destination_warehouse=default_warehouse,
    )
    gr = post(receipt=gr, user=admin_user)
    lot = MaterialStockLot.objects.filter(project=project, material=material).first()
    lot.quantity = 1  # 2 consumed by some other operation
    lot.save(update_fields=["quantity"])
    with pytest.raises(ValidationError):
        unpost(receipt=gr, user=admin_user)


def _seed_other_part_stock(project, part, warehouse, n):
    """n доступних штук тієї ж деталі з ІНШОГО джерела (origin=adjustment)."""
    return [
        StockItem.objects.create(
            project=project,
            item_kind=StockItem.ItemKind.PART,
            part=part,
            warehouse=warehouse,
            origin=StockItem.Origin.ADJUSTMENT,
            status=StockItem.Status.AVAILABLE,
            notes="інше джерело",
        )
        for _ in range(n)
    ]


def test_unpost_part_uses_provenance_not_other_stock(project, admin_user, part, default_warehouse):
    """GR.unpost деталей видаляє ВЛАСНІ штуки (через `source_goods_receipt_line`),
    а не будь-які взаємозамінні. Чужий запас тієї ж деталі — недоторканий."""
    other = _seed_other_part_stock(project, part, default_warehouse, 3)
    gr = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=3, part_id=part.id)],
        destination_warehouse=default_warehouse,
    )
    gr = post(receipt=gr, user=admin_user)
    gr_pieces = list(StockItem.objects.filter(part=part, source_goods_receipt_line__isnull=False))
    assert len(gr_pieces) == 3

    gr = unpost(receipt=gr, user=admin_user)
    assert gr.status == GoodsReceipt.Status.DRAFT
    for p in gr_pieces:
        p.refresh_from_db()
        assert p.is_deleted is True
    for o in other:
        o.refresh_from_db()
        assert o.is_deleted is False
        assert o.status == StockItem.Status.AVAILABLE


def test_unpost_part_blocked_when_own_consumed_preserving_other_stock(
    project, admin_user, part, default_warehouse
):
    """Критичний баг: коли власні штуки GR спожиті (видані MIN), unpost має
    ВІДМОВИТИ і НЕ чіпати чужий запас тієї ж деталі. До фіксу key-based
    discovery видаляв чужі AVAILABLE-штуки і 'успішно' розпроводив."""
    other = _seed_other_part_stock(project, part, default_warehouse, 3)
    gr = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=3, part_id=part.id)],
        destination_warehouse=default_warehouse,
    )
    gr = post(receipt=gr, user=admin_user)
    gr_pieces = list(StockItem.objects.filter(part=part, source_goods_receipt_line__isnull=False))
    assert len(gr_pieces) == 3
    # Симуляція видачі власних штук GR через MIN.
    for p in gr_pieces:
        p.status = StockItem.Status.CONSUMED
        p.save(update_fields=["status"])

    with pytest.raises(ValidationError):
        unpost(receipt=gr, user=admin_user)

    gr.refresh_from_db()
    assert gr.status == GoodsReceipt.Status.POSTED  # атомарний rollback
    for o in other:
        o.refresh_from_db()
        assert o.is_deleted is False
        assert o.status == StockItem.Status.AVAILABLE


def test_post_rejects_non_draft(project, admin_user, material, default_warehouse):
    gr = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=1, material_id=material.id, length_mm=6000)],
        destination_warehouse=default_warehouse,
    )
    gr = post(receipt=gr, user=admin_user)
    with pytest.raises(ValidationError):
        gr = post(receipt=gr, user=admin_user)


def test_delete_draft_removes_receipt(project, admin_user, material):
    gr = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=1, material_id=material.id, length_mm=6000)],
    )
    delete_draft(receipt=gr, user=admin_user)
    assert not GoodsReceipt.objects.filter(pk=gr.pk).exists()


def test_delete_blocked_for_posted(project, admin_user, material, default_warehouse):
    gr = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=1, material_id=material.id, length_mm=6000)],
        destination_warehouse=default_warehouse,
    )
    gr = post(receipt=gr, user=admin_user)
    with pytest.raises(ValidationError):
        delete_draft(receipt=gr, user=admin_user)


def test_numbering_increments(project, admin_user, material):
    gr1 = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=1, material_id=material.id, length_mm=6000)],
    )
    gr2 = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=1, material_id=material.id, length_mm=6000)],
    )
    assert gr1.number != gr2.number
    # Last 6 chars are the sequence
    seq1 = int(gr1.number.split("-")[-1])
    seq2 = int(gr2.number.split("-")[-1])
    assert seq2 == seq1 + 1


def test_create_draft_rejects_project_wo_mismatch(project, admin_user):
    """#9: GR create_draft з project ≠ work_order.project → 409 (cross-project)."""
    from decimal import Decimal

    from apps.workorders.models import WorkOrder, WorkOrderStatus, WorkOrderType

    other = Project.objects.create(code="GR-X2", name="Other proj")
    wo = WorkOrder.objects.create(
        project=other,
        number="GRX2-C-001",
        work_order_type=WorkOrderType.CUTTER,
        status=WorkOrderStatus.DRAFT,
        work_date=date(2026, 5, 1),
        created_by=admin_user,
        kerf_mm=Decimal("3.00"),
        remnant_threshold_mm=200,
        allow_join_from_two=False,
    )
    with pytest.raises(ValidationError):
        create_draft(
            project=project,
            receipt_date=date(2026, 5, 17),
            storekeeper=admin_user,
            created_by=admin_user,
            lines=[],
            work_order=wo,
        )
