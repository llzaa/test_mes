"""BOM AssemblyComponent services with cycle detection."""

from __future__ import annotations

from collections import deque
from typing import Any, Literal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction

from apps.bom.models import Assembly, AssemblyComponent, Part

User = get_user_model()


@transaction.atomic
def create_component(
    *,
    parent_assembly: Assembly,
    component_kind: Literal["DET", "ASM"],
    component_id: int,
    quantity: int = 1,
    user: Any,
) -> AssemblyComponent:
    """Create a new BOM edge under parent_assembly.

    Validates same-project FK and runs cycle check for ASM components.
    Raises ValidationError on XOR violation, cross-project FK, or cycle.
    """
    if component_kind == "DET":
        try:
            comp: Part = Part.objects.get(pk=component_id)
        except Part.DoesNotExist as exc:
            raise ValidationError({"component_id": ["Part не знайдено"]}) from exc
        if comp.project_id != parent_assembly.project_id:
            raise ValidationError({"component_id": ["Part з іншого проекту"]})
        edge = AssemblyComponent(
            project=parent_assembly.project,
            parent_assembly=parent_assembly,
            component_part=comp,
            quantity=quantity,
        )
    else:  # ASM
        try:
            sub: Assembly = Assembly.objects.get(pk=component_id)
        except Assembly.DoesNotExist as exc:
            raise ValidationError({"component_id": ["Assembly не знайдено"]}) from exc
        if sub.project_id != parent_assembly.project_id:
            raise ValidationError({"component_id": ["Assembly з іншого проекту"]})
        # Cycle check before full_clean so _cycle_path is attached to the error.
        _check_no_cycle(parent=parent_assembly, descendant=sub)
        edge = AssemblyComponent(
            project=parent_assembly.project,
            parent_assembly=parent_assembly,
            component_assembly=sub,
            quantity=quantity,
        )
    edge.full_clean()
    edge.save()
    return edge


@transaction.atomic
def update_component(
    component: AssemblyComponent,
    *,
    fields: dict[str, Any],
    user: Any,
) -> AssemblyComponent:
    """Patch component fields. Re-runs cycle check when parent_assembly_id changes."""
    if "parent_assembly_id" in fields:
        new_parent_id = fields["parent_assembly_id"]
        try:
            new_parent = Assembly.objects.get(pk=new_parent_id)
        except Assembly.DoesNotExist as exc:
            raise ValidationError({"parent_assembly_id": ["Assembly не знайдено"]}) from exc
        if new_parent.project_id != component.project_id:
            raise ValidationError({"parent_assembly_id": ["Assembly з іншого проекту"]})
        if component.component_assembly_id:
            descendant = component.component_assembly
            assert descendant is not None  # FK loaded; id-check above
            _check_no_cycle(
                parent=new_parent,
                descendant=descendant,
            )
    for key, value in fields.items():
        setattr(component, key, value)
    component.full_clean()
    component.save()
    return component


@transaction.atomic
def delete_component(component: AssemblyComponent, *, user: Any) -> None:
    """Hard-delete the BOM edge. Referenced Part/Assembly is unaffected."""
    component.delete()


def _check_no_cycle(*, parent: Assembly, descendant: Assembly) -> None:
    """Raise ValidationError if adding descendant under parent creates a cycle.

    Uses BFS downward from descendant through component_assembly edges.
    If parent is reachable from descendant, a cycle exists.

    The error path is anchored on descendant:
      [descendant.code, ..., parent.code, descendant.code]

    This means path[0] == path[-1] == descendant.code, and all intermediate
    nodes are the assemblies on the path from descendant to parent.

    Attached to the error as ``_cycle_path`` so the API layer can surface it
    in the 409 response body.
    """
    if parent.pk == descendant.pk:
        path = [parent.code, parent.code]
        raise ValidationError(
            {
                "non_field_errors": [
                    f"Створює цикл: {' → '.join(path)}",
                ],
                "_cycle_path": path,
            }
        )

    # BFS downward from descendant.
    # predecessors maps node.pk → the pk of the node we came from (or None for root).
    predecessors: dict[int, int | None] = {descendant.pk: None}
    queue: deque[Assembly] = deque([descendant])

    while queue:
        node = queue.popleft()
        children_qs = AssemblyComponent.objects.filter(
            parent_assembly=node,
            component_assembly__isnull=False,
        ).select_related("component_assembly")
        for ac in children_qs:
            child = ac.component_assembly
            assert child is not None  # filtered by component_assembly__isnull=False
            if child.pk in predecessors:
                continue
            predecessors[child.pk] = node.pk
            if child.pk == parent.pk:
                # Cycle found — reconstruct path.
                # Walk back from parent to descendant via predecessors.
                # trail_pks: [parent.pk, ..., descendant.pk]
                trail_pks: list[int] = [child.pk]
                cur: int | None = node.pk
                while cur is not None:
                    trail_pks.append(cur)
                    cur = predecessors[cur]
                # trail_pks is now [parent.pk, node_pk, ..., descendant.pk]
                # Reverse → [descendant.pk, ..., parent.pk]
                trail_pks.reverse()

                # Resolve pks to codes
                code_by_pk = {a.pk: a.code for a in Assembly.objects.filter(pk__in=set(trail_pks))}

                # Path: descendant → ... → parent → descendant (close the loop)
                path_codes: list[str] = [code_by_pk[pk] for pk in trail_pks]
                path_codes.append(code_by_pk[trail_pks[0]])  # close: append descendant

                raise ValidationError(
                    {
                        "non_field_errors": [
                            f"Створює цикл: {' → '.join(path_codes)}",
                        ],
                        "_cycle_path": path_codes,
                    }
                )
            queue.append(child)
