from __future__ import annotations

from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.template.response import TemplateResponse
from django.urls import reverse

from apps.bom.models import Project
from apps.inventory.models import StockReceipt
from apps.workorders.models import WorkOrder


@staff_member_required
def documents_journal(request):
    """Chronological journal that UNIONs StockReceipt + WorkOrder per project.

    Mirrors the unified Nomenclature view: operators see all business
    documents in one place, sorted by date desc, with optional filter by
    project. Uses ``admin.site.each_context`` so the Unfold sidebar
    navigation appears the same as on every other admin page.
    """
    project_id = request.GET.get("project", "")

    receipts = StockReceipt.objects.select_related("project")
    workorders = WorkOrder.objects.select_related("project")
    if project_id:
        receipts = receipts.filter(project_id=project_id)
        workorders = workorders.filter(project_id=project_id)

    items: list[dict] = []
    for r in receipts:
        items.append(
            {
                "type": "Прибуткова накладна",
                "kind_code": "SR",
                "number": r.number or f"id:{r.id}",
                "date": r.document_date,
                "project": r.project,
                "status": r.get_status_display(),
                "status_code": r.status,
                "edit_url": reverse("admin:inventory_stockreceipt_change", args=[r.pk]),
            }
        )
    for wo in workorders:
        items.append(
            {
                "type": "Наряд",
                "kind_code": "WO",
                "number": wo.number,
                "date": wo.work_date,
                "project": wo.project,
                "status": wo.get_status_display(),
                "status_code": wo.status,
                "edit_url": reverse("admin:workorders_workorder_change", args=[wo.pk]),
            }
        )

    # Sort by date desc, then by number desc — None dates sink to the bottom.
    items.sort(
        key=lambda x: (x["date"] is not None, x["date"], x["number"]),
        reverse=True,
    )

    base_context = admin.site.each_context(request)
    return TemplateResponse(
        request,
        "admin/inventory/documents_journal.html",
        {
            **base_context,
            "title": "Журнал документів",
            "items": items,
            "project_id_filter": project_id,
            "projects": Project.objects.filter(is_active=True).order_by("code"),
        },
    )
