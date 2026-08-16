"""GoodsReceipt.destination_warehouse + Variant C cascade behaviour (ADR-0006).

Locks in:
- GR має header-level `destination_warehouse` FK (nullable у DRAFT).
- `post(receipt)` raises ValidationError якщо `destination_warehouse` is None.
- Усі створювані MSL / MSI / StockItem(part/assembly) отримують
  `warehouse=gr.destination_warehouse`.
- НЕМА β-precheck: part/assembly можуть лягти у будь-який склад.
- Variant C cascade: GR(assembly) consume parts AVAILABLE з
  `StockItem.project == component_part.project` (незалежно від складу), FIFO
  `(created_at, id)`.
"""

from __future__ import annotations

from datetime import date

import pytest
from django.core.exceptions import ValidationError

from apps.bom.models import Assembly, AssemblyComponent, Part, Project
from apps.catalog.models import Material
from apps.core.models import User
from apps.inventory.models import (
    MaterialStockItem,
    MaterialStockLot,
    StockItem,
)
from apps.warehouse.factories import WarehouseFactory
from apps.warehouse.models import GoodsReceipt
from apps.warehouse.services.goods_receipt import (
    GoodsReceiptLineInput,
    create_draft,
    post,
)


@pytest.fixture
def project(db):
    return Project.objects.create(code="GR-T8", name="GR T8")


@pytest.fixture
def other_project(db):
    return Project.objects.create(code="GR-OTHER", name="GR Other")


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser(
        tab_no="GR8-A",
        email="gr8@mes.local",
        password="pw",
        last_name="ГР8",
    )


@pytest.fixture
def material(db):
    return Material.objects.create(code="M-GR8", name="M-GR8")


@pytest.fixture
def part(project, material):
    return Part.objects.create(project=project, material=material, code="P-GR8", name="P-GR8")


@pytest.fixture
def assembly(project):
    return Assembly.objects.create(project=project, code="A-GR8", name="A-GR8")


def _make_draft(project, admin_user, lines, destination_warehouse=None):
    return create_draft(
        project=project,
        receipt_date=date(2026, 5, 22),
        storekeeper=admin_user,
        created_by=admin_user,
        lines=lines,
        destination_warehouse=destination_warehouse,
    )


# ──────────────────────────── destination required ───────────────────────────


@pytest.mark.django_db
def test_gr_requires_destination_warehouse_on_post(project, admin_user, material):
    """post(receipt) без destination_warehouse → ValidationError."""
    gr = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=1, material_id=material.id, length_mm=6000)],
    )
    assert gr.destination_warehouse_id is None
    with pytest.raises(ValidationError) as exc:
        post(receipt=gr, user=admin_user)
    assert "destination_warehouse" in str(exc.value).lower()


# ───────────── post creates stock у destination_warehouse ─────────────────────


@pytest.mark.django_db
def test_gr_post_creates_msl_in_destination(project, admin_user, material):
    """post створює MSL з warehouse=gr.destination_warehouse."""
    dest = WarehouseFactory()
    gr = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=2, material_id=material.id, length_mm=6000)],
        destination_warehouse=dest,
    )
    post(receipt=gr, user=admin_user)
    lot = MaterialStockLot.objects.get()
    assert lot.warehouse_id == dest.id


@pytest.mark.django_db
def test_gr_post_creates_msi_remnant_in_destination(project, admin_user, material):
    dest = WarehouseFactory()
    gr = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=2, material_id=material.id, length_mm=500, is_remnant=True)],
        destination_warehouse=dest,
    )
    post(receipt=gr, user=admin_user)
    msis = list(MaterialStockItem.objects.all())
    assert len(msis) == 2
    assert {m.warehouse_id for m in msis} == {dest.id}


@pytest.mark.django_db
def test_gr_post_creates_stock_item_in_destination(project, admin_user, part):
    """post створює per-piece StockItem з warehouse=gr.destination_warehouse."""
    dest = WarehouseFactory()
    gr = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=3, part_id=part.id)],
        destination_warehouse=dest,
    )
    post(receipt=gr, user=admin_user)
    items = list(StockItem.objects.filter(part=part))
    assert len(items) == 3
    assert {si.warehouse_id for si in items} == {dest.id}


# ───────── ADR-0006: any warehouse allowed for part/assembly lines ───────────


@pytest.mark.django_db
def test_gr_post_any_warehouse_allowed_for_part_assembly_lines(project, admin_user, part):
    """ADR-0006: warehouse — чиста локація; part/assembly можуть лягти у
    будь-який склад. StockItem отримує `project = gr.project` незалежно.
    """
    w = WarehouseFactory()
    gr = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=1, part_id=part.id)],
        destination_warehouse=w,
    )
    post(receipt=gr, user=admin_user)
    si = StockItem.objects.get(part=part)
    assert si.warehouse_id == w.id
    assert si.project_id == project.id


# ──────────────── Assembly build — receive-only (ADR-0007) ──────────────────


@pytest.mark.django_db
def test_gr_assembly_receive_only_keeps_component_parts(project, admin_user, assembly, part):
    """ADR-0007: GR(assembly) — receive-only. Створює вузол, складові деталі
    НЕ споживає (списання — окремий MaterialIssueNote у ланцюгу наряду)."""
    AssemblyComponent.objects.create(
        project=project, parent_assembly=assembly, component_part=part, quantity=2
    )
    w = WarehouseFactory()
    si_a = StockItem.objects.create(
        project=project,
        item_kind=StockItem.ItemKind.PART,
        part=part,
        warehouse=w,
        origin=StockItem.Origin.ADJUSTMENT,
        status=StockItem.Status.AVAILABLE,
        notes="seed",
    )
    si_b = StockItem.objects.create(
        project=project,
        item_kind=StockItem.ItemKind.PART,
        part=part,
        warehouse=w,
        origin=StockItem.Origin.ADJUSTMENT,
        status=StockItem.Status.AVAILABLE,
        notes="seed",
    )

    dest = WarehouseFactory()
    gr = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=1, assembly_id=assembly.id)],
        destination_warehouse=dest,
    )
    post(receipt=gr, user=admin_user)

    si_a.refresh_from_db()
    si_b.refresh_from_db()
    # Деталі лишаються наявними — прихідний нічого не списує.
    assert si_a.status == StockItem.Status.AVAILABLE
    assert si_b.status == StockItem.Status.AVAILABLE
    # Вузол створено у складі призначення.
    asm = StockItem.objects.get(assembly=assembly, is_deleted=False)
    assert asm.status == StockItem.Status.AVAILABLE
    assert asm.warehouse_id == dest.id


@pytest.mark.django_db
def test_gr_assembly_receive_only_succeeds_without_component_stock(
    project, admin_user, assembly, part
):
    """ADR-0007: прийом вузла проходить навіть коли складових деталей на складі
    немає — каскаду немає, споживання живе у розхідному (MIN)."""
    AssemblyComponent.objects.create(
        project=project, parent_assembly=assembly, component_part=part, quantity=1
    )
    # ⚠ Жодного StockItem(part) — і це ОК для receive-only прийому.

    dest = WarehouseFactory()
    gr = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=1, assembly_id=assembly.id)],
        destination_warehouse=dest,
    )
    gr = post(receipt=gr, user=admin_user)
    assert gr.status == GoodsReceipt.Status.POSTED
    assert StockItem.objects.filter(assembly=assembly, is_deleted=False).count() == 1


@pytest.mark.django_db
def test_gr_post_succeeds_without_cascade_when_no_assembly(project, admin_user, material):
    """GR(material) НЕ ініціює cascade — кейс sanity-check."""
    dest = WarehouseFactory()
    gr = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=1, material_id=material.id, length_mm=6000)],
        destination_warehouse=dest,
    )
    post(receipt=gr, user=admin_user)
    gr.refresh_from_db()
    assert gr.status == GoodsReceipt.Status.POSTED


# ─────────── unpost: receive-only (ADR-0007) — знімає лише створений вузол ──────


@pytest.mark.django_db
def test_gr_unpost_assembly_removes_created_keeps_parts(project, admin_user, assembly, part):
    """ADR-0007: unpost(receipt) з assembly-рядком знімає створений вузол.
    Складові деталі ніколи не споживались прийомом — лишаються AVAILABLE.
    """
    AssemblyComponent.objects.create(
        project=project, parent_assembly=assembly, component_part=part, quantity=2
    )
    w = WarehouseFactory()
    parts = [
        StockItem.objects.create(
            project=project,
            item_kind=StockItem.ItemKind.PART,
            part=part,
            warehouse=w,
            origin=StockItem.Origin.ADJUSTMENT,
            status=StockItem.Status.AVAILABLE,
            notes="seed",
        )
        for _ in range(2)
    ]

    dest = WarehouseFactory()
    gr = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=1, assembly_id=assembly.id)],
        destination_warehouse=dest,
    )
    gr = post(receipt=gr, user=admin_user)

    # Post: вузол створений, складові недоторкані (receive-only).
    for p in parts:
        p.refresh_from_db()
        assert p.status == StockItem.Status.AVAILABLE
    asm_pieces = list(StockItem.objects.filter(assembly=assembly, is_deleted=False))
    assert len(asm_pieces) == 1

    from apps.warehouse.services.goods_receipt import unpost as gr_unpost

    gr = gr_unpost(receipt=gr, user=admin_user)
    assert gr.status == GoodsReceipt.Status.DRAFT

    # Вузол знятий; складові так само AVAILABLE.
    asm_pieces[0].refresh_from_db()
    assert asm_pieces[0].is_deleted is True
    for p in parts:
        p.refresh_from_db()
        assert p.status == StockItem.Status.AVAILABLE


@pytest.mark.django_db
def test_gr_unpost_assembly_blocked_when_built_piece_consumed(project, admin_user, assembly):
    """Якщо створений вузол уже спожито (видано/поглинуто далі) — unpost
    відмовляє (атомарний rollback), GR лишається POSTED."""
    dest = WarehouseFactory()
    gr = _make_draft(
        project,
        admin_user,
        [GoodsReceiptLineInput(qty=1, assembly_id=assembly.id)],
        destination_warehouse=dest,
    )
    gr = post(receipt=gr, user=admin_user)
    asm = StockItem.objects.get(assembly=assembly, is_deleted=False)
    asm.status = StockItem.Status.CONSUMED
    asm.save(update_fields=["status"])

    from apps.warehouse.services.goods_receipt import unpost as gr_unpost

    with pytest.raises(ValidationError):
        gr_unpost(receipt=gr, user=admin_user)

    gr.refresh_from_db()
    assert gr.status == GoodsReceipt.Status.POSTED
