import pytest
from django.core.exceptions import ValidationError

from apps.bom.models import Assembly, Part, Project
from apps.catalog.models import Material
from apps.inventory.models import StockItem, StockReceipt, StockReceiptLine


@pytest.fixture
def project(db):
    return Project.objects.create(code="PRJ-001", name="Test")


@pytest.fixture
def material(project):
    return Material.objects.create(code="M1", name="M1")


@pytest.fixture
def part(project, material):
    return Part.objects.create(project=project, material=material, code="P1", name="Part")


@pytest.fixture
def assembly(project):
    return Assembly.objects.create(project=project, code="A1", name="Asm")


@pytest.fixture
def receipt(project):
    return StockReceipt.objects.create(project=project, title="R")


@pytest.fixture
def receipt_line(receipt, part):
    return StockReceiptLine.objects.create(receipt=receipt, part=part, quantity=1)


@pytest.mark.django_db
def test_lot_with_part(project, part, receipt_line, default_warehouse):
    lot = StockItem.objects.create(
        project=project,
        item_kind=StockItem.ItemKind.PART,
        part=part,
        warehouse=default_warehouse,
        origin=StockItem.Origin.RECEIPT,
        receipt_line=receipt_line,
    )
    assert lot.item_kind == "part"
    assert lot.target == part


@pytest.mark.django_db
def test_lot_with_assembly(project, assembly, default_warehouse):
    lot = StockItem.objects.create(
        project=project,
        item_kind=StockItem.ItemKind.ASSEMBLY,
        assembly=assembly,
        warehouse=default_warehouse,
        origin=StockItem.Origin.ADJUSTMENT,
    )
    assert lot.item_kind == "assembly"
    assert lot.target == assembly


@pytest.mark.django_db
def test_lot_item_kind_must_match_part_fk(project, assembly):
    with pytest.raises(ValidationError):
        StockItem.objects.create(
            project=project,
            item_kind=StockItem.ItemKind.PART,
            assembly=assembly,
            origin="adjustment",
        )


@pytest.mark.django_db
def test_lot_item_kind_must_match_assembly_fk(project, part):
    with pytest.raises(ValidationError):
        StockItem.objects.create(
            project=project,
            item_kind=StockItem.ItemKind.ASSEMBLY,
            part=part,
            origin="adjustment",
        )


@pytest.mark.django_db
def test_lot_work_order_origin_blocked_phase_3(project, part):
    with pytest.raises(ValidationError):
        StockItem.objects.create(
            project=project,
            item_kind="part",
            part=part,
            origin=StockItem.Origin.WORK_ORDER,
        )


@pytest.mark.django_db
def test_lot_default_status_available(project, part, default_warehouse):
    """Per-piece: новостворений StockItem за замовчуванням AVAILABLE."""
    lot = StockItem.objects.create(
        project=project,
        item_kind="part",
        part=part,
        warehouse=default_warehouse,
        origin="adjustment",
    )
    assert lot.status == StockItem.Status.AVAILABLE
    assert not lot.is_deleted


@pytest.mark.django_db
def test_lot_active_queryset(project, part, default_warehouse):
    a = StockItem.objects.create(
        project=project,
        item_kind="part",
        part=part,
        warehouse=default_warehouse,
        origin="adjustment",
    )
    b = StockItem.objects.create(
        project=project,
        item_kind="part",
        part=part,
        warehouse=default_warehouse,
        origin="adjustment",
        is_deleted=True,
    )
    assert list(StockItem.objects.active()) == [a]
    assert list(StockItem.objects.deleted()) == [b]
