from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import Group
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from simple_history.admin import SimpleHistoryAdmin
from unfold.admin import ModelAdmin

from apps.common.admin import TimestampAdminMixin
from apps.core.admin_forms import UserAdminAddForm, UserAdminChangeForm
from apps.core.models import Position, User

admin.site.unregister(Group)

admin.site.site_header = "Виробнича система"
admin.site.site_title = "MES"
admin.site.index_title = "Керування"


@admin.register(User)
class UserAdmin(TimestampAdminMixin, BaseUserAdmin, ModelAdmin, SimpleHistoryAdmin):
    ordering = ["tab_no"]
    list_display = [
        "tab_no",
        "full_name",
        "email",
        "position",
        "is_staff",
        "is_active",
        "is_superuser",
        "date_joined",
    ]
    list_filter = [
        "position",
        "is_staff",
        "is_superuser",
        "is_active",
    ]
    list_select_related = ["position"]
    search_fields = [
        "tab_no",
        "email",
        "full_name",
        "last_name",
        "first_name",
        "patronymic",
    ]
    readonly_fields = ["date_joined", "last_login", "password_status"]
    autocomplete_fields = ["position"]
    filter_horizontal = ()
    form = UserAdminChangeForm
    fieldsets = (
        (
            "ПІБ",
            {"fields": ("last_name", "first_name", "patronymic")},
        ),
        (
            "Робота",
            {"fields": ("tab_no", "position", "notes")},
        ),
        (
            "Доступ до системи",
            {
                "fields": ("email", "password_status", "new_password1", "new_password2"),
                "description": _(
                    "Email і пароль потрібні тільки для майстрів та адміністраторів. "
                    "Робітники без доступу можуть лишатись без email/пароля."
                ),
            },
        ),
        (
            "Дозволи",
            {"fields": ("is_active", "is_staff", "is_superuser")},
        ),
        (
            "Системні дати",
            {
                "classes": ("collapse",),
                "fields": ("last_login", "date_joined"),
            },
        ),
    )

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == "is_active":
            kwargs["label"] = _("Активний працівник")
            kwargs["help_text"] = _(
                "Неактивні не з'являються у списках виконавців нарядів. "
                "Зніміть галочку замість видалення запису."
            )
        elif db_field.name == "is_staff":
            kwargs["label"] = _("Адміністратор")
            kwargs["help_text"] = _(
                "Дозволяє входити в адмінку та редагувати каталог / BOM / "
                "приймання. Без галочки — оператор: тільки наряди й видача стоку."
            )
        elif db_field.name == "is_superuser":
            kwargs["label"] = _("Суперкористувач")
            kwargs["help_text"] = _("Має всі дозволи без обмежень. Призначайте обережно.")
        return super().formfield_for_dbfield(db_field, request, **kwargs)

    @admin.display(description=_("Статус пароля"))
    def password_status(self, obj):
        if obj is None or obj.pk is None:
            return "—"
        if obj.has_usable_password():
            return format_html(
                '<span class="inline-flex items-center gap-1 rounded-default '
                "bg-green-100 px-2 py-1 text-xs font-medium text-green-700 "
                'dark:bg-green-900 dark:text-green-200">{}</span>',
                _("Пароль встановлено"),
            )
        return format_html(
            '<span class="inline-flex items-center gap-1 rounded-default '
            "bg-amber-100 px-2 py-1 text-xs font-medium text-amber-700 "
            'dark:bg-amber-900 dark:text-amber-200">{}</span> '
            '<span class="text-xs text-base-500 ml-2">{}</span>',
            _("Пароль не встановлено"),
            _("користувач не може увійти"),
        )

    add_form = UserAdminAddForm
    add_fieldsets = (
        (
            "Працівник",
            {
                "classes": ("wide",),
                "fields": (
                    "tab_no",
                    "last_name",
                    "first_name",
                    "patronymic",
                    "position",
                    "notes",
                ),
            },
        ),
        (
            "Доступ до системи (опційно)",
            {
                "classes": ("wide",),
                "description": (
                    "Заповніть email і пароль для майстрів та адміністраторів. "
                    "Залиште порожнім для робітників без логіну — пізніше "
                    "облікові дані можна додати через редагування."
                ),
                "fields": ("email", "password1", "password2"),
            },
        ),
        (
            "Дозволи",
            {
                "classes": ("collapse",),
                "fields": ("is_active", "is_staff", "is_superuser"),
            },
        ),
    )


@admin.register(Position)
class PositionAdmin(TimestampAdminMixin, ModelAdmin, SimpleHistoryAdmin):
    list_display = ["code", "name", "is_active"]
    list_filter = ["is_active"]
    search_fields = ["code", "name"]
    ordering = ["code"]
