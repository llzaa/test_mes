"""Спільні admin-міксини.

`TimestampAdminMixin` / `TimestampInlineMixin` уніфіковано показують
`created_at` / `updated_at` у адмінці скрізь, де модель має ці поля:
- у списку (`list_display`),
- як readonly у формі,
- окремим згорнутим fieldset на сторінці деталей (для ModelAdmin).

Міксини — no-op для моделей без цих полів, тож їх безпечно додавати
до будь-якого admin/inline-класу. Реальна база (unfold `ModelAdmin` /
`TabularInline`) надає методи, які тут викликаються через `super()`;
`type: ignore[misc]` — бо у самому mixin-і базою є лише `object`.
"""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

_TIMESTAMP_FIELDS = ("created_at", "updated_at")


class _TimestampFieldsMixin:
    def _timestamp_fields(self) -> tuple[str, ...]:
        model_fields = {f.name for f in self.model._meta.get_fields()}  # type: ignore[attr-defined]
        return tuple(f for f in _TIMESTAMP_FIELDS if f in model_fields)

    def get_readonly_fields(self, request, obj=None):
        base = list(super().get_readonly_fields(request, obj))  # type: ignore[misc]
        for f in self._timestamp_fields():
            if f not in base:
                base.append(f)
        return base


class TimestampAdminMixin(_TimestampFieldsMixin):
    """Для `ModelAdmin`: timestamps у list_display + readonly + окремий fieldset."""

    def get_list_display(self, request):
        base = list(super().get_list_display(request))  # type: ignore[misc]
        for f in self._timestamp_fields():
            if f not in base:
                base.append(f)
        return base

    def get_fieldsets(self, request, obj=None):
        fieldsets = super().get_fieldsets(request, obj)  # type: ignore[misc]
        ts = self._timestamp_fields()
        # На сторінці створення (obj is None) auto_now-полів ще нема — не чіпаємо.
        if not ts or obj is None:
            return fieldsets
        shown: set[str] = set()
        for _name, opts in fieldsets:
            for field in opts.get("fields", ()) or ():
                # `fields` може містити вкладені групи (str або послідовність str).
                if isinstance(field, str):
                    shown.add(field)
                else:
                    shown.update(field)
        missing = tuple(f for f in ts if f not in shown)
        if not missing:
            return fieldsets
        return [*fieldsets, (_("Системні дати"), {"fields": missing, "classes": ("collapse",)})]


class TimestampInlineMixin(_TimestampFieldsMixin):
    """Для inline: timestamps readonly + додані у `fields` (показ як колонки)."""

    def get_fields(self, request, obj=None):
        base = list(super().get_fields(request, obj))  # type: ignore[misc]
        for f in self._timestamp_fields():
            if f not in base:
                base.append(f)
        return base
