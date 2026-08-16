import pytest
from django.core.exceptions import ValidationError

from apps.bom.models import Assembly, DrawingSheet, Project, ProjectDrawingFile


@pytest.fixture
def project(db):
    return Project.objects.create(code="PRJ-001", name="T")


@pytest.mark.django_db
def test_assembly_code_unique_per_project(project):
    Assembly.objects.create(project=project, code="A-001", name="A")
    with pytest.raises(ValidationError):
        Assembly.objects.create(project=project, code="A-001", name="B")


@pytest.mark.django_db
def test_assembly_drawing_sheet_protected(project):
    f = ProjectDrawingFile.objects.create(project=project, name="x.pdf", pdf="drawings/x.pdf")
    sheet = DrawingSheet.objects.create(
        file=f,
        sheet_no="1",
        pdf_page_number=1,
        preview_image_path="a.png",
    )
    Assembly.objects.create(project=project, code="A-001", name="A", drawing_sheet=sheet)
    from django.db.models import ProtectedError

    with pytest.raises(ProtectedError):
        sheet.delete()


@pytest.mark.django_db
def test_assembly_drawing_sheet_cross_project_rejected(project):
    other = Project.objects.create(code="PRJ-002", name="X")
    f = ProjectDrawingFile.objects.create(project=other, name="x.pdf", pdf="drawings/x.pdf")
    sheet = DrawingSheet.objects.create(
        file=f,
        sheet_no="1",
        pdf_page_number=1,
        preview_image_path="a.png",
    )
    a = Assembly(project=project, code="A-001", name="A", drawing_sheet=sheet)
    with pytest.raises(ValidationError) as exc:
        a.full_clean()
    assert "drawing_sheet" in exc.value.message_dict
