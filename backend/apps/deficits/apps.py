from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class DeficitsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.deficits"
    verbose_name = _("Дефіцити")
