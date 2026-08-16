"""MaterialIssueNote.source_warehouse FK behaviour + strict consumption (ADR-0006).

Locks in:
- MIN має header-level `source_warehouse` FK (nullable у DRAFT).
- НЕМА β-barrier на warehouse.project (warehouse — чиста локація).
- Строге споживання у `material_issue.post`: `stock.project == effective
  project` (`wo.project` якщо WO, інакше `note.project`). Нічийний (NULL) і
  чужий матеріал відхиляються — спершу Transfer у проєкт.
- `MaterialIssueNoteLine.clean()` (та service `_validate_line_warehouses`)
  перевіряє, що `line.lot/.msi/.stock_item.warehouse_id == note.source_warehouse_id`.
- `post` raises ValidationError якщо source_warehouse is None.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.bom.models import Project
from apps.catalog.models import Material
from apps.core.models import User
from apps.inventory.models import (
    MaterialStockItem,
    MaterialStockLot,
    StockReceipt,
    StockReceiptLine,
)
from apps.inventory.tests.factories import StockItemFactory
from apps.warehouse.factories import WarehouseFactory
from apps.workorders.models import (
    MaterialIssueNote,
    MaterialIssueNoteLine,
    WorkOrder,
    WorkOrderStatus,
    WorkOrderType,
)
from apps.workorders.services.material_issue import (
    MaterialIssueLineInput,
    create_draft,
    update_draft,
)

# ──────────────────────────── fixtures ──────────────────────────────────────


@pytest.fixture
def user(db):
    return User.objects.create_superuser(
        tab_no="A1",
        email="a1@mes.local",
        password="pw",
    )


@pytest.fixture
def project_a(db):
    return Project.objects.create(code="PA", name="A")


@pytest.fixture
def project_b(db):
    return Project.objects.create(code="PB", name="B")


@pytest.fixture
def material(db):
    return Material.objects.create(code="M-WH", name="M-WH")


@pytest.fixture
def wo_a_posted(project_a, user):
    wo = WorkOrder.objects.create(
        project=project_a,
        number="PA-C-001",
        work_order_type=WorkOrderType.CUTTER,
        status=WorkOrderStatus.POSTED,
        work_date=date(2026, 5, 22),
        posted_at=None,  # OK для тест-сетапу
        created_by=user,
        kerf_mm=Decimal("3.00"),
        remnant_threshold_mm=500,
        allow_join_from_two=False,
    )
    return wo


def _posted_lot(project, material, warehouse, user, *, project_owner=...):
    """Helper: створити POSTED-receipt + MSL у warehouse.

    `project_owner` (sentinel ...) → лот належить `project`; інакше явно
    переданий власник (може бути None для нічийного або інший проєкт).
    """
    owner = project if project_owner is ... else project_owner
    receipt = StockReceipt.objects.create(
        project=project,
        title="R",
        status=StockReceipt.Status.POSTED,
        created_by=user,
    )
    rl = StockReceiptLine.objects.create(
        receipt=receipt, material=material, quantity=5, length_mm=6000
    )
    return MaterialStockLot.objects.create(
        project=owner,
        material=material,
        warehouse=warehouse,
        quantity=5,
        length_mm=6000,
        origin=MaterialStockLot.Origin.RECEIPT,
        receipt_line=rl,
    )


# ─────────────────── warehouse no longer carries a project ───────────────────


@pytest.mark.django_db
def test_min_source_warehouse_any_warehouse_clean_ok(project_a, wo_a_posted, user):
    """ADR-0006: warehouse — чиста локація, MIN.clean() не несе project-barrier."""
    w = WarehouseFactory()
    note = MaterialIssueNote(
        number="НВ-WH-1",
        project=project_a,
        work_order=wo_a_posted,
        issue_date=date(2026, 5, 22),
        storekeeper=user,
        recipient=user,
        created_by=user,
        source_warehouse=w,
    )
    note.full_clean()  # не raises — barrier знято


@pytest.mark.django_db
def test_min_source_warehouse_null_in_draft_ok(project_a, wo_a_posted, user):
    """Draft без source_warehouse — nullable дозволено."""
    note = MaterialIssueNote(
        number="НВ-N-1",
        project=project_a,
        work_order=wo_a_posted,
        issue_date=date(2026, 5, 22),
        storekeeper=user,
        recipient=user,
        created_by=user,
        # source_warehouse=None — nullable у draft
    )
    note.full_clean()  # OK


# ────────────────── strict consumption (stock.project == WO) ─────────────────


@pytest.mark.django_db
def test_min_post_consume_own_project_ok(project_a, wo_a_posted, material, user):
    """Лот, що належить проєкту наряду → post проходить."""
    from apps.workorders.services.material_issue import post as min_post

    w = WarehouseFactory()
    lot = _posted_lot(project_a, material, w, user)  # owner=project_a
    note = create_draft(
        wo=wo_a_posted,
        issue_date=date(2026, 5, 22),
        recipient=user,
        lines=[MaterialIssueLineInput(qty_issued=1, material_stock_lot_id=lot.id)],
        storekeeper=user,
        source_warehouse=w,
    )
    min_post(note=note, user=user)
    note.refresh_from_db()
    assert note.status == MaterialIssueNote.Status.POSTED


@pytest.mark.django_db
def test_min_post_consume_unowned_lot_rejected(project_a, wo_a_posted, material, user):
    """Нічийний (project=None) лот → post відхиляється (спершу Transfer)."""
    from apps.workorders.services.material_issue import post as min_post

    w = WarehouseFactory()
    lot = _posted_lot(project_a, material, w, user, project_owner=None)
    note = create_draft(
        wo=wo_a_posted,
        issue_date=date(2026, 5, 22),
        recipient=user,
        lines=[MaterialIssueLineInput(qty_issued=1, material_stock_lot_id=lot.id)],
        storekeeper=user,
        source_warehouse=w,
    )
    with pytest.raises(ValidationError) as exc:
        min_post(note=note, user=user)
    assert "material_stock_lot" in exc.value.message_dict


@pytest.mark.django_db
def test_min_post_consume_foreign_lot_rejected(
    project_a, project_b, wo_a_posted, material, user
):
    """Чужий (project_b) лот при наряді project_a → post відхиляється."""
    from apps.workorders.services.material_issue import post as min_post

    w = WarehouseFactory()
    # receipt project_b owns the lot; MSL.project=project_b
    lot = _posted_lot(project_b, material, w, user, project_owner=project_b)
    note = create_draft(
        wo=wo_a_posted,
        issue_date=date(2026, 5, 22),
        recipient=user,
        lines=[MaterialIssueLineInput(qty_issued=1, material_stock_lot_id=lot.id)],
        storekeeper=user,
        source_warehouse=w,
    )
    with pytest.raises(ValidationError) as exc:
        min_post(note=note, user=user)
    assert "material_stock_lot" in exc.value.message_dict


@pytest.mark.django_db
def test_min_post_no_wo_uses_note_project(project_a, project_b, material, user):
    """Без WO effective project = note.project; чужий лот → відхилено."""
    from apps.workorders.services.material_issue import post as min_post

    w = WarehouseFactory()
    lot = _posted_lot(project_b, material, w, user, project_owner=project_b)
    note = create_draft(
        wo=None,
        project=project_a,
        issue_date=date(2026, 5, 22),
        recipient=user,
        lines=[MaterialIssueLineInput(qty_issued=1, material_stock_lot_id=lot.id)],
        storekeeper=user,
        source_warehouse=w,
    )
    with pytest.raises(ValidationError) as exc:
        min_post(note=note, user=user)
    assert "material_stock_lot" in exc.value.message_dict


# ───────────────────────── line.warehouse constraint ────────────────────────


@pytest.mark.django_db
def test_min_line_lot_must_be_in_source_warehouse(project_a, material, user):
    """Лот зі стороннього warehouse → ValidationError на full_clean."""
    w_src = WarehouseFactory()
    w_other = WarehouseFactory()
    receipt = StockReceipt.objects.create(
        project=project_a,
        title="R",
        status=StockReceipt.Status.POSTED,
        created_by=user,
    )
    rl = StockReceiptLine.objects.create(
        receipt=receipt, material=material, quantity=2, length_mm=6000
    )
    lot_other = MaterialStockLot.objects.create(
        project=project_a,
        material=material,
        warehouse=w_other,
        quantity=2,
        length_mm=6000,
        origin=MaterialStockLot.Origin.RECEIPT,
        receipt_line=rl,
    )
    note = MaterialIssueNote.objects.create(
        number="НВ-WL-1",
        project=project_a,
        issue_date=date(2026, 5, 22),
        storekeeper=user,
        recipient=user,
        created_by=user,
        source_warehouse=w_src,
    )
    line = MaterialIssueNoteLine(
        note=note,
        material_stock_lot=lot_other,
        qty_issued=1,
    )
    with pytest.raises(ValidationError) as exc:
        line.full_clean()
    assert "material_stock_lot" in str(exc.value).lower() or "warehouse" in str(exc.value).lower()


@pytest.mark.django_db
def test_min_line_msi_must_be_in_source_warehouse(project_a, material, user):
    """MaterialStockItem (remnant) зі стороннього warehouse → ValidationError."""
    w_src = WarehouseFactory()
    w_other = WarehouseFactory()
    wo = WorkOrder.objects.create(
        project=project_a,
        number="PA-C-X",
        work_order_type=WorkOrderType.CUTTER,
        status=WorkOrderStatus.DRAFT,
        work_date=date(2026, 5, 22),
        created_by=user,
    )
    msi_other = MaterialStockItem.objects.create(
        project=project_a,
        material=material,
        warehouse=w_other,
        origin=MaterialStockItem.Origin.WORK_ORDER,
        source_work_order=wo,
        length_mm=1500,
        status=MaterialStockItem.Status.AVAILABLE,
    )
    note = MaterialIssueNote.objects.create(
        number="НВ-WM-1",
        project=project_a,
        issue_date=date(2026, 5, 22),
        storekeeper=user,
        recipient=user,
        created_by=user,
        source_warehouse=w_src,
    )
    line = MaterialIssueNoteLine(
        note=note,
        material_stock_item=msi_other,
        qty_issued=1,
    )
    with pytest.raises(ValidationError) as exc:
        line.full_clean()
    assert "material_stock_item" in str(exc.value).lower() or "warehouse" in str(exc.value).lower()


@pytest.mark.django_db
def test_min_line_stock_item_must_be_in_source_warehouse(project_a, user):
    """StockItem (part/assembly) зі стороннього warehouse → ValidationError."""
    w_src = WarehouseFactory()
    w_other = WarehouseFactory()
    si_other = StockItemFactory(project=project_a, warehouse=w_other)
    note = MaterialIssueNote.objects.create(
        number="НВ-WS-1",
        project=project_a,
        issue_date=date(2026, 5, 22),
        storekeeper=user,
        recipient=user,
        created_by=user,
        source_warehouse=w_src,
    )
    line = MaterialIssueNoteLine(
        note=note,
        stock_item=si_other,
        qty_issued=1,
    )
    with pytest.raises(ValidationError) as exc:
        line.full_clean()
    assert "stock_item" in exc.value.message_dict


# ───────────────────────────── post-time guard ──────────────────────────────


@pytest.mark.django_db
def test_min_post_requires_source_warehouse(project_a, wo_a_posted, material, user):
    """post() без source_warehouse → ValidationError."""
    w_x = WarehouseFactory()
    receipt = StockReceipt.objects.create(
        project=project_a,
        title="R",
        status=StockReceipt.Status.POSTED,
        created_by=user,
    )
    rl = StockReceiptLine.objects.create(
        receipt=receipt, material=material, quantity=2, length_mm=6000
    )
    lot = MaterialStockLot.objects.create(
        project=project_a,
        material=material,
        warehouse=w_x,
        quantity=2,
        length_mm=6000,
        origin=MaterialStockLot.Origin.RECEIPT,
        receipt_line=rl,
    )
    # create_and_post з WO (project буде autofilled) але без source_warehouse →
    # ValidationError на post-time guard.
    note = create_draft(
        wo=wo_a_posted,
        issue_date=date(2026, 5, 22),
        recipient=user,
        lines=[MaterialIssueLineInput(qty_issued=1, material_stock_lot_id=lot.id)],
        storekeeper=user,
        notes="",
        source_warehouse=None,  # explicitly null
    )
    from apps.workorders.services.material_issue import post as min_post

    with pytest.raises(ValidationError) as exc:
        min_post(note=note, user=user)
    assert "source_warehouse" in str(exc.value).lower()


@pytest.mark.django_db
def test_min_post_with_source_warehouse_ok(project_a, material, user):
    """create_and_post з source_warehouse + lot з того ж warehouse — OK."""
    w_x = WarehouseFactory()
    receipt = StockReceipt.objects.create(
        project=project_a,
        title="R",
        status=StockReceipt.Status.POSTED,
        created_by=user,
    )
    rl = StockReceiptLine.objects.create(
        receipt=receipt, material=material, quantity=2, length_mm=6000
    )
    lot = MaterialStockLot.objects.create(
        project=project_a,
        material=material,
        warehouse=w_x,
        quantity=2,
        length_mm=6000,
        origin=MaterialStockLot.Origin.RECEIPT,
        receipt_line=rl,
    )
    note = create_draft(
        wo=None,
        project=project_a,
        issue_date=date(2026, 5, 22),
        recipient=user,
        lines=[MaterialIssueLineInput(qty_issued=1, material_stock_lot_id=lot.id)],
        storekeeper=user,
        notes="",
        source_warehouse=w_x,
    )
    assert note.source_warehouse_id == w_x.id
    assert note.status == MaterialIssueNote.Status.DRAFT


# ───────────────────── update_draft source_warehouse sentinel ──────────────


class TestUpdateDraftSourceWarehouseSentinel:
    """`update_draft(source_warehouse=...)` має sentinel-семантику:
    - не передано → значення зберігається;
    - `None` → очищується;
    - Warehouse → встановлюється/змінюється.
    """

    @pytest.fixture
    def draft_with_warehouse(self, project_a, material, user):
        """DRAFT-видача з виставленим source_warehouse + lot з того ж warehouse."""
        w_init = WarehouseFactory()
        receipt = StockReceipt.objects.create(
            project=project_a,
            title="R",
            status=StockReceipt.Status.POSTED,
            created_by=user,
        )
        rl = StockReceiptLine.objects.create(
            receipt=receipt, material=material, quantity=2, length_mm=6000
        )
        lot = MaterialStockLot.objects.create(
            project=project_a,
            material=material,
            warehouse=w_init,
            quantity=2,
            length_mm=6000,
            origin=MaterialStockLot.Origin.RECEIPT,
            receipt_line=rl,
        )
        note = create_draft(
            wo=None,
            project=project_a,
            issue_date=date(2026, 5, 22),
            recipient=user,
            lines=[MaterialIssueLineInput(qty_issued=1, material_stock_lot_id=lot.id)],
            storekeeper=user,
            notes="",
            source_warehouse=w_init,
        )
        return note, w_init

    @pytest.mark.django_db
    def test_update_draft_keeps_warehouse_when_not_provided(self, draft_with_warehouse, user):
        """Без `source_warehouse` arg → існуюче значення збережене (sentinel)."""
        note, w_init = draft_with_warehouse
        updated = update_draft(
            note=note,
            user=user,
            notes="оновлена нотатка",
        )
        updated.refresh_from_db()
        assert updated.source_warehouse_id == w_init.id

    @pytest.mark.django_db
    def test_update_draft_clears_warehouse_when_null(self, draft_with_warehouse, user):
        """`source_warehouse=None` явно → значення очищується."""
        note, _w_init = draft_with_warehouse
        # Видаляємо рядки спершу — без source_warehouse line-warehouse check
        # пропускається у clean(), але мати line consistency правильніше.
        note.lines.all().delete()
        updated = update_draft(
            note=note,
            user=user,
            source_warehouse=None,
        )
        updated.refresh_from_db()
        assert updated.source_warehouse_id is None

    @pytest.mark.django_db
    def test_update_draft_sets_warehouse_when_provided(self, draft_with_warehouse, project_a, user):
        """Новий Warehouse → значення замінюється."""
        note, w_init = draft_with_warehouse
        # Видаляємо initial lines щоб не падати по line-warehouse mismatch
        # після зміни source_warehouse.
        note.lines.all().delete()
        w_new = WarehouseFactory()
        updated = update_draft(
            note=note,
            user=user,
            source_warehouse=w_new,
        )
        updated.refresh_from_db()
        assert updated.source_warehouse_id == w_new.id
        assert updated.source_warehouse_id != w_init.id
