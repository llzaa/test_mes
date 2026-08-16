from __future__ import annotations

import pytest

from apps.core.models import User
from apps.inventory.tests.factories import StockItemFactory


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser(
        tab_no="A001",
        email="admin@stockapi.com",
        password="pw",
        last_name="Адмін",
    )


@pytest.fixture
def admin_client(client, admin_user):
    client.force_login(admin_user)
    return client


@pytest.mark.django_db
def test_get_stock_returns_aggregated_items_and_totals(admin_client):
    si = StockItemFactory(item_kind="part", status="available")
    StockItemFactory(
        item_kind="part",
        part=si.part,
        warehouse=si.warehouse,
        project=si.project,
        status="available",
    )

    response = admin_client.get("/api/stock")

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["quantity"] == 2
    assert body["items"][0]["code"] == si.part.code
    assert any(t["warehouse_code"] == "ALL" for t in body["warehouse_totals"])


@pytest.mark.django_db
def test_filter_by_warehouse_id_returns_only_that_warehouse(admin_client):
    from apps.warehouse.factories import WarehouseFactory

    wh1 = WarehouseFactory()
    wh2 = WarehouseFactory()
    si1 = StockItemFactory(item_kind="part", warehouse=wh1, status="available")
    StockItemFactory(item_kind="part", warehouse=wh2, project=si1.project, status="available")

    response = admin_client.get(f"/api/stock?warehouse_id={wh1.id}")
    body = response.json()

    assert body["total"] == 1
    assert body["items"][0]["warehouse_id"] == wh1.id


@pytest.mark.django_db
def test_search_matches_code_and_name(admin_client):
    si = StockItemFactory(item_kind="part", status="available")
    StockItemFactory(item_kind="part", status="available")

    response = admin_client.get(f"/api/stock?search={si.part.code}")
    body = response.json()

    assert body["total"] == 1


@pytest.mark.django_db
def test_get_stock_origins_returns_breakdown(admin_client, default_warehouse):
    from apps.bom.tests.factories import ProjectFactory
    from apps.core.models import User
    from apps.workorders.tests.factories import WorkOrderFactory

    project = ProjectFactory()
    user = User.objects.create_user(tab_no="WO-USER-2", last_name="Тест2")
    wo = WorkOrderFactory(project=project, created_by=user)
    si = StockItemFactory(
        item_kind="part",
        origin="work_order",
        project=project,
        source_work_order=wo,
        status="available",
    )

    key = f"part:{si.part.code}:{si.warehouse_id}:0"
    response = admin_client.get(f"/api/stock/origins?key={key}")

    assert response.status_code == 200
    body = response.json()
    assert body["key"] == key
    assert len(body["origins"]) == 1
    assert body["origins"][0]["ref_id"] == wo.id


@pytest.mark.django_db
def test_stock_response_includes_summary_and_type_totals(admin_client):
    from apps.warehouse.factories import WarehouseFactory

    wh = WarehouseFactory()
    StockItemFactory(item_kind="part", warehouse=wh, status="available")
    si_asm = StockItemFactory(item_kind="part", warehouse=wh, status="available")
    # Create an assembly item using the same project to avoid constraint issues
    from apps.bom.tests.factories import AssemblyFactory

    asm = AssemblyFactory(project=si_asm.project)
    from apps.inventory.models import StockItem

    StockItem.objects.create(
        item_kind="assembly",
        assembly=asm,
        project=si_asm.project,
        warehouse=wh,
        origin=StockItem.Origin.ADJUSTMENT,
        status=StockItem.Status.AVAILABLE,
    )

    response = admin_client.get("/api/stock")
    body = response.json()

    assert "summary" in body
    assert body["summary"]["total_groups"] == 3
    assert body["summary"]["total_quantity"] == 3

    assert "type_totals" in body
    type_qs = {t["item_type"]: t["quantity"] for t in body["type_totals"]}
    assert type_qs["part"] == 2
    assert type_qs["assembly"] == 1


@pytest.mark.django_db
def test_stock_sort_by_quantity_desc_via_api(admin_client):
    from apps.warehouse.factories import WarehouseFactory

    wh = WarehouseFactory()
    si_a = StockItemFactory(item_kind="part", warehouse=wh, status="available")
    si_b = StockItemFactory(item_kind="part", warehouse=wh, status="available")
    StockItemFactory(
        item_kind="part", part=si_b.part, project=si_b.project, warehouse=wh, status="available"
    )

    response = admin_client.get("/api/stock?sort_by=quantity&sort_dir=desc")
    body = response.json()
    assert body["items"][0]["code"] == si_b.part.code
    assert body["items"][1]["code"] == si_a.part.code
