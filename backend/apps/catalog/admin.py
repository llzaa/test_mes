from __future__ import annotations

from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin
from unfold.admin import ModelAdmin

from apps.catalog.models import Material
from apps.common.admin import TimestampAdminMixin


@admin.register(Material)
class MaterialAdmin(TimestampAdminMixin, ModelAdmin, SimpleHistoryAdmin):
    list_display = ("code", "name", "profile", "steel_grade", "default_unit", "is_active")
    list_filter = ("is_active", "profile", "steel_grade")
    search_fields = ("code", "name", "profile", "steel_grade")
    readonly_fields = ("created_at", "updated_at")
    autocomplete_fields = ("default_unit", "group")
    fieldsets = (
        (None, {"fields": ("code", "name", "is_active", "notes")}),
        ("Сортамент", {"fields": ("profile", "steel_grade")}),
        ("Каталог", {"fields": ("default_unit", "group")}),
        ("Системне", {"fields": ("created_at", "updated_at")}),
    )
    list_per_page = 50
