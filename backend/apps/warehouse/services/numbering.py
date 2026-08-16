"""Document numbering для warehouse-документів.

`GoodsReceipt` нумерується per-(project, year): `GR-2026-000001`. Аллокація
відбувається ВСЕРЕДИНІ ``transaction.atomic`` з ``select_for_update``
на лічильнику — конкурентні створення серіалізуються.

`Transfer` нумерується per-(source_warehouse, year): `T-{warehouse_code}-2026-0001`.
"""

from __future__ import annotations

from datetime import date

from django.db import transaction

from apps.warehouse.models import GoodsReceiptNumberSequence, TransferNumberSequence


@transaction.atomic
def allocate_goods_receipt_number(project_id: int, year: int | None = None) -> str:
    """Алокує наступний номер GR для (project, year)."""
    year = year or date.today().year
    seq, _created = GoodsReceiptNumberSequence.objects.select_for_update().get_or_create(
        project_id=project_id, year=year, defaults={"next_number": 1}
    )
    number = f"GR-{year}-{seq.next_number:06d}"
    seq.next_number += 1
    seq.save(update_fields=["next_number", "updated_at"])
    return number


@transaction.atomic
def allocate_transfer_number(
    warehouse_code: str,
    warehouse_id: int,
    year: int | None = None,
) -> str:
    """Алокує наступний номер Transfer для (source warehouse, year).

    Format: ``T-{warehouse_code}-{year}-{seq:04d}``.
    """
    year = year or date.today().year
    seq, _created = TransferNumberSequence.objects.select_for_update().get_or_create(
        warehouse_id=warehouse_id, year=year, defaults={"next_number": 1}
    )
    number = f"T-{warehouse_code}-{year}-{seq.next_number:04d}"
    seq.next_number += 1
    seq.save(update_fields=["next_number", "updated_at"])
    return number
