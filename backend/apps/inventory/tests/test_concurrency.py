import threading

import pytest
from django.db import connection

from apps.bom.models import Project
from apps.catalog.models import Material
from apps.core.models import User
from apps.inventory.models import StockReceipt, StockReceiptLine
from apps.inventory.services.receipts import post_receipt
from apps.warehouse.models import Warehouse


@pytest.mark.django_db(transaction=True)
def test_concurrent_post_receipt_idempotent():
    """Two threads race to post the same receipt.
    On Postgres: select_for_update serializes — one thread posts, other rejects.
    On SQLite (tests): table-level lock may cause OperationalError; either way
    the key invariant holds — receipt ends up in posted state exactly once."""
    user = User.objects.create_user(tab_no="a", email="a@mes.local", password="pw")
    project = Project.objects.create(code="P", name="T")
    material = Material.objects.create(code="M", name="M")
    # autouse fixture не активний на transaction=True — створюємо W-TEST вручну
    w, _ = Warehouse.objects.get_or_create(
        code="W-TEST",
        defaults={"name": "Тестовий", "responsible": user},
    )
    receipt = StockReceipt.objects.create(
        project=project,
        title="R",
        destination_warehouse=w,
    )
    StockReceiptLine.objects.create(receipt=receipt, material=material, quantity=1)

    results: list[str] = []

    def worker():
        try:
            post_receipt(receipt, user)
            results.append("posted")
        except Exception as exc:
            results.append(f"rejected:{type(exc).__name__}")
        finally:
            connection.close()

    t1 = threading.Thread(target=worker)
    t2 = threading.Thread(target=worker)
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    # Exactly one thread posted successfully; one was rejected or errored
    assert results.count("posted") == 1, f"expected 1 post, got results={results}"
    assert len(results) == 2, f"both workers should record outcome, got={results}"

    receipt.refresh_from_db()
    assert receipt.status == "posted"


@pytest.mark.django_db
def test_sequential_double_post_rejected(default_warehouse):
    from django.core.exceptions import ValidationError

    user = User.objects.create_user(tab_no="a", email="a@mes.local", password="pw")
    project = Project.objects.create(code="P", name="T")
    material = Material.objects.create(code="M", name="M")
    receipt = StockReceipt.objects.create(
        project=project,
        title="R",
        destination_warehouse=default_warehouse,
    )
    StockReceiptLine.objects.create(receipt=receipt, material=material, quantity=1)

    post_receipt(receipt, user)
    with pytest.raises(ValidationError):
        post_receipt(receipt, user)
