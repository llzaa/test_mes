from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.bom.models import Assembly, Part, Project
from apps.catalog.models import Material
from apps.core.models import User
from apps.inventory.models import (
    MaterialStockItem,
    MaterialStockLot,
    StockItem,
    StockReceipt,
    StockReceiptLine,
)
from apps.inventory.services.receipts import (
    delete_draft_receipt,
    post_receipt,
    unpost_receipt,
)


@pytest.fixture
def user(db):
    return User.objects.create_user(tab_no="a", email="a@mes.local", password="pw")


@pytest.fixture
def project(db):
    return Project.objects.create(code="P", name="T")


@pytest.fixture
def material(project):
    return Material.objects.create(code="M", name="M")


@pytest.fixture
def part(project, material):
    return Part.objects.create(project=project, material=material, code="P1", name="X")


@pytest.fixture
def assembly(project):
    return Assembly.objects.create(project=project, code="A1", name="Y")


@pytest.fixture
def receipt_with_material_line(project, material, default_warehouse):
    """SR with material line + default destination warehouse (W-TEST)."""
    r = StockReceipt.objects.create(
        project=project,
        title="R",
        destination_warehouse=default_warehouse,
    )
    StockReceiptLine.objects.create(
        receipt=r,
        material=material,
        quantity=3,
        length_mm=12000,
        weight_kg=Decimal("15.5"),
    )
    return r


@pytest.fixture
def receipt_with_part_line(project, part, default_warehouse):
    """SR with part line + default destination warehouse (W-TEST)."""
    r = StockReceipt.objects.create(
        project=project,
        title="R",
        destination_warehouse=default_warehouse,
    )
    StockReceiptLine.objects.create(receipt=r, part=part, quantity=10)
    return r


@pytest.mark.django_db
def test_post_creates_single_lot_for_material_line(receipt_with_material_line, user):
    """1 receipt line з qty=3 → 1 MaterialStockLot з quantity=3."""
    post_receipt(receipt_with_material_line, user)
    assert MaterialStockLot.objects.count() == 1
    lot = MaterialStockLot.objects.get()
    assert lot.origin == "receipt"
    assert lot.quantity == 3
    assert lot.length_mm == 12000
    assert lot.weight_kg == Decimal("15.5")
    # Remnant MSIs are NOT created from receipts.
    assert MaterialStockItem.objects.count() == 0


@pytest.mark.django_db
def test_post_creates_per_piece_lots_for_part_line(receipt_with_part_line, user):
    """Per-piece: 1 receipt line з qty=10 → 10 StockItem рядків (quantity=1 кожен)."""
    post_receipt(receipt_with_part_line, user)
    assert StockItem.objects.count() == 10
    lots = list(StockItem.objects.all())
    assert all(lot.item_kind == "part" for lot in lots)
    assert all(lot.origin == "receipt" for lot in lots)
    assert all(lot.status == "available" for lot in lots)


@pytest.mark.django_db
def test_post_sets_status_and_posted_at(receipt_with_material_line, user):
    post_receipt(receipt_with_material_line, user)
    receipt_with_material_line.refresh_from_db()
    assert receipt_with_material_line.status == "posted"
    assert receipt_with_material_line.posted_at is not None


@pytest.mark.django_db
def test_post_on_non_draft_rejected(receipt_with_material_line, user):
    post_receipt(receipt_with_material_line, user)
    with pytest.raises(ValidationError):
        post_receipt(receipt_with_material_line, user)


@pytest.mark.django_db
def test_post_empty_receipt_rejected(project, user):
    r = StockReceipt.objects.create(project=project, title="Empty")
    with pytest.raises(ValidationError):
        post_receipt(r, user)


@pytest.mark.django_db
def test_unpost_on_draft_rejected(project, user):
    r = StockReceipt.objects.create(project=project, title="R")
    with pytest.raises(ValidationError):
        unpost_receipt(r, user)


@pytest.mark.django_db
def test_unpost_soft_deletes_lot_returns_to_draft(receipt_with_material_line, user):
    post_receipt(receipt_with_material_line, user)
    unpost_receipt(receipt_with_material_line, user)
    receipt_with_material_line.refresh_from_db()
    assert receipt_with_material_line.status == "draft"
    assert receipt_with_material_line.posted_at is None
    lot = MaterialStockLot.objects.get()
    assert lot.is_deleted is True
    assert lot.quantity == 0


@pytest.mark.django_db
def test_unpost_rejected_if_lot_modified(receipt_with_material_line, user):
    """downstream document touched the lot — must unpost downstream first."""
    post_receipt(receipt_with_material_line, user)
    lot = MaterialStockLot.objects.get()
    lot.quantity -= 1
    lot.save(update_fields=["quantity"])
    with pytest.raises(ValidationError):
        unpost_receipt(receipt_with_material_line, user)


@pytest.mark.django_db
def test_delete_draft_hard_delete(project, user):
    r = StockReceipt.objects.create(project=project, title="R")
    rid = r.id
    delete_draft_receipt(r, user)
    assert not StockReceipt.objects.filter(pk=rid).exists()


@pytest.mark.django_db
def test_delete_draft_rejects_non_draft(receipt_with_material_line, user):
    post_receipt(receipt_with_material_line, user)
    with pytest.raises(ValidationError):
        delete_draft_receipt(receipt_with_material_line, user)


# ---- backdated posting ------------------------------------------------------


@pytest.mark.django_db
def test_post_defaults_to_now_when_posted_at_omitted(receipt_with_material_line, user):
    from django.utils import timezone

    before = timezone.now()
    post_receipt(receipt_with_material_line, user)
    receipt_with_material_line.refresh_from_db()
    assert receipt_with_material_line.posted_at is not None
    assert before <= receipt_with_material_line.posted_at <= timezone.now()


@pytest.mark.django_db
def test_backdate_lives_on_document_date_not_posted_at(receipt_with_material_line, user):
    """Контракт дат: заднім числом — через облікову `document_date`; `posted_at`
    лишається read-only аудитом (≈now()), оператор його не задає."""
    from datetime import date

    from django.utils import timezone

    backdate = date(2025, 1, 15)
    receipt_with_material_line.document_date = backdate
    receipt_with_material_line.save(update_fields=["document_date"])

    before = timezone.now()
    post_receipt(receipt_with_material_line, user)
    receipt_with_material_line.refresh_from_db()

    # Облікова дата збережена як задана (минула), а посилаючись на неї звіт
    # покаже рух у січні 2025.
    assert receipt_with_material_line.document_date == backdate
    # posted_at — фактичний момент проведення, не операторський backdate.
    assert before <= receipt_with_material_line.posted_at <= timezone.now()
