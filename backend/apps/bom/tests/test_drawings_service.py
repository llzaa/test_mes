import io
from pathlib import Path
from unittest.mock import patch

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.bom.models import Project, ProjectDrawingFile
from apps.bom.services.drawings import (
    MAX_PAGES,
    count_pdf_pages,
    ingest_pdf,
)


@pytest.fixture
def project(db):
    return Project.objects.create(code="PRJ-001", name="T")


def _tiny_pdf_bytes(num_pages: int = 1) -> bytes:
    """Build a minimal valid multi-page PDF via reportlab-free trick — use Pillow save_all as PDF."""
    pages = [Image.new("RGB", (100, 100), color=(255, 255, 255)) for _ in range(num_pages)]
    buf = io.BytesIO()
    pages[0].save(buf, format="PDF", save_all=True, append_images=pages[1:])
    return buf.getvalue()


@pytest.mark.django_db
def test_count_pdf_pages_reports_correct_count(tmp_path):
    pdf_path = tmp_path / "t.pdf"
    pdf_path.write_bytes(_tiny_pdf_bytes(3))
    assert count_pdf_pages(str(pdf_path)) == 3


@pytest.mark.django_db
def test_ingest_pdf_creates_sheets(project, tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    pdf_bytes = _tiny_pdf_bytes(2)
    f = ProjectDrawingFile.objects.create(
        project=project,
        name="t.pdf",
        pdf=SimpleUploadedFile("t.pdf", pdf_bytes, content_type="application/pdf"),
    )
    ingest_pdf(f)
    f.refresh_from_db()
    assert f.page_count == 2
    assert f.sheets.count() == 2
    # sheet_no is stringified page number by default
    nos = sorted(f.sheets.values_list("sheet_no", flat=True))
    assert nos == ["1", "2"]


@pytest.mark.django_db
def test_ingest_pdf_rejects_over_max_pages(project, tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    pdf_bytes = _tiny_pdf_bytes(1)
    f = ProjectDrawingFile.objects.create(
        project=project,
        name="t.pdf",
        pdf=SimpleUploadedFile("t.pdf", pdf_bytes, content_type="application/pdf"),
    )
    with patch("apps.bom.services.drawings.count_pdf_pages", return_value=MAX_PAGES + 1):
        with pytest.raises(ValidationError) as exc:
            ingest_pdf(f)
        assert "pdf" in exc.value.message_dict or "non_field_errors" in exc.value.message_dict


@pytest.mark.django_db
def test_ingest_pdf_max_pages_constant_is_500():
    assert MAX_PAGES == 500


@pytest.mark.django_db
def test_ingest_pdf_writes_preview_images_to_disk(project, tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    pdf_bytes = _tiny_pdf_bytes(1)
    f = ProjectDrawingFile.objects.create(
        project=project,
        name="t.pdf",
        pdf=SimpleUploadedFile("t.pdf", pdf_bytes, content_type="application/pdf"),
    )
    ingest_pdf(f)
    sheet = f.sheets.first()
    preview = Path(settings.MEDIA_ROOT) / sheet.preview_image_path
    assert preview.exists()
    assert preview.stat().st_size > 0


@pytest.mark.django_db
def test_ingest_pdf_uses_custom_sheet_no_resolver(project, tmp_path, settings):
    """Custom resolver maps page → sheet_no, so multi-file projects can keep
    a global numbering even when each PDF starts page-counting at 1."""
    settings.MEDIA_ROOT = tmp_path
    pdf_bytes = _tiny_pdf_bytes(3)
    f = ProjectDrawingFile.objects.create(
        project=project,
        name="t.pdf",
        pdf=SimpleUploadedFile("t.pdf", pdf_bytes, content_type="application/pdf"),
    )
    # Simulate the seed's "offset" kind: PDF pages 1..3 represent global sheets 239..241.
    ingest_pdf(f, sheet_no_resolver=lambda p: str(p + 238))
    f.refresh_from_db()
    assert f.page_count == 3
    nos = sorted(f.sheets.values_list("sheet_no", flat=True), key=int)
    assert nos == ["239", "240", "241"]
    # pdf_page_number remains 1-based within this PDF — independent of sheet_no.
    pages = sorted(f.sheets.values_list("pdf_page_number", flat=True))
    assert pages == [1, 2, 3]


@pytest.mark.django_db
def test_ingest_pdf_default_resolver_unchanged(project, tmp_path, settings):
    """Backwards compat: default behavior keeps sheet_no = str(page_num)."""
    settings.MEDIA_ROOT = tmp_path
    f = ProjectDrawingFile.objects.create(
        project=project,
        name="t.pdf",
        pdf=SimpleUploadedFile("t.pdf", _tiny_pdf_bytes(2), content_type="application/pdf"),
    )
    ingest_pdf(f)  # no resolver kwarg
    nos = sorted(f.sheets.values_list("sheet_no", flat=True), key=int)
    assert nos == ["1", "2"]
