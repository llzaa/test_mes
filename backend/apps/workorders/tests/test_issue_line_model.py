import pytest
from django.core.exceptions import ValidationError

from apps.workorders.models import WorkOrderIssueLine


@pytest.mark.django_db
def test_cutter_issue_valid(wo_draft_cutter, msi):
    line = WorkOrderIssueLine(
        work_order=wo_draft_cutter,
        material_stock_lot=msi,
        quantity=1,
    )
    line.full_clean()
    line.save()
    assert line.unit == "шт"


@pytest.mark.django_db
def test_cutter_issue_rejects_lot(wo_draft_cutter, stock_lot_part):
    line = WorkOrderIssueLine(
        work_order=wo_draft_cutter,
        stock_item=stock_lot_part,
        quantity=1,
    )
    with pytest.raises(ValidationError):
        line.full_clean()


@pytest.mark.django_db
def test_issue_quantity_positive(wo_draft_cutter, msi):
    line = WorkOrderIssueLine(
        work_order=wo_draft_cutter,
        material_stock_lot=msi,
        quantity=0,
    )
    with pytest.raises(ValidationError):
        line.full_clean()


@pytest.mark.django_db
def test_issue_project_match(
    wo_draft_cutter,
    other_project,
    admin_user,
    default_warehouse,
):
    from apps.catalog.models import Material
    from apps.inventory.models import MaterialStockLot, StockReceipt

    other_material = Material.objects.create(code="M-Y", name="M-Y")
    r = StockReceipt.objects.create(
        project=other_project,
        title="T",
        status="posted",
        created_by=admin_user,
    )
    line_r = r.lines.create(material=other_material, quantity=1)
    other_lot = MaterialStockLot.objects.create(
        project=other_project,
        material=other_material,
        warehouse=default_warehouse,
        quantity=1,
        length_mm=6000,
        origin=MaterialStockLot.Origin.RECEIPT,
        receipt_line=line_r,
    )
    line = WorkOrderIssueLine(
        work_order=wo_draft_cutter,
        material_stock_lot=other_lot,
        quantity=1,
    )
    with pytest.raises(ValidationError):
        line.full_clean()
