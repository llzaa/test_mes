"""Position CRUD services."""

from __future__ import annotations

from typing import Any

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction

from apps.core.models import Position

User = get_user_model()


@transaction.atomic
def create_position(*, code: str, name: str) -> Position:
    pos = Position(code=code.strip(), name=name.strip())
    pos.full_clean()
    pos.save()
    return pos


@transaction.atomic
def update_position(pos: Position, *, fields: dict[str, Any]) -> Position:
    for key, value in fields.items():
        setattr(pos, key, value)
    pos.full_clean()
    pos.save()
    return pos


def position_blocking_refs(pos: Position) -> list[str]:
    tab_nos = list(User.objects.filter(position=pos).values_list("tab_no", flat=True)[:10])
    return [f"користувач {t}" for t in tab_nos]


@transaction.atomic
def delete_position(pos: Position) -> None:
    refs = position_blocking_refs(pos)
    if refs:
        raise ValidationError(
            {"non_field_errors": [f"Не можна видалити: посада прив'язана до {', '.join(refs)}"]}
        )
    pos.delete()
