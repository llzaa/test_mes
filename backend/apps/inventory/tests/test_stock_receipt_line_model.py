from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.bom.models import Assembly, Part, Project
from apps.catalog.models import Material
from apps.inventory.models import StockReceipt, StockReceiptLine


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
    return StockReceipt.objects.create(project=project, title="R1")


@pytest.mark.django_db
def test_line_with_material(receipt, material):
    line = StockReceiptLine.objects.create(
        receipt=receipt,
        material=material,
        quantity=3,
        length_mm=12000,
        weight_kg=Decimal("15.500"),
    )
    assert line.material == material
    assert line.part is None
    assert line.assembly is None
    assert line.quantity == 3
    assert line.length_mm == 12000


@pytest.mark.django_db
def test_line_with_part(receipt, part):
    line = StockReceiptLine.objects.create(receipt=receipt, part=part, quantity=5)
    assert line.part == part
    assert line.material is None
    assert line.assembly is None


@pytest.mark.django_db
def test_line_with_assembly(receipt, assembly):
    line = StockReceiptLine.objects.create(receipt=receipt, assembly=assembly, quantity=1)
    assert line.assembly == assembly


@pytest.mark.django_db
def test_line_rejects_no_target(receipt):
    with pytest.raises(ValidationError):
        StockReceiptLine.objects.create(receipt=receipt, quantity=1)


@pytest.mark.django_db
def test_line_rejects_two_targets(receipt, material, part):
    with pytest.raises(ValidationError):
        StockReceiptLine.objects.create(receipt=receipt, material=material, part=part, quantity=1)


@pytest.mark.django_db
def test_line_quantity_must_be_positive(receipt, material):
    # quantity=0 should fail the CheckConstraint
    with pytest.raises(ValidationError):
        StockReceiptLine.objects.create(receipt=receipt, material=material, quantity=0)


@pytest.mark.django_db
def test_receipt_lines_reverse_accessor(receipt, material):
    StockReceiptLine.objects.create(receipt=receipt, material=material, quantity=1)
    StockReceiptLine.objects.create(receipt=receipt, material=material, quantity=2)
    assert receipt.lines.count() == 2
