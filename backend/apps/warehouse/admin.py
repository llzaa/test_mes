from __future__ import annotations

from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin
from unfold.admin import ModelAdmin, TabularInline

from apps.common.admin import TimestampAdminMixin, TimestampInlineMixin
from apps.warehouse.models import GoodsReceipt, GoodsReceiptLine, Warehouse


@admin.register(Warehouse)
class WarehouseAdmin(TimestampAdminMixin, ModelAdmin, SimpleHistoryAdmin):
    list_display = ("code", "name", "responsible", "is_active")
    list_filter = ("is_active",)
    search_fields = ("code", "name")
    autocomplete_fields = ("responsible",)
    readonly_fields = ("created_at", "updated_at")


class GoodsReceiptLineInline(TimestampInlineMixin, TabularInline):
    model = GoodsReceiptLine
    extra = 0
    autocomplete_fields = ("material", "part", "assembly")
    fields = (
        "material",
        "part",
        "assembly",
        "qty",
        "length_mm",
        "width_mm",
        "height_mm",
        "weight_kg",
        "is_remnant",
        "notes",
    )


@admin.register(GoodsReceipt)
class GoodsReceiptAdmin(TimestampAdminMixin, ModelAdmin, SimpleHistoryAdmin):
    list_display = (
        "number",
        "receipt_date",
        "project",
        "work_order",
        "storekeeper",
        "status",
    )
    list_filter = ("status", "receipt_date", "project")
    search_fields = ("number", "notes")
    readonly_fields = ("created_at", "posted_at")
    autocomplete_fields = ("project", "work_order", "storekeeper", "created_by")
    inlines = [GoodsReceiptLineInline]
    fieldsets = (
        (
            None,
            {
                "fields": (
                    "number",
                    "receipt_date",
                    "project",
                    "work_order",
                    "storekeeper",
                    "status",
                    "notes",
                )
            },
        ),
        ("Системне", {"fields": ("created_by", "created_at", "posted_at")}),
    )
    list_per_page = 50
