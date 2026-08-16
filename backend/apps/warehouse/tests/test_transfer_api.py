"""Tests for Transfer API (Task 10 — warehouse-model plan).

Coverage:
- GET /api/transfers — list + filters (status, source_wh, project)
- GET /api/transfers/{id} — detail z lines
- POST /api/transfers — create draft (admin only); mixed MSL + MSI lines
- PATCH /api/transfers/{id} — replace lines + update header
- DELETE /api/transfers/{id} — delete draft only
- POST /api/transfers/{id}/post — DRAFT → POSTED; stock moved
- POST /api/transfers/{id}/unpost — reverse
- 403 non-admin on writes
- 409 on post already-posted / delete posted
"""

from __future__ import annotations

import pytest
from django.test import Client

from apps.bom.tests.factories import ProjectFactory
from apps.catalog.tests.factories import MaterialFactory
from apps.core.models import User
from apps.inventory.models import MaterialStockLot
from apps.inventory.tests.factories import (
    MaterialStockItemFactory,
    MaterialStockLotFactory,
)
from apps.warehouse.factories import TransferFactory, WarehouseFactory
from apps.warehouse.models import Transfer, TransferLine

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser(
        tab_no="T-ADM",
        email="transfer-admin@mail.com",
        password="pw",
        last_name="Адмін",
    )


@pytest.fixture
def non_admin_user(db):
    return User.objects.create_user(
        tab_no="T-USR",
        email="transfer-user@mail.com",
        password="pw",
    )


@pytest.fixture
def admin_client(admin_user):
    c = Client()
    c.force_login(admin_user)
    return c


@pytest.fixture
def non_admin_client(non_admin_user):
    c = Client()
    c.force_login(non_admin_user)
    return c


# --- list / get ----------------------------------------------------------


def test_list_transfers_returns_all(admin_client):
    TransferFactory.create_batch(3)
    r = admin_client.get("/api/transfers")
    assert r.status_code == 200, r.content
    body = r.json()
    assert len(body) == 3
    assert {"id", "number", "source_warehouse_id", "lines"} <= set(body[0].keys())


def test_list_transfers_filter_status(admin_client):
    t1 = TransferFactory()
    t2 = TransferFactory()
    t2.status = Transfer.Status.POSTED
    t2.save(update_fields=["status"])
    r = admin_client.get("/api/transfers?status=posted")
    assert r.status_code == 200
    assert [x["id"] for x in r.json()] == [t2.id]
    r2 = admin_client.get("/api/transfers?status=draft")
    assert [x["id"] for x in r2.json()] == [t1.id]


def test_list_transfers_filter_source_warehouse(admin_client):
    w1 = WarehouseFactory()
    w2 = WarehouseFactory()
    t1 = TransferFactory(source_warehouse=w1)
    TransferFactory(source_warehouse=w2)
    r = admin_client.get(f"/api/transfers?source_warehouse_id={w1.id}")
    assert r.status_code == 200
    body = r.json()
    assert len(body) == 1
    assert body[0]["id"] == t1.id


def test_list_transfers_filter_project(admin_client):
    """ADR-0006: `project_id` фільтр — через `target_project_id`."""
    p = ProjectFactory()
    t1 = TransferFactory(target_project=p)
    TransferFactory()  # target_project=None (нічийний)
    r = admin_client.get(f"/api/transfers?project_id={p.id}")
    assert r.status_code == 200
    body = r.json()
    assert len(body) == 1
    assert body[0]["id"] == t1.id


def test_get_transfer_includes_lines(admin_client):
    src = WarehouseFactory()
    dest = WarehouseFactory()
    t = TransferFactory(source_warehouse=src, destination_warehouse=dest)
    lot = MaterialStockLotFactory(warehouse=src, quantity=10)
    TransferLine.objects.create(transfer=t, material_stock_lot=lot, quantity=3)
    r = admin_client.get(f"/api/transfers/{t.id}")
    assert r.status_code == 200, r.content
    body = r.json()
    assert body["id"] == t.id
    assert body["number"] == t.number
    assert len(body["lines"]) == 1
    assert body["lines"][0]["material_stock_lot_id"] == lot.id
    assert body["lines"][0]["quantity"] == 3


def test_get_transfer_404(admin_client):
    r = admin_client.get("/api/transfers/99999")
    assert r.status_code == 404


# --- create --------------------------------------------------------------


def test_create_transfer_admin_201_mixed_lines(admin_client, admin_user):
    src = WarehouseFactory(code="W-SRC-CRT")
    dest = WarehouseFactory(code="W-DST-CRT")
    lot = MaterialStockLotFactory(warehouse=src, quantity=10, length_mm=6000)
    msi = MaterialStockItemFactory(warehouse=src)
    payload = {
        "source_warehouse_id": src.id,
        "destination_warehouse_id": dest.id,
        "transfer_date": "2026-05-22",
        "notes": "пробний transfer",
        "lines": [
            {"material_stock_lot_id": lot.id, "quantity": 4},
            {"material_stock_item_id": msi.id, "quantity": 1, "notes": "remnant"},
        ],
    }
    r = admin_client.post("/api/transfers", payload, content_type="application/json")
    assert r.status_code == 201, r.content
    body = r.json()
    assert body["source_warehouse_id"] == src.id
    assert body["destination_warehouse_id"] == dest.id
    assert body["status"] == "draft"
    assert body["number"].startswith(f"T-{src.code}-2026-")
    assert len(body["lines"]) == 2


def test_create_transfer_non_admin_403(non_admin_client):
    src = WarehouseFactory()
    dest = WarehouseFactory()
    payload = {
        "source_warehouse_id": src.id,
        "destination_warehouse_id": dest.id,
        "transfer_date": "2026-05-22",
        "lines": [],
    }
    r = non_admin_client.post(
        "/api/transfers",
        payload,
        content_type="application/json",
    )
    assert r.status_code == 403


def test_create_transfer_same_src_dest_empty_draft_allowed(admin_client):
    """ADR-0006: same src==dest у порожньому DRAFT — дозволено (no-op guard на post)."""
    w = WarehouseFactory()
    payload = {
        "source_warehouse_id": w.id,
        "destination_warehouse_id": w.id,
        "transfer_date": "2026-05-22",
        "lines": [],
    }
    r = admin_client.post("/api/transfers", payload, content_type="application/json")
    assert r.status_code == 201, r.content


def test_create_transfer_missing_field_422(admin_client):
    src = WarehouseFactory()
    payload = {
        # missing destination_warehouse_id
        "source_warehouse_id": src.id,
        "transfer_date": "2026-05-22",
        "lines": [],
    }
    r = admin_client.post("/api/transfers", payload, content_type="application/json")
    assert r.status_code == 422


# --- patch ---------------------------------------------------------------


def test_patch_transfer_admin_replaces_lines(admin_client, admin_user):
    src = WarehouseFactory()
    dest = WarehouseFactory()
    t = TransferFactory(source_warehouse=src, destination_warehouse=dest)
    lot1 = MaterialStockLotFactory(warehouse=src, quantity=20, length_mm=6000)
    lot2 = MaterialStockLotFactory(warehouse=src, quantity=15, length_mm=3000)
    TransferLine.objects.create(transfer=t, material_stock_lot=lot1, quantity=5)
    payload = {
        "notes": "patched",
        "lines": [
            {"material_stock_lot_id": lot2.id, "quantity": 7},
        ],
    }
    r = admin_client.patch(
        f"/api/transfers/{t.id}",
        payload,
        content_type="application/json",
    )
    assert r.status_code == 200, r.content
    body = r.json()
    assert body["notes"] == "patched"
    assert len(body["lines"]) == 1
    assert body["lines"][0]["material_stock_lot_id"] == lot2.id
    assert body["lines"][0]["quantity"] == 7


def test_patch_transfer_non_admin_403(non_admin_client):
    t = TransferFactory()
    r = non_admin_client.patch(
        f"/api/transfers/{t.id}",
        {"notes": "x"},
        content_type="application/json",
    )
    assert r.status_code == 403


def test_patch_transfer_posted_blocks_409(admin_client):
    t = TransferFactory()
    t.status = Transfer.Status.POSTED
    t.save(update_fields=["status"])
    r = admin_client.patch(
        f"/api/transfers/{t.id}",
        {"notes": "x"},
        content_type="application/json",
    )
    assert r.status_code == 409, r.content


# --- delete --------------------------------------------------------------


def test_delete_draft_admin_204(admin_client):
    t = TransferFactory()
    r = admin_client.delete(f"/api/transfers/{t.id}")
    assert r.status_code == 204, r.content
    assert not Transfer.objects.filter(id=t.id).exists()


def test_delete_posted_blocks_409(admin_client):
    t = TransferFactory()
    t.status = Transfer.Status.POSTED
    t.save(update_fields=["status"])
    r = admin_client.delete(f"/api/transfers/{t.id}")
    assert r.status_code == 409, r.content
    assert Transfer.objects.filter(id=t.id).exists()


def test_delete_transfer_non_admin_403(non_admin_client):
    t = TransferFactory()
    r = non_admin_client.delete(f"/api/transfers/{t.id}")
    assert r.status_code == 403


# --- post / unpost -------------------------------------------------------


def test_post_transfer_endpoint_moves_stock(admin_client):
    project = ProjectFactory()
    material = MaterialFactory()
    src = WarehouseFactory()
    dest = WarehouseFactory()
    t = TransferFactory(source_warehouse=src, destination_warehouse=dest)
    lot = MaterialStockLotFactory(
        warehouse=src,
        material=material,
        project=project,
        quantity=10,
        length_mm=6000,
    )
    TransferLine.objects.create(transfer=t, material_stock_lot=lot, quantity=4)

    r = admin_client.post(f"/api/transfers/{t.id}/post")
    assert r.status_code == 200, r.content
    body = r.json()
    assert body["status"] == "posted"
    assert body["posted_at"] is not None

    lot.refresh_from_db()
    assert lot.quantity == 6
    new_lot = MaterialStockLot.objects.get(warehouse=dest, material=material)
    assert new_lot.quantity == 4


def test_post_transfer_already_posted_409(admin_client):
    t = TransferFactory()
    t.status = Transfer.Status.POSTED
    t.save(update_fields=["status"])
    r = admin_client.post(f"/api/transfers/{t.id}/post")
    assert r.status_code == 409, r.content


def test_unpost_transfer_endpoint_reverses(admin_client):
    project = ProjectFactory()
    material = MaterialFactory()
    src = WarehouseFactory()
    dest = WarehouseFactory()
    t = TransferFactory(source_warehouse=src, destination_warehouse=dest)
    lot = MaterialStockLotFactory(
        warehouse=src,
        material=material,
        project=project,
        quantity=10,
        length_mm=6000,
    )
    TransferLine.objects.create(transfer=t, material_stock_lot=lot, quantity=3)

    r_post = admin_client.post(f"/api/transfers/{t.id}/post")
    assert r_post.status_code == 200

    r = admin_client.post(f"/api/transfers/{t.id}/unpost")
    assert r.status_code == 200, r.content
    body = r.json()
    assert body["status"] == "draft"
    assert body["posted_at"] is None

    lot.refresh_from_db()
    assert lot.quantity == 10


def test_unpost_draft_409(admin_client):
    t = TransferFactory()
    r = admin_client.post(f"/api/transfers/{t.id}/unpost")
    assert r.status_code == 409, r.content


def test_post_transfer_non_admin_403(non_admin_client):
    t = TransferFactory()
    r = non_admin_client.post(f"/api/transfers/{t.id}/post")
    assert r.status_code == 403


def test_unpost_transfer_non_admin_403(non_admin_client):
    t = TransferFactory()
    r = non_admin_client.post(f"/api/transfers/{t.id}/unpost")
    assert r.status_code == 403


# --- post / unpost: MSI ---------------------------------------------------


def test_post_transfer_endpoint_moves_msi_warehouse(admin_client):
    project = ProjectFactory()
    src = WarehouseFactory()
    dest = WarehouseFactory()
    t = TransferFactory(source_warehouse=src, destination_warehouse=dest)
    msi = MaterialStockItemFactory(project=project, warehouse=src)
    TransferLine.objects.create(transfer=t, material_stock_item=msi, quantity=1)

    r = admin_client.post(f"/api/transfers/{t.id}/post")
    assert r.status_code == 200, r.content
    body = r.json()
    assert body["status"] == "posted"
    msi.refresh_from_db()
    assert msi.warehouse_id == dest.id


def test_unpost_transfer_endpoint_reverses_msi(admin_client):
    project = ProjectFactory()
    src = WarehouseFactory()
    dest = WarehouseFactory()
    t = TransferFactory(source_warehouse=src, destination_warehouse=dest)
    msi = MaterialStockItemFactory(project=project, warehouse=src)
    TransferLine.objects.create(transfer=t, material_stock_item=msi, quantity=1)

    r_post = admin_client.post(f"/api/transfers/{t.id}/post")
    assert r_post.status_code == 200

    r = admin_client.post(f"/api/transfers/{t.id}/unpost")
    assert r.status_code == 200, r.content
    body = r.json()
    assert body["status"] == "draft"
    msi.refresh_from_db()
    assert msi.warehouse_id == src.id


def test_unpost_transfer_blocks_when_msi_moved_further(admin_client):
    """Multi-hop guard: MSI вже перенесено далі — unpost блокується з 409."""
    project = ProjectFactory()
    src = WarehouseFactory()
    dest = WarehouseFactory()
    next_wh = WarehouseFactory()
    t = TransferFactory(source_warehouse=src, destination_warehouse=dest)
    msi = MaterialStockItemFactory(project=project, warehouse=src)
    TransferLine.objects.create(transfer=t, material_stock_item=msi, quantity=1)

    r_post = admin_client.post(f"/api/transfers/{t.id}/post")
    assert r_post.status_code == 200

    # Simulate the next hop: another document moved MSI further to `next_wh`.
    msi.refresh_from_db()
    msi.warehouse = next_wh
    msi.save(update_fields=["warehouse", "updated_at"])

    r = admin_client.post(f"/api/transfers/{t.id}/unpost")
    assert r.status_code == 409, r.content
