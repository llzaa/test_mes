"""Tests for cross-project material stock lot visibility (ADR-0006).

`GET /api/projects/{project_id}/material-stock-lots` with the opt-in
`include_cross_project_warehouses=true` flag:
  - returns lots of the material regardless of owner (own project, нічийний,
    foreign);
  - includes `lot_project_id` (mirror of `lot.project_id`) and
    `requires_transfer` per lot;
  - `requires_transfer=True` when `lot.project_id != project_id` — i.e. the lot
    must be OWNED by the reference project to be directly consumable; нічийний
    (`project=None`) and foreign both require a Transfer first.

Used by the cutter's material auto-fill dialog so operators see ALL physical
inventory of a material and can decide if a Transfer is needed before consumption.
"""

from __future__ import annotations

import pytest
from django.test import Client

from apps.bom.tests.factories import ProjectFactory
from apps.catalog.tests.factories import MaterialFactory
from apps.core.models import User
from apps.inventory.tests.factories import MaterialStockLotFactory
from apps.warehouse.factories import WarehouseFactory


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser(
        tab_no="MSL-A",
        email="msl-admin@mail.com",
        password="pw",
        last_name="Адмін",
    )


@pytest.fixture
def admin_client(admin_user):
    c = Client()
    c.force_login(admin_user)
    return c


@pytest.mark.django_db
def test_material_auto_fill_includes_cross_project_with_flag(admin_client):
    """Three MSLs of the same material (ADR-0006 — ownership на lot.project):
    - lot_own: p1-owned — `requires_transfer=False`,
    - lot_unowned: нічийний (project=None) — `requires_transfer=True`,
    - lot_foreign: p2-owned — also visible with opt-in, `requires_transfer=True`.
    """
    p1 = ProjectFactory()
    p2 = ProjectFactory()
    material = MaterialFactory()
    w = WarehouseFactory()
    lot_own = MaterialStockLotFactory(
        project=p1,
        material=material,
        warehouse=w,
        quantity=10,
    )
    lot_unowned = MaterialStockLotFactory(
        project=None,
        material=material,
        warehouse=w,
        quantity=20,
    )
    lot_foreign = MaterialStockLotFactory(
        project=p2,
        material=material,
        warehouse=w,
        quantity=15,
    )

    r = admin_client.get(
        f"/api/projects/{p1.id}/material-stock-lots"
        f"?material_id={material.id}&include_cross_project_warehouses=true"
    )
    assert r.status_code == 200, r.content
    items_by_id = {it["id"]: it for it in r.json()["items"]}
    assert lot_own.id in items_by_id
    assert lot_unowned.id in items_by_id
    assert lot_foreign.id in items_by_id

    own_entry = items_by_id[lot_own.id]
    unowned_entry = items_by_id[lot_unowned.id]
    foreign_entry = items_by_id[lot_foreign.id]

    assert own_entry["lot_project_id"] == p1.id
    assert own_entry["requires_transfer"] is False

    assert unowned_entry["lot_project_id"] is None
    assert unowned_entry["requires_transfer"] is True

    assert foreign_entry["lot_project_id"] == p2.id
    assert foreign_entry["requires_transfer"] is True


@pytest.mark.django_db
def test_unowned_lot_requires_transfer(admin_client):
    """ADR-0006: нічийний (project=None) лот теж потребує Transfer у проєкт
    перед прямим споживанням — `requires_transfer=True`.
    """
    p = ProjectFactory()
    material = MaterialFactory()
    w = WarehouseFactory()
    lot = MaterialStockLotFactory(
        project=None,
        material=material,
        warehouse=w,
        quantity=5,
    )
    r = admin_client.get(
        f"/api/projects/{p.id}/material-stock-lots"
        f"?material_id={material.id}&include_cross_project_warehouses=true"
    )
    assert r.status_code == 200, r.content
    items_by_id = {it["id"]: it for it in r.json()["items"]}
    assert lot.id in items_by_id
    entry = items_by_id[lot.id]
    assert entry["lot_project_id"] is None
    assert entry["requires_transfer"] is True


@pytest.mark.django_db
def test_default_behaviour_hides_cross_project(admin_client):
    """Without the opt-in flag the endpoint keeps its legacy semantic — filter
    by `lot.project_id` only.
    """
    p1 = ProjectFactory()
    p2 = ProjectFactory()
    material = MaterialFactory()
    w = WarehouseFactory()
    own = MaterialStockLotFactory(
        project=p1,
        material=material,
        warehouse=w,
        quantity=10,
    )
    unowned = MaterialStockLotFactory(
        project=None,
        material=material,
        warehouse=w,
        quantity=20,
    )
    foreign = MaterialStockLotFactory(
        project=p2,
        material=material,
        warehouse=w,
        quantity=30,
    )

    r = admin_client.get(f"/api/projects/{p1.id}/material-stock-lots?material_id={material.id}")
    assert r.status_code == 200, r.content
    ids = {it["id"] for it in r.json()["items"]}
    # Default mode = strict ownership filter (lot.project_id == p1).
    assert own.id in ids
    assert unowned.id not in ids
    assert foreign.id not in ids
