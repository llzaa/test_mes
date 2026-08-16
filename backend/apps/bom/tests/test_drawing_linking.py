"""Attaching uploaded drawing pages to the rows that named them."""

from __future__ import annotations

import pytest

from apps.bom.models import (
    Assembly,
    BomImportRun,
    DrawingSheet,
    Part,
    Project,
    ProjectDrawingFile,
)
from apps.bom.services.drawing_linking import _normalise, link_drawings
from apps.catalog.models import Material

pytestmark = pytest.mark.django_db


@pytest.fixture
def project(db):
    return Project.objects.create(code="LNK", name="Linking")


@pytest.fixture
def material(db):
    return Material.objects.create(code="M-LNK", name="Material")


def _file_with_pages(project: Project, name: str, pages: int) -> ProjectDrawingFile:
    file = ProjectDrawingFile.objects.create(project=project, name=name, page_count=pages)
    for page in range(1, pages + 1):
        DrawingSheet.objects.create(
            file=file,
            sheet_no=str(page),
            pdf_page_number=page,
            preview_image_path=f"drawings/f{file.pk}/page_{page:04d}.png",
        )
    return file


def _run(project: Project, *, parts=(), assemblies=()) -> BomImportRun:
    return BomImportRun.objects.create(
        project=project,
        payload={
            "schema_version": "1.0",
            "project": {"code": project.code, "name": project.name},
            "parts": list(parts),
            "assemblies": list(assemblies),
        },
    )


class TestNameNormalisation:
    @pytest.mark.parametrize(
        ("written", "uploaded"),
        [
            ("деталі.pdf", "деталі.pdf"),
            ("деталі.pdf", "Деталі.PDF"),
            ("збірки.pdf", "збірки (2).pdf"),
            ("монтажні схеми.pdf", "монтажні_схеми.pdf"),
        ],
    )
    def test_a_renamed_file_still_matches(self, written, uploaded):
        assert _normalise(written) == _normalise(uploaded)

    def test_different_files_do_not_collide(self):
        assert _normalise("деталі.pdf") != _normalise("збірки.pdf")


class TestLinking:
    def test_part_is_attached_to_the_page_its_import_named(self, project, material):
        _file_with_pages(project, "деталі.pdf", 5)
        part = Part.objects.create(project=project, material=material, name="Лист", no=5)
        _run(project, parts=[{"no": 5, "source": {"file": "деталі.pdf", "page": 5}}])

        result = link_drawings(project=project)

        part.refresh_from_db()
        assert result.linked_parts == 1
        assert part.drawing_sheet is not None
        assert part.drawing_sheet.pdf_page_number == 5

    def test_assembly_is_attached_too(self, project, material):
        _file_with_pages(project, "збірки.pdf", 3)
        asm = Assembly.objects.create(project=project, code="Б/1", name="Балка")
        _run(project, assemblies=[{"code": "Б/1", "source": {"file": "збірки.pdf", "page": 2}}])

        result = link_drawings(project=project)

        asm.refresh_from_db()
        assert result.linked_assemblies == 1
        assert asm.drawing_sheet.pdf_page_number == 2

    def test_upload_renamed_by_the_browser_still_matches(self, project, material):
        _file_with_pages(project, "збірки (2).pdf", 3)
        part = Part.objects.create(project=project, material=material, name="Лист", no=1)
        _run(project, parts=[{"no": 1, "source": {"file": "збірки.pdf", "page": 3}}])

        link_drawings(project=project)

        part.refresh_from_db()
        assert part.drawing_sheet is not None

    def test_missing_page_is_reported_not_guessed(self, project, material):
        _file_with_pages(project, "деталі.pdf", 2)
        Part.objects.create(project=project, material=material, name="Лист", no=9)
        _run(project, parts=[{"no": 9, "source": {"file": "деталі.pdf", "page": 40}}])

        result = link_drawings(project=project)

        assert result.linked_parts == 0
        assert any("Деталь 9" in u for u in result.unmatched)

    def test_running_twice_changes_nothing(self, project, material):
        _file_with_pages(project, "деталі.pdf", 3)
        Part.objects.create(project=project, material=material, name="Лист", no=2)
        _run(project, parts=[{"no": 2, "source": {"file": "деталі.pdf", "page": 2}}])

        first = link_drawings(project=project)
        second = link_drawings(project=project)

        assert first.linked_parts == 1
        assert second.linked_parts == 0
        assert second.already_linked == 1

    def test_an_existing_sheet_is_never_overwritten(self, project, material):
        file = _file_with_pages(project, "деталі.pdf", 4)
        pinned = DrawingSheet.objects.get(file=file, pdf_page_number=1)
        part = Part.objects.create(
            project=project, material=material, name="Лист", no=3, drawing_sheet=pinned
        )
        _run(project, parts=[{"no": 3, "source": {"file": "деталі.pdf", "page": 4}}])

        link_drawings(project=project)

        part.refresh_from_db()
        assert part.drawing_sheet_id == pinned.pk

    def test_rows_without_a_source_are_left_alone(self, project, material):
        _file_with_pages(project, "деталі.pdf", 2)
        part = Part.objects.create(project=project, material=material, name="Лист", no=7)
        _run(project, parts=[{"no": 7}])

        result = link_drawings(project=project)

        part.refresh_from_db()
        assert part.drawing_sheet is None
        assert result.unmatched == []
