from __future__ import annotations

from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils.translation import gettext_lazy as _
from simple_history.models import HistoricalRecords

if TYPE_CHECKING:
    from django.utils.functional import _StrPromise


class Project(models.Model):
    code = models.CharField(_("Код"), max_length=64, unique=True)
    name = models.CharField(_("Назва"), max_length=255)
    customer_name = models.CharField(_("Замовник"), max_length=255, blank=True, default="")
    notes = models.TextField(_("Примітка"), blank=True, default="")
    is_active = models.BooleanField(_("Активний"), default=True)
    created_at = models.DateTimeField(_("Створено"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Оновлено"), auto_now=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ["code"]
        verbose_name = _("Проєкт")
        verbose_name_plural = _("Проєкти")

    def __str__(self) -> str:
        return self.name


class UnitOfMeasure(models.Model):
    code = models.CharField(_("Код"), max_length=16, unique=True, blank=True)
    name = models.CharField(_("Найменування"), max_length=64)
    short_name = models.CharField(_("Скорочення"), max_length=8)
    is_active = models.BooleanField(_("Активна"), default=True)
    created_at = models.DateTimeField(_("Створено"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Оновлено"), auto_now=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ["short_name"]
        verbose_name = _("Одиниця виміру")
        verbose_name_plural = _("Одиниці виміру")

    def __str__(self) -> str:
        return f"{self.short_name} ({self.name})"

    @transaction.atomic
    def save(self, *args, **kwargs):
        if not self.code:
            from django.db.models import Max

            max_pk = UnitOfMeasure.objects.aggregate(m=Max("pk"))["m"] or 0
            self.code = f"U-{max_pk + 1}"
        return super().save(*args, **kwargs)


class NomenclatureGroup(models.Model):
    project = models.ForeignKey(
        Project,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="nomenclature_groups",
        verbose_name=_("Проєкт"),
    )
    parent = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="children",
        verbose_name=_("Батьківська група"),
    )
    code = models.CharField(_("Код"), max_length=64)
    name = models.CharField(_("Найменування"), max_length=255)
    is_active = models.BooleanField(_("Активна"), default=True)
    created_at = models.DateTimeField(_("Створено"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Оновлено"), auto_now=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ["project", "code"]
        verbose_name = _("Група номенклатури")
        verbose_name_plural = _("Групи номенклатури")
        constraints = [
            models.UniqueConstraint(
                fields=["project", "parent", "code"],
                name="nomgroup_uniq_project_parent_code",
            ),
        ]
        indexes = [
            models.Index(fields=["project", "parent"], name="nomgroup_proj_parent_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def clean(self) -> None:
        super().clean()
        # 4-case parent-project compatibility:
        #   parent.project=NULL + self.project=NULL → OK (both global)
        #   parent.project=X    + self.project=X    → OK (same project)
        #   parent.project=NULL + self.project=X    → FAIL (global parent → project child)
        #   parent.project=X    + self.project=NULL → FAIL (project parent → global child)
        if self.parent_id is not None and self.parent is not None:
            parent_project_id = self.parent.project_id
            self_project_id = self.project_id
            if parent_project_id != self_project_id:
                raise ValidationError(
                    {
                        "parent": _(
                            "Батьківська група має бути з того самого scope: "
                            "глобальна група лише під глобальним батьком, проектна — під проектним того ж проєкту."
                        )
                    }
                )
        if self.pk and self._creates_cycle():
            raise ValidationError({"parent": _("Групи не можуть утворювати цикл.")})
        # Manual unique check (NULL-aware): same-code siblings under same parent
        # within the same project namespace (project may itself be NULL for global).
        # Postgres treats NULL as distinct, so the DB-level UniqueConstraint
        # (project, parent, code) cannot catch two global root groups with the
        # same code; enforce the invariant manually here.
        if self.code:
            qs = type(self)._default_manager.filter(
                parent=self.parent,
                code=self.code,
            )
            if self.project_id is not None:
                qs = qs.filter(project_id=self.project_id)
            else:
                qs = qs.filter(project__isnull=True)
            if self.pk:
                qs = qs.exclude(pk=self.pk)
            if qs.exists():
                raise ValidationError({"code": _("Група з таким кодом вже існує на цьому рівні.")})

    def _creates_cycle(self) -> bool:
        seen: set[int] = {self.pk}
        node = self.parent
        while node is not None:
            if node.pk in seen:
                return True
            seen.add(node.pk)
            node = node.parent
        return False

    @property
    def depth(self) -> int:
        d = 0
        node = self.parent
        while node is not None:
            d += 1
            node = node.parent
        return d


class ProjectDrawingFile(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="drawing_files")
    name = models.CharField(_("Назва"), max_length=255)
    pdf = models.FileField(_("PDF"), upload_to="drawings/%Y/%m/")
    page_count = models.PositiveIntegerField(_("Кількість сторінок"), null=True, blank=True)
    uploaded_at = models.DateTimeField(_("Завантажено"), auto_now_add=True)
    uploaded_by = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        related_name="uploaded_drawing_files",
        null=True,
        blank=True,
        verbose_name=_("Хто завантажив"),
    )

    history = HistoricalRecords()

    class Meta:
        ordering = ["uploaded_at"]
        verbose_name = _("Файл креслень")
        verbose_name_plural = _("Файли креслень")

    def __str__(self) -> str:
        return self.name


class DrawingSheet(models.Model):
    file = models.ForeignKey(ProjectDrawingFile, on_delete=models.CASCADE, related_name="sheets")
    sheet_no = models.CharField(_("Аркуш"), max_length=64)
    pdf_page_number = models.PositiveIntegerField(_("Сторінка PDF"))
    preview_image_path = models.CharField(_("Шлях до preview"), max_length=512)
    created_at = models.DateTimeField(_("Створено"), auto_now_add=True)

    class Meta:
        ordering = ["file", "pdf_page_number"]
        verbose_name = _("Аркуш креслення")
        verbose_name_plural = _("Аркуші креслень")
        constraints = [
            models.UniqueConstraint(
                fields=["file", "sheet_no"],
                name="drawingsheet_unique_file_sheet",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.file.name} #{self.sheet_no}"


class BomImportRun(models.Model):
    """One accepted JSON import: what arrived, and what it did.

    Kept for three reasons that all need the payload itself, not a summary.
    It is the audit trail for "what was written, from where, and did anything
    fail". It lets a package that arrived in chunks be reconstructed. And it
    carries each row's ``source`` — the file and page it was read from — which
    is what lets drawings uploaded later attach themselves to the right part
    without anyone matching them by hand.

    A log, not a business document: it is never posted or reversed, and
    deleting it changes nothing about the project it describes.
    """

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="bom_import_runs")
    created_by = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="bom_import_runs",
        verbose_name=_("Хто імпортував"),
    )
    created_at = models.DateTimeField(_("Створено"), auto_now_add=True)
    payload = models.JSONField(_("Вхідний JSON"), default=dict)
    report = models.JSONField(_("Звіт"), default=dict)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Імпорт складу виробу")
        verbose_name_plural = _("Імпорти складу виробу")

    def __str__(self) -> str:
        return f"Імпорт {self.project.code} від {self.created_at:%d.%m.%Y %H:%M}"


class Part(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="parts")
    material = models.ForeignKey(
        "catalog.Material",
        on_delete=models.PROTECT,
        related_name="parts",
    )
    no = models.PositiveIntegerField(
        _("Номер позиції"),
        null=True,
        blank=True,
        help_text=_("Інженерна «поз. N» з креслення"),
    )
    code = models.CharField(_("Код"), max_length=64)
    name = models.CharField(_("Назва"), max_length=255)
    qty_total = models.PositiveIntegerField(
        _("Потрібно на проєкт, шт"),
        default=0,
        help_text=_("Задекларована кресленням потреба; 0 — на аркуші не вказано"),
    )
    length_mm = models.PositiveIntegerField(_("Довжина, мм"), null=True, blank=True)
    unit_weight_kg = models.DecimalField(
        _("Маса одиниці, кг"),
        max_digits=10,
        decimal_places=3,
        null=True,
        blank=True,
    )
    drawing_sheet = models.ForeignKey(
        DrawingSheet,
        on_delete=models.PROTECT,
        related_name="parts",
        null=True,
        blank=True,
        verbose_name=_("Аркуш креслення"),
    )
    dxf_file = models.FileField(
        _("DXF-файл"),
        upload_to="dxf/%Y/%m/",
        null=True,
        blank=True,
    )
    default_unit = models.ForeignKey(
        "UnitOfMeasure",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="parts",
        verbose_name=_("Базова одиниця виміру"),
    )
    group = models.ForeignKey(
        "NomenclatureGroup",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="parts",
        verbose_name=_("Група номенклатури"),
    )
    notes = models.TextField(_("Коментар"), blank=True, default="")
    is_active = models.BooleanField(_("Активна"), default=True)
    created_at = models.DateTimeField(_("Створено"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Оновлено"), auto_now=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ["code"]
        verbose_name = _("Деталь")
        verbose_name_plural = _("Деталі")
        constraints = [
            models.UniqueConstraint(fields=["project", "code"], name="part_unique_project_code"),
            models.UniqueConstraint(
                fields=["project", "no"],
                condition=models.Q(no__isnull=False),
                name="part_unique_project_no",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    @transaction.atomic
    def save(self, *args, **kwargs):
        # Outer atomic — see Material.save for rationale (lock held across
        # generate_code → full_clean → INSERT).
        if not self.code and self.project_id:
            from apps.bom.services.codegen import generate_code

            self.code = generate_code(self.project, Part)
        self.full_clean()
        return super().save(*args, **kwargs)

    def clean(self) -> None:
        errors: dict[str, list[str | _StrPromise]] = {}
        if self.group_id and self.project_id:
            assert self.group is not None  # FK loaded with group_id
            if self.group.project_id != self.project_id:
                errors.setdefault("group", []).append(_("Група має належати тому самому проєкту."))
        if errors:
            raise ValidationError(errors)


class Assembly(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="assemblies")
    code = models.CharField(_("Код"), max_length=64)
    name = models.CharField(_("Назва"), max_length=255)
    quantity_planned = models.PositiveIntegerField(_("Планова кількість"), default=1)
    unit_weight_kg = models.DecimalField(
        _("Маса одиниці, кг"),
        max_digits=10,
        decimal_places=3,
        null=True,
        blank=True,
    )
    drawing_sheet = models.ForeignKey(
        DrawingSheet,
        on_delete=models.PROTECT,
        related_name="assemblies",
        null=True,
        blank=True,
        verbose_name=_("Аркуш креслення"),
    )
    default_unit = models.ForeignKey(
        "UnitOfMeasure",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="assemblies",
        verbose_name=_("Базова одиниця виміру"),
    )
    group = models.ForeignKey(
        "NomenclatureGroup",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="assemblies",
        verbose_name=_("Група номенклатури"),
    )
    notes = models.TextField(_("Коментар"), blank=True, default="")
    is_active = models.BooleanField(_("Активний"), default=True)
    created_at = models.DateTimeField(_("Створено"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Оновлено"), auto_now=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ["code"]
        verbose_name = _("Вузол")
        verbose_name_plural = _("Вузли")
        constraints = [
            models.UniqueConstraint(
                fields=["project", "code"], name="assembly_unique_project_code"
            ),
        ]

    def __str__(self) -> str:
        return self.name

    @transaction.atomic
    def save(self, *args, **kwargs):
        # Outer atomic — see Material.save for rationale (lock held across
        # generate_code → full_clean → INSERT).
        if not self.code and self.project_id:
            from apps.bom.services.codegen import generate_code

            self.code = generate_code(self.project, Assembly)
        self.full_clean()
        return super().save(*args, **kwargs)

    def clean(self) -> None:
        errors: dict[str, list[str | _StrPromise]] = {}
        if self.project_id and self.drawing_sheet_id:
            assert self.drawing_sheet is not None  # FK loaded with drawing_sheet_id
            if self.drawing_sheet.file.project_id != self.project_id:
                errors.setdefault("drawing_sheet", []).append(
                    _("Аркуш креслення має належати тому самому проєкту.")
                )
        if self.group_id and self.project_id:
            assert self.group is not None  # FK loaded with group_id
            if self.group.project_id != self.project_id:
                errors.setdefault("group", []).append(_("Група має належати тому самому проєкту."))
        if errors:
            raise ValidationError(errors)


def _assembly_reaches_target(
    *,
    start_assembly_id: int,
    target_assembly_id: int,
    visited: set[int],
) -> bool:
    child_ids = list(
        AssemblyComponent.objects.filter(
            parent_assembly_id=start_assembly_id,
            component_assembly_id__isnull=False,
        ).values_list("component_assembly_id", flat=True)
    )
    for child_id in child_ids:
        if child_id == target_assembly_id:
            return True
        if child_id in visited:
            continue
        next_visited = visited | {child_id}
        if _assembly_reaches_target(
            start_assembly_id=child_id,
            target_assembly_id=target_assembly_id,
            visited=next_visited,
        ):
            return True
    return False


class AssemblyComponent(models.Model):
    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="assembly_components"
    )
    parent_assembly = models.ForeignKey(
        Assembly, on_delete=models.CASCADE, related_name="components"
    )
    component_part = models.ForeignKey(
        Part,
        on_delete=models.PROTECT,
        related_name="part_components",
        null=True,
        blank=True,
    )
    component_assembly = models.ForeignKey(
        Assembly,
        on_delete=models.PROTECT,
        related_name="assembly_components",
        null=True,
        blank=True,
    )
    quantity = models.PositiveIntegerField(_("Кількість"))
    created_at = models.DateTimeField(_("Створено"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Оновлено"), auto_now=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ["parent_assembly__code", "id"]
        verbose_name = _("Компонент вузла")
        verbose_name_plural = _("Компоненти вузлів")
        indexes = [
            models.Index(fields=["parent_assembly"], name="assemblycomponent_parent_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    (
                        models.Q(component_part__isnull=False)
                        & models.Q(component_assembly__isnull=True)
                    )
                    | (
                        models.Q(component_part__isnull=True)
                        & models.Q(component_assembly__isnull=False)
                    )
                ),
                name="assemblycomponent_exactly_one_target",
            )
        ]

    def __str__(self) -> str:
        return f"{self.__class__.__name__}#{self.pk}"

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def clean(self) -> None:
        errors: dict[str, list[str | _StrPromise]] = {}
        has_part = self.component_part_id is not None
        has_assembly = self.component_assembly_id is not None

        if has_part == has_assembly:
            msg = _("Потрібно вказати рівно один цільовий компонент: деталь або вузол.")
            errors.setdefault("component_part", []).append(msg)
            errors.setdefault("component_assembly", []).append(msg)

        if self.parent_assembly_id and self.project_id:
            assert self.parent_assembly is not None  # FK loaded with parent_assembly_id
            if self.parent_assembly.project_id != self.project_id:
                errors.setdefault("project", []).append(
                    _("Проєкт компонента має збігатися з проєктом батьківського вузла.")
                )

        if self.component_part_id and self.project_id:
            assert self.component_part is not None  # FK loaded with component_part_id
            if self.component_part.project_id != self.project_id:
                errors.setdefault("component_part", []).append(
                    _("Деталь компонента має належати тому самому проєкту.")
                )

        if self.component_assembly_id and self.project_id:
            assert self.component_assembly is not None  # FK loaded with component_assembly_id
            if self.component_assembly.project_id != self.project_id:
                errors.setdefault("component_assembly", []).append(
                    _("Вузол компонента має належати тому самому проєкту.")
                )

        if (
            self.parent_assembly_id
            and self.component_assembly_id
            and self.parent_assembly_id == self.component_assembly_id
        ):
            errors.setdefault("component_assembly", []).append(
                _("Вузол не може містити сам себе як компонент.")
            )

        if (
            self.parent_assembly_id
            and self.component_assembly_id
            and _assembly_reaches_target(
                start_assembly_id=self.component_assembly_id,
                target_assembly_id=self.parent_assembly_id,
                visited={self.component_assembly_id},
            )
        ):
            errors.setdefault("component_assembly", []).append(
                _("Вузол не може утворювати цикл у складі BOM.")
            )

        if errors:
            raise ValidationError(errors)
