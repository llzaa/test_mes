import pytest

from apps.inventory.services.stock_query import query_stock_grouped
from apps.inventory.tests.factories import StockItemFactory


@pytest.mark.django_db
def test_query_stock_empty_db_returns_empty():
    result = query_stock_grouped(
        warehouse_ids=None,
        item_types=None,
        search=None,
        limit=50,
        offset=0,
    )
    assert result["total"] == 0
    assert result["items"] == []


@pytest.mark.django_db
def test_two_identical_stock_items_group_into_one_row():
    si1 = StockItemFactory(item_kind="part", status="available")
    StockItemFactory(
        item_kind="part",
        part=si1.part,
        warehouse=si1.warehouse,
        project=si1.project,
        status="available",
    )

    result = query_stock_grouped(
        warehouse_ids=None, item_types=None, search=None, limit=50, offset=0
    )

    assert result["total"] == 1
    row = result["items"][0]
    assert row["item_type"] == "part"
    assert row["code"] == si1.part.code
    assert row["warehouse_id"] == si1.warehouse.id
    assert row["quantity"] == 2


@pytest.mark.django_db
def test_same_part_in_different_warehouses_are_separate_rows():
    from apps.warehouse.factories import WarehouseFactory

    wh1 = WarehouseFactory()
    wh2 = WarehouseFactory()
    si1 = StockItemFactory(item_kind="part", warehouse=wh1, status="available")
    StockItemFactory(
        item_kind="part",
        part=si1.part,
        project=si1.project,
        warehouse=wh2,
        status="available",
    )

    result = query_stock_grouped(
        warehouse_ids=None, item_types=None, search=None, limit=50, offset=0
    )

    assert result["total"] == 2
    keys = sorted(r["warehouse_id"] for r in result["items"])
    assert keys == sorted([wh1.id, wh2.id])


@pytest.mark.django_db
def test_consumed_and_deleted_stock_items_excluded():
    StockItemFactory(item_kind="part", status="consumed")
    StockItemFactory(item_kind="part", is_deleted=True, status="available")
    si = StockItemFactory(item_kind="part", status="available")

    result = query_stock_grouped(
        warehouse_ids=None, item_types=None, search=None, limit=50, offset=0
    )

    assert result["total"] == 1
    assert result["items"][0]["warehouse_id"] == si.warehouse_id


@pytest.mark.django_db
def test_material_stock_lot_aggregated_by_length_and_warehouse():
    from apps.inventory.tests.factories import MaterialStockLotFactory

    lot = MaterialStockLotFactory(quantity=12, length_mm=6000)

    result = query_stock_grouped(
        warehouse_ids=None, item_types=None, search=None, limit=50, offset=0
    )

    assert result["total"] == 1
    row = result["items"][0]
    assert row["item_type"] == "material"
    assert row["code"] == lot.material.code
    assert row["size_mm"] == 6000
    assert row["quantity"] == 12
    assert row["warehouse_id"] == lot.warehouse_id


@pytest.mark.django_db
def test_material_stock_item_remnant_listed_as_remnant_type():
    from apps.inventory.tests.factories import MaterialStockItemFactory

    _msi = MaterialStockItemFactory(length_mm=1250, status="available")

    result = query_stock_grouped(
        warehouse_ids=None, item_types=None, search=None, limit=50, offset=0
    )

    assert result["total"] == 1
    row = result["items"][0]
    assert row["item_type"] == "remnant"
    assert row["size_mm"] == 1250
    assert row["quantity"] == 1


@pytest.mark.django_db
def test_type_totals_aggregates_by_item_type():
    from apps.bom.tests.factories import AssemblyFactory
    from apps.inventory.tests.factories import MaterialStockLotFactory
    from apps.warehouse.factories import WarehouseFactory

    wh = WarehouseFactory()
    si_a = StockItemFactory(item_kind="part", warehouse=wh, status="available")
    # Share part so these two group into one "part" row
    StockItemFactory(
        item_kind="part", part=si_a.part, project=si_a.project, warehouse=wh, status="available"
    )
    # Assembly item requires assembly FK and no part
    asm = AssemblyFactory(project=si_a.project)
    StockItemFactory(
        item_kind="assembly",
        part=None,
        assembly=asm,
        project=si_a.project,
        warehouse=wh,
        status="available",
    )
    MaterialStockLotFactory(warehouse=wh, quantity=5)

    from apps.inventory.services.stock_query import type_totals

    totals = type_totals(warehouse_ids=None, search=None)
    by_type = {t["item_type"]: t for t in totals}
    assert by_type["part"]["quantity"] == 2
    assert by_type["part"]["groups"] == 1
    assert by_type["assembly"]["quantity"] == 1
    assert by_type["material"]["quantity"] == 5


@pytest.mark.django_db
def test_stock_summary_aggregates_correctly():
    from apps.warehouse.factories import WarehouseFactory

    wh1 = WarehouseFactory()
    wh2 = WarehouseFactory()
    StockItemFactory(item_kind="part", warehouse=wh1, status="available")
    si_b = StockItemFactory(item_kind="part", warehouse=wh2, status="available")
    # Same part as si_b so wh2 has 2 items in 1 group
    StockItemFactory(
        item_kind="part", part=si_b.part, project=si_b.project, warehouse=wh2, status="available"
    )

    from apps.inventory.services.stock_query import stock_summary

    s = stock_summary(warehouse_ids=None, item_types=None, search=None)
    assert s["total_quantity"] == 3
    assert (
        s["total_groups"] == 2
    )  # wh1 has 1 group (1 part), wh2 has 1 group (2 parts of same code)
    assert s["biggest_warehouse"]["warehouse_id"] == wh2.id
    assert s["biggest_warehouse"]["quantity"] == 2


@pytest.mark.django_db
def test_sort_by_quantity_desc():
    from apps.warehouse.factories import WarehouseFactory

    wh = WarehouseFactory()
    si_a = StockItemFactory(item_kind="part", warehouse=wh, status="available")
    si_b = StockItemFactory(item_kind="part", warehouse=wh, status="available")
    StockItemFactory(
        item_kind="part", part=si_b.part, project=si_b.project, warehouse=wh, status="available"
    )
    StockItemFactory(
        item_kind="part", part=si_b.part, project=si_b.project, warehouse=wh, status="available"
    )

    result = query_stock_grouped(
        warehouse_ids=None,
        item_types=None,
        search=None,
        limit=50,
        offset=0,
        sort_by="quantity",
        sort_dir="desc",
    )
    assert result["items"][0]["code"] == si_b.part.code  # 3 items, comes first
    assert result["items"][1]["code"] == si_a.part.code  # 1 item


@pytest.mark.django_db
def test_sort_by_code_asc():
    from apps.warehouse.factories import WarehouseFactory

    wh = WarehouseFactory()
    StockItemFactory(item_kind="part", warehouse=wh, status="available")
    StockItemFactory(item_kind="part", warehouse=wh, status="available")

    result = query_stock_grouped(
        warehouse_ids=None,
        item_types=None,
        search=None,
        limit=50,
        offset=0,
        sort_by="code",
        sort_dir="asc",
    )
    codes = [r["code"] for r in result["items"]]
    assert codes == sorted(codes)


@pytest.mark.django_db
def test_warehouse_totals_includes_all_pseudo_row():
    from apps.warehouse.factories import WarehouseFactory

    wh1 = WarehouseFactory()
    si1 = StockItemFactory(item_kind="part", warehouse=wh1, status="available")
    StockItemFactory(
        item_kind="part", part=si1.part, warehouse=wh1, project=si1.project, status="available"
    )

    from apps.inventory.services.stock_query import warehouse_totals

    totals = warehouse_totals(item_types=None, search=None)

    assert any(t["warehouse_code"] == "ALL" and t["quantity"] == 2 for t in totals)
    assert any(t["warehouse_id"] == wh1.id and t["quantity"] == 2 for t in totals)
