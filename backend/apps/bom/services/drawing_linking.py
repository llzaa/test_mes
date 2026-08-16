"""Attach uploaded drawing pages to the parts and marks they belong to.

The extraction already recorded, for every row it read, which file and which
page it came from. Once those files are uploaded, that record is a complete
mapping — no filename guessing, no matching by eye. This walks the project's
stored import payloads and resolves each ``source`` into the DrawingSheet the
upload created.

Matching a file name is deliberately forgiving. The name the extractor wrote
down came from whatever the operator called the file, and the same package
gets renamed on its way through a mail client, an archive and a browser
upload: "збірки.pdf", "збірки (2).pdf", "zbirky.pdf". Case, extension and
punctuation are ignored; what remains has to be unambiguous, and an ambiguous
match is reported rather than guessed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from django.db import transaction

from apps.bom.models import Assembly, DrawingSheet, Part, ProjectDrawingFile

if TYPE_CHECKING:
    from apps.bom.models import Project


@dataclass(frozen=True)
class LinkResult:
    linked_parts: int = 0
    linked_assemblies: int = 0
    already_linked: int = 0
    unmatched: list[str] = field(default_factory=list)


def _normalise(name: str) -> str:
    """Strip everything that survives a rename but carries no meaning."""
    stem = re.sub(r"\.pdf$", "", name.strip(), flags=re.IGNORECASE)
    stem = re.sub(r"\s*\(\d+\)\s*$", "", stem)  # "збірки (2)" -> "збірки"
    stem = re.sub(r"[\s_\-.]+", "", stem)
    return stem.casefold()


def _sheet_index(project: Project) -> dict[tuple[str, int], DrawingSheet]:
    """Every uploaded page of the project, keyed by (normalised file, page)."""
    index: dict[tuple[str, int], DrawingSheet] = {}
    ambiguous: set[str] = set()
    seen_names: dict[str, int] = {}

    for file in ProjectDrawingFile.objects.filter(project=project):
        key = _normalise(file.name)
        if key in seen_names and seen_names[key] != file.pk:
            ambiguous.add(key)
        seen_names[key] = file.pk

    for sheet in DrawingSheet.objects.filter(file__project=project).select_related("file"):
        key = _normalise(sheet.file.name)
        if key in ambiguous:
            continue
        index[(key, sheet.pdf_page_number)] = sheet
    return index


def _sources_from_payloads(
    project: Project,
) -> tuple[dict[int, tuple[str, int]], dict[str, tuple[str, int]]]:
    """Read every import payload of the project into source maps.

    Later runs win: re-importing a corrected payload should move a part to the
    page the correction names.
    """
    part_src: dict[int, tuple[str, int]] = {}
    asm_src: dict[str, tuple[str, int]] = {}

    for run in project.bom_import_runs.order_by("created_at"):
        payload = run.payload or {}
        for row in payload.get("parts", []) or []:
            src = row.get("source") or {}
            if src.get("file") and src.get("page") and row.get("no"):
                part_src[int(row["no"])] = (str(src["file"]), int(src["page"]))
        for row in payload.get("assemblies", []) or []:
            src = row.get("source") or {}
            if src.get("file") and src.get("page") and row.get("code"):
                asm_src[str(row["code"])] = (str(src["file"]), int(src["page"]))
    return part_src, asm_src


@transaction.atomic
def link_drawings(*, project: Project) -> LinkResult:
    """Point every part and mark at its drawing page, where the pair is known.

    Only fills gaps: an entity that already has a sheet keeps it, so running
    this again after uploading one more file is safe.
    """
    index = _sheet_index(project)
    part_src, asm_src = _sources_from_payloads(project)
    unmatched: list[str] = []
    linked_parts = linked_assemblies = already = 0

    for part in Part.objects.filter(project=project, no__isnull=False):
        if part.drawing_sheet_id is not None:
            already += 1
            continue
        source = part_src.get(part.no) if part.no is not None else None
        if source is None:
            continue
        sheet = index.get((_normalise(source[0]), source[1]))
        if sheet is None:
            unmatched.append(f"Деталь {part.no} → {source[0]}, с. {source[1]}")
            continue
        part.drawing_sheet = sheet
        part.save(update_fields=["drawing_sheet", "updated_at"])
        linked_parts += 1

    for assembly in Assembly.objects.filter(project=project):
        if assembly.drawing_sheet_id is not None:
            already += 1
            continue
        source = asm_src.get(assembly.code)
        if source is None:
            continue
        sheet = index.get((_normalise(source[0]), source[1]))
        if sheet is None:
            unmatched.append(f"Марка {assembly.code} → {source[0]}, с. {source[1]}")
            continue
        assembly.drawing_sheet = sheet
        assembly.save(update_fields=["drawing_sheet", "updated_at"])
        linked_assemblies += 1

    return LinkResult(
        linked_parts=linked_parts,
        linked_assemblies=linked_assemblies,
        already_linked=already,
        unmatched=unmatched,
    )
