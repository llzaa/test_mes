from __future__ import annotations

from django import forms
from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from simple_history.admin import SimpleHistoryAdmin
from unfold.admin import ModelAdmin, TabularInline
from unfold.widgets import UnfoldAdminSelect2MultipleWidget

from apps.common.admin import TimestampAdminMixin, TimestampInlineMixin
from apps.workorders.models import (
    MaterialIssueNote,
    MaterialIssueNoteLine,
    Operation,
    ProductionReport,
    ProductionReportLine,
    WorkOrder,
    WorkOrderCutPlanLine,
    WorkOrderCutPlanPlacement,
    WorkOrderIssueLine,
    WorkOrderNumberSequence,
    WorkOrderOutputLine,
    WorkOrderStatus,
    WorkOrderTaskLine,
    WorkOrderType,
)
from apps.workorders.services.numbering import allocate_work_order_number
from apps.workorders.services.state import (
    post_work_order,
    unpost_work_order,
)

# ============ Catalogs ============


class OperationAdminForm(forms.ModelForm):
    """Render Operation.work_order_types (a Postgres ArrayField of choices)
    as a Select2 multi-select dropdown.
    """

    work_order_types = forms.MultipleChoiceField(
        choices=WorkOrderType.choices,
        widget=UnfoldAdminSelect2MultipleWidget,
        label=_("Типи нарядів"),
        help_text=_("Оберіть типи нарядів, у яких ця операція може використовуватись."),
    )

    class Meta:
        model = Operation
        fields = "__all__"  # noqa: DJ007 — admin form mirrors entire Operation model


@admin.register(Operation)
class OperationAdmin(TimestampAdminMixin, ModelAdmin, SimpleHistoryAdmin):
    form = OperationAdminForm
    list_display = ["code", "name", "types_display", "is_active"]
    list_filter = ["is_active"]
    search_fields = ["code", "name"]
    readonly_fields = ["created_at", "updated_at"]

    @admin.display(description=_("Типи нарядів"))
    def types_display(self, obj):
        labels = dict(WorkOrderType.choices)
        return ", ".join(str(labels.get(t, t)) for t in obj.work_order_types)


@admin.register(WorkOrderNumberSequence)
class WorkOrderNumberSequenceAdmin(TimestampAdminMixin, ModelAdmin):
    list_display = ["project", "work_order_type", "next_number", "updated_at"]
    list_filter = ["work_order_type"]
    search_fields = ["project__code"]
    readonly_fields = ["project", "work_order_type", "next_number", "updated_at"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


# ============ WorkOrder inlines ============


class WorkOrderTaskLineInline(TimestampInlineMixin, TabularInline):
    model = WorkOrderTaskLine
    extra = 0
    autocomplete_fields = ["part", "assembly", "operation"]
    fields = [
        "part",
        "assembly",
        "quantity",
        "operation",
        "norm_hours_per_unit",
        "line_status",
        "store_transfer_quantity",
        "notes",
    ]


class WorkOrderIssueLineInline(TimestampInlineMixin, TabularInline):
    model = WorkOrderIssueLine
    extra = 0
    autocomplete_fields = ["material_stock_lot", "material_stock_item", "stock_item"]
    fields = [
        "material_stock_lot",
        "material_stock_item",
        "stock_item",
        "quantity",
        "actual_quantity",
        "notes",
    ]


class WorkOrderOutputLineInline(TimestampInlineMixin, TabularInline):
    model = WorkOrderOutputLine
    extra = 0
    autocomplete_fields = ["part", "assembly", "storekeeper"]
    fields = ["part", "assembly", "quantity", "actual_quantity", "storekeeper", "notes"]


class WorkOrderCutPlanLineInline(TimestampInlineMixin, TabularInline):
    """Read-only inline показує cut plan у WorkOrderAdmin change view."""

    model = WorkOrderCutPlanLine
    extra = 0
    can_delete = False
    show_change_link = True
    fields = [
        "sort_order",
        "source_material_stock_lot",
        "source_material_stock_item",
        "source_length_mm",
        "segment_length_mm",
        "remnant_length_mm",
        "scrap_length_mm",
    ]
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(WorkOrder)
class WorkOrderAdmin(TimestampAdminMixin, ModelAdmin, SimpleHistoryAdmin):
    list_display = [
        "number",
        "work_order_type",
        "status_badge",
        "project",
        "work_date",
        "created_by",
        "posted_at",
    ]
    list_filter = ["work_order_type", "status", "project"]
    search_fields = ["number", "notes"]
    list_select_related = ["project", "created_by"]
    autocomplete_fields = ["project"]
    inlines = [
        WorkOrderTaskLineInline,
        WorkOrderIssueLineInline,
        WorkOrderOutputLineInline,
        WorkOrderCutPlanLineInline,
    ]
    readonly_fields = [
        "number",
        "status",
        "posted_at",
        "created_by",
        "created_at",
    ]
    actions = ["admin_action_post", "admin_action_unpost"]
    date_hierarchy = "work_date"
    ordering = ["-work_date", "-id"]

    fieldsets = (
        (
            None,
            {
                "fields": (
                    "number",
                    "project",
                    "work_order_type",
                    "status",
                    "work_date",
                    "notes",
                )
            },
        ),
        (
            _("Параметри різання"),
            {
                "fields": ("kerf_mm", "remnant_threshold_mm", "allow_join_from_two"),
                "classes": ("collapse",),
            },
        ),
        (
            _("Аудит"),
            {
                "fields": (
                    "posted_at",
                    "created_by",
                    "created_at",
                )
            },
        ),
    )

    def get_readonly_fields(self, request, obj=None):
        base = list(super().get_readonly_fields(request, obj))
        if obj is None:
            return base
        if obj.status != WorkOrderStatus.DRAFT:
            base += [
                "project",
                "work_order_type",
                "work_date",
                "kerf_mm",
                "remnant_threshold_mm",
                "allow_join_from_two",
            ]
        if obj.status == WorkOrderStatus.POSTED:
            base += ["notes"]
        return base

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.status != WorkOrderStatus.DRAFT:
            return False
        return super().has_delete_permission(request, obj)

    def save_model(self, request, obj, form, change):
        if not change:
            if not obj.number:
                obj.number = allocate_work_order_number(
                    obj.project,
                    obj.work_order_type,
                )
            if not obj.created_by_id:
                obj.created_by = request.user
        super().save_model(request, obj, form, change)

    @admin.action(description=_("Провести наряди"))
    def admin_action_post(self, request, queryset):
        for wo in queryset.filter(status=WorkOrderStatus.DRAFT):
            try:
                post_work_order(wo, request.user)
                self.message_user(request, f"Проведено: {wo.number}", level=messages.SUCCESS)
            except ValidationError as e:
                self.message_user(request, f"{wo.number}: {e}", level=messages.ERROR)

    @admin.action(description=_("Розпровести наряди"))
    def admin_action_unpost(self, request, queryset):
        for wo in queryset.filter(status=WorkOrderStatus.POSTED):
            try:
                unpost_work_order(wo, request.user)
                self.message_user(request, f"Розпроведено: {wo.number}", level=messages.SUCCESS)
            except ValidationError as e:
                self.message_user(request, f"{wo.number}: {e}", level=messages.ERROR)

    @admin.display(description=_("Статус"), ordering="status")
    def status_badge(self, obj):
        colors = {
            WorkOrderStatus.DRAFT: "#6b7280",
            WorkOrderStatus.POSTED: "#10b981",
        }
        color = colors.get(obj.status, "#6b7280")
        return format_html(
            '<span style="padding:3px 10px;border-radius:4px;'
            'background:{};color:white;font-weight:600;">{}</span>',
            color,
            obj.get_status_display(),
        )


# ============ Line standalone admins ============


@admin.register(WorkOrderTaskLine)
class WorkOrderTaskLineAdmin(TimestampAdminMixin, ModelAdmin, SimpleHistoryAdmin):
    list_display = ["work_order", "part", "assembly", "quantity", "operation", "line_status"]
    list_filter = ["line_status", "work_order__work_order_type", "operation"]
    search_fields = ["work_order__number", "part__code", "assembly__code"]
    list_select_related = ["work_order", "part", "assembly", "operation"]
    autocomplete_fields = ["work_order", "part", "assembly", "operation"]


@admin.register(WorkOrderIssueLine)
class WorkOrderIssueLineAdmin(TimestampAdminMixin, ModelAdmin, SimpleHistoryAdmin):
    list_display = [
        "work_order",
        "material_stock_lot",
        "material_stock_item",
        "stock_item",
        "quantity",
        "actual_quantity",
    ]
    list_filter = ["work_order__work_order_type", "work_order__status"]
    search_fields = ["work_order__number"]
    list_select_related = [
        "work_order",
        "material_stock_lot",
        "material_stock_item",
        "stock_item",
    ]
    autocomplete_fields = [
        "work_order",
        "material_stock_lot",
        "material_stock_item",
        "stock_item",
    ]


@admin.register(WorkOrderOutputLine)
class WorkOrderOutputLineAdmin(TimestampAdminMixin, ModelAdmin, SimpleHistoryAdmin):
    list_display = [
        "work_order",
        "part",
        "assembly",
        "quantity",
        "actual_quantity",
        "storekeeper",
    ]
    list_filter = ["work_order__work_order_type", "work_order__status"]
    search_fields = ["work_order__number", "part__code", "assembly__code"]
    list_select_related = ["work_order", "part", "assembly", "storekeeper"]
    autocomplete_fields = ["work_order", "part", "assembly", "storekeeper"]


# ============ Cut plan (read-only) ============


class WorkOrderCutPlanPlacementInline(TimestampInlineMixin, TabularInline):
    """Read-only placements inline на WorkOrderCutPlanLineAdmin."""

    model = WorkOrderCutPlanPlacement
    extra = 0
    can_delete = False
    show_change_link = False
    fields = [
        "sort_order",
        "part",
        "part_length_mm",
        "is_join_segment",
        "task_line",
        "output_line",
    ]
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(WorkOrderCutPlanLine)
class WorkOrderCutPlanLineAdmin(TimestampAdminMixin, ModelAdmin):
    list_display = [
        "work_order",
        "sort_order",
        "task_line",
        "output_line",
        "source_material_stock_lot",
        "source_material_stock_item",
        "segment_length_mm",
        "remnant_length_mm",
    ]
    list_filter = ["work_order__status", "work_order__project"]
    list_select_related = [
        "work_order",
        "task_line",
        "output_line",
        "source_material_stock_lot",
        "source_material_stock_item",
    ]
    readonly_fields = [f.name for f in WorkOrderCutPlanLine._meta.fields]
    inlines = [WorkOrderCutPlanPlacementInline]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(WorkOrderCutPlanPlacement)
class WorkOrderCutPlanPlacementAdmin(TimestampAdminMixin, ModelAdmin):
    list_display = ["cut_plan_line", "sort_order", "part", "part_length_mm", "is_join_segment"]
    readonly_fields = [f.name for f in WorkOrderCutPlanPlacement._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


# ============ Material Issue Note ============


class MaterialIssueNoteLineInline(TimestampInlineMixin, TabularInline):
    model = MaterialIssueNoteLine
    extra = 0
    fields = [
        "material_stock_lot",
        "material_stock_item",
        "stock_item",
        "qty_issued",
        "lot_substituted",
        "substitution_reason",
        "notes",
    ]


@admin.register(MaterialIssueNote)
class MaterialIssueNoteAdmin(TimestampAdminMixin, ModelAdmin):
    list_display = [
        "number",
        "work_order",
        "source_warehouse",
        "issue_date",
        "storekeeper",
        "recipient",
        "status",
        "posted_at",
    ]
    list_filter = ["status", "issue_date", "source_warehouse"]
    search_fields = ["number", "work_order__number"]
    readonly_fields = ["created_at", "posted_at"]
    list_select_related = ["work_order", "source_warehouse", "storekeeper", "recipient"]
    autocomplete_fields = ["source_warehouse"]
    inlines = [MaterialIssueNoteLineInline]


# ============ Production Report ============


class ProductionReportLineInline(TimestampInlineMixin, TabularInline):
    model = ProductionReportLine
    extra = 0
    fields = [
        "task_line",
        "produced_qty",
        "hours_spent",
        "material_consumed_qty",
        "consumed_from_lot",
        "notes",
    ]


@admin.register(ProductionReport)
class ProductionReportAdmin(TimestampAdminMixin, ModelAdmin):
    list_display = [
        "number",
        "work_order",
        "shift_date",
        "created_by",
        "status",
        "posted_at",
        "reversal_of",
    ]
    list_filter = ["status", "shift_date"]
    search_fields = ["number", "work_order__number"]
    readonly_fields = ["created_at", "posted_at"]
    inlines = [ProductionReportLineInline]
