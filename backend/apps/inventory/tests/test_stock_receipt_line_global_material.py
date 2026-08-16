from __future__ import annotations

import pytest

from apps.bom.tests.factories import ProjectFactory
from apps.catalog.tests.factories import MaterialFactory
from apps.inventory.models import StockReceipt, StockReceiptLine


@pytest.mark.django_db
def test_receipt_line_links_to_global_material():
    project = ProjectFactory()
    material = MaterialFactory()
    receipt = StockReceipt.objects.create(project=project, title="Прихід 1")

    line = StockReceiptLine.objects.create(
        receipt=receipt,
        material=material,
        quantity=10,
        length_mm=6000,
    )

    assert line.material_id == material.id
    assert line.material.code == material.code


@pytest.mark.django_db
def test_two_projects_can_share_global_material():
    """Two different projects make receipts on the same global material."""
    p1 = ProjectFactory()
    p2 = ProjectFactory()
    material = MaterialFactory()

    r1 = StockReceipt.objects.create(project=p1, title="r1")
    r2 = StockReceipt.objects.create(project=p2, title="r2")
    StockReceiptLine.objects.create(
        receipt=r1,
        material=material,
        quantity=5,
        length_mm=6000,
    )
    StockReceiptLine.objects.create(
        receipt=r2,
        material=material,
        quantity=3,
        length_mm=6000,
    )

    assert material.receipt_lines.count() == 2
