"""Гарантує, що admin показує `created_at`/`updated_at` СКРІЗЬ, де поле є.

Ітерує всі зареєстровані ModelAdmin: якщо модель має timestamp-поле, воно
має бути у `list_display` та `readonly_fields`; на сторінці деталей —
у якомусь fieldset.
"""

from __future__ import annotations

import pytest
from django.contrib import admin as dj_admin
from django.test import RequestFactory

from apps.common.admin import TimestampAdminMixin
from apps.core.models import User

_TS = ("created_at", "updated_at")

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_request():
    user = User.objects.create_superuser(
        tab_no="ADM-TS", email="adm-ts@mes.local", password="pw", last_name="Адмін"
    )
    req = RequestFactory().get("/")
    req.user = user
    return req


def test_all_model_admins_show_timestamps_in_list_and_readonly(admin_request):
    failures: list[str] = []
    for model, model_admin in dj_admin.site._registry.items():
        model_fields = {f.name for f in model._meta.get_fields()}
        present = [ts for ts in _TS if ts in model_fields]
        if not present:
            continue
        list_display = list(model_admin.get_list_display(admin_request))
        readonly = list(model_admin.get_readonly_fields(admin_request))
        for ts in present:
            if ts not in list_display:
                failures.append(f"{model.__name__}: {ts} відсутнє у list_display")
            if ts not in readonly:
                failures.append(f"{model.__name__}: {ts} відсутнє у readonly_fields")
    assert not failures, failures


def test_timestamp_admins_render_fields_in_detail_fieldsets(admin_request):
    """На сторінці деталей timestamp-поля мають бути у якомусь fieldset."""
    failures: list[str] = []
    for model, model_admin in dj_admin.site._registry.items():
        if not isinstance(model_admin, TimestampAdminMixin):
            continue
        model_fields = {f.name for f in model._meta.get_fields()}
        present = [ts for ts in _TS if ts in model_fields]
        if not present:
            continue
        obj = model._default_manager.first()
        fieldsets = model_admin.get_fieldsets(admin_request, obj=obj)
        shown: set[str] = set()
        for _name, opts in fieldsets:
            shown.update(opts.get("fields", ()) or ())
        for ts in present:
            if ts not in shown:
                failures.append(f"{model.__name__}: {ts} не показано на деталях")
    assert not failures, failures
