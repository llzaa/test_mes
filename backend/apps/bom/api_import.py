"""Endpoints for importing a project BOM from a JSON payload.

Two calls, deliberately separate. ``preview`` parses and reconciles without
touching the database, so the operator sees what would happen and what does
not add up. ``commit`` does it again and writes — re-validating rather than
trusting a client-held plan, because the project may have changed between the
two calls.

A payload can create a project or extend one. Extending is how a package too
large for a single upload gets in: each chunk is its own payload, and the ones
after the first reference parts the earlier chunks already wrote.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.utils import IntegrityError
from django.shortcuts import get_object_or_404
from ninja import File, Router, Schema

# Runtime import on purpose: Ninja resolves endpoint annotations at import time
# to build the multipart parser, so this name must exist outside TYPE_CHECKING.
from ninja.files import UploadedFile  # noqa: TC002
from pydantic import ValidationError as PydanticValidationError

from apps.bom.api import router as bom_router
from apps.bom.import_schema import ProjectImportSchema
from apps.bom.models import BomImportRun, DrawingSheet, Project, ProjectDrawingFile
from apps.bom.services.drawing_linking import link_drawings
from apps.bom.services.drawings import ingest_pdf
from apps.bom.services.import_apply import ImportPlan, apply_import, plan_import
from apps.bom.services.import_validation import (
    CrossCheckReport,
    cross_check,
    cross_check_project,
)
from apps.bom.services.projects import create_project
from apps.catalog.models import Material
from apps.core.permissions import require_admin

router = Router(tags=["bom-import"])


class ImportRequest(Schema):
    payload: dict[str, Any]
    project_id: int | None = None


class IssueOut(Schema):
    kind: str
    severity: str
    ref: str
    message: str
    expected: str | None = None
    actual: str | None = None
    details: list[str] = []
    # What the extractor said about this same row, if anything.
    note: str | None = None


class EntityOut(Schema):
    """One row the payload would create, as the operator would recognise it."""

    key: str
    name: str
    detail: str


class ConflictOut(Schema):
    ref: str
    field: str
    stored: str
    incoming: str


class PreviewOut(Schema):
    project_code: str
    project_name: str
    project_id: int | None
    creates_project: bool
    parts_in_payload: int
    assemblies_in_payload: int
    total_pieces: int
    total_weight_kg: str
    new_materials: int
    new_parts: int
    new_assemblies: int
    new_components: int
    existing_materials: int
    existing_parts: int
    existing_assemblies: int
    existing_components: int
    issues: list[IssueOut]
    conflicts: list[ConflictOut]
    has_errors: bool
    new_material_rows: list[EntityOut]
    new_part_rows: list[EntityOut]
    new_assembly_rows: list[EntityOut]
    extraction_notes: list[str]


class CommitOut(Schema):
    project_id: int
    project_code: str
    created_project: bool
    created_materials: int
    created_parts: int
    created_assemblies: int
    created_components: int
    skipped_materials: int
    skipped_parts: int
    skipped_assemblies: int
    skipped_components: int
    conflicts: list[ConflictOut]
    project_issues: list[IssueOut]
    project_has_errors: bool


def _context_for(project: Project | None) -> dict[str, Any]:
    """What the project already knows, so a later chunk may reference it."""
    if project is None:
        return {}
    return {
        "existing_part_nos": set(
            project.parts.filter(no__isnull=False).values_list("no", flat=True)
        ),
        "existing_assembly_codes": set(project.assemblies.values_list("code", flat=True)),
        "existing_material_codes": set(Material.objects.values_list("code", flat=True)),
    }


def _parse(payload: dict[str, Any], project: Project | None) -> ProjectImportSchema:
    return ProjectImportSchema.model_validate(payload, context=_context_for(project))


# A duplicate that the model catches in full_clean() before the database does
# is still a duplicate: the repo maps unique-constraint collisions to 409.
_CONFLICT_MARKERS = ("вже існує", "уже існує", "already exists")


def _django_envelope(exc: DjangoValidationError) -> tuple[int, dict]:
    if hasattr(exc, "message_dict"):
        errors = dict(exc.message_dict)
    elif hasattr(exc, "messages"):
        errors = {"non_field_errors": list(exc.messages)}
    else:
        errors = {"non_field_errors": [str(exc)]}
    flat = " ".join(str(v) for values in errors.values() for v in values).lower()
    status = 409 if any(marker in flat for marker in _CONFLICT_MARKERS) else 400
    return status, {"errors": errors}


def _pydantic_envelope(exc: PydanticValidationError) -> tuple[int, dict]:
    """Turn Pydantic's error list into the project-wide error envelope."""
    errors: dict[str, list[str]] = {}
    for err in exc.errors():
        location = ".".join(str(p) for p in err["loc"]) or "non_field_errors"
        errors.setdefault(location, []).append(err["msg"])
    return 400, {"errors": errors}


def _extractor_notes(payload: dict[str, Any]) -> tuple[dict[str, str], list[str]]:
    """Split the extractor's own warnings into per-row notes and general ones.

    The model that read the drawings usually knows *why* a number disagrees —
    which table it came from, which sheet was missing, what it had to invent.
    Dropping that on the floor and showing the operator a bare "6 vs 24" throws
    away the most useful half of the report.
    """
    per_row: dict[str, str] = {}
    general: list[str] = []
    report = payload.get("extraction_report") or {}
    for entry in report.get("warnings") or []:
        if not isinstance(entry, dict):
            continue
        note = str(entry.get("note") or "").strip()
        if not note:
            continue
        part_no = entry.get("part_no")
        asm_code = entry.get("assembly_code")
        targets: list[str] = []
        if isinstance(part_no, list):
            targets = [f"Деталь {n}" for n in part_no]
        elif part_no is not None:
            targets = [f"Деталь {part_no}"]
        elif asm_code is not None:
            targets = [f"Марка {asm_code}"]
        if targets:
            for target in targets:
                per_row[target] = note if target not in per_row else f"{per_row[target]} {note}"
        else:
            general.append(note)
    return per_row, general


def _issues_out(report: CrossCheckReport, notes: dict[str, str] | None = None) -> list[dict]:
    notes = notes or {}
    return [
        {
            "kind": i.kind,
            "severity": i.severity,
            "ref": i.ref,
            "message": i.message,
            "expected": i.expected,
            "actual": i.actual,
            "details": i.details,
            "note": notes.get(i.ref),
        }
        for i in report.issues
    ]


def _resolve_project(project_id: int | None) -> Project | None:
    return None if project_id is None else get_object_or_404(Project, pk=project_id)


@router.post("/bom-imports/preview", response={200: PreviewOut, 400: dict, 404: dict})
def preview_import(request, body: ImportRequest):
    """Parse, reconcile and diff — without writing anything."""
    require_admin(request.user)
    project = _resolve_project(body.project_id)
    try:
        schema = _parse(body.payload, project)
    except PydanticValidationError as exc:
        return _pydantic_envelope(exc)

    report = cross_check(schema)

    if project is not None:
        plan = plan_import(project=project, schema=schema)
    else:
        # Nothing exists yet except globally shared materials, which other
        # projects may already have brought in.
        known = set(
            Material.objects.filter(code__in=[m.code for m in schema.materials]).values_list(
                "code", flat=True
            )
        )
        plan = ImportPlan(
            new_materials=len([m for m in schema.materials if m.code not in known]),
            existing_materials=len(known),
            new_parts=len(schema.parts),
            new_assemblies=len(schema.assemblies),
            new_components=sum(len(a.components) for a in schema.assemblies),
        )

    per_row_notes, general_notes = _extractor_notes(body.payload)

    existing_parts = (
        set(project.parts.filter(no__isnull=False).values_list("no", flat=True))
        if project is not None
        else set()
    )
    existing_assemblies = (
        set(project.assemblies.values_list("code", flat=True)) if project is not None else set()
    )
    known_material_codes = set(
        Material.objects.filter(code__in=[m.code for m in schema.materials]).values_list(
            "code", flat=True
        )
    )

    material_rows = [
        {
            "key": m.code,
            "name": m.name,
            "detail": " · ".join(filter(None, [m.profile, m.steel_grade])),
        }
        for m in schema.materials
        if m.code not in known_material_codes
    ]
    part_rows = [
        {
            "key": f"поз. {p.no}",
            "name": p.name,
            "detail": " · ".join(
                filter(
                    None,
                    [
                        p.material_code,
                        f"{p.length_mm} мм" if p.length_mm else "",
                        f"{p.unit_weight_kg} кг" if p.unit_weight_kg is not None else "",
                        f"потрібно {p.qty_total} шт" if p.qty_total else "",
                    ],
                )
            ),
        }
        for p in schema.parts
        if p.no not in existing_parts
    ]
    assembly_rows = [
        {
            "key": a.code,
            "name": a.name,
            "detail": " · ".join(
                filter(
                    None,
                    [
                        f"тираж {a.quantity_planned}",
                        f"{a.unit_weight_kg} кг" if a.unit_weight_kg is not None else "",
                        f"{len(a.components)} компонентів",
                    ],
                )
            ),
        }
        for a in schema.assemblies
        if a.code not in existing_assemblies
    ]

    return 200, {
        "project_code": schema.project.code,
        "project_name": schema.project.name,
        "project_id": project.pk if project else None,
        "creates_project": project is None,
        "parts_in_payload": len(schema.parts),
        "assemblies_in_payload": len(schema.assemblies),
        "total_pieces": report.total_pieces,
        "total_weight_kg": str(report.total_weight_kg),
        "new_materials": plan.new_materials,
        "new_parts": plan.new_parts,
        "new_assemblies": plan.new_assemblies,
        "new_components": plan.new_components,
        "existing_materials": plan.existing_materials,
        "existing_parts": plan.existing_parts,
        "existing_assemblies": plan.existing_assemblies,
        "existing_components": plan.existing_components,
        "issues": _issues_out(report, per_row_notes),
        "conflicts": [
            {"ref": c.ref, "field": c.field, "stored": c.stored, "incoming": c.incoming}
            for c in plan.conflicts
        ],
        "has_errors": report.has_errors,
        "new_material_rows": material_rows,
        "new_part_rows": part_rows,
        "new_assembly_rows": assembly_rows,
        "extraction_notes": general_notes,
    }


@router.post("/bom-imports/commit", response={201: CommitOut, 400: dict, 404: dict, 409: dict})
def commit_import(request, body: ImportRequest):
    """Create or extend the project, then report what the whole project now says."""
    require_admin(request.user)
    project = _resolve_project(body.project_id)
    try:
        schema = _parse(body.payload, project)
    except PydanticValidationError as exc:
        return _pydantic_envelope(exc)

    created_project = False
    if project is None:
        try:
            project = create_project(
                code=schema.project.code,
                name=schema.project.name,
                customer_name=schema.project.customer_name,
                notes=schema.project.notes,
                user=request.user,
            )
        except DjangoValidationError as exc:
            return _django_envelope(exc)
        except IntegrityError:
            return 409, {"errors": {"code": ["Проєкт із таким кодом уже існує"]}}
        created_project = True

    try:
        result = apply_import(project=project, schema=schema, user=request.user)
    except DjangoValidationError as exc:
        return _django_envelope(exc)
    except IntegrityError as exc:
        return 409, {"errors": {"non_field_errors": [str(exc)]}}

    # The verdict that counts: chunks are incomplete on their own, so hold the
    # assembled project — not this payload — to the drawing's arithmetic.
    final = cross_check_project(project)
    per_row_notes, _general = _extractor_notes(body.payload)

    run_report = {
        "created": {
            "materials": result.created_materials,
            "parts": result.created_parts,
            "assemblies": result.created_assemblies,
            "components": result.created_components,
        },
        "skipped": {
            "materials": result.skipped_materials,
            "parts": result.skipped_parts,
            "assemblies": result.skipped_assemblies,
            "components": result.skipped_components,
        },
        "conflicts": [
            {"ref": c.ref, "field": c.field, "stored": c.stored, "incoming": c.incoming}
            for c in result.conflicts
        ],
        "project_issues": _issues_out(final, per_row_notes),
    }
    # Keep the payload: it is the audit trail, it lets a chunked package be
    # reconstructed, and it carries the source file/page that drawings
    # uploaded later use to find their part.
    BomImportRun.objects.create(
        project=project,
        created_by=request.user if request.user.is_authenticated else None,
        payload=body.payload,
        report=run_report,
    )

    return 201, {
        "project_id": project.pk,
        "project_code": project.code,
        "created_project": created_project,
        "created_materials": result.created_materials,
        "created_parts": result.created_parts,
        "created_assemblies": result.created_assemblies,
        "created_components": result.created_components,
        "skipped_materials": result.skipped_materials,
        "skipped_parts": result.skipped_parts,
        "skipped_assemblies": result.skipped_assemblies,
        "skipped_components": result.skipped_components,
        "conflicts": [
            {"ref": c.ref, "field": c.field, "stored": c.stored, "incoming": c.incoming}
            for c in result.conflicts
        ],
        "project_issues": _issues_out(final, per_row_notes),
        "project_has_errors": final.has_errors,
    }


class DrawingUploadOut(Schema):
    uploaded_files: int
    created_sheets: int
    skipped_duplicates: list[str]
    failed: list[str]


class LinkDrawingsOut(Schema):
    linked_parts: int
    linked_assemblies: int
    already_linked: int
    unmatched: list[str]


# Registered on the bom router, not this one: it already owns
# GET /projects/{id}/drawing-files/, and Django resolves a path to a single
# view — a POST declared on a second router at the same path would never be
# reached, only 405.
@bom_router.post(
    "/projects/{project_id}/drawing-files/",
    response={201: DrawingUploadOut, 400: dict, 404: dict},
)
def upload_drawing_files(request, project_id: int, files: list[UploadedFile] = File(...)):
    """Attach PDF drawings to a project, one DrawingSheet per page.

    Rendering a preview for every page is slow enough to feel like a hang on a
    large file, so the client is expected to send files one or a few at a time
    and show its own progress rather than posting the whole package at once.

    A file already attached under the same name is skipped: re-uploading a
    package after adding one drawing to it should not duplicate the rest.
    """
    require_admin(request.user)
    project = get_object_or_404(Project, pk=project_id)

    existing = set(
        ProjectDrawingFile.objects.filter(project=project).values_list("name", flat=True)
    )
    uploaded = created_sheets = 0
    skipped: list[str] = []
    failed: list[str] = []

    for upload in files:
        name = upload.name or "drawing.pdf"
        if not name.lower().endswith(".pdf"):
            failed.append(f"{name}: не PDF")
            continue
        if name in existing:
            skipped.append(name)
            continue
        try:
            with transaction.atomic():
                drawing_file = ProjectDrawingFile(
                    project=project, name=name, uploaded_by=request.user
                )
                drawing_file.pdf.save(name, upload, save=False)
                drawing_file.save()
                ingest_pdf(drawing_file, sheet_no_resolver=lambda page: str(page))
                created_sheets += DrawingSheet.objects.filter(file=drawing_file).count()
            existing.add(name)
            uploaded += 1
        except Exception as exc:
            failed.append(f"{name}: {exc}")

    return 201, {
        "uploaded_files": uploaded,
        "created_sheets": created_sheets,
        "skipped_duplicates": skipped,
        "failed": failed,
    }


@bom_router.post(
    "/projects/{project_id}/link-drawings/",
    response={200: LinkDrawingsOut, 404: dict},
)
def link_project_drawings(request, project_id: int):
    """Point parts and marks at the drawing pages their import named."""
    require_admin(request.user)
    project = get_object_or_404(Project, pk=project_id)
    result = link_drawings(project=project)
    return 200, {
        "linked_parts": result.linked_parts,
        "linked_assemblies": result.linked_assemblies,
        "already_linked": result.already_linked,
        "unmatched": result.unmatched,
    }
