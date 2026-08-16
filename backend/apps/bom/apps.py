from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class BomConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.bom"
    verbose_name = _("Структура виробу")
