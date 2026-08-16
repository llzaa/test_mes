"""Shared fixtures for warehouse tests.

T4 (warehouse FK on MSL/MSI): GR.post використовує W-TEST fallback warehouse
до T8. Тести GR-сервісу автоматично отримують W-TEST через autouse тільки
для test_goods_receipt_* / test_gr_* файлів — для catalog-API tests
(test_warehouse_api.py) W-TEST не створюється, бо вони рахують записи у
Warehouse.
"""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _ensure_w_test_for_gr_tests(request, db):
    """Autouse для GR-related test файлів: створює W-TEST у DB."""
    test_path = request.fspath.basename
    if test_path.startswith("test_goods_receipt") or test_path.startswith("test_gr_"):
        from apps.core.models import User
        from apps.warehouse.models import Warehouse

        responsible, _ = User.objects.get_or_create(
            tab_no="W-RESP",
            defaults={
                "email": "w-resp@mes.local",
                "last_name": "Складовий",
            },
        )
        Warehouse.objects.get_or_create(
            code="W-TEST",
            defaults={"name": "Тестовий", "responsible": responsible},
        )
    yield
