"""Integration tests for GET /api/reports/stock-movements endpoint."""

import pytest
from django.test.client import Client

from apps.inventory.models import StockReceipt, StockReceiptLine
from apps.inventory.services.receipts import post_receipt


@pytest.mark.django_db
def test_endpoint_returns_200_and_rows(
    project_a, material_sheet, warehouse_main, admin_user, client: Client
):
    sr = StockReceipt.objects.create(
        project=project_a,
        destination_warehouse=warehouse_main,
        title="Seed",
        created_by=admin_user,
    )
    StockReceiptLine.objects.create(
        receipt=sr,
        material=material_sheet,
        quantity=5,
        length_mm=6000,
    )
    post_receipt(sr, admin_user)

    client.force_login(admin_user)
    resp = client.get(
        "/api/reports/stock-movements",
        data={"period_from": "2026-01-01", "period_to": "2026-12-31"},
    )
    assert resp.status_code == 200, resp.content
    data = resp.json()
    assert data["preset"] == "by_warehouse"
    assert any(r["group_type"] == "warehouse" for r in data["rows"])


@pytest.mark.django_db
def test_invalid_period_returns_422(client: Client, admin_user):
    client.force_login(admin_user)
    resp = client.get(
        "/api/reports/stock-movements",
        data={"period_from": "2026-12-31", "period_to": "2026-01-01"},
    )
    assert resp.status_code == 422


@pytest.mark.django_db
def test_anonymous_returns_401(client: Client):
    resp = client.get(
        "/api/reports/stock-movements",
        data={"period_from": "2026-01-01", "period_to": "2026-12-31"},
    )
    assert resp.status_code == 401
