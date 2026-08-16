import pytest

from apps.deficits.services.calculate import calculate_deficit


@pytest.mark.django_db
def test_basic_no_stock_returns_expected_parts(basic_project):
    """Project with 1 x A x 3 P, no stock -> parts_index has 1 row with deficit=3."""
    result = calculate_deficit(basic_project)
    assert result["project"]["id"] == basic_project.id
    assert result["project"]["code"] == "BASIC"
    parts = result["parts_index"]
    assert len(parts) == 1
    row = parts[0]
    assert row["code"] == "P-1"
    assert row["required"] == 3
    assert row["made"] == 0
    assert row["deficit"] == 3


@pytest.mark.django_db
def test_summary_includes_deficit_weight_kg(basic_project):
    """Сума ваги дефіциту = sum(deficit × unit_weight_kg).

    basic_project: 1 Assembly A × 3 Part P-1, склад порожній → deficit=3.
    Тест нічого не знає про конкретне unit_weight_kg, тому перевіряє
    лише наявність поля і його type.
    """
    from decimal import Decimal

    result = calculate_deficit(basic_project)
    weight = result["summary"]["total_part_deficit_weight_kg"]
    assert isinstance(weight, Decimal)
    assert weight >= Decimal("0")


@pytest.mark.django_db
def test_empty_project_returns_empty(empty_project):
    result = calculate_deficit(empty_project)
    assert result["tree"] == []
    assert result["parts_index"] == []
    assert result["summary"]["total_part_deficit_units"] == 0
    assert result["summary"]["distinct_parts_required"] == 0


@pytest.mark.django_db
def test_assembly_with_no_components_returns_node_with_empty_children(empty_project, admin_user):
    """Assembly exists in project but has no BOM → tree node exists, children=[]."""
    from apps.bom.models import Assembly

    Assembly.objects.create(
        project=empty_project,
        code="EMPTY-A",
        name="Empty",
        quantity_planned=1,
    )
    result = calculate_deficit(empty_project)
    assert len(result["tree"]) == 1
    node = result["tree"][0]
    assert node["kind"] == "assembly"
    assert node["children"] == []
    assert result["parts_index"] == []


@pytest.mark.django_db
def test_assembly_fully_stocked_no_deficit(basic_project, admin_user, stock_assembly):
    """Brutto model: Assembly A on stock → assembly deficit=0, but part required STILL FULL.

    Unlike netto, brutto always explodes the full BOM. The assembly being on hand
    reduces only the assembly-level deficit, not the part requirements cascade.
    """
    from apps.bom.models import Assembly

    a = Assembly.objects.get(project=basic_project, code="A-1")
    stock_assembly(basic_project, a, 1, admin_user)  # demand is 1
    result = calculate_deficit(basic_project)
    node = result["tree"][0]
    # Brutto: assembly is "made" so deficit=0 at assembly level...
    assert node["made"] == 1
    assert node["deficit"] == 0
    # ...but full BOM is still rendered and parts are still required
    assert len(node["children"]) == 1
    parts = result["parts_index"]
    assert len(parts) == 1
    assert parts[0]["required"] == 3
    assert parts[0]["deficit"] == 3  # no parts made yet


@pytest.mark.django_db
def test_assembly_partial_stock(
    basic_project,
    admin_user,
    stock_assembly,
    default_warehouse,
):
    """Assembly has 0 pre-made but Part has partial stock → part deficit reduced."""
    from apps.bom.models import Part

    p = Part.objects.get(project=basic_project, code="P-1")
    # seed 2 parts on hand (demand is 3 P)
    from apps.inventory.models import StockItem, StockReceipt, StockReceiptLine

    recv = StockReceipt.objects.create(
        project=basic_project, status="posted", created_by=admin_user
    )
    rl = StockReceiptLine.objects.create(receipt=recv, part=p, quantity=2)
    # Per-piece: 2 рядки з quantity=1 кожен.
    for _ in range(2):
        StockItem.objects.create(
            project=basic_project,
            item_kind=StockItem.ItemKind.PART,
            part=p,
            warehouse=default_warehouse,
            origin=StockItem.Origin.RECEIPT,
            receipt_line=rl,
        )
    result = calculate_deficit(basic_project)
    parts = result["parts_index"]
    assert parts[0]["made"] == 2
    assert parts[0]["deficit"] == 1  # 3 required - 2 made (AVAILABLE)


@pytest.mark.django_db
def test_soft_deleted_stock_lot_ignored(basic_project, admin_user, stock_part):
    """is_deleted=True pieces must not be counted as on_hand."""
    from apps.bom.models import Part
    from apps.inventory.models import StockItem

    p = Part.objects.get(project=basic_project, code="P-1")
    stock_part(basic_project, p, 5, admin_user)
    # Per-piece: stock_part creates 5 individual StockItem rows.
    # Soft-delete всі 5 щоб симулювати «весь склад видалено».
    from django.utils import timezone

    now = timezone.now()
    for item in StockItem.objects.filter(part=p, is_deleted=False):
        item.is_deleted = True
        item.deleted_at = now
        item.save(update_fields=["is_deleted", "deleted_at"])
    result = calculate_deficit(basic_project)
    row = result["parts_index"][0]
    assert row["made"] == 0
    assert row["deficit"] == 3


@pytest.mark.django_db
def test_summary_includes_total_part_made_units(basic_project, admin_user, stock_part):
    """`total_part_made_units` = count(AVAILABLE) + count(CONSUMED) per part, summed.

    Стартовий стан basic_project: 0 deталей на складі → made = 0.
    Після створення 2 шт. Деталі P-1 (AVAILABLE) — made == 2.
    """
    from apps.bom.models import Part

    result0 = calculate_deficit(basic_project)
    assert result0["summary"]["total_part_made_units"] == 0

    p = Part.objects.get(project=basic_project, code="P-1")
    stock_part(basic_project, p, 2, admin_user)

    result1 = calculate_deficit(basic_project)
    assert result1["summary"]["total_part_made_units"] == 2


@pytest.mark.django_db
def test_summary_on_stock_and_buildable(basic_project, admin_user, stock_part, stock_assembly):
    """`on_stock` = AVAILABLE assemblies; `buildable` = floor(avail_part / per-unit need).

    basic_project: A-1 (planned 1) needs 3 × P-1.
      - empty склад → on_stock=0, buildable=0
      - 7 × P-1 available → buildable = floor(7/3) = 2 (assembly stock irrelevant)
      - 1 × A-1 on stock → on_stock = 1, buildable unchanged (рахуються деталі)
    """
    from apps.bom.models import Assembly, Part

    r0 = calculate_deficit(basic_project)["summary"]
    assert r0["total_assemblies_on_stock_units"] == 0
    assert r0["total_assemblies_buildable_units"] == 0

    p = Part.objects.get(project=basic_project, code="P-1")
    stock_part(basic_project, p, 7, admin_user)
    r1 = calculate_deficit(basic_project)["summary"]
    assert r1["total_assemblies_buildable_units"] == 2
    assert r1["total_assemblies_on_stock_units"] == 0

    a = Assembly.objects.get(project=basic_project, code="A-1")
    stock_assembly(basic_project, a, 1, admin_user)
    r2 = calculate_deficit(basic_project)["summary"]
    assert r2["total_assemblies_on_stock_units"] == 1
    assert r2["total_assemblies_buildable_units"] == 2
