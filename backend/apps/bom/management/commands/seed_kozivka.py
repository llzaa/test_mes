"""Seed the real-world Козівка project from project_example/kozivka.json.

Imports a real metal-construction project (305 parts, 193 assemblies, 23
materials, full BOM) into a development DB. Source assets (PDFs/DXFs) live
under ``project_example/Козівка_20.05.2026/``.

Run:
    docker compose run --rm backend uv run python manage.py seed_kozivka

Flags:
    --wipe             Delete existing KOZV project before re-creating
    --skip-if-exists   Do nothing if KOZV is already there (unattended boots)
    --skip-pdfs        Don't copy PDF artefacts into MEDIA_ROOT (fast mode)
    --skip-dxfs        Don't copy DXF cut-files into MEDIA_ROOT (fast mode)
    --json-path        Override default kozivka.json
    --source-dir       Override default Козівка_20.05.2026 root

Idempotency: ``--wipe`` deletes existing KOZV project (cascading through
AssemblyComponent → Part → Assembly → ProjectDrawingFile → Project). Global
Materials are deduplicated via get_or_create — never wiped, since they may
be referenced from other projects.

``--wipe`` is for a human who means it. Anything running unattended — the
production entrypoint above all — must use ``--skip-if-exists``: a container
restart is not a decision to throw the project away.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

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
    AssemblyComponent,
    DrawingSheet,
    NomenclatureGroup,
    Part,
    Project,
    ProjectDrawingFile,
    UnitOfMeasure,
)
from apps.bom.services.assemblies import create_assembly
from apps.bom.services.components import create_component
from apps.bom.services.drawings import ingest_pdf
from apps.bom.services.parts import create_part
from apps.catalog.models import Material

User = get_user_model()

ROOT = Path(__file__).resolve().parents[5]
DEFAULT_JSON = ROOT / "project_example" / "kozivka.json"
DEFAULT_SOURCE = ROOT / "project_example" / "Козівка_20.05.2026"

PROJECT_CODE = "KOZV"

# Display labels for assembly mark prefixes (Kozivka-specific). The
# engineering code itself (Б, БО, ВЗФ, …) is unchanged and lives in
# ``nomenclature_group_path`` of the JSON; this mapping only enriches
# the human-readable group name shown in admin/UI trees.
MARK_DISPLAY_NAMES = {
    "Б": "Балки",
    "БО": "Балки огородження",
    "ВЗФ": "Вертикальні зв'язі ферм",
    "ЗВ": "Вертикальні зв'язі",
    "ЗВ-ВП": "Зв'язі вертикальної площини",
    "ЗВ-НП": "Зв'язі нахиленої площини",
    "К": "Колони",
    "Кф": "Колони ферм",
    "Ф": "Ферми",
}


class Command(BaseCommand):
    help = "Seed Козівка project (real data: 23 materials, 305 parts, 193 assemblies, full BOM)."

    def add_arguments(self, parser):
        parser.add_argument("--json-path", default=str(DEFAULT_JSON))
        parser.add_argument("--source-dir", default=str(DEFAULT_SOURCE))
        parser.add_argument("--wipe", action="store_true")
        parser.add_argument(
            "--skip-if-exists",
            action="store_true",
            help=(
                "Do nothing when the project is already there, instead of failing. "
                "For unattended boots: seeding must never be a reason to destroy "
                "or to crash a container."
            ),
        )
        parser.add_argument("--skip-pdfs", action="store_true")
        parser.add_argument("--skip-dxfs", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        import json as _json

        json_path = Path(options["json_path"])
        source_dir = Path(options["source_dir"])
        skip_pdfs = options["skip_pdfs"]
        skip_dxfs = options["skip_dxfs"]

        if not json_path.exists():
            raise CommandError(
                f"kozivka.json not found at {json_path}. "
                f"Run `python scripts/parse_kozivka.py` first."
            )
        raw = _json.loads(json_path.read_text(encoding="utf-8"))
        try:
            data = ProjectImportSchema(**raw)
        except PydanticValidationError as exc:
            raise CommandError(f"kozivka.json failed schema validation:\n{exc}") from exc

        self._report_bom_consistency(raw)

        if options["skip_if_exists"] and options["wipe"]:
            raise CommandError(
                "--skip-if-exists and --wipe contradict each other: one preserves "
                "the project, the other destroys it. Pick one."
            )

        existing = Project.objects.filter(code=PROJECT_CODE).first()
        if existing is not None:
            if options["skip_if_exists"]:
                self._log(f"Project {PROJECT_CODE!r} already exists — leaving it untouched.")
                return
            if not options["wipe"]:
                raise CommandError(
                    f"Project {PROJECT_CODE!r} already exists. "
                    f"Run with --wipe to delete and re-seed."
                )
            self._wipe_existing(existing)

        # 0. Reference catalogs (operations, units, positions, global NG root).
        from django.core.management import call_command

        call_command("bootstrap_system", verbosity=0)
        self._uom_piece = UnitOfMeasure.objects.get(short_name="шт")

        # 1. Admin user (needed for service create_part etc.)
        admin = self._ensure_admin_user()
        workers = self._ensure_worker_employees()
        self._assign_positions(admin, workers)

        # 1b. Default demo warehouse — створюємо W-TEST як стартовий склад
        # для dev-середовища. Після T6-T8 документи (SR/MIN/GR) мають FK на
        # `destination_warehouse` / `source_warehouse`, і dev-flow за замовч.
        # використовує саме W-TEST. Не fallback — стандартний seed warehouse.
        self._ensure_test_warehouse(admin)

        # 2. Project
        project = self._create_project(data.project)

        # 3. Materials
        materials = self._create_materials(data.materials)
        self._log(f"  ✓ Materials: {len(materials)}")

        # 4. PDFs (spec + 291 details + 154 marks)
        if skip_pdfs:
            self._log("  → SKIP: PDFs (--skip-pdfs)")
            detail_sheets: dict[int, DrawingSheet] = {}
            mark_sheets: dict[str, DrawingSheet] = {}
        else:
            detail_sheets, mark_sheets = self._copy_pdfs(
                project,
                source_dir,
                admin,
                data,
            )

        # 5. Parts (with optional dxf_file copy)
        parts = self._create_parts(
            project,
            data.parts,
            materials,
            detail_sheets,
            source_dir,
            admin,
            skip_dxfs=skip_dxfs,
        )
        self._log(f"  ✓ Parts: {len(parts)}")

        # 6. Assemblies
        assemblies = self._create_assemblies(
            project,
            data.assemblies,
            mark_sheets,
            admin,
        )
        self._log(f"  ✓ Assemblies: {len(assemblies)}")

        # 7. BOM (AssemblyComponent rows)
        component_count = self._create_bom(
            data.assemblies,
            parts,
            assemblies,
            admin,
        )
        self._log(f"  ✓ BOM links: {component_count}")

        # 8. Group assignment (assemblies only — no global Метал, no Вузли wrapper)
        self._assign_groups(project, assemblies, data)

        # 9. Final stats — без operational shell. Документи (SR/WO/MIN/PR/GR)
        #    оператор створює вручну на чистому проекті.
        del workers  # unused after operational shell removal
        self._log(
            f"\n✓ Seed complete.\n"
            f"  Project: {project.code} — {project.name}\n"
            f"  Materials: {len(materials)}, Parts: {len(parts)}, "
            f"Assemblies: {len(assemblies)}, BOM rows: {component_count}\n"
            f"  Drawing files: "
            f"{ProjectDrawingFile.objects.filter(project=project).count()}"
        )

    # ───────────────────────────────────────── BOM consistency check ────

    def _report_bom_consistency(self, raw: dict) -> None:
        """Compare Σ(asm.quantity_planned × component.qty) against parts[].qty_total.

        Engineering source-of-truth weights (from detail PDFs) define
        ``parts[].qty_total``. The BOM extracted from mark specifications
        sometimes under-reports because (a) certain detail positions don't
        appear in any mark-spec table at all, or (b) the spec extractor
        couldn't read 100% of cells reliably. We log the gap — we do NOT
        abort, because both numbers come from the same engineering
        documentation set and an exact match is not guaranteed.

        Aborts only on absurd surplus (BOM > 2× qty_total) — that signals
        a parser regression (the v1 noise problem).
        """
        from collections import defaultdict

        parts_by_no = {p["no"]: p for p in raw["parts"]}
        bom_qty: dict[int, int] = defaultdict(int)
        for a in raw["assemblies"]:
            qp = a["quantity_planned"]
            for c in a["components"]:
                pno = c.get("part_no")
                if pno is None:
                    continue
                bom_qty[pno] += qp * c["qty"]

        matches = mismatches = surplus_blowouts = 0
        total_qty_total = total_bom = 0
        for pno, p in parts_by_no.items():
            qt = int(p.get("qty_total") or 0)
            bq = bom_qty.get(pno, 0)
            total_qty_total += qt
            total_bom += bq
            if qt == bq:
                matches += 1
            else:
                mismatches += 1
                if qt > 0 and bq > 2 * qt:
                    surplus_blowouts += 1

        pct_match = (100 * matches / len(parts_by_no)) if parts_by_no else 0
        self._log(
            f"  BOM consistency: {matches}/{len(parts_by_no)} parts match qty_total "
            f"exactly ({pct_match:.1f}%); Σ qty_total={total_qty_total}, "
            f"Σ BOM={total_bom}"
        )
        if surplus_blowouts > 0:
            raise CommandError(
                f"BOM blow-out: {surplus_blowouts} parts have BOM-derived demand "
                f"more than 2× qty_total — likely a parser regression (legacy noise). "
                f"Regenerate kozivka.json with scripts/parse_kozivka.py first."
            )

    # ───────────────────────────────────────── wipe + bootstrap ────

    def _wipe_existing(self, project: Project) -> None:
        """Delete project and all dependents (PROTECT-aware order).

        Materials are NOT deleted — they're global and may be referenced
        from other projects. NomenclatureGroup has self-FK with PROTECT,
        so we delete leaves iteratively until the tree is empty (handles
        arbitrary depth from JSON nomenclature_group_path).

        Operational records (receipts/work-orders/stock) are deleted in a
        manual order because of cross-app PROTECT cycles:
        WO ← IssueLine → StockItem → WO. We delete the PROTECT-edges first
        (issue/cut-plan lines), then lots and MSIs, then the work orders
        themselves. Receipts and sequences cascade when the Project is
        finally deleted.
        """
        from apps.inventory.models import (
            MaterialStockItem,
            MaterialStockLot,
            StockItem,
        )
        from apps.warehouse.models import GoodsReceipt
        from apps.workorders.models import (
            MaterialIssueNote,
            ProductionReport,
            WorkOrder,
            WorkOrderCutPlanLine,
            WorkOrderCutPlanPlacement,
            WorkOrderIssueLine,
            WorkOrderOutputLine,
            WorkOrderTaskLine,
        )

        self._log(f"  ⚠ Wiping existing project {project.code}…")

        # Operational data (receipts/WOs/stock).
        # ADR-0003: GoodsReceipt holds PROTECT FK to WO — drop GR first.
        GoodsReceipt.objects.filter(project=project).delete()
        # ADR-0003 Iter 2: PR/MIN тепер мають свій project FK (можуть бути без
        # WO). Видаляємо за project ИЛИ за work_order__project, щоб покрити обидва
        # випадки (standalone drafts + linked posted).
        from django.db.models import Q

        ProductionReport.objects.filter(
            Q(project=project) | Q(work_order__project=project)
        ).delete()
        MaterialIssueNote.objects.filter(
            Q(project=project) | Q(work_order__project=project)
        ).delete()
        WorkOrderIssueLine.objects.filter(work_order__project=project).delete()
        WorkOrderCutPlanPlacement.objects.filter(
            cut_plan_line__work_order__project=project,
        ).delete()
        WorkOrderCutPlanLine.objects.filter(work_order__project=project).delete()
        WorkOrderOutputLine.objects.filter(work_order__project=project).delete()
        WorkOrderTaskLine.objects.filter(work_order__project=project).delete()
        StockItem.objects.filter(project=project).delete()
        # MSI tepеr remnant-only, без parent_item — простий .delete().
        MaterialStockItem.objects.filter(project=project).delete()
        MaterialStockLot.objects.filter(project=project).delete()
        WorkOrder.objects.filter(project=project).delete()

        # Receipts before Part/Assembly: StockReceiptLine has PROTECT FKs
        # to part/assembly, but cascades from StockReceipt.
        from apps.inventory.models import StockReceipt

        StockReceipt.objects.filter(project=project).delete()

        # BOM + drawings + groups.
        AssemblyComponent.objects.filter(project=project).delete()
        Part.objects.filter(project=project).delete()
        Assembly.objects.filter(project=project).delete()
        ProjectDrawingFile.objects.filter(project=project).delete()  # CASCADEs DrawingSheet
        for _ in range(20):  # safety bound; real depth is 3
            deleted, _details = NomenclatureGroup.objects.filter(
                project=project,
                children__isnull=True,
            ).delete()
            if deleted == 0:
                break
        project.delete()  # cascades StockReceipt + sequences

    def _ensure_admin_user(self) -> Any:
        """Return existing tab_no=A001 admin or create one (idempotent).

        Required by services (create_part, create_assembly, create_component)
        which take ``user`` for history attribution.

        Lookup by ``tab_no`` (stable across email renames) — якщо існує admin
        з застарілим email (наприклад legacy ``admin@mes.local``), оновлюємо.
        """

        admin = User.objects.filter(tab_no="A001").first()
        if admin is None:
            return User.objects.create_superuser(
                tab_no="A001",
                email="admin@mail.com",
                password="admin",
                last_name="Системний",
                first_name="Адміністратор",
            )
        if admin.email != "admin@mail.com":
            admin.email = "admin@mail.com"
            admin.save(update_fields=["email"])
        return admin

    def _ensure_worker_employees(self) -> list[Any]:
        """Idempotent: 4 worker users.

        Required for WorkOrder workflows (worker FKs are PROTECT). Workers
        не мають login — лише tab_no.
        """
        workers: list[Any] = []
        for tab_no, last, first, patronymic in [
            ("101", "Коваленко", "Іван", "Сергійович"),
            ("102", "Ткаченко", "Олег", "Миколайович"),
            ("103", "Мельник", "Андрій", "Петрович"),
            ("104", "Бондар", "Сергій", "Васильович"),
        ]:
            worker = User.objects.filter(tab_no=tab_no).first()
            if worker is None:
                worker = User.objects.create_user(
                    tab_no=tab_no,
                    last_name=last,
                    first_name=first,
                    patronymic=patronymic,
                )
            workers.append(worker)
        return workers

    def _ensure_test_warehouse(self, responsible: Any) -> Any:
        """Idempotent: створює default demo warehouse W-TEST якщо не існує.

        Це штатний default warehouse у dev-seed: після T6-T8 документи
        (SR/MIN/GR) тримають warehouse FK у header'і, і dev-flow за
        замовчуванням використовує W-TEST як destination/source. Не fallback —
        просто гарантує що у свіжо-засіяному dev-env є один global warehouse,
        готовий для прийомів і видач.
        """
        from apps.warehouse.models import Warehouse

        w, _created = Warehouse.objects.get_or_create(
            code="W-TEST",
            defaults={
                "name": "Тестовий склад",
                "responsible": responsible,
                "notes": "Default demo warehouse seeded by seed_kozivka.",
            },
        )
        return w

    def _assign_positions(self, admin: Any, workers: list[Any]) -> None:
        """Pin seeded users to their roles. Position rows come from bootstrap_system."""
        from apps.core.models import Position

        pos_adm = Position.objects.get(code="ADM")
        pos_opr = Position.objects.get(code="OPR")
        User.objects.filter(pk=admin.pk).update(position=pos_adm)
        worker_pks = [w.pk for w in workers]
        if worker_pks:
            User.objects.filter(pk__in=worker_pks).update(position=pos_opr)

    # ────────────────────────────────────────────── project ────

    def _create_project(self, project_data: Any) -> Project:
        return Project.objects.create(
            code=project_data.code,
            name=project_data.name,
            customer_name=project_data.customer_name,
            notes=project_data.notes or "Seed з project_example/kozivka.json — реальний проєкт.",
        )

    # ────────────────────────────────────────────── materials ────

    def _create_materials(
        self,
        materials_data: list[Any],
    ) -> dict[str, Material]:
        """Create global Material rows from the materials list.

        Idempotent: ``get_or_create`` keyed on code — re-using existing
        Materials (e.g. if previously seeded by another project).
        """
        out: dict[str, Material] = {}
        uom_cache: dict[str, UnitOfMeasure] = {}

        for m in materials_data:
            unit: UnitOfMeasure | None = None
            if m.default_unit_short_name:
                key = m.default_unit_short_name
                if key not in uom_cache:
                    uom_cache[key] = UnitOfMeasure.objects.get(short_name=key)
                unit = uom_cache[key]

            material, _ = Material.objects.get_or_create(
                code=m.code,
                defaults={
                    "name": m.name,
                    "profile": m.profile,
                    "steel_grade": m.steel_grade,
                    "default_unit": unit,
                },
            )

            update_fields: list[str] = []
            if not material.profile and m.profile:
                material.profile = m.profile
                material.steel_grade = m.steel_grade
                update_fields += ["profile", "steel_grade"]
            if material.default_unit_id is None and unit is not None:
                material.default_unit = unit
                update_fields.append("default_unit")
            if update_fields:
                material.save(update_fields=update_fields)

            out[m.code] = material
        return out

    # ────────────────────────────────────────────── PDFs ────

    def _copy_pdfs(
        self,
        project: Project,
        source: Path,
        admin: Any,
        data: ProjectImportSchema,
    ) -> tuple[dict[int, DrawingSheet], dict[str, DrawingSheet]]:
        """Copy spec + detail + mark PDFs into MEDIA_ROOT.

        Returns:
            (detail_sheets, mark_sheets) — lookup maps:
            - detail_sheets: part.no (int) → DrawingSheet (per-detail PDF)
            - mark_sheets:   mark code (str) → DrawingSheet (per-mark PDF)
        """
        detail_sheets: dict[int, DrawingSheet] = {}
        mark_sheets: dict[str, DrawingSheet] = {}

        # Spec PDFs (no special linkage)
        spec_dir = source / "сп"
        if spec_dir.exists():
            for pdf in sorted(spec_dir.iterdir()):
                if pdf.suffix == ".pdf":
                    self._ingest_one(project, pdf, admin, sheet_no="—")

        # General-arrangement drawings ("Збірні креслення <дата>") — reference plans
        # and sections, no BOM linkage. Folder name carries a date, so glob the prefix.
        for ga_dir in sorted(source.glob("Збірні креслення*")):
            if not ga_dir.is_dir():
                continue
            for pdf in sorted(ga_dir.iterdir()):
                if pdf.suffix == ".pdf":
                    self._ingest_one(project, pdf, admin, sheet_no="—")

        # Detail PDFs — one per part
        details_dir = source / "деталі"
        if details_dir.exists():
            total = len(data.parts)
            self._log(f"  → ingesting {total} detail PDFs…")
            done = missing = 0
            for part in data.parts:
                pdf_rel = part.drawing.pdf_path
                if not pdf_rel:
                    continue
                pdf_path = source / pdf_rel
                if not pdf_path.exists():
                    missing += 1
                    continue
                file_obj = self._ingest_one(
                    project,
                    pdf_path,
                    admin,
                    sheet_no=str(part.no),
                )
                if file_obj is not None:
                    sheet = file_obj.sheets.first()
                    if sheet is not None:
                        detail_sheets[part.no] = sheet
                        done += 1
                if (done + missing) % 50 == 0 and (done + missing) > 0:
                    self._log(f"    [{done + missing}/{total}] details ingested")
            self._log(f"    ✓ {done} detail PDFs ingested ({missing} missing files)")

        # Mark PDFs — one per assembly
        marks_dir = source / "марки"
        if marks_dir.exists():
            total = len(data.assemblies)
            self._log(f"  → ingesting {total} mark PDFs…")
            done = missing = 0
            for asm in data.assemblies:
                pdf_rel = asm.drawing.pdf_path
                if not pdf_rel:
                    continue
                pdf_path = source / pdf_rel
                if not pdf_path.exists():
                    missing += 1
                    continue
                file_obj = self._ingest_one(
                    project,
                    pdf_path,
                    admin,
                    sheet_no=asm.code,
                )
                if file_obj is not None:
                    sheet = file_obj.sheets.first()
                    if sheet is not None:
                        mark_sheets[asm.code] = sheet
                        done += 1
                if (done + missing) % 30 == 0 and (done + missing) > 0:
                    self._log(f"    [{done + missing}/{total}] marks ingested")
            self._log(f"    ✓ {done} mark PDFs ingested ({missing} missing files)")

        return detail_sheets, mark_sheets

    def _ingest_one(
        self,
        project: Project,
        pdf_path: Path,
        admin: Any,
        *,
        sheet_no: str,
    ) -> ProjectDrawingFile | None:
        """Copy + render single PDF, returning the persisted file object.

        Each page of a multi-page PDF gets a distinct DrawingSheet.sheet_no
        (``{base}`` for page 1, ``{base}-p{n}`` for pages 2..N) so the
        unique constraint ``(file, sheet_no)`` holds. A nested savepoint
        isolates failures so a corrupt PDF doesn't break the outer atomic.
        """

        def resolver(page: int) -> str:
            return sheet_no if page == 1 else f"{sheet_no}-p{page}"

        try:
            with transaction.atomic():
                instance = ProjectDrawingFile(
                    project=project,
                    name=pdf_path.name,
                    uploaded_by=admin,
                )
                with pdf_path.open("rb") as fh:
                    instance.pdf.save(pdf_path.name, File(fh), save=False)
                instance.save()
                ingest_pdf(instance, sheet_no_resolver=resolver)
                return instance
        except Exception as exc:
            self._log(f"  ! failed to ingest {pdf_path.name}: {exc}")
            return None

    # ────────────────────────────────────────────── parts ────

    def _create_parts(
        self,
        project: Project,
        parts_data: list[PartImport],
        materials: dict[str, Material],
        sheets: dict[int, DrawingSheet],
        source: Path,
        admin: Any,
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
                default_unit_id=self._uom_piece.pk,
                user=admin,
            )

            # Optional DXF copy
            if not skip_dxfs and p.dxf_path:
                dxf_path = source / p.dxf_path
                if dxf_path.exists():
                    with dxf_path.open("rb") as fh:
                        part.dxf_file.save(dxf_path.name, File(fh), save=True)

            out[p.no] = part
        return out

    # ────────────────────────────────────────────── assemblies ────

    def _create_assemblies(
        self,
        project: Project,
        assemblies_data: list[AssemblyImport],
        sheets: dict[str, DrawingSheet],
        admin: Any,
    ) -> dict[str, Assembly]:
        out: dict[str, Assembly] = {}
        for a in assemblies_data:
            sheet = sheets.get(a.code)
            group_label = a.nomenclature_group_path[-1] if a.nomenclature_group_path else None
            notes = a.notes or (f"Папка марки: {group_label}" if group_label else "")
            asm = create_assembly(
                project=project,
                name=a.name or a.code,
                code=a.code,
                quantity_planned=a.quantity_planned,
                unit_weight_kg=a.unit_weight_kg,
                drawing_sheet_id=sheet.pk if sheet else None,
                default_unit_id=self._uom_piece.pk,
                notes=notes,
                user=admin,
            )
            out[a.code] = asm
        return out

    # ────────────────────────────────────────────── BOM ────

    def _create_bom(
        self,
        assemblies_data: list[AssemblyImport],
        parts: dict[int, Part],
        assemblies: dict[str, Assembly],
        admin: Any,
    ) -> int:
        """Wire AssemblyComponent rows from assembly.components.

        Each component references either a Part (`part_no`) or another
        Assembly (`assembly_code`); the schema enforces mutual exclusion.
        Skips components that resolve to unknown targets (logs warning).
        """
        count = 0
        skipped = 0
        for a in assemblies_data:
            parent_asm = assemblies.get(a.code)
            if parent_asm is None:
                continue
            for comp in a.components:
                if comp.part_no is not None:
                    part = parts.get(comp.part_no)
                    if part is None:
                        skipped += 1
                        continue
                    create_component(
                        parent_assembly=parent_asm,
                        component_kind="DET",
                        component_id=part.pk,
                        quantity=comp.qty,
                        user=admin,
                    )
                    count += 1
                else:
                    assert comp.assembly_code is not None
                    sub = assemblies.get(comp.assembly_code)
                    if sub is None:
                        skipped += 1
                        continue
                    create_component(
                        parent_assembly=parent_asm,
                        component_kind="ASM",
                        component_id=sub.pk,
                        quantity=comp.qty,
                        user=admin,
                    )
                    count += 1
        if skipped:
            self._log(f"  ! Skipped {skipped} BOM rows (unknown target)")
        return count

    # ────────────────────────────────────────────── groups ────

    def _assign_groups(
        self,
        project: Project,
        assemblies: dict[str, Assembly],
        data: ProjectImportSchema,
    ) -> None:
        """Assemblies → per-mark-type folder (`Б`, `Ф`, `К`, …) at project root.

        Materials and parts stay folder-less:
          * Materials — global catalog is flat, no wrapper folder.
          * Parts — surface in the tree only as ``AssemblyComponent`` rows
            under their parent assembly.
        """
        path_cache: dict[tuple[str, ...], NomenclatureGroup] = {}
        for asm_in in data.assemblies:
            path = tuple(asm_in.nomenclature_group_path or ())
            if not path:
                continue
            assemblies[asm_in.code].group = self._resolve_assembly_group(
                project,
                path,
                path_cache,
            )
        if assemblies:
            Assembly.objects.bulk_update(list(assemblies.values()), fields=["group"])

    def _resolve_assembly_group(
        self,
        project: Project,
        path: tuple[str, ...],
        cache: dict[tuple[str, ...], NomenclatureGroup],
    ) -> NomenclatureGroup:
        """Walk path top-down, get_or_create each level. Top level → parent=None."""
        if path in cache:
            return cache[path]
        parent: NomenclatureGroup | None = None
        for depth in range(1, len(path) + 1):
            sub_path = path[:depth]
            if sub_path in cache:
                parent = cache[sub_path]
                continue
            name = sub_path[-1]
            display_name = MARK_DISPLAY_NAMES.get(name, name)
            grp, _ = NomenclatureGroup.objects.get_or_create(
                project=project,
                parent=parent,
                code=name[:64],
                defaults={"name": display_name},
            )
            cache[sub_path] = grp
            parent = grp
        assert parent is not None  # path is non-empty by guard above
        return parent

    # ────────────────────────────────────────────── helpers ────

    def _log(self, msg: str) -> None:
        self.stdout.write(msg)
