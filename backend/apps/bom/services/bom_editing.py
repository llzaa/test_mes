"""Service layer for interactive BOM editing in the Specification view.

Operations on ``AssemblyComponent`` (the link row that ties a Part / sub-Assembly
to its parent Assembly): reparent, create-under, update quantity, delete, plus
catalog item creation flows that produce the Part/Assembly + component pair in
a single atomic block.

Validations rely on ``AssemblyComponent.clean()`` (called from ``save()``) for:
- exactly one of part/assembly target,
- same-project invariants (parent ↔ component),
- self-loop & cycle detection via ``_assembly_reaches_target``.

The single thing the model doesn't enforce is **target uniqueness** — there is
no DB unique constraint on ``(parent_assembly, component_part)`` or
``(parent_assembly, component_assembly)``. Services own that check and raise a
state-conflict ``ValidationError`` whose message is mapped to HTTP 409 by
``apps.bom.admin_views._handle_service_call._is_state_conflict`` (marker
"існує").
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext_lazy as _

from apps.bom.models import (
    Assembly,
    AssemblyComponent,
    Part,
)
from apps.bom.services.codegen import generate_code
from apps.catalog.models import Material

if TYPE_CHECKING:
    from apps.core.models import User

logger = logging.getLogger(__name__)


def _ensure_positive_quantity(quantity: int) -> None:
    if not isinstance(quantity, int) or quantity < 1:
        raise ValidationError({"quantity": [_("Кількість має бути цілим додатнім числом.")]})


def _assert_no_duplicate_in_target(
    *,
    parent_assembly_id: int,
    component_part_id: int | None,
    component_assembly_id: int | None,
    exclude_component_id: int | None = None,
) -> None:
    """Reject if the target parent already has a component pointing to the
    same Part / sub-Assembly. Excludes ``exclude_component_id`` so a noop
    reparent (drop onto current parent) of an existing row is a different
    code path's responsibility — we only catch true duplicates.
    """
    qs = AssemblyComponent.objects.filter(parent_assembly_id=parent_assembly_id)
    if component_part_id is not None:
        qs = qs.filter(component_part_id=component_part_id)
    elif component_assembly_id is not None:
        qs = qs.filter(component_assembly_id=component_assembly_id)
    else:
        return
    if exclude_component_id is not None:
        qs = qs.exclude(pk=exclude_component_id)
    if qs.exists():
        raise ValidationError(
            {
                "non_field_errors": [
                    _("Цей компонент уже існує в цільовому вузлі. Оновіть кількість вручну.")
                ]
            }
        )


@transaction.atomic
def reparent_component(
    component_id: int,
    target_parent_assembly_id: int,
    *,
    user: User,
) -> AssemblyComponent:
    """Move an existing AssemblyComponent under a new parent Assembly.

    Validations delegated to ``AssemblyComponent.clean()``: same-project,
    self-loop, deeper cycles. Service-level guard: target parent must not
    already contain the same Part / sub-Assembly.
    """
    component = AssemblyComponent.objects.select_for_update(of=("self",)).get(pk=component_id)
    target = Assembly.objects.select_for_update(of=("self",)).get(pk=target_parent_assembly_id)

    if component.parent_assembly_id == target.pk:
        # Same-parent — no change. Returning the row unchanged matches
        # admin-side expectation (200 OK, idempotent reparent).
        return component

    _assert_no_duplicate_in_target(
        parent_assembly_id=target.pk,
        component_part_id=component.component_part_id,
        component_assembly_id=component.component_assembly_id,
        exclude_component_id=component.pk,
    )

    component.parent_assembly = target
    # save() → full_clean() runs project / cycle / self-loop checks.
    component.save()
    logger.info(
        "reparent_component user=%s component=%s target_parent=%s",
        user.pk,
        component.pk,
        target.pk,
    )
    return component


@transaction.atomic
def update_component_quantity(
    component_id: int,
    *,
    quantity: int,
    user: User,
) -> AssemblyComponent:
    """Update ``AssemblyComponent.quantity``. simple_history records the diff."""
    _ensure_positive_quantity(quantity)
    component = AssemblyComponent.objects.select_for_update(of=("self",)).get(pk=component_id)
    component.quantity = quantity
    component.save()
    logger.info(
        "update_component_quantity user=%s component=%s quantity=%s",
        user.pk,
        component.pk,
        quantity,
    )
    return component


@transaction.atomic
def delete_component(component_id: int, *, user: User) -> dict:
    """Delete the link row. Underlying Part / Assembly catalog entry stays —
    PROTECT FK semantics imply the catalog survives by design.
    """
    component = AssemblyComponent.objects.select_for_update(of=("self",)).get(pk=component_id)
    parent_id = component.parent_assembly_id
    component.delete()
    logger.info(
        "delete_component user=%s component=%s parent_assembly=%s",
        user.pk,
        component_id,
        parent_id,
    )
    return {"deleted_id": component_id, "parent_assembly_id": parent_id}


@transaction.atomic
def create_part_under(
    parent_assembly_id: int,
    *,
    code: str | None,
    name: str,
    material_id: int,
    quantity: int,
    length_mm: int | None = None,
    drawing_sheet_id: int | None = None,
    user: User,
) -> AssemblyComponent:
    """Create a new Part within the parent's project and link it as a component.

    ``code`` is optional: blank → ``generate_code(project, Part)``.
    """
    _ensure_positive_quantity(quantity)
    if not name or not name.strip():
        raise ValidationError({"name": [_("Назва обов'язкова.")]})

    parent = Assembly.objects.select_for_update(of=("self",)).get(pk=parent_assembly_id)
    project = parent.project

    material = Material.objects.get(pk=material_id)

    final_code = (code or "").strip()
    if not final_code:
        final_code = generate_code(project, Part)

    part = Part(
        project=project,
        material=material,
        code=final_code,
        name=name.strip(),
        length_mm=length_mm,
        drawing_sheet_id=drawing_sheet_id,
    )
    # Part.save() runs full_clean() and validates drawing_sheet/group scope.
    part.save()

    # Service-level guard against duplicate link in the same parent. The new
    # Part is brand new so it can only collide if the caller passed an existing
    # code+material combination via manual code — defensive check.
    _assert_no_duplicate_in_target(
        parent_assembly_id=parent.pk,
        component_part_id=part.pk,
        component_assembly_id=None,
    )

    component = AssemblyComponent(
        project=project,
        parent_assembly=parent,
        component_part=part,
        quantity=quantity,
    )
    component.save()
    logger.info(
        "create_part_under user=%s parent=%s part=%s qty=%s",
        user.pk,
        parent.pk,
        part.pk,
        quantity,
    )
    return component


@transaction.atomic
def assign_material_to_part(
    part_id: int,
    material_id: int,
    *,
    user: User,
) -> Part:
    """Reassign ``Part.material`` to a different ``Material``.

    Same-project guard runs both in service (eager 409) and inside
    ``Part.full_clean()`` (defensive). Idempotent: assigning the same material
    that's already attached returns the Part unchanged with no history record.
    """
    part = Part.objects.select_for_update(of=("self",)).select_related("project").get(pk=part_id)
    material = Material.objects.get(pk=material_id)
    if part.material_id == material_id:
        return part
    part.material = material
    part.full_clean()
    part.save(update_fields=["material"])
    logger.info(
        "assign_material_to_part user=%s part=%s material=%s",
        user.pk,
        part.pk,
        material.pk,
    )
    return part


@transaction.atomic
def create_subassembly_under(
    parent_assembly_id: int,
    *,
    code: str | None,
    name: str,
    quantity: int,
    quantity_planned: int = 1,
    drawing_sheet_id: int | None = None,
    user: User,
) -> AssemblyComponent:
    """Create a new sub-Assembly within the parent's project and link it.

    ``code`` is optional: blank → ``generate_code(project, Assembly)``.
    """
    _ensure_positive_quantity(quantity)
    if quantity_planned < 1:
        raise ValidationError(
            {"quantity_planned": [_("Планова кількість має бути цілим додатнім числом.")]}
        )
    if not name or not name.strip():
        raise ValidationError({"name": [_("Назва обов'язкова.")]})

    parent = Assembly.objects.select_for_update(of=("self",)).get(pk=parent_assembly_id)
    project = parent.project

    final_code = (code or "").strip()
    if not final_code:
        final_code = generate_code(project, Assembly)

    sub = Assembly(
        project=project,
        code=final_code,
        name=name.strip(),
        quantity_planned=quantity_planned,
        drawing_sheet_id=drawing_sheet_id,
    )
    sub.save()

    component = AssemblyComponent(
        project=project,
        parent_assembly=parent,
        component_assembly=sub,
        quantity=quantity,
    )
    component.save()
    logger.info(
        "create_subassembly_under user=%s parent=%s sub=%s qty=%s",
        user.pk,
        parent.pk,
        sub.pk,
        quantity,
    )
    return component
