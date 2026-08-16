from __future__ import annotations

from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.db import transaction as db_transaction

from apps.workorders.models import (
    WORK_ORDER_TYPE_PREFIX,
    DocumentNumberSequence,
    WorkOrderNumberSequence,
)

if TYPE_CHECKING:
    from apps.bom.models import Project


@db_transaction.atomic
def allocate_work_order_number(project: Project, work_order_type: str) -> str:
    """
    Allocate the next work-order number for (project, work_order_type).

    Format: "{project.code}-{TYPE_PREFIX}-{NNN}" — e.g., "OR-C-001".

    Concurrency: SELECT ... FOR UPDATE on the sequence row. If row does not
    exist yet, get_or_create atomically initializes it with next_number=1.

    Rolls back cleanly if caller transaction rolls back.

    Raises:
        ValidationError: if work_order_type is not in WORK_ORDER_TYPE_PREFIX.
    """
    if work_order_type not in WORK_ORDER_TYPE_PREFIX:
        raise ValidationError({"work_order_type": f"Невідомий тип наряду: {work_order_type!r}"})

    seq, _created = WorkOrderNumberSequence.objects.select_for_update().get_or_create(
        project=project,
        work_order_type=work_order_type,
        defaults={"next_number": 1},
    )
    current = seq.next_number
    seq.next_number = current + 1
    seq.save(update_fields=["next_number", "updated_at"])

    prefix = WORK_ORDER_TYPE_PREFIX[work_order_type]
    return f"{project.code}-{prefix}-{current:03d}"


@db_transaction.atomic
def allocate_simple_project_number(project_id: int, prefix: str) -> str:
    """Race-safe per-(project, prefix) номер для простих документів (MIN/PR).

    Format: ``{prefix}-{project.code}-{NNNN}`` — напр. ``НВ-OR-0001``.

    Concurrency: ``select_for_update`` на рядку лічильника; новий рядок
    ініціалізується атомарно через ``get_or_create``. Замінює старий
    id-based ``MAX(id)+1`` (гонка + глобальний scope).
    """
    from apps.bom.models import Project

    seq, _created = DocumentNumberSequence.objects.select_for_update().get_or_create(
        project_id=project_id,
        prefix=prefix,
        defaults={"next_number": 1},
    )
    current = seq.next_number
    seq.next_number = current + 1
    seq.save(update_fields=["next_number", "updated_at"])

    code = Project.objects.values_list("code", flat=True).get(pk=project_id)
    return f"{prefix}-{code}-{current:04d}"


def allocate_temp_doc_number(prefix: str) -> str:
    """Тимчасовий унікальний номер для draft без проєкту.

    Формат ``{prefix}-NEW-{ms}``; реальний project-scoped номер виділяється
    коли project встановлюється (``update_draft``) або на ``post``. Дзеркало
    GoodsReceipt ``_allocate_temp_gr_number``.
    """
    from time import time

    return f"{prefix}-NEW-{int(time() * 1000) % 1_000_000:06d}"
