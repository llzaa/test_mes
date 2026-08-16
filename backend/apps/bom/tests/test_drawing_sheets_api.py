"""API + service-mapper tests for DrawingSheet endpoints.

Covers the contract that frontend depends on:
- `sheet_to_out_dict` builds correct media URLs for preview PNG and PDF file
- `list_drawing_sheets` and `get_drawing_sheet` expose `preview_url`,
  `pdf_url`, `file_name` so the inspector card and pdf.js viewer can render
  without an extra round-trip per sheet.
"""

from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.bom.models import DrawingSheet, ProjectDrawingFile
from apps.bom.services.drawings import sheet_to_out_dict
from apps.bom.tests.factories import ProjectFactory

User = get_user_model()


@pytest.fixture
def auth_client(client, db, django_user_model):
    user = django_user_model.objects.create_user(tab_no="t1", email="t1@mes.local", password="x")
    client.force_login(user)
    return client


def _make_sheet(project, *, sheet_no: str = "414", page: int = 1) -> DrawingSheet:
    f = ProjectDrawingFile.objects.create(
        project=project,
        name="Assembly_Main.pdf",
        pdf=SimpleUploadedFile("Assembly_Main.pdf", b"%PDF-fake", content_type="application/pdf"),
    )
    return DrawingSheet.objects.create(
        file=f,
        sheet_no=sheet_no,
        pdf_page_number=page,
        preview_image_path=f"drawings/file_{f.id}_previews/page_{page:04d}.png",
    )


@pytest.mark.django_db
def test_sheet_to_out_dict_builds_media_urls(settings):
    """Mapper concatenates MEDIA_URL with preview path and exposes the
    file's storage URL — so frontend never has to guess /media/ prefixes."""
    settings.MEDIA_URL = "/media/"
    project = ProjectFactory()
    sheet = _make_sheet(project, sheet_no="414", page=1)
    sheet = DrawingSheet.objects.select_related("file").get(pk=sheet.pk)

    out = sheet_to_out_dict(sheet)

    assert out["id"] == sheet.id
    assert out["file_id"] == sheet.file_id
    assert out["sheet_no"] == "414"
    assert out["pdf_page_number"] == 1
    assert out["preview_url"] == f"/media/drawings/file_{sheet.file_id}_previews/page_0001.png"
    assert out["pdf_url"].startswith("/media/drawings/")
    assert out["pdf_url"].endswith(".pdf")
    assert out["file_name"] == "Assembly_Main.pdf"


@pytest.mark.django_db
def test_sheet_to_out_dict_handles_media_url_without_trailing_slash(settings):
    """Defensive: settings.MEDIA_URL might be configured without a trailing
    slash; mapper must still produce a valid concatenated URL."""
    settings.MEDIA_URL = "/media"
    project = ProjectFactory()
    sheet = _make_sheet(project)
    sheet = DrawingSheet.objects.select_related("file").get(pk=sheet.pk)

    out = sheet_to_out_dict(sheet)

    assert "//" not in out["preview_url"].replace("//media", "/media", 1).split("/media", 1)[1]
    assert out["preview_url"].startswith("/media/drawings/")


@pytest.mark.django_db
def test_list_drawing_sheets_includes_preview_url(auth_client, settings):
    """Frontend reads `preview_url`, `pdf_url`, `file_name` from the list
    endpoint — regression contract for the inspector preview card."""
    settings.MEDIA_URL = "/media/"
    project = ProjectFactory()
    sheet = _make_sheet(project, sheet_no="414", page=1)

    r = auth_client.get(f"/api/drawing-files/{sheet.file_id}/sheets/")
    assert r.status_code == 200, r.content
    body = r.json()
    assert isinstance(body, list)
    assert len(body) == 1
    item = body[0]
    assert item["sheet_no"] == "414"
    assert item["preview_url"].endswith("/page_0001.png")
    assert item["pdf_url"].endswith(".pdf")
    assert item["file_name"] == "Assembly_Main.pdf"


@pytest.mark.django_db
def test_get_drawing_sheet_returns_full_payload(auth_client, settings):
    """Single-sheet GET enables the inspector to fetch metadata for one
    sheet without listing the whole file — used by `DrawingPreviewCard`."""
    settings.MEDIA_URL = "/media/"
    project = ProjectFactory()
    sheet = _make_sheet(project, sheet_no="A-1", page=3)

    r = auth_client.get(f"/api/drawing-sheets/{sheet.pk}/")
    assert r.status_code == 200, r.content
    body = r.json()
    assert body["id"] == sheet.pk
    assert body["sheet_no"] == "A-1"
    assert body["pdf_page_number"] == 3
    assert body["preview_url"].endswith("/page_0003.png")
    assert body["file_name"] == "Assembly_Main.pdf"
