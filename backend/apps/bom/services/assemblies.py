"""BOM Assembly services."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction

from apps.bom.models import Assembly, AssemblyComponent

if TYPE_CHECKING:
    from apps.bom.models import Project

User = get_user_model()


@transaction.atomic
def create_assembly(
    *,
    project: Project,
    name: str,
    code: str = "",
    quantity_planned: int = 1,
    unit_weight_kg: Any = None,
    drawing_sheet_id: int | None = None,
    default_unit_id: int | None = None,
    group_id: int | None = None,
    notes: str = "",
    parent_assembly: Assembly | None = None,
    user: Any,
) -> Assembly:
    """Create an Assembly. Code auto-generated when blank (Assembly.save handles).

    When ``parent_assembly`` is provided, an ``AssemblyComponent`` edge linking
    the new Assembly under that parent is created in the same transaction.
    Cycle / cross-project violations from ``create_component`` roll back the
    new Assembly.
    """
    asm = Assembly(
        project=project,
        name=name,
        code=code,
        quantity_planned=quantity_planned,
        unit_weight_kg=unit_weight_kg,
        drawing_sheet_id=drawing_sheet_id,
        default_unit_id=default_unit_id,
        group_id=group_id,
        notes=notes,
    )
    asm.save()
    if parent_assembly is not None:
        # Lazy import to keep service-module dependency graph acyclic.
        from apps.bom.services.components import create_component

        create_component(
            parent_assembly=parent_assembly,
            component_kind="ASM",
            component_id=asm.id,
            quantity=1,
            user=user,
        )
    return asm


@transaction.atomic
def update_assembly(
    assembly: Assembly,
    *,
    fields: dict[str, Any],
    user: Any,
) -> Assembly:
    """Patch the given fields on Assembly.

    Runs full_clean for cross-field invariants (group↔project compatibility,
    drawing_sheet project match).
    """
    for key, value in fields.items():
        setattr(assembly, key, value)
    assembly.full_clean()
    assembly.save()
    return assembly


def assembly_blocking_refs(assembly: Assembly) -> list[str]:
    """Return human-readable references blocking hard-delete of an Assembly.

    Walks every PROTECT FK (AssemblyComponent.component_assembly,
    StockItem.assembly, WorkOrderTaskLine.assembly, WorkOrderOutputLine.assembly).
    AssemblyComponent.parent_assembly cascades, so children edges don't block.
    """
    refs: list[str] = []

    used_in = list(
        AssemblyComponent.objects.filter(component_assembly=assembly)
        .select_related("parent_assembly")
        .values_list("parent_assembly__code", flat=True)
        .distinct()[:10]
    )
    refs.extend(f"батьківська збірка {code}" for code in used_in)

    from apps.inventory.models import StockItem
    from apps.workorders.models import WorkOrderOutputLine, WorkOrderTaskLine

    if StockItem.objects.filter(assembly=assembly).exists():
        refs.append("складські лоти")
    if WorkOrderTaskLine.objects.filter(assembly=assembly).exists():
        refs.append("рядки нарядів")
    if WorkOrderOutputLine.objects.filter(assembly=assembly).exists():
        refs.append("випуски нарядів")

    return refs


@transaction.atomic
def delete_assembly(assembly: Assembly, *, user: Any) -> None:
    """Hard-delete an Assembly. Raises ValidationError(409) if FK refs exist."""
    refs = assembly_blocking_refs(assembly)
    if refs:
        joined = ", ".join(refs)
        raise ValidationError(
            {"non_field_errors": [f"Не можна видалити: використовується як {joined}"]}
        )
    assembly.delete()
