"""Additive write of a validated import payload into a project.

Importing is additive on purpose. By the time a second revision of a package
arrives, the project is usually already in production: work orders, issue
notes and stock rows point at its parts through protected foreign keys, and
quietly rewriting a part that the shop floor is mid-way through cutting would
corrupt work already done. So an existing part, mark or BOM edge is never
touched — a payload that disagrees with it produces a conflict in the report
and the operator decides.

Identity comes from the drawing, not from our surrogate keys: a part is the
position number ``no`` within its project, a mark is its ``code``, a material
is its globally unique ``code``. That is what makes re-running the same import
a no-op.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Literal

from django.db import transaction

from apps.bom.models import Assembly, AssemblyComponent, Part
from apps.bom.services.assemblies import create_assembly
from apps.bom.services.components import create_component
from apps.bom.services.parts import create_part
from apps.catalog.models import Material

if TYPE_CHECKING:
    from apps.bom.import_schema import ProjectImportSchema
    from apps.bom.models import Project


@dataclass(frozen=True)
class Conflict:
    """An existing row that the payload disagrees with. Nothing was changed."""

    ref: str
    field: str
    stored: str
    incoming: str


@dataclass(frozen=True)
class ImportPlan:
    """What a payload would do to the project, without doing it."""

    new_materials: int = 0
    existing_materials: int = 0
    new_parts: int = 0
    existing_parts: int = 0
    new_assemblies: int = 0
    existing_assemblies: int = 0
    new_components: int = 0
    existing_components: int = 0
    conflicts: list[Conflict] = field(default_factory=list)


@dataclass(frozen=True)
class ImportResult:
    """What the payload actually wrote, for the stored import report."""

    created_materials: int = 0
    created_parts: int = 0
    created_assemblies: int = 0
    created_components: int = 0
    skipped_materials: int = 0
    skipped_parts: int = 0
    skipped_assemblies: int = 0
    skipped_components: int = 0
    conflicts: list[Conflict] = field(default_factory=list)
    parts: list[Part] = field(default_factory=list)
    assemblies: list[Assembly] = field(default_factory=list)
    total_weight_kg: Decimal = Decimal("0")


def _existing_parts(project: Project) -> dict[int, Part]:
    out: dict[int, Part] = {}
    for part in project.parts.filter(no__isnull=False):
        assert part.no is not None  # guaranteed by the filter above
        out[part.no] = part
    return out


def _existing_assemblies(project: Project) -> dict[str, Assembly]:
    return {a.code: a for a in project.assemblies.all()}


def _existing_edges(project: Project) -> dict[tuple[int, str, int], AssemblyComponent]:
    """Keyed by (parent assembly id, component kind, component id)."""
    edges: dict[tuple[int, str, int], AssemblyComponent] = {}
    for edge in AssemblyComponent.objects.filter(parent_assembly__project=project).select_related(
        "component_part", "component_assembly"
    ):
        if edge.component_part_id is not None:
            edges[(edge.parent_assembly_id, "DET", edge.component_part_id)] = edge
        elif edge.component_assembly_id is not None:
            edges[(edge.parent_assembly_id, "ASM", edge.component_assembly_id)] = edge
    return edges


def _part_conflicts(stored: Part, incoming: Any) -> list[Conflict]:
    ref = f"Деталь {stored.no}"
    out: list[Conflict] = []
    if incoming.length_mm is not None and stored.length_mm != incoming.length_mm:
        out.append(Conflict(ref, "length_mm", str(stored.length_mm), str(incoming.length_mm)))
    if incoming.unit_weight_kg is not None and stored.unit_weight_kg != incoming.unit_weight_kg:
        out.append(
            Conflict(
                ref,
                "unit_weight_kg",
                str(stored.unit_weight_kg),
                str(incoming.unit_weight_kg),
            )
        )
    if stored.material.code != incoming.material_code:
        out.append(Conflict(ref, "material", stored.material.code, incoming.material_code))
    return out


def _assembly_conflicts(stored: Assembly, incoming: Any) -> list[Conflict]:
    ref = f"Марка {stored.code}"
    out: list[Conflict] = []
    if stored.quantity_planned != incoming.quantity_planned:
        out.append(
            Conflict(
                ref,
                "quantity_planned",
                str(stored.quantity_planned),
                str(incoming.quantity_planned),
            )
        )
    if incoming.unit_weight_kg is not None and stored.unit_weight_kg != incoming.unit_weight_kg:
        out.append(
            Conflict(
                ref,
                "unit_weight_kg",
                str(stored.unit_weight_kg),
                str(incoming.unit_weight_kg),
            )
        )
    return out


def plan_import(*, project: Project, schema: ProjectImportSchema) -> ImportPlan:
    """Dry-run: report what the payload would add, skip and contradict."""
    stored_materials = set(
        Material.objects.filter(code__in=[m.code for m in schema.materials]).values_list(
            "code", flat=True
        )
    )
    parts_by_no = _existing_parts(project)
    asms_by_code = _existing_assemblies(project)
    edges = _existing_edges(project)

    conflicts: list[Conflict] = []
    new_parts = existing_parts = 0
    for part in schema.parts:
        stored = parts_by_no.get(part.no)
        if stored is None:
            new_parts += 1
        else:
            existing_parts += 1
            conflicts.extend(_part_conflicts(stored, part))

    new_asms = existing_asms = new_edges = existing_edges_count = 0
    for asm in schema.assemblies:
        stored_asm = asms_by_code.get(asm.code)
        if stored_asm is None:
            new_asms += 1
            new_edges += len(asm.components)
            continue
        existing_asms += 1
        conflicts.extend(_assembly_conflicts(stored_asm, asm))
        for comp in asm.components:
            key = _edge_key(stored_asm, comp, parts_by_no, asms_by_code)
            if key is None or key not in edges:
                new_edges += 1
            else:
                existing_edges_count += 1
                if edges[key].quantity != comp.qty:
                    conflicts.append(
                        Conflict(
                            f"Марка {asm.code}",
                            "quantity",
                            str(edges[key].quantity),
                            str(comp.qty),
                        )
                    )

    return ImportPlan(
        new_materials=len([m for m in schema.materials if m.code not in stored_materials]),
        existing_materials=len([m for m in schema.materials if m.code in stored_materials]),
        new_parts=new_parts,
        existing_parts=existing_parts,
        new_assemblies=new_asms,
        existing_assemblies=existing_asms,
        new_components=new_edges,
        existing_components=existing_edges_count,
        conflicts=conflicts,
    )


def _edge_key(
    parent: Assembly,
    comp: Any,
    parts_by_no: dict[int, Part],
    asms_by_code: dict[str, Assembly],
) -> tuple[int, str, int] | None:
    if comp.part_no is not None:
        target = parts_by_no.get(comp.part_no)
        return None if target is None else (parent.pk, "DET", target.pk)
    target_asm = asms_by_code.get(comp.assembly_code)
    return None if target_asm is None else (parent.pk, "ASM", target_asm.pk)


@transaction.atomic
def apply_import(*, project: Project, schema: ProjectImportSchema, user: Any) -> ImportResult:
    """Write everything the project does not have yet, in one transaction.

    Either the whole payload lands or none of it does: a half-written project
    would leave marks referencing parts that were never created.
    """
    created_materials = skipped_materials = 0
    materials: dict[str, Material] = {}
    for mat in schema.materials:
        obj = Material.objects.filter(code=mat.code).first()
        if obj is None:
            obj = Material.objects.create(
                code=mat.code,
                name=mat.name,
                profile=mat.profile,
                steel_grade=mat.steel_grade,
                notes=mat.notes,
            )
            created_materials += 1
        else:
            skipped_materials += 1
        materials[mat.code] = obj

    parts_by_no = _existing_parts(project)
    conflicts: list[Conflict] = []
    created_parts = skipped_parts = 0
    touched_parts: list[Part] = []

    for part in schema.parts:
        stored = parts_by_no.get(part.no)
        if stored is not None:
            skipped_parts += 1
            conflicts.extend(_part_conflicts(stored, part))
            continue
        created = create_part(
            project=project,
            material=materials[part.material_code],
            name=part.name,
            code=part.code or "",
            no=part.no,
            qty_total=part.qty_total,
            length_mm=part.length_mm,
            unit_weight_kg=part.unit_weight_kg,
            notes=part.notes,
            user=user,
        )
        parts_by_no[part.no] = created
        touched_parts.append(created)
        created_parts += 1

    asms_by_code = _existing_assemblies(project)
    created_assemblies = skipped_assemblies = 0
    touched_assemblies: list[Assembly] = []

    for asm in schema.assemblies:
        stored_asm = asms_by_code.get(asm.code)
        if stored_asm is not None:
            skipped_assemblies += 1
            conflicts.extend(_assembly_conflicts(stored_asm, asm))
            continue
        created_asm = create_assembly(
            project=project,
            name=asm.name,
            code=asm.code,
            quantity_planned=asm.quantity_planned,
            unit_weight_kg=asm.unit_weight_kg,
            notes=asm.notes,
            user=user,
        )
        asms_by_code[asm.code] = created_asm
        touched_assemblies.append(created_asm)
        created_assemblies += 1

    edges = _existing_edges(project)
    created_components = skipped_components = 0

    for asm in schema.assemblies:
        parent = asms_by_code[asm.code]
        for comp in asm.components:
            key = _edge_key(parent, comp, parts_by_no, asms_by_code)
            if key is not None and key in edges:
                skipped_components += 1
                if edges[key].quantity != comp.qty:
                    conflicts.append(
                        Conflict(
                            f"Марка {asm.code}",
                            "quantity",
                            str(edges[key].quantity),
                            str(comp.qty),
                        )
                    )
                continue
            kind: Literal["DET", "ASM"]
            if comp.part_no is not None:
                target_id = parts_by_no[comp.part_no].pk
                kind = "DET"
            else:
                # Schema guarantees exactly one of part_no / assembly_code.
                assert comp.assembly_code is not None
                target_id = asms_by_code[comp.assembly_code].pk
                kind = "ASM"
            edge = create_component(
                parent_assembly=parent,
                component_kind=kind,
                component_id=target_id,
                quantity=comp.qty,
                user=user,
            )
            edges[(parent.pk, kind, target_id)] = edge
            created_components += 1

    total_weight = sum(
        (
            asm.unit_weight_kg * asm.quantity_planned
            for asm in schema.assemblies
            if asm.unit_weight_kg is not None
        ),
        Decimal("0"),
    )

    return ImportResult(
        created_materials=created_materials,
        created_parts=created_parts,
        created_assemblies=created_assemblies,
        created_components=created_components,
        skipped_materials=skipped_materials,
        skipped_parts=skipped_parts,
        skipped_assemblies=skipped_assemblies,
        skipped_components=skipped_components,
        conflicts=conflicts,
        parts=touched_parts,
        assemblies=touched_assemblies,
        total_weight_kg=total_weight,
    )
