"""Aggregator service for the global Nomenclature page (1C-style).

Builds a single payload that combines, for every active project:

  - the full ``NomenclatureGroup`` tree (folders, recursive),
  - the project's BOM via :func:`build_structure_tree` (assemblies + parts +
    components + materials referenced from those parts),

plus a top-level ``global_materials`` section with the global
``NomenclatureGroup`` tree (``project_id IS NULL``) and every active global
``Material``.

This is a read-only service. No mutations happen here — folder reorganisation
and BOM composition are performed via existing per-project mutation endpoints.

The payload is intentionally flat (parent_id pointers, lists of ids) so the
frontend can do tree assembly + virtualisation on its own without paying for
deep-nested JSON.
"""

from __future__ import annotations

from apps.bom.models import NomenclatureGroup, Project
from apps.bom.services.structure_tree import build_structure_tree
from apps.catalog.models import Material


def _group_to_dict(g: NomenclatureGroup) -> dict:
    return {
        "id": g.id,
        "parent_id": g.parent_id,
        "code": g.code,
        "name": g.name,
        "is_active": g.is_active,
    }


def _project_section(project: Project, *, include_inactive: bool) -> dict:
    groups_qs = NomenclatureGroup.objects.filter(project_id=project.id)
    if not include_inactive:
        groups_qs = groups_qs.filter(is_active=True)
    groups = [_group_to_dict(g) for g in groups_qs.order_by("code")]
    return {
        "id": project.id,
        "code": project.code,
        "name": project.name,
        "is_active": project.is_active,
        "groups": groups,
        "structure_tree": build_structure_tree(project.id, include_inactive=include_inactive),
    }


def _global_materials_section(*, include_inactive: bool) -> dict:
    groups_qs = NomenclatureGroup.objects.filter(project_id__isnull=True)
    materials_qs = Material.objects.all()
    if not include_inactive:
        groups_qs = groups_qs.filter(is_active=True)
        materials_qs = materials_qs.filter(is_active=True)
    groups = [_group_to_dict(g) for g in groups_qs.order_by("code")]
    materials = [
        {
            "id": m.id,
            "code": m.code,
            "name": m.name,
            "group_id": m.group_id,
            "is_active": m.is_active,
        }
        for m in materials_qs.order_by("code")
    ]
    return {"groups": groups, "materials": materials}


def build_global_overview(*, include_inactive: bool = False) -> dict:
    """Return the cross-project nomenclature overview payload.

    See module docstring for the response shape.

    ``include_inactive=False`` (default) hides soft-deleted folders, parts,
    assemblies, and materials. Pass ``True`` for the archive view.
    """
    project_qs = Project.objects.all()
    if not include_inactive:
        project_qs = project_qs.filter(is_active=True)
    projects = [
        _project_section(p, include_inactive=include_inactive) for p in project_qs.order_by("code")
    ]
    return {
        "projects": projects,
        "global_materials": _global_materials_section(include_inactive=include_inactive),
    }


__all__ = ["build_global_overview"]
