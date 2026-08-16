"""UnitOfMeasure CRUD services."""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.bom.models import Assembly, Part, UnitOfMeasure


@transaction.atomic
def create_unit(*, name: str, short_name: str = "") -> UnitOfMeasure:
    unit = UnitOfMeasure(name=name.strip(), short_name=short_name.strip())
    unit.full_clean()
    unit.save()
    return unit


@transaction.atomic
def update_unit(unit: UnitOfMeasure, *, fields: dict[str, Any]) -> UnitOfMeasure:
    for key, value in fields.items():
        setattr(unit, key, value)
    unit.full_clean()
    unit.save()
    return unit


def unit_blocking_refs(unit: UnitOfMeasure) -> list[str]:
    """Human-readable references blocking hard-delete of a UnitOfMeasure."""
    from apps.catalog.models import Material

    refs: list[str] = []
    if Part.objects.filter(default_unit=unit).exists():
        refs.append("деталі")
    if Assembly.objects.filter(default_unit=unit).exists():
        refs.append("вузли")
    if Material.objects.filter(default_unit=unit).exists():
        refs.append("матеріали (глобальний каталог)")
    return refs


@transaction.atomic
def delete_unit(unit: UnitOfMeasure) -> None:
    refs = unit_blocking_refs(unit)
    if refs:
        raise ValidationError(
            {
                "non_field_errors": [
                    f"Не можна видалити: одиниця використовується у {', '.join(refs)}"
                ]
            }
        )
    unit.delete()
