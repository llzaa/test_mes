from __future__ import annotations

import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _
from pdf2image import convert_from_path

from apps.bom.models import DrawingSheet, ProjectDrawingFile

if TYPE_CHECKING:
    from collections.abc import Callable

MAX_PAGES = 500
PREVIEW_DPI = 150


def sheet_to_out_dict(sheet: DrawingSheet) -> dict:
    """Map DrawingSheet to DrawingSheetOut shape with media URLs.

    Caller must pass a sheet loaded with `select_related("file")` to avoid N+1.
    """
    media_url = settings.MEDIA_URL if settings.MEDIA_URL.endswith("/") else settings.MEDIA_URL + "/"
    return {
        "id": sheet.id,
        "file_id": sheet.file_id,
        "sheet_no": sheet.sheet_no,
        "pdf_page_number": sheet.pdf_page_number,
        "preview_url": f"{media_url}{sheet.preview_image_path}",
        "pdf_url": sheet.file.pdf.url,
        "file_name": sheet.file.name,
        "page_count": sheet.file.page_count,
    }


def count_pdf_pages(pdf_path: str) -> int:
    """Fast pdfinfo-based page count (no rendering)."""
    result = subprocess.run(
        ["pdfinfo", pdf_path],
        capture_output=True,
        text=True,
        check=True,
    )
    for line in result.stdout.splitlines():
        if line.startswith("Pages:"):
            return int(line.split(":", 1)[1].strip())
    raise ValidationError({"pdf": _("Не вдалося визначити кількість сторінок PDF.")})


def ingest_pdf(
    drawing_file: ProjectDrawingFile,
    *,
    sheet_no_resolver: Callable[[int], str] | None = None,
) -> None:
    """
    Synchronous: render each PDF page to PNG, create DrawingSheet rows.
    Called from admin save_model on create. Blocks worker until done.

    sheet_no_resolver: optional fn(page_num: int) -> str used to derive
    DrawingSheet.sheet_no for each rendered page. Default str(page_num)
    keeps existing admin-upload behavior; the seed command supplies
    custom resolvers to map per-PDF page numbers to global sheet codes.
    """
    pdf_path = drawing_file.pdf.path
    page_count = count_pdf_pages(pdf_path)
    if page_count > MAX_PAGES:
        raise ValidationError(
            {
                "pdf": _("PDF має %(pages)d сторінок, максимум %(max)d.")
                % {
                    "pages": page_count,
                    "max": MAX_PAGES,
                }
            }
        )

    preview_root = Path(settings.MEDIA_ROOT) / "drawings" / f"file_{drawing_file.id}_previews"
    preview_root.mkdir(parents=True, exist_ok=True)

    resolve = sheet_no_resolver or (lambda p: str(p))

    for page_num in range(1, page_count + 1):
        images = convert_from_path(
            pdf_path,
            dpi=PREVIEW_DPI,
            first_page=page_num,
            last_page=page_num,
        )
        image = images[0]
        preview_path = preview_root / f"page_{page_num:04d}.png"
        image.save(preview_path, format="PNG", optimize=True)
        rel_path = preview_path.relative_to(settings.MEDIA_ROOT)
        DrawingSheet.objects.create(
            file=drawing_file,
            sheet_no=resolve(page_num),
            pdf_page_number=page_num,
            preview_image_path=str(rel_path),
        )

    drawing_file.page_count = page_count
    drawing_file.save(update_fields=["page_count"])
