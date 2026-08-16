"""Phase 13 Task 10 — hydration tests for IssueLineOut, OutputLineOut."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.bom.models import DrawingSheet, Part, ProjectDrawingFile, UnitOfMeasure
from apps.catalog.models import Material
from apps.workorders.models import (
    WorkOrderIssueLine,
    WorkOrderOutputLine,
)
from apps.workorders.schemas import IssueLineOut, OutputLineOut


@pytest.mark.django_db
class TestIssueLineHydration:
    def test_material_name_and_code_via_lot(self, wo_draft_cutter, project, default_warehouse):
        """IssueLineOut.material_name/code resolve via material_stock_lot.material."""
        from apps.inventory.models import MaterialStockLot

        material = Material.objects.create(code="M-ISS-001", name="Профіль 100x60x3")
        msi = MaterialStockLot.objects.create(
            project=project,
            material=material,
            warehouse=default_warehouse,
            quantity=5,
            length_mm=5000,
            origin=MaterialStockLot.Origin.ADJUSTMENT,
            notes="hydration test",
        )
        line = WorkOrderIssueLine.objects.create(
            work_order=wo_draft_cutter,
            material_stock_lot=msi,
            quantity=2,
        )

        line_hydrated = WorkOrderIssueLine.objects.select_related(
            "material_stock_lot__material",
            "material_stock_item__material",
        ).get(pk=line.pk)
        out = IssueLineOut.from_orm(line_hydrated)

        assert out.material_name == "Профіль 100x60x3"
        assert out.material_code == "M-ISS-001"

    def test_material_length_and_unit_via_lot(self, wo_draft_cutter, project, default_warehouse):
        """IssueLineOut.material_length_mm + material_unit_short_name via lot."""
        from apps.inventory.models import MaterialStockLot

        unit = UnitOfMeasure.objects.create(name="Штука", short_name="шт")
        material = Material.objects.create(
            code="M-LEN-001", name="Профіль 50x50", default_unit=unit
        )
        lot = MaterialStockLot.objects.create(
            project=project,
            material=material,
            warehouse=default_warehouse,
            quantity=3,
            length_mm=6000,
            origin=MaterialStockLot.Origin.ADJUSTMENT,
            notes="length+unit hydration test",
        )
        line = WorkOrderIssueLine.objects.create(
            work_order=wo_draft_cutter, material_stock_lot=lot, quantity=1
        )

        line_hydrated = WorkOrderIssueLine.objects.select_related(
            "material_stock_lot__material__default_unit",
            "material_stock_item__material__default_unit",
        ).get(pk=line.pk)
        out = IssueLineOut.from_orm(line_hydrated)

        assert out.material_length_mm == 6000
        assert out.material_unit_short_name == "шт"

    def test_material_unit_none_when_default_unit_missing(
        self, wo_draft_cutter, project, default_warehouse
    ):
        from apps.inventory.models import MaterialStockLot

        material = Material.objects.create(code="M-NO-UNIT", name="No unit")
        lot = MaterialStockLot.objects.create(
            project=project,
            material=material,
            warehouse=default_warehouse,
            quantity=1,
            length_mm=3000,
            origin=MaterialStockLot.Origin.ADJUSTMENT,
            notes="no-unit hydration test",
        )
        line = WorkOrderIssueLine.objects.create(
            work_order=wo_draft_cutter, material_stock_lot=lot, quantity=1
        )
        line_hydrated = WorkOrderIssueLine.objects.select_related(
            "material_stock_lot__material__default_unit",
        ).get(pk=line.pk)
        out = IssueLineOut.from_orm(line_hydrated)

        assert out.material_length_mm == 3000
        assert out.material_unit_short_name is None


@pytest.mark.django_db
class TestOutputLineHydration:
    def test_part_name_and_code_for_cutter_output(self, wo_draft_cutter, project, material):
        """OutputLineOut.part_name/code resolve from part FK."""
        part = Part.objects.create(
            project=project,
            material=material,
            code="P-OUT-001",
            name="Ребро жорсткості",
        )
        line = WorkOrderOutputLine.objects.create(
            work_order=wo_draft_cutter,
            part=part,
            quantity=4,
        )

        line_hydrated = WorkOrderOutputLine.objects.select_related("part").get(pk=line.pk)
        out = OutputLineOut.from_orm(line_hydrated)

        assert out.part_name == "Ребро жорсткості"
        assert out.part_code == "P-OUT-001"

    def test_part_length_and_drawing_metadata(self, wo_draft_cutter, project, material):
        """OutputLineOut exposes part_length_mm + part_drawing_* для cutter."""
        drawing_file = ProjectDrawingFile.objects.create(
            project=project,
            name="MainAssembly",
            pdf=SimpleUploadedFile(
                "MainAssembly.pdf", b"%PDF-fake", content_type="application/pdf"
            ),
        )
        sheet = DrawingSheet.objects.create(
            file=drawing_file,
            sheet_no="СБ-12",
            pdf_page_number=3,
            preview_image_path="previews/sb-12.png",
        )
        part = Part.objects.create(
            project=project,
            material=material,
            code="P-OUT-LEN",
            name="Лист",
            length_mm=1200,
            drawing_sheet=sheet,
        )
        line = WorkOrderOutputLine.objects.create(work_order=wo_draft_cutter, part=part, quantity=2)

        line_hydrated = WorkOrderOutputLine.objects.select_related("part__drawing_sheet__file").get(
            pk=line.pk
        )
        out = OutputLineOut.from_orm(line_hydrated)

        assert out.part_length_mm == 1200
        assert out.part_drawing_sheet_no == "СБ-12"
        assert out.part_drawing_pdf_page == 3
        assert out.part_drawing_pdf_url is not None
        assert out.part_drawing_pdf_url.endswith(".pdf")

    def test_part_drawing_fields_none_when_no_sheet(self, wo_draft_cutter, project, material):
        part = Part.objects.create(
            project=project,
            material=material,
            code="P-NO-DRW",
            name="Без креслення",
            length_mm=400,
        )
        line = WorkOrderOutputLine.objects.create(work_order=wo_draft_cutter, part=part, quantity=1)
        line_hydrated = WorkOrderOutputLine.objects.select_related("part__drawing_sheet__file").get(
            pk=line.pk
        )
        out = OutputLineOut.from_orm(line_hydrated)

        assert out.part_length_mm == 400
        assert out.part_drawing_sheet_no is None
        assert out.part_drawing_pdf_page is None
        assert out.part_drawing_pdf_url is None
