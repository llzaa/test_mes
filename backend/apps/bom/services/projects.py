"""Project CRUD services. Admin-only.

Follow the same `_blocking_refs` pre-check pattern as `services.parts` so the
API can return a friendly 409 with the kinds of dependents the project still
has, instead of an opaque `ProtectedError` from PROTECT cascade.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.bom.models import Project

if TYPE_CHECKING:
    from apps.core.models import User


@transaction.atomic
def create_project(
    *,
    code: str,
    name: str,
    customer_name: str = "",
    notes: str = "",
    is_active: bool = True,
    user: User,
) -> Project:
    proj = Project(
        code=code.strip(),
        name=name.strip(),
        customer_name=customer_name.strip(),
        notes=notes.strip(),
        is_active=is_active,
    )
    proj.full_clean()
    proj.save()
    return proj


@transaction.atomic
def update_project(
    project: Project,
    *,
    code: str | None = None,
    name: str | None = None,
    customer_name: str | None = None,
    notes: str | None = None,
    is_active: bool | None = None,
    user: User,
) -> Project:
    locked = Project.objects.select_for_update().get(pk=project.pk)
    if code is not None:
        locked.code = code.strip()
    if name is not None:
        locked.name = name.strip()
    if customer_name is not None:
        locked.customer_name = customer_name.strip()
    if notes is not None:
        locked.notes = notes.strip()
    if is_active is not None:
        locked.is_active = is_active
    locked.full_clean()
    locked.save()
    return locked


def project_blocking_refs(project: Project) -> list[str]:
    """Return human-readable dependents preventing hard-delete of a Project.

    Lazy imports to keep this module free of cross-app eager deps. Order
    mirrors the order users meet entities (BOM → operational → inventory).
    """
    refs: list[str] = []

    from apps.bom.models import Assembly, Part

    if Part.objects.filter(project=project).exists():
        refs.append("деталі")
    if Assembly.objects.filter(project=project).exists():
        refs.append("вузли")

    from apps.workorders.models import WorkOrder

    if WorkOrder.objects.filter(project=project).exists():
        refs.append("наряди")

    from apps.inventory.models import StockItem, StockReceipt

    if StockReceipt.objects.filter(project=project).exists():
        refs.append("приходи")
    if StockItem.objects.filter(project=project).exists():
        refs.append("лоти")

    return refs


@transaction.atomic
def delete_project(project: Project, *, user: User) -> None:
    """Hard-delete a Project. Raises ValidationError(→ 409) when dependents exist."""
    refs = project_blocking_refs(project)
    if refs:
        joined = ", ".join(refs)
        raise ValidationError(
            {"non_field_errors": [f"Не можна видалити: використовується у {joined}"]}
        )
    project.delete()
