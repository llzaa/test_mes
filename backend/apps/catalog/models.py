from __future__ import annotations

from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _
from simple_history.models import HistoricalRecords

if TYPE_CHECKING:
    from django.utils.functional import _StrPromise


class Material(models.Model):
    code = models.CharField(_("Код"), max_length=64, unique=True)
    name = models.CharField(_("Найменування"), max_length=255)
    profile = models.CharField(_("Профіль"), max_length=64, blank=True, default="")
    steel_grade = models.CharField(_("Марка сталі"), max_length=32, blank=True, default="")
    default_unit = models.ForeignKey(
        "bom.UnitOfMeasure",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="global_materials",
        verbose_name=_("Базова одиниця виміру"),
    )
    group = models.ForeignKey(
        "bom.NomenclatureGroup",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="global_materials",
        verbose_name=_("Група номенклатури (глобальна)"),
    )
    notes = models.TextField(_("Коментар"), blank=True, default="")
    is_active = models.BooleanField(_("Активний"), default=True)
    created_at = models.DateTimeField(_("Створено"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Оновлено"), auto_now=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ["code"]
        verbose_name = _("Матеріал")
        verbose_name_plural = _("Матеріали")

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def clean(self) -> None:
        super().clean()
        errors: dict[str, list[str | _StrPromise]] = {}
        if not self.name:
            errors.setdefault("name", []).append(_("Це поле обов'язкове."))
        if self.group_id is not None:
            assert self.group is not None  # FK loaded with group_id
            if self.group.project_id is not None:
                errors.setdefault("group", []).append(
                    _(
                        "Глобальний матеріал має використовувати тільки глобальну групу (project=NULL)."
                    )
                )
        if errors:
            raise ValidationError(errors)
