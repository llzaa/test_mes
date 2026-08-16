from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.core.models import Position, User

if TYPE_CHECKING:
    from collections.abc import Iterable


def list_users(*, include_archived: bool = False) -> Iterable[User]:
    qs = User.objects.all() if include_archived else User.objects.filter(is_active=True)
    return qs.select_related("position").order_by("full_name", "tab_no")


def _resolve_position(position_id: int | None) -> Position | None:
    if position_id is None:
        return None
    try:
        pos = Position.objects.get(pk=position_id)
    except Position.DoesNotExist as exc:
        raise ValidationError({"position_id": ["Посаду не знайдено."]}) from exc
    if not pos.is_active:
        raise ValidationError({"position_id": ["Посада неактивна."]})
    return pos


@transaction.atomic
def create_worker_user(
    *,
    tab_no: str,
    first_name: str = "",
    last_name: str = "",
    patronymic: str = "",
    position_id: int | None = None,
) -> User:
    """Worker-style create: no email, unusable password.

    Operator/admin accounts (with email + password + is_staff) are still
    managed via Django admin per the references-section scope.
    """
    pos = _resolve_position(position_id)
    user: User = User.objects.create_user(
        tab_no=tab_no.strip(),
        email=None,
        password=None,  # → set_unusable_password() inside _create_user
        first_name=first_name.strip(),
        last_name=last_name.strip(),
        patronymic=patronymic.strip(),
        position=pos,
    )
    return user


@transaction.atomic
def update_user(user: User, *, fields: dict[str, Any]) -> User:
    if "position_id" in fields:
        pos = _resolve_position(fields.pop("position_id"))
        user.position = pos
    for key, value in fields.items():
        if isinstance(value, str):
            value = value.strip()
        setattr(user, key, value)
    user.full_clean()
    user.save()
    return user
