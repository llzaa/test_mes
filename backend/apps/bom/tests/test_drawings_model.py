import pytest
from django.db import IntegrityError

from apps.bom.models import DrawingSheet, Project, ProjectDrawingFile


@pytest.fixture
def project(db):
    return Project.objects.create(code="PRJ-001", name="Test")


@pytest.mark.django_db
def test_drawing_sheet_unique_file_sheet_no(project):
    f = ProjectDrawingFile.objects.create(project=project, name="x.pdf", pdf="drawings/x.pdf")
    DrawingSheet.objects.create(
        file=f,
        sheet_no="1",
        pdf_page_number=1,
        preview_image_path="a.png",
    )
    with pytest.raises(IntegrityError):
        DrawingSheet.objects.create(
            file=f,
            sheet_no="1",
            pdf_page_number=2,
            preview_image_path="b.png",
        )


@pytest.mark.django_db
def test_drawing_sheet_same_sheet_no_different_files(project):
    f1 = ProjectDrawingFile.objects.create(project=project, name="1.pdf", pdf="drawings/1.pdf")
    f2 = ProjectDrawingFile.objects.create(project=project, name="2.pdf", pdf="drawings/2.pdf")
    DrawingSheet.objects.create(
        file=f1, sheet_no="1", pdf_page_number=1, preview_image_path="a.png"
    )
    DrawingSheet.objects.create(
        file=f2, sheet_no="1", pdf_page_number=1, preview_image_path="b.png"
    )


@pytest.mark.django_db
def test_deleting_drawing_file_cascades_sheets(project):
    f = ProjectDrawingFile.objects.create(project=project, name="x.pdf", pdf="drawings/x.pdf")
    DrawingSheet.objects.create(file=f, sheet_no="1", pdf_page_number=1, preview_image_path="a.png")
    DrawingSheet.objects.create(file=f, sheet_no="2", pdf_page_number=2, preview_image_path="b.png")
    assert DrawingSheet.objects.count() == 2
    f.delete()
    assert DrawingSheet.objects.count() == 0


@pytest.mark.django_db
def test_deleting_project_cascades_drawing_files(project):
    ProjectDrawingFile.objects.create(project=project, name="x.pdf", pdf="drawings/x.pdf")
    assert ProjectDrawingFile.objects.count() == 1
    project.delete()
    assert ProjectDrawingFile.objects.count() == 0
