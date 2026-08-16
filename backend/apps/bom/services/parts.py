"""BOM Part services."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext_lazy as _

from apps.bom.models import AssemblyComponent, Part, Project

if TYPE_CHECKING:
    from decimal import Decimal

    from apps.bom.models import Assembly
    from apps.catalog.models import Material

User = get_user_model()


@transaction.atomic
def attach_material(*, part: Part, material: Material) -> Part:
    """Re-attach part to a different material, recording history."""
    if not material.is_active:
        raise ValidationError({"material": _("Матеріал неактивний.")})
    part.material = material
    part.save(update_fields=["material"])
    return part


@transaction.atomic
def bulk_attach_material(*, parts: list[Part], material: Material) -> int:
    """Bulk-attach for admin action. Returns count of updated parts."""
    if not material.is_active:
        raise ValidationError({"material": _("Матеріал неактивний.")})
    updated = 0
    for part in parts:
        part.material = material
        part.save(update_fields=["material"])
        updated += 1
    return updated


@transaction.atomic
def create_part(
    *,
    project: Project,
    material: Material,
    name: str,
    code: str = "",
    no: int | None = None,
    qty_total: int = 0,
    length_mm: int | None = None,
    unit_weight_kg: Decimal | None = None,
    drawing_sheet_id: int | None = None,
    default_unit_id: int | None = None,
    group_id: int | None = None,
    notes: str = "",
    parent_assembly: Assembly | None = None,
    user: Any,
) -> Part:
    """Create a Part. Code is auto-generated when blank (Part.save handles this).

    When ``parent_assembly`` is provided, an ``AssemblyComponent`` edge linking
    the new Part under that parent is created in the same transaction. Cycle /
    cross-project violations from ``create_component`` roll back the Part.
    """
    part = Part(
        project=project,
        material=material,
        name=name,
        code=code,
        no=no,
        qty_total=qty_total,
        length_mm=length_mm,
        unit_weight_kg=unit_weight_kg,
        drawing_sheet_id=drawing_sheet_id,
        default_unit_id=default_unit_id,
        group_id=group_id,
        notes=notes,
    )
    part.save()  # save() calls full_clean + generate_code if code is blank
    if parent_assembly is not None:
        # Lazy import: services/components.py imports from services/parts indirectly
        # via apps.bom.models is fine, but keep the import scoped to avoid cycles.
        from apps.bom.services.components import create_component

        create_component(
            parent_assembly=parent_assembly,
            component_kind="DET",
            component_id=part.id,
            quantity=1,
            user=user,
        )
    return part


@transaction.atomic
def update_part(
    part: Part,
    *,
    fields: dict[str, Any],
    user: Any,
) -> Part:
    """Patch the given fields on a Part.

    Runs full_clean for cross-field invariants (group↔project compatibility,
    drawing_sheet project match).
    """
    for key, value in fields.items():
        setattr(part, key, value)
    part.full_clean()
    part.save()
    return part


def part_blocking_refs(part: Part) -> list[str]:
    """Return human-readable references blocking hard-delete of a Part.

    Walks every PROTECT FK (AssemblyComponent.component_part, StockItem.part,
    WorkOrderTaskLine.part, WorkOrderOutputLine.part, WorkOrderCutPlanPlacement.part)
    and reports whichever exist. Used as a pre-check so the API can return
    a friendly 409 instead of an opaque IntegrityError.
    """
    refs: list[str] = []

    used_in = list(
        AssemblyComponent.objects.filter(component_part=part)
        .select_related("parent_assembly")
        .values_list("parent_assembly__code", flat=True)
        .distinct()[:10]
    )
    refs.extend(f"збірка {code}" for code in used_in)

    # Stock / work-orders refs — imported lazily to avoid app-loading cycles.
    from apps.inventory.models import StockItem
    from apps.workorders.models import (
        WorkOrderCutPlanPlacement,
        WorkOrderOutputLine,
        WorkOrderTaskLine,
    )

    if StockItem.objects.filter(part=part).exists():
        refs.append("складські лоти")
    if WorkOrderTaskLine.objects.filter(part=part).exists():
        refs.append("рядки нарядів")
    if WorkOrderOutputLine.objects.filter(part=part).exists():
        refs.append("випуски нарядів")
    if WorkOrderCutPlanPlacement.objects.filter(part=part).exists():
        refs.append("карти різання")

    return refs


@transaction.atomic
def delete_part(part: Part, *, user: Any) -> None:
    """Hard-delete a Part. Raises ValidationError(409) if any FK reference exists."""
    refs = part_blocking_refs(part)
    if refs:
        joined = ", ".join(refs)
        raise ValidationError(
            {"non_field_errors": [f"Не можна видалити: використовується у {joined}"]}
        )
    part.delete()
