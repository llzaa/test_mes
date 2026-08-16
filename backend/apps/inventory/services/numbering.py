from __future__ import annotations

from typing import TYPE_CHECKING

from django.db import transaction as db_transaction

from apps.inventory.models import StockReceiptNumberSequence

if TYPE_CHECKING:
    from apps.bom.models import Project


@db_transaction.atomic
def allocate_receipt_number(project: Project) -> str:
    """
    Allocate the next stock-receipt number for a project.

    Format: ``"{PROJ4}-SR-{N:04d}"`` where ``PROJ4`` is the project code
    truncated/padded to 4 ASCII-uppercase characters (padding with ``X``).

    Concurrency: ``SELECT ... FOR UPDATE`` on the sequence row. If the row does
    not exist yet, ``get_or_create`` atomically initializes it with
    ``next_number=1``.

    Rolls back cleanly if the caller transaction rolls back.
    """
    proj_part = project.code[:4].upper().ljust(4, "X")
    seq, _created = StockReceiptNumberSequence.objects.select_for_update().get_or_create(
        project=project,
        defaults={"next_number": 1},
    )
    current = seq.next_number
    seq.next_number = current + 1
    seq.save(update_fields=["next_number", "updated_at"])
    return f"{proj_part}-SR-{current:04d}"
