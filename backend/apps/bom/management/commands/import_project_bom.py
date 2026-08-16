"""Import a project's BOM (Materials + Parts + Assemblies + Components) from JSON.

Use this on prod to load a real client BOM from the canonical JSON schema
(``schema_version: "1.0"``; see docs/09_IMPORT_FORMAT.md). No demo lifecycle
(no users/employees/receipts/work orders) — only catalog + BOM rows.

Usage:
    manage.py import_project_bom <json_path_or_url> \\
        [--code OVERRIDE] [--name X] [--customer Y] \\
        [--pdf-dir /path] [--skip-pdfs] [--skip-dxfs] \\
        [--created-by admin@example.com]

The single positional arg accepts either a local file path or http(s) URL.
JSON must conform to ``apps.bom.import_schema.ProjectImportSchema`` —
top-level ``project.{code,name,customer_name}`` is canonical; CLI ``--code``
etc. override JSON values when given. The whole import runs in one
transaction; on duplicate code or any validation error nothing is persisted.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.request import Request, urlopen

from django.contrib.auth import get_user_model
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from pydantic import ValidationError as PydanticValidationError

from apps.bom.import_schema import (
    AssemblyImport,
    PartImport,
    ProjectImportSchema,
)
from apps.bom.models import (
    Assembly,
    DrawingSheet,
    NomenclatureGroup,
    Part,
    Project,
    ProjectDrawingFile,
)
from apps.bom.services.assemblies import create_assembly
from apps.bom.services.components import create_component
from apps.bom.services.drawings import ingest_pdf
from apps.bom.services.parts import create_part
from apps.catalog.models import Material

User = get_user_model()

URL_FETCH_TIMEOUT_S = 30


class Command(BaseCommand):
    help = "Import a project BOM from canonical JSON file or URL."

    def add_arguments(self, parser):
        parser.add_argument(
            "source",
            help="Path to JSON file OR http(s) URL (canonical schema_version 1.0).",
        )
        parser.add_argument(
            "--code",
            help="Override Project.code (default: JSON project.code).",
        )
        parser.add_argument(
            "--name",
            help="Override Project.name (default: JSON project.name).",
        )
        parser.add_argument(
            "--customer",
            help="Override Project.customer_name (default: JSON project.customer_name).",
        )
        parser.add_argument(
            "--pdf-dir",
            help="Local PDF source directory; if omitted, parts/assemblies "
            "are created without drawing references.",
        )
        parser.add_argument(
            "--skip-pdfs",
            action="store_true",
            help="Skip PDF ingestion even if --pdf-dir given.",
        )
        parser.add_argument(
            "--skip-dxfs",
            action="store_true",
            help="Skip DXF copy even if dxf_path is set in parts.",
        )
        parser.add_argument(
            "--created-by",
            help="Email of the User to record as drawing-file uploader. "
            "Defaults to first active superuser.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        raw = self._load_json(options["source"])
        try:
            data = ProjectImportSchema(**raw)
        except PydanticValidationError as exc:
            raise CommandError(f"JSON failed schema validation:\n{exc}") from exc

        code = options.get("code") or data.project.code
        if Project.objects.filter(code=code).exists():
            raise CommandError(f"Project '{code}' already exists.")

        actor = self._resolve_actor(options.get("created_by"))

        project = Project.objects.create(
            code=code,
            name=options.get("name") or data.project.name,
            customer_name=options.get("customer") or data.project.customer_name,
            notes=data.project.notes or f"BOM імпорт з {options['source']}",
        )
        self._log(f"— project '{project.name}' ({project.code}) —")

        self._log("— materials —")
        materials = self._create_materials(data.materials)

        skip_pdfs = options["skip_pdfs"] or not options.get("pdf_dir")
        detail_sheets: dict[int, DrawingSheet] = {}
        mark_sheets: dict[str, DrawingSheet] = {}
        if not skip_pdfs:
            pdf_dir = Path(options["pdf_dir"])
            if not pdf_dir.exists():
                raise CommandError(f"PDF dir not found: {pdf_dir}")
            self._log("— drawing files (PDFs) + sheets —")
            detail_sheets, mark_sheets = self._copy_pdfs(project, pdf_dir, actor, data)

        self._log("— parts —")
        parts = self._create_parts(
            project,
            data.parts,
            materials,
            detail_sheets,
            Path(options["pdf_dir"]) if options.get("pdf_dir") else None,
            actor,
            skip_dxfs=options["skip_dxfs"],
        )

        self._log("— assemblies —")
        assemblies = self._create_assemblies(
            project,
            data.assemblies,
            mark_sheets,
            actor,
        )

        self._log("— components —")
        component_count = self._create_bom(data.assemblies, parts, assemblies, actor)

        self._log("— nomenclature groups —")
        self._assign_groups(project, data, materials, parts, assemblies)

        self._log(
            f"\n✓ Imported project '{project.code}': "
            f"materials={len(materials)}, parts={len(parts)}, "
            f"assemblies={len(assemblies)}, components={component_count}, "
            f"drawings={ProjectDrawingFile.objects.filter(project=project).count()}"
        )

    # ─────────────────────────────────────────── source loading ────

    @staticmethod
    def _load_json(source: str) -> dict:
        if source.startswith(("http://", "https://")):
            req = Request(source, headers={"User-Agent": "mes-import-bom/1.0"})
            try:
                with urlopen(req, timeout=URL_FETCH_TIMEOUT_S) as resp:
                    raw = resp.read().decode("utf-8")
            except URLError as e:
                raise CommandError(f"Failed to fetch JSON from {source}: {e}") from e
            try:
                parsed: Any = json.loads(raw)
            except json.JSONDecodeError as e:
                raise CommandError(f"Invalid JSON at {source}: {e}") from e
        else:
            path = Path(source)
            if not path.exists():
                raise CommandError(f"JSON not found: {path}")
            try:
                parsed = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as e:
                raise CommandError(f"Invalid JSON at {path}: {e}") from e
        if not isinstance(parsed, dict):
            raise CommandError("JSON root must be an object.")
        return parsed

    @staticmethod
    def _resolve_actor(email: str | None):
        if email:
            try:
                return User.objects.get(email=email)
            except User.DoesNotExist as e:
                raise CommandError(f"User '{email}' not found.") from e
        actor = User.objects.filter(is_superuser=True, is_active=True).order_by("id").first()
        if actor is None:
            raise CommandError(
                "No active superuser to record as uploader. "
                "Pass --created-by or run manage.py createsuperuser first."
            )
        return actor

    # ────────────────────────────────────────────────── catalog ────

    def _create_materials(self, materials_data: list[Any]) -> dict[str, Material]:
        out: dict[str, Material] = {}
        for m in materials_data:
            material, _ = Material.objects.get_or_create(
                code=m.code,
                defaults={
                    "name": m.name,
                    "profile": m.profile,
                    "steel_grade": m.steel_grade,
                },
            )
            if not material.profile and m.profile:
                material.profile = m.profile
                material.steel_grade = m.steel_grade
                material.save(update_fields=["profile", "steel_grade"])
            out[m.code] = material
        return out

    # ─────────────────────────────────────────────────── PDFs ────

    def _copy_pdfs(
        self,
        project: Project,
        source: Path,
        actor: Any,
        data: ProjectImportSchema,
    ) -> tuple[dict[int, DrawingSheet], dict[str, DrawingSheet]]:
        detail_sheets: dict[int, DrawingSheet] = {}
        mark_sheets: dict[str, DrawingSheet] = {}

        for part in data.parts:
            pdf_rel = part.drawing.pdf_path
            if not pdf_rel:
                continue
            pdf_path = source / pdf_rel
            if not pdf_path.exists():
                continue
            file_obj = self._ingest_one(project, pdf_path, actor, sheet_no=str(part.no))
            if file_obj is not None:
                sheet = file_obj.sheets.first()
                if sheet is not None:
                    detail_sheets[part.no] = sheet

        for asm in data.assemblies:
            pdf_rel = asm.drawing.pdf_path
            if not pdf_rel:
                continue
            pdf_path = source / pdf_rel
            if not pdf_path.exists():
                continue
            file_obj = self._ingest_one(project, pdf_path, actor, sheet_no=asm.code)
            if file_obj is not None:
                sheet = file_obj.sheets.first()
                if sheet is not None:
                    mark_sheets[asm.code] = sheet

        return detail_sheets, mark_sheets

    def _ingest_one(
        self,
        project: Project,
        pdf_path: Path,
        actor: Any,
        *,
        sheet_no: str,
    ) -> ProjectDrawingFile | None:
        def resolver(page: int) -> str:
            return sheet_no if page == 1 else f"{sheet_no}-p{page}"

        try:
            with transaction.atomic():
                instance = ProjectDrawingFile(
                    project=project,
                    name=pdf_path.name,
                    uploaded_by=actor,
                )
                with pdf_path.open("rb") as fh:
                    instance.pdf.save(pdf_path.name, File(fh), save=False)
                instance.save()
                ingest_pdf(instance, sheet_no_resolver=resolver)
                return instance
        except Exception as exc:
            self._log(f"  ! failed to ingest {pdf_path.name}: {exc}")
            return None

    # ────────────────────────────────────────────────── parts ────

    def _create_parts(
        self,
        project: Project,
        parts_data: list[PartImport],
        materials: dict[str, Material],
        sheets: dict[int, DrawingSheet],
        source: Path | None,
        actor: Any,
        *,
        skip_dxfs: bool,
    ) -> dict[int, Part]:
        out: dict[int, Part] = {}
        for p in parts_data:
            mat = materials[p.material_code]
            sheet = sheets.get(p.no)
            part = create_part(
                project=project,
                material=mat,
                name=p.name,
                code=p.code or "",
                no=p.no,
                qty_total=p.qty_total,
                length_mm=p.length_mm,
                unit_weight_kg=p.unit_weight_kg,
                drawing_sheet_id=sheet.pk if sheet else None,
                user=actor,
            )
            if not skip_dxfs and p.dxf_path and source is not None:
                dxf_path = source / p.dxf_path
                if dxf_path.exists():
                    with dxf_path.open("rb") as fh:
                        part.dxf_file.save(dxf_path.name, File(fh), save=True)
            out[p.no] = part
        return out

    # ─────────────────────────────────────────────── assemblies ────

    def _create_assemblies(
        self,
        project: Project,
        assemblies_data: list[AssemblyImport],
        sheets: dict[str, DrawingSheet],
        actor: Any,
    ) -> dict[str, Assembly]:
        out: dict[str, Assembly] = {}
        for a in assemblies_data:
            sheet = sheets.get(a.code)
            asm = create_assembly(
                project=project,
                name=a.name or a.code,
                code=a.code,
                quantity_planned=a.quantity_planned,
                unit_weight_kg=a.unit_weight_kg,
                drawing_sheet_id=sheet.pk if sheet else None,
                notes=a.notes,
                user=actor,
            )
            out[a.code] = asm
        return out

    # ─────────────────────────────────────────────────────── BOM ────

    def _create_bom(
        self,
        assemblies_data: list[AssemblyImport],
        parts: dict[int, Part],
        assemblies: dict[str, Assembly],
        actor: Any,
    ) -> int:
        count = 0
        skipped = 0
        for a in assemblies_data:
            parent = assemblies.get(a.code)
            if parent is None:
                continue
            for comp in a.components:
                if comp.part_no is not None:
                    part = parts.get(comp.part_no)
                    if part is None:
                        skipped += 1
                        continue
                    create_component(
                        parent_assembly=parent,
                        component_kind="DET",
                        component_id=part.pk,
                        quantity=comp.qty,
                        user=actor,
                    )
                else:
                    assert comp.assembly_code is not None
                    sub = assemblies.get(comp.assembly_code)
                    if sub is None:
                        skipped += 1
                        continue
                    create_component(
                        parent_assembly=parent,
                        component_kind="ASM",
                        component_id=sub.pk,
                        quantity=comp.qty,
                        user=actor,
                    )
                count += 1
        if skipped:
            self._log(f"  ! Skipped {skipped} BOM rows (unknown target)")
        return count

    # ───────────────────────────────────── nomenclature groups ────

    def _assign_groups(
        self,
        project: Project,
        data: ProjectImportSchema,
        materials: dict[str, Material],
        parts: dict[int, Part],
        assemblies: dict[str, Assembly],
    ) -> None:
        """Resolve nomenclature_group_path → NomenclatureGroup tree (idempotent).

        Materials → global groups (project IS NULL). Parts/Assemblies → project-scoped.
        Empty/None paths skip group assignment.
        """
        global_cache: dict[tuple[str, ...], NomenclatureGroup] = {}
        project_cache: dict[tuple[str, ...], NomenclatureGroup] = {}

        for m in data.materials:
            if m.nomenclature_group_path:
                grp = self._resolve_group(
                    None,
                    tuple(m.nomenclature_group_path),
                    global_cache,
                )
                materials[m.code].group = grp
        Material.objects.bulk_update(
            [mat for mat in materials.values() if mat.group_id],
            fields=["group"],
        )

        for p in data.parts:
            if p.nomenclature_group_path:
                grp = self._resolve_group(
                    project,
                    tuple(p.nomenclature_group_path),
                    project_cache,
                )
                parts[p.no].group = grp
        Part.objects.bulk_update(
            [pt for pt in parts.values() if pt.group_id],
            fields=["group"],
        )

        for a in data.assemblies:
            if a.nomenclature_group_path:
                grp = self._resolve_group(
                    project,
                    tuple(a.nomenclature_group_path),
                    project_cache,
                )
                assemblies[a.code].group = grp
        Assembly.objects.bulk_update(
            [asm for asm in assemblies.values() if asm.group_id],
            fields=["group"],
        )

    def _resolve_group(
        self,
        project: Project | None,
        path: tuple[str, ...],
        cache: dict[tuple[str, ...], NomenclatureGroup],
    ) -> NomenclatureGroup:
        """get_or_create the group identified by the path, cached.

        Walks the path top-down, creating each missing level under its parent.
        """
        if path in cache:
            return cache[path]
        parent = None
        for depth in range(1, len(path) + 1):
            sub_path = path[:depth]
            if sub_path in cache:
                parent = cache[sub_path]
                continue
            name = sub_path[-1]
            grp, _ = NomenclatureGroup.objects.get_or_create(
                project=project,
                parent=parent,
                name=name,
                defaults={"code": name[:64]},
            )
            cache[sub_path] = grp
            parent = grp
        return parent  # type: ignore[return-value]

    def _log(self, msg: str) -> None:
        self.stdout.write(msg)
