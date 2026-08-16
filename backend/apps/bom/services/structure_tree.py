from __future__ import annotations

from django.db.models import Prefetch

from apps.bom.models import Assembly, AssemblyComponent, Part
from apps.catalog.models import Material


def build_structure_tree(project_id: int, *, include_inactive: bool = False) -> dict:
    """Return the project's BOM as a normalized response.

    Shape (see ``StructureTreeOut`` schema):
      - ``top_level_assembly_ids``: assemblies not used as a child anywhere.
      - ``orphan_part_ids``: parts not referenced in any AssemblyComponent
        (preserves the ``code``-sorted order for stable UX rendering).
      - ``assemblies``: every (filtered) assembly listed once with its
        components as id-references — no recursive subtree duplication. The
        frontend recurses by id lookup against the same flat list.
      - ``parts``: every part referenced by an included assembly plus
        all in-scope orphans. Referenced-but-out-of-filter parts (e.g. an
        inactive Part still wired into an active Assembly when
        ``include_inactive=False``) are also included so the frontend never
        sees a dangling reference.
      - ``materials``: every Material referenced by an included Part
        (deduped).

    By default returns only ``is_active=True`` items. Pass
    ``include_inactive=True`` for the archive view (admin needs to see and
    reactivate soft-deleted items).

    This is a read service — no ``@transaction.atomic`` decorator. Cycle
    detection is enforced on writes in ``apps.bom.services.components``;
    the previous ``MAX_DEPTH`` recursion guard is no longer relevant since
    the response is flat.
    """
    asm_qs = Assembly.objects.filter(project_id=project_id)
    part_qs = Part.objects.filter(project_id=project_id)
    if not include_inactive:
        asm_qs = asm_qs.filter(is_active=True)
        part_qs = part_qs.filter(is_active=True)

    assemblies = list(
        asm_qs.prefetch_related(
            Prefetch(
                "components",
                queryset=AssemblyComponent.objects.order_by("id"),
            )
        ).order_by("id")
    )

    # Top-level: assemblies not used as a sub-component anywhere in the project.
    used_as_child: set[int] = set(
        AssemblyComponent.objects.filter(
            project_id=project_id,
            component_assembly__isnull=False,
        ).values_list("component_assembly_id", flat=True)
    )
    top_level_ids = [a.id for a in assemblies if a.id not in used_as_child]

    # Parts referenced as components anywhere in the project (used to compute
    # orphans, and to widen the parts response so we never dangle a reference).
    used_part_ids: set[int] = set(
        AssemblyComponent.objects.filter(
            project_id=project_id,
            component_part__isnull=False,
        ).values_list("component_part_id", flat=True)
    )

    # Parts referenced by assemblies in the current response (may differ from
    # global used_part_ids when include_inactive=False filters out an asm).
    referenced_part_ids: set[int] = {
        c.component_part_id for a in assemblies for c in a.components.all() if c.component_part_id
    }

    # Load every part that should appear in the response, ordered by code so
    # the orphan list keeps a stable code-sort that matches Phase 1 behaviour.
    in_scope_part_ids = set(part_qs.values_list("id", flat=True))
    parts_to_load_ids = in_scope_part_ids | referenced_part_ids
    parts_loaded = list(
        Part.objects.filter(id__in=parts_to_load_ids).select_related("material").order_by("code")
    )
    orphan_part_ids = [
        p.id for p in parts_loaded if p.id in in_scope_part_ids and p.id not in used_part_ids
    ]

    # Materials referenced by any included Part — deduped, ordered by id.
    material_ids = {p.material_id for p in parts_loaded if p.material_id}
    materials_loaded = list(Material.objects.filter(id__in=material_ids).order_by("id"))

    return {
        "project_id": project_id,
        "top_level_assembly_ids": top_level_ids,
        "orphan_part_ids": orphan_part_ids,
        "assemblies": [
            {
                "id": a.id,
                "code": a.code,
                "name": a.name,
                "quantity_planned": a.quantity_planned,
                "unit_weight_kg": a.unit_weight_kg,
                "is_active": a.is_active,
                "group_id": a.group_id,
                "components": [
                    {
                        "id": c.id,
                        "quantity": c.quantity,
                        "component_kind": "DET" if c.component_part_id else "ASM",
                        "component_id": c.component_part_id or c.component_assembly_id,
                    }
                    for c in a.components.all()
                ],
            }
            for a in assemblies
        ],
        "parts": [
            {
                "id": p.id,
                "code": p.code,
                "name": p.name,
                "material_id": p.material_id,
                "unit_weight_kg": p.unit_weight_kg,
                "is_active": p.is_active,
                "group_id": p.group_id,
            }
            for p in parts_loaded
        ],
        "materials": [
            {
                "id": m.id,
                "code": m.code,
                "name": m.name,
                "is_active": m.is_active,
            }
            for m in materials_loaded
        ],
    }
