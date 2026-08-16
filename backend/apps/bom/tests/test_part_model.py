import pytest
from django.core.exceptions import ValidationError

from apps.bom.models import DrawingSheet, Part, Project, ProjectDrawingFile
from apps.catalog.models import Material


@pytest.fixture
def project(db):
    return Project.objects.create(code="PRJ-001", name="T")


@pytest.fixture
def material(project):
    return Material.objects.create(code="MAT-001", name="MAT-001")


@pytest.mark.django_db
def test_part_code_unique_per_project(project, material):
    Part.objects.create(project=project, material=material, code="P-001", name="A")
    with pytest.raises(ValidationError):
        Part.objects.create(project=project, material=material, code="P-001", name="B")


@pytest.mark.django_db
def test_deleting_material_protects_part(project, material):
    Part.objects.create(project=project, material=material, code="P-001", name="A")
    from django.db.models import ProtectedError

    with pytest.raises(ProtectedError):
        material.delete()


@pytest.mark.django_db
def test_deleting_drawing_sheet_protects_part(project, material):
    f = ProjectDrawingFile.objects.create(project=project, name="x.pdf", pdf="drawings/x.pdf")
    sheet = DrawingSheet.objects.create(
        file=f,
        sheet_no="1",
        pdf_page_number=1,
        preview_image_path="a.png",
    )
    Part.objects.create(
        project=project,
        material=material,
        code="P-001",
        name="A",
        drawing_sheet=sheet,
    )
    from django.db.models import ProtectedError

    with pytest.raises(ProtectedError):
        sheet.delete()
