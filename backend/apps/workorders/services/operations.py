"""Operation CRUD services."""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.workorders.models import Operation, WorkOrderTaskLine, WorkOrderType

_ALLOWED_TYPES: set[str] = {WorkOrderType.CUTTER}


def _normalize_types(types: list[str]) -> list[str]:
    cleaned = sorted({t.strip() for t in types if t and t.strip()})
    invalid = [t for t in cleaned if t not in _ALLOWED_TYPES]
    if invalid:
        raise ValidationError({"work_order_types": [f"Невідомий тип наряду: {', '.join(invalid)}"]})
    return cleaned


@transaction.atomic
def create_operation(*, code: str, name: str, work_order_types: list[str]) -> Operation:
    op = Operation(
        code=code.strip(),
        name=name.strip(),
        work_order_types=_normalize_types(work_order_types),
    )
    op.full_clean()
    op.save()
    return op


@transaction.atomic
def update_operation(op: Operation, *, fields: dict[str, Any]) -> Operation:
    if "work_order_types" in fields and fields["work_order_types"] is not None:
        fields["work_order_types"] = _normalize_types(fields["work_order_types"])
    for key, value in fields.items():
        setattr(op, key, value)
    op.full_clean()
    op.save()
    return op


def operation_blocking_refs(op: Operation) -> list[str]:
    wo_numbers = list(
        WorkOrderTaskLine.objects.filter(operation=op)
        .select_related("work_order")
        .values_list("work_order__number", flat=True)
        .distinct()[:10]
    )
    return [f"наряд {n}" for n in wo_numbers]


@transaction.atomic
def delete_operation(op: Operation) -> None:
    refs = operation_blocking_refs(op)
    if refs:
        raise ValidationError(
            {
                "non_field_errors": [
                    f"Не можна видалити: операція використовується у {', '.join(refs)}"
                ]
            }
        )
    op.delete()
