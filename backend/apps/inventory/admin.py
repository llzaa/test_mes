from __future__ import annotations

from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.utils.html import format_html
from simple_history.admin import SimpleHistoryAdmin
from unfold.admin import ModelAdmin, TabularInline

from apps.common.admin import TimestampAdminMixin, TimestampInlineMixin
from apps.inventory.models import (
    MaterialStockItem,
    MaterialStockLot,
    StockItem,
    StockReceipt,
    StockReceiptLine,
    StockReceiptNumberSequence,
)
from apps.inventory.services import (
    delete_draft_receipt,
    post_receipt,
    soft_delete_material_stock_item,
    soft_delete_stock_item,
    unpost_receipt,
)


class StockReceiptLineInline(TimestampInlineMixin, TabularInline):
    model = StockReceiptLine
    extra = 0
    autocomplete_fields = ["material", "part", "assembly"]
    fields = ["material", "part", "assembly", "quantity", "length_mm", "weight_kg", "notes"]


@admin.register(StockReceipt)
class StockReceiptAdmin(TimestampAdminMixin, ModelAdmin, SimpleHistoryAdmin):
    list_display = [
        "number",
        "title",
        "project",
        "destination_warehouse",
        "document_number",
        "document_date",
        "status_badge",
        "posted_at",
        "created_at",
    ]
    list_filter = ["status", "project", "destination_warehouse"]
    search_fields = ["number", "title", "document_number"]
    date_hierarchy = "document_date"
    readonly_fields = [
        "number",
        "status",
        "posted_at",
        "created_by",
        "created_at",
        "created_items_summary",
    ]
    list_select_related = ["project", "destination_warehouse", "created_by"]
    autocomplete_fields = ["destination_warehouse"]
    ordering = ["-created_at"]
    inlines = [StockReceiptLineInline]
    actions = ["admin_action_post", "admin_action_unpost"]

    @admin.display(description="Статус", ordering="status")
    def status_badge(self, obj):
        colors = {
            StockReceipt.Status.DRAFT: "#6b7280",
            StockReceipt.Status.POSTED: "#10b981",
        }
        color = colors.get(obj.status, "#6b7280")
        return format_html(
            '<span style="padding:3px 10px;border-radius:4px;'
            'background:{};color:white;font-weight:600;">{}</span>',
            color,
            obj.get_status_display(),
        )

    @admin.display(description="Створені одиниці")
    def created_items_summary(self, obj):
        if obj is None or obj.pk is None or obj.status == StockReceipt.Status.DRAFT:
            return "—"
        items_created = 0
        items_active = 0
        items_deleted = 0
        for line in obj.lines.all():
            for lot in line.created_material_lots.all():
                items_created += 1
                if lot.is_deleted:
                    items_deleted += 1
                else:
                    items_active += 1
            for lot in line.created_stock_items.all():
                items_created += 1
                if lot.is_deleted:
                    items_deleted += 1
                else:
                    items_active += 1
        return format_html(
            "<pre style='font-size:13px'>Всього: {c} / активних: {a} / видалених: {d}</pre>",
            c=items_created,
            a=items_active,
            d=items_deleted,
        )

    def get_readonly_fields(self, request, obj=None):
        base = list(super().get_readonly_fields(request, obj))
        if obj and obj.status != StockReceipt.Status.DRAFT:
            base += [
                "title",
                "document_number",
                "document_date",
                "notes",
                "project",
                "destination_warehouse",
            ]
        return base

    def delete_model(self, request, obj):
        delete_draft_receipt(obj, request.user)

    def delete_queryset(self, request, queryset):
        for obj in queryset:
            delete_draft_receipt(obj, request.user)

    @admin.action(description="Провести виділені")
    def admin_action_post(self, request, queryset):
        for r in queryset.filter(status=StockReceipt.Status.DRAFT):
            try:
                post_receipt(r, request.user)
                self.message_user(request, f"Проведено: {r}", level=messages.SUCCESS)
            except ValidationError as e:
                self.message_user(request, f"{r}: {e}", level=messages.ERROR)

    @admin.action(description="Розпровести виділені")
    def admin_action_unpost(self, request, queryset):
        for r in queryset.filter(status=StockReceipt.Status.POSTED):
            try:
                unpost_receipt(r, request.user)
                self.message_user(request, f"Розпроведено: {r}", level=messages.SUCCESS)
            except ValidationError as e:
                self.message_user(request, f"{r}: {e}", level=messages.ERROR)


@admin.register(StockReceiptLine)
class StockReceiptLineAdmin(TimestampAdminMixin, ModelAdmin, SimpleHistoryAdmin):
    list_display = ["receipt", "material", "part", "assembly", "quantity", "length_mm", "weight_kg"]
    list_filter = ["receipt__project"]
    search_fields = ["notes", "material__code", "part__code", "assembly__code"]
    autocomplete_fields = ["receipt", "material", "part", "assembly"]
    list_select_related = ["receipt", "material", "part", "assembly"]


@admin.register(MaterialStockLot)
class MaterialStockLotAdmin(TimestampAdminMixin, ModelAdmin, SimpleHistoryAdmin):
    """Admin for aggregated raw stock (Phase 11.5)."""

    list_display = [
        "id",
        "project",
        "material",
        "quantity",
        "length_mm",
        "weight_kg",
        "origin",
        "is_deleted",
    ]
    list_filter = ["origin", "is_deleted", "project"]
    search_fields = ["id", "material__code", "notes"]
    list_select_related = ["project", "material", "receipt_line"]
    autocomplete_fields = ["project", "material"]
    ordering = ["-created_at"]
    readonly_fields = [
        "project",
        "material",
        "origin",
        "receipt_line",
        "is_deleted",
        "deleted_at",
        "created_at",
        "updated_at",
    ]


@admin.register(MaterialStockItem)
class MaterialStockItemAdmin(TimestampAdminMixin, ModelAdmin, SimpleHistoryAdmin):
    """Admin for remnant MSIs (post-Phase 11.5: only remnants, no raw)."""

    list_display = [
        "id",
        "project",
        "material",
        "status",
        "origin",
        "length_mm",
        "weight_kg",
        "is_deleted",
    ]
    list_filter = ["status", "origin", "is_deleted", "project"]
    search_fields = ["id", "material__code", "notes"]
    list_select_related = ["project", "material", "source_work_order"]
    ordering = ["-created_at"]
    readonly_fields = [
        "project",
        "material",
        "origin",
        "source_work_order",
        "source_goods_receipt_line",
        "status",
        "is_deleted",
        "deleted_at",
        "created_at",
        "updated_at",
    ]

    def delete_model(self, request, obj):
        soft_delete_material_stock_item(obj, request.user, reason="admin delete")

    def delete_queryset(self, request, queryset):
        for obj in queryset.filter(is_deleted=False):
            soft_delete_material_stock_item(obj, request.user, reason="admin bulk delete")


@admin.register(StockItem)
class StockItemAdmin(TimestampAdminMixin, ModelAdmin, SimpleHistoryAdmin):
    list_display = [
        "id",
        "project",
        "item_kind",
        "part",
        "assembly",
        "status",
        "origin",
        "is_deleted",
    ]
    list_filter = ["item_kind", "status", "origin", "is_deleted", "project"]
    search_fields = ["id", "part__code", "assembly__code"]
    list_select_related = ["project", "part", "assembly", "receipt_line"]
    ordering = ["-created_at"]
    readonly_fields = [
        "project",
        "item_kind",
        "part",
        "assembly",
        "origin",
        "receipt_line",
        "status",
        "is_deleted",
        "deleted_at",
        "created_at",
        "updated_at",
    ]

    def delete_model(self, request, obj):
        soft_delete_stock_item(obj, request.user, reason="admin delete")

    def delete_queryset(self, request, queryset):
        for obj in queryset.filter(is_deleted=False):
            soft_delete_stock_item(obj, request.user, reason="admin bulk delete")


@admin.register(StockReceiptNumberSequence)
class StockReceiptNumberSequenceAdmin(TimestampAdminMixin, ModelAdmin):
    list_display = ["project", "next_number", "updated_at"]
    list_filter = ["project"]
    search_fields = ["project__code"]
    readonly_fields = ["project", "next_number", "updated_at"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
