"""Project-wide pytest fixtures.

T4 (warehouse model): додано NOT NULL `warehouse` FK на MaterialStockLot /
MaterialStockItem. SR.post / GR.post тимчасово (до T6/T8) створюють stock з
warehouse=W-TEST fallback — тому W-TEST має існувати у будь-якій test-DB
коли тест викликає ці сервіси.

`default_warehouse` — звичайна фікстура (НЕ autouse): тести які створюють
MSL/MSI безпосередньо або викликають post_*-сервіси інжектять цей fixture
явно. Autouse не підходить бо він би леакав W-TEST у `warehouse` catalog
API tests, які count'ять warehouses у DB.
"""

from __future__ import annotations

import pytest


@pytest.fixture
def default_warehouse(db):
    """Створює W-TEST + responsible W-RESP, ідемпотентно.

    Інжектити параметром у тести які створюють MSL/MSI безпосередньо або
    викликають post_receipt / goods_receipt.post (вони звертаються до
    Warehouse.objects.get(code="W-TEST") до T6/T8).
    """
    from apps.core.models import User
    from apps.warehouse.models import Warehouse

    responsible, _ = User.objects.get_or_create(
        tab_no="W-RESP",
        defaults={
            "email": "w-resp@mes.local",
            "last_name": "Складовий",
        },
    )
    w, _ = Warehouse.objects.get_or_create(
        code="W-TEST",
        defaults={"name": "Тестовий", "responsible": responsible},
    )
    return w
