"""Catalog material services. Functions, not classes."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.catalog.models import Material

if TYPE_CHECKING:
    from apps.core.models import User


@transaction.atomic
def get_or_create_material(
    *,
    code: str,
    name: str,
    defaults: dict[str, Any] | None = None,
) -> tuple[Material, bool]:
    """Auto-create + dedup material by ``code``.

    ``code`` is the unique key (typically the JSON ``MAT-NNN``). Existing rows
    are returned untouched — ``defaults`` are ignored when a matching material
    already exists. ``select_for_update`` keeps concurrent imports from racing
    past each other.
    """
    defaults = defaults or {}

    qs = Material.objects.select_for_update().filter(code=code)
    existing = qs.first()
    if existing is not None:
        return existing, False

    material = Material.objects.create(
        code=code,
        name=name,
        default_unit_id=defaults.get("default_unit_id"),
        group_id=defaults.get("group_id"),
        notes=defaults.get("notes", ""),
    )
    return material, True


def material_blocking_refs(material: Material) -> list[str]:
    """Return human-readable references blocking hard-delete of a Material.

    PROTECT FKs to walk: Part.material, StockItem.material, MaterialStockItem.material.
    """
    from apps.bom.models import Part

    refs: list[str] = []

    parts = list(
        Part.objects.filter(material=material).select_related("project").order_by("code")[:10]
    )
    refs.extend(
        f"деталь {p.code} ({p.project.code})" if p.project else f"деталь {p.code}" for p in parts
    )

    from apps.inventory.models import MaterialStockItem

    if MaterialStockItem.objects.filter(material=material).exists():
        refs.append("матеріальні позиції на складі")

    return refs


@transaction.atomic
def delete_material(material: Material, *, user: User) -> None:
    """Hard-delete a Material. Raises ValidationError(409) if FK refs exist."""
    refs = material_blocking_refs(material)
    if refs:
        joined = ", ".join(refs)
        raise ValidationError(
            {"non_field_errors": [f"Не можна видалити: використовується у {joined}"]}
        )
    material.delete()
