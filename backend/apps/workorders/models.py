from __future__ import annotations

from typing import TYPE_CHECKING

from django.contrib.postgres.fields import ArrayField
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _
from simple_history.models import HistoricalRecords

if TYPE_CHECKING:
    from django.utils.functional import _StrPromise


class WorkOrderType(models.TextChoices):
    CUTTER = "cutter", _("Різання")
    WELDER = "welder", _("Зварювання")


class WorkOrderStatus(models.TextChoices):
    DRAFT = "draft", _("Чернетка")
    POSTED = "posted", _("Проведено")


class WorkOrderLineStatus(models.TextChoices):
    PLANNED = "planned", _("Заплановано")
    IN_PROGRESS = "in_progress", _("В роботі")
    DONE = "done", _("Виконано")


WORK_ORDER_TYPE_PREFIX = {
    WorkOrderType.CUTTER.value: "C",
    WorkOrderType.WELDER.value: "W",
}


class Operation(models.Model):
    code = models.CharField(_("Код"), max_length=32, unique=True)
    name = models.CharField(_("Назва"), max_length=128)
    work_order_types = ArrayField(
        models.CharField(max_length=8, choices=WorkOrderType.choices),
        size=3,
        verbose_name=_("Типи нарядів"),
    )
    is_active = models.BooleanField(_("Активна"), default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ["code"]
        verbose_name = _("Операція")
        verbose_name_plural = _("Операції")

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"


class WorkOrderNumberSequence(models.Model):
    project = models.ForeignKey(
        "bom.Project",
        on_delete=models.CASCADE,
        related_name="wo_number_sequences",
        verbose_name=_("Проєкт"),
    )
    work_order_type = models.CharField(
        _("Тип наряду"),
        max_length=8,
        choices=WorkOrderType.choices,
    )
    next_number = models.PositiveIntegerField(_("Наступний номер"), default=1)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["project", "work_order_type"],
                name="uniq_wo_number_sequence_project_type",
            ),
        ]
        ordering = ["project_id", "work_order_type"]
        verbose_name = _("Лічильник номера наряду")
        verbose_name_plural = _("Лічильники номерів нарядів")

    def __str__(self) -> str:
        prefix = WORK_ORDER_TYPE_PREFIX.get(self.work_order_type, "?")
        return f"{self.project.code}-{prefix}: next={self.next_number}"


class DocumentNumberSequence(models.Model):
    """Per-(project, prefix) лічильник для простих документів (MIN/PR).

    Замінює id-based ``MAX(id)+1`` (гонка + глобальний scope) на race-safe
    per-project counter — той самий патерн, що ``WorkOrderNumberSequence`` /
    ``GoodsReceiptNumberSequence``. Аллокація — ``select_for_update`` на рядку.
    """

    project = models.ForeignKey(
        "bom.Project",
        on_delete=models.CASCADE,
        related_name="doc_number_sequences",
        verbose_name=_("Проєкт"),
    )
    prefix = models.CharField(_("Префікс"), max_length=8)
    next_number = models.PositiveIntegerField(_("Наступний номер"), default=1)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["project", "prefix"],
                name="uniq_doc_number_sequence_project_prefix",
            ),
        ]
        ordering = ["project_id", "prefix"]
        verbose_name = _("Лічильник номера документа")
        verbose_name_plural = _("Лічильники номерів документів")

    def __str__(self) -> str:
        return f"{self.prefix}-{self.project_id}: next={self.next_number}"


class WorkOrder(models.Model):
    project = models.ForeignKey(
        "bom.Project",
        on_delete=models.PROTECT,
        related_name="work_orders",
        verbose_name=_("Проєкт"),
    )
    number = models.CharField(_("Номер"), max_length=96, unique=True)
    work_order_type = models.CharField(
        _("Тип"),
        max_length=8,
        choices=WorkOrderType.choices,
    )
    status = models.CharField(
        _("Статус"),
        max_length=12,
        choices=WorkOrderStatus.choices,
        default=WorkOrderStatus.DRAFT,
        db_index=True,
    )

    posted_at = models.DateTimeField(_("Проведено"), null=True, blank=True)

    work_date = models.DateField(_("Дата роботи"))

    kerf_mm = models.DecimalField(
        _("Пропил (мм)"),
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
    )
    remnant_threshold_mm = models.PositiveIntegerField(
        _("Поріг залишку (мм)"),
        null=True,
        blank=True,
    )
    allow_join_from_two = models.BooleanField(
        _("Стикування 2 сегментів"),
        null=True,
        blank=True,
    )

    notes = models.TextField(_("Примітки"), blank=True, default="")

    created_by = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        related_name="created_work_orders",
        verbose_name=_("Створив"),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Наряд")
        verbose_name_plural = _("Наряди")
        indexes = [
            models.Index(fields=["project", "work_order_type"]),
            models.Index(fields=["status", "work_order_type"]),
        ]

    def __str__(self) -> str:
        return f"{self.number} ({self.get_work_order_type_display()})"

    def clean(self) -> None:
        super().clean()
        if not self.work_order_type:
            return  # CharField validation handles empty/invalid type
        if self.work_order_type == WorkOrderType.CUTTER:
            if self.kerf_mm is None:
                raise ValidationError({"kerf_mm": _("Обов'язково для нарядів різання.")})
            if self.remnant_threshold_mm is None:
                raise ValidationError(
                    {"remnant_threshold_mm": _("Обов'язково для нарядів різання.")}
                )
            if self.allow_join_from_two is None:
                raise ValidationError(
                    {"allow_join_from_two": _("Обов'язково для нарядів різання.")}
                )
        else:
            forbidden = []
            if self.kerf_mm is not None:
                forbidden.append("kerf_mm")
            if self.remnant_threshold_mm is not None:
                forbidden.append("remnant_threshold_mm")
            if self.allow_join_from_two is not None:
                forbidden.append("allow_join_from_two")
            if forbidden:
                raise ValidationError(
                    {f: _("Заборонено для нарядів зварювання/складання.") for f in forbidden}
                )


class WorkOrderTaskLine(models.Model):
    work_order = models.ForeignKey(
        WorkOrder,
        on_delete=models.CASCADE,
        related_name="task_lines",
        verbose_name=_("Наряд"),
    )
    part = models.ForeignKey(
        "bom.Part",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        verbose_name=_("Деталь"),
    )
    assembly = models.ForeignKey(
        "bom.Assembly",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        verbose_name=_("Вузол"),
    )
    quantity = models.PositiveIntegerField(_("Кількість (план)"))
    operation = models.ForeignKey(
        Operation,
        on_delete=models.PROTECT,
        verbose_name=_("Операція"),
    )
    norm_hours_per_unit = models.DecimalField(
        _("Норма годин/шт"),
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
    )
    line_status = models.CharField(
        _("Статус рядка"),
        max_length=16,
        choices=WorkOrderLineStatus.choices,
        default=WorkOrderLineStatus.PLANNED,
    )
    store_transfer_quantity = models.PositiveIntegerField(
        _("Передано на склад"),
        null=True,
        blank=True,
    )
    notes = models.TextField(_("Примітки"), blank=True, default="")

    history = HistoricalRecords()

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    (Q(part__isnull=False) & Q(assembly__isnull=True))
                    | (Q(part__isnull=True) & Q(assembly__isnull=False))
                ),
                name="task_line_exactly_one_target",
            ),
            models.CheckConstraint(
                condition=Q(quantity__gt=0),
                name="task_line_quantity_positive",
            ),
        ]
        verbose_name = _("Завдання")
        verbose_name_plural = _("Завдання")

    def __str__(self) -> str:
        target = self.part or self.assembly
        return f"{self.work_order} / {target} x{self.quantity}"

    @property
    def unit(self) -> str:
        return "шт"

    def clean(self):
        super().clean()
        wo = self.work_order
        if wo.work_order_type == WorkOrderType.CUTTER:
            if self.part is None:
                raise ValidationError({"part": _("Для різання — обов'язково part.")})
            if self.assembly is not None:
                raise ValidationError({"assembly": _("Для різання — assembly заборонена.")})
        else:
            if self.assembly is None:
                raise ValidationError(
                    {"assembly": _("Для зварювання/складання — обов'язково assembly.")}
                )
            if self.part is not None:
                raise ValidationError({"part": _("Для зварювання/складання — part заборонена.")})
        # operation-type match
        if wo.work_order_type not in self.operation.work_order_types:
            raise ValidationError({"operation": _("Операція не сумісна з типом наряду.")})
        # project match
        target = self.part or self.assembly
        if target and target.project_id != wo.project_id:
            raise ValidationError(_("Виріб з іншого проєкту."))


class WorkOrderIssueLine(models.Model):
    work_order = models.ForeignKey(
        WorkOrder,
        on_delete=models.CASCADE,
        related_name="issue_lines",
    )
    material_stock_lot = models.ForeignKey(
        "inventory.MaterialStockLot",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="issue_lines",
    )
    material_stock_item = models.ForeignKey(
        "inventory.MaterialStockItem",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="issue_lines",
    )
    stock_item = models.ForeignKey(
        "inventory.StockItem",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="issue_lines",
    )
    part = models.ForeignKey(
        "bom.Part",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="wo_issue_lines",
        verbose_name=_("Деталь"),
    )
    quantity = models.PositiveIntegerField(_("Кількість (план)"))
    actual_quantity = models.PositiveIntegerField(
        _("Фактична кількість"),
        null=True,
        blank=True,
    )
    required_quantity_snapshot = models.PositiveIntegerField(null=True, blank=True)
    available_quantity_snapshot = models.PositiveIntegerField(null=True, blank=True)
    deficit_quantity_snapshot = models.PositiveIntegerField(null=True, blank=True)
    notes = models.TextField(blank=True, default="")

    history = HistoricalRecords()

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(
                        material_stock_lot__isnull=False,
                        material_stock_item__isnull=True,
                        stock_item__isnull=True,
                        part__isnull=True,
                    )
                    | Q(
                        material_stock_lot__isnull=True,
                        material_stock_item__isnull=False,
                        stock_item__isnull=True,
                        part__isnull=True,
                    )
                    | Q(
                        material_stock_lot__isnull=True,
                        material_stock_item__isnull=True,
                        stock_item__isnull=False,
                        part__isnull=True,
                    )
                    | Q(
                        material_stock_lot__isnull=True,
                        material_stock_item__isnull=True,
                        stock_item__isnull=True,
                        part__isnull=False,
                    )
                ),
                name="issue_line_exactly_one_target",
            ),
            models.CheckConstraint(
                condition=Q(quantity__gt=0),
                name="issue_line_quantity_positive",
            ),
        ]
        verbose_name = _("Рядок видачі")
        verbose_name_plural = _("Рядки видачі")

    def __str__(self) -> str:
        return f"IssueLine#{self.id}"

    @property
    def unit(self) -> str:
        return "шт"

    def clean(self):
        super().clean()
        wo = self.work_order
        if wo.work_order_type == WorkOrderType.CUTTER:
            if self.material_stock_lot is None and self.material_stock_item is None:
                raise ValidationError(
                    {
                        "material_stock_lot": _(
                            "Для різання — обов'язково MaterialStockLot або MaterialStockItem."
                        )
                    }
                )
            if self.stock_item is not None:
                raise ValidationError({"stock_item": _("Для різання — StockItem заборонений.")})
            if self.part is not None:
                raise ValidationError({"part": _("Для різання — Part заборонений.")})
        else:
            if self.part is None:
                raise ValidationError(
                    {"part": _("Для зварювання/складання — обов'язково Part (Деталь+кількість).")}
                )
            if (
                self.material_stock_lot is not None
                or self.material_stock_item is not None
                or self.stock_item is not None
            ):
                raise ValidationError(
                    {
                        "part": _(
                            "Для зварювання/складання видача — на рівні Part; "
                            "конкретні штуки беруться у накладній на видачу (MIN)."
                        )
                    }
                )
        target = self.material_stock_lot or self.material_stock_item or self.stock_item or self.part
        if target and target.project_id != wo.project_id:
            raise ValidationError(_("Елемент стоку з іншого проєкту."))


class WorkOrderOutputLine(models.Model):
    work_order = models.ForeignKey(
        WorkOrder,
        on_delete=models.CASCADE,
        related_name="output_lines",
    )
    part = models.ForeignKey(
        "bom.Part",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )
    assembly = models.ForeignKey(
        "bom.Assembly",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )
    quantity = models.PositiveIntegerField(_("Кількість (план)"))
    actual_quantity = models.PositiveIntegerField(null=True, blank=True)
    storekeeper = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="stored_output_lines",
    )
    notes = models.TextField(blank=True, default="")

    history = HistoricalRecords()

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    (Q(part__isnull=False) & Q(assembly__isnull=True))
                    | (Q(part__isnull=True) & Q(assembly__isnull=False))
                ),
                name="output_line_exactly_one_target",
            ),
            models.CheckConstraint(
                condition=Q(quantity__gt=0),
                name="output_line_quantity_positive",
            ),
        ]
        verbose_name = _("Рядок виходу")
        verbose_name_plural = _("Рядки виходу")

    def __str__(self) -> str:
        return f"OutputLine#{self.id}"

    def clean(self):
        super().clean()
        wo = self.work_order
        if wo.work_order_type == WorkOrderType.CUTTER:
            if self.part is None:
                raise ValidationError({"part": _("Для різання — part обов'язкова.")})
            if self.assembly is not None:
                raise ValidationError({"assembly": _("Для різання — assembly заборонена.")})
        else:
            if self.assembly is None:
                raise ValidationError(
                    {"assembly": _("Для зварювання/складання — assembly обов'язкова.")}
                )
            if self.part is not None:
                raise ValidationError({"part": _("Для зварювання/складання — part заборонена.")})
        target = self.part or self.assembly
        if target and target.project_id != wo.project_id:
            raise ValidationError(_("Виріб з іншого проєкту."))


class WorkOrderCutPlanLine(models.Model):
    work_order = models.ForeignKey(
        WorkOrder,
        on_delete=models.CASCADE,
        related_name="cut_plan_lines",
    )
    task_line = models.ForeignKey(
        WorkOrderTaskLine,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="cut_plan_lines",
    )
    output_line = models.ForeignKey(
        WorkOrderOutputLine,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="cut_plan_lines",
    )
    source_material_stock_lot = models.ForeignKey(
        "inventory.MaterialStockLot",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="cut_plan_lines",
    )
    source_material_stock_item = models.ForeignKey(
        "inventory.MaterialStockItem",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="cut_plan_lines",
    )
    source_length_mm = models.PositiveIntegerField()
    segment_length_mm = models.PositiveIntegerField()
    kerf_mm = models.DecimalField(max_digits=5, decimal_places=2)
    remnant_length_mm = models.PositiveIntegerField(null=True, blank=True)
    scrap_length_mm = models.PositiveIntegerField(null=True, blank=True)
    sort_order = models.PositiveIntegerField()

    class Meta:
        ordering = ["work_order", "sort_order"]
        verbose_name = _("Рядок плану різання")
        verbose_name_plural = _("Рядки плану різання")
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(
                        source_material_stock_lot__isnull=False,
                        source_material_stock_item__isnull=True,
                    )
                    | Q(
                        source_material_stock_lot__isnull=True,
                        source_material_stock_item__isnull=False,
                    )
                ),
                name="cutplanline_exactly_one_source",
            ),
        ]

    def __str__(self) -> str:
        return f"CutPlanLine#{self.id}"

    def clean(self) -> None:
        super().clean()
        if self.source_length_mm < self.segment_length_mm:
            raise ValidationError(
                {"source_length_mm": _("source_length_mm має бути ≥ segment_length_mm.")}
            )
        if self.remnant_length_mm is not None and self.scrap_length_mm is not None:
            raise ValidationError(
                {
                    "remnant_length_mm": _("remnant_length_mm і scrap_length_mm взаємовиключні."),
                    "scrap_length_mm": _("remnant_length_mm і scrap_length_mm взаємовиключні."),
                }
            )
        if self.task_line_id is None and self.output_line_id is not None:
            raise ValidationError(
                {
                    "output_line": _(
                        "Якщо task_line NULL (multi-placement), output_line теж має бути NULL."
                    )
                }
            )


class WorkOrderCutPlanPlacement(models.Model):
    cut_plan_line = models.ForeignKey(
        WorkOrderCutPlanLine,
        on_delete=models.CASCADE,
        related_name="placements",
    )
    task_line = models.ForeignKey(WorkOrderTaskLine, on_delete=models.PROTECT)
    output_line = models.ForeignKey(WorkOrderOutputLine, on_delete=models.PROTECT)
    part = models.ForeignKey("bom.Part", on_delete=models.PROTECT)
    part_code_snapshot = models.CharField(max_length=64)
    part_length_mm = models.PositiveIntegerField()
    is_join_segment = models.BooleanField(default=False)
    sort_order = models.PositiveIntegerField()

    class Meta:
        ordering = ["cut_plan_line", "sort_order"]
        verbose_name = _("Розміщення у плані різання")
        verbose_name_plural = _("Розміщення у плані різання")

    def __str__(self) -> str:
        return f"CutPlanPlacement#{self.id}"

    def clean(self) -> None:
        super().clean()
        source_material_id = None
        if self.cut_plan_line_id:
            cpl = self.cut_plan_line
            assert cpl is not None  # FK loaded; id-check above
            if cpl.source_material_stock_lot_id is not None:
                assert cpl.source_material_stock_lot is not None
                source_material_id = cpl.source_material_stock_lot.material_id
            elif cpl.source_material_stock_item_id is not None:
                assert cpl.source_material_stock_item is not None
                source_material_id = cpl.source_material_stock_item.material_id
        if source_material_id is not None and self.part.material_id != source_material_id:
            raise ValidationError(
                {
                    "part": _(
                        "part.material не збігається з material source CPL "
                        "(MaterialStockLot або MaterialStockItem)."
                    )
                }
            )
        wo_project_id = self.cut_plan_line.work_order.project_id if self.cut_plan_line_id else None
        if wo_project_id is not None and self.part.project_id != wo_project_id:
            raise ValidationError({"part": _("part.project не збігається з проєктом наряду.")})


class MaterialIssueNote(models.Model):
    """Накладна на видачу матеріалів зі складу у виробництво (Phase 12)."""

    class Status(models.TextChoices):
        DRAFT = "draft", _("Чернетка")
        POSTED = "posted", _("Проведено")

    number = models.CharField(_("Номер"), max_length=96, unique=True)
    project = models.ForeignKey(
        "bom.Project",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="material_issues",
        verbose_name=_("Проєкт"),
    )
    work_order = models.ForeignKey(
        WorkOrder,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="material_issues",
        verbose_name=_("Наряд"),
    )
    issue_date = models.DateField(_("Дата видачі"))
    storekeeper = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        related_name="issued_material_notes",
        verbose_name=_("Комірник"),
    )
    recipient = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        related_name="received_material_notes",
        verbose_name=_("Отримувач"),
    )
    source_warehouse = models.ForeignKey(
        "warehouse.Warehouse",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="outgoing_issues",
        verbose_name=_("Склад джерело"),
    )
    status = models.CharField(
        _("Статус"),
        max_length=10,
        choices=Status.choices,
        default=Status.DRAFT,
    )
    posted_at = models.DateTimeField(_("Проведено"), null=True, blank=True)
    notes = models.TextField(_("Нотатки"), blank=True, default="")
    created_at = models.DateTimeField(_("Створено"), auto_now_add=True)
    created_by = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        related_name="created_material_issues",
        verbose_name=_("Створив"),
    )

    history = HistoricalRecords()

    class Meta:
        ordering = ["-issue_date", "-id"]
        verbose_name = _("Накладна на видачу матеріалів")
        verbose_name_plural = _("Накладні на видачу матеріалів")

    def __str__(self) -> str:
        return f"{self.number} (WO {self.work_order_id})"

    # ADR-0006: warehouse — чиста локація без project-barrier. Споживання
    # строге за stock.project == effective project — валідовано у сервісі
    # `material_issue.post` (не у clean, бо потрібен доступ до рядків і їх
    # stock-проєктів). MIN.clean() більше не несе cross-project guard.


class MaterialIssueNoteLine(models.Model):
    note = models.ForeignKey(
        MaterialIssueNote,
        on_delete=models.CASCADE,
        related_name="lines",
        verbose_name=_("Накладна"),
    )
    material_stock_lot = models.ForeignKey(
        "inventory.MaterialStockLot",
        on_delete=models.PROTECT,
        related_name="material_issue_lines",
        null=True,
        blank=True,
        verbose_name=_("Лот сировини"),
    )
    material_stock_item = models.ForeignKey(
        "inventory.MaterialStockItem",
        on_delete=models.PROTECT,
        related_name="material_issue_lines",
        null=True,
        blank=True,
        verbose_name=_("Обрізок матеріалу"),
    )
    stock_item = models.ForeignKey(
        "inventory.StockItem",
        on_delete=models.PROTECT,
        related_name="material_issue_lines",
        null=True,
        blank=True,
        verbose_name=_("Штука"),
    )
    qty_issued = models.PositiveIntegerField(_("Видано"))
    lot_substituted = models.BooleanField(_("Підмінено лот"), default=False)
    substitution_reason = models.TextField(_("Причина підміни"), blank=True, default="")
    notes = models.CharField(_("Нотатки"), max_length=255, blank=True, default="")

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(qty_issued__gt=0),
                name="material_issue_line_qty_positive",
            ),
            models.CheckConstraint(
                condition=Q(lot_substituted=False) | ~Q(substitution_reason=""),
                name="material_issue_line_substitution_reason_required",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        material_stock_lot__isnull=False,
                        material_stock_item__isnull=True,
                        stock_item__isnull=True,
                    )
                    | Q(
                        material_stock_lot__isnull=True,
                        material_stock_item__isnull=False,
                        stock_item__isnull=True,
                    )
                    | Q(
                        material_stock_lot__isnull=True,
                        material_stock_item__isnull=True,
                        stock_item__isnull=False,
                    )
                ),
                name="material_issue_line_exactly_one_target",
            ),
        ]
        ordering = ["id"]
        verbose_name = _("Рядок накладної на видачу")
        verbose_name_plural = _("Рядки накладних на видачу")

    def __str__(self) -> str:
        return f"MaterialIssueNoteLine#{self.pk}"

    def clean(self) -> None:
        """Кожен target (lot/msi/stock_item) має лежати у `note.source_warehouse`.

        Якщо note.source_warehouse_id ще не set (DRAFT-stage), пропускаємо —
        post-time guard у service підхопить.

        Admin safety — створення через ``MaterialIssueNoteLine.objects.create``
        у сервісі `_validate_line_warehouses` робить ту саму перевірку явно
        (бо ``create`` пропускає ``full_clean``).
        """
        super().clean()
        errors: dict[str, list[str | _StrPromise]] = {}
        if self.note_id and self.note.source_warehouse_id:
            src_wh_id = self.note.source_warehouse_id
            if (
                self.material_stock_lot_id
                and self.material_stock_lot is not None
                and self.material_stock_lot.warehouse_id != src_wh_id
            ):
                errors.setdefault("material_stock_lot", []).append(
                    _("Лот має лежати у source_warehouse документа.")
                )
            if (
                self.material_stock_item_id
                and self.material_stock_item is not None
                and self.material_stock_item.warehouse_id != src_wh_id
            ):
                errors.setdefault("material_stock_item", []).append(
                    _("Обрізок має лежати у source_warehouse документа.")
                )
            if (
                self.stock_item_id
                and self.stock_item is not None
                and self.stock_item.warehouse_id != src_wh_id
            ):
                errors.setdefault("stock_item", []).append(
                    _("Штука має лежати у source_warehouse документа.")
                )
        if errors:
            raise ValidationError(errors)


class ProductionReport(models.Model):
    """Виробничий звіт за зміну (Phase 12). Документ де виконавець звітує про
    обсяг виконаної роботи: produced_qty, hours_spent, material_consumed_qty."""

    class Status(models.TextChoices):
        DRAFT = "draft", _("Чернетка")
        POSTED = "posted", _("Проведено")

    number = models.CharField(_("Номер"), max_length=96, unique=True)
    project = models.ForeignKey(
        "bom.Project",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="production_reports",
        verbose_name=_("Проєкт"),
    )
    work_order = models.ForeignKey(
        WorkOrder,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reports",
        verbose_name=_("Наряд"),
    )
    shift_date = models.DateField(_("Дата зміни"))
    created_by = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        related_name="production_reports",
        verbose_name=_("Створив"),
    )
    status = models.CharField(
        _("Статус"),
        max_length=10,
        choices=Status.choices,
        default=Status.DRAFT,
    )
    posted_at = models.DateTimeField(_("Проведено"), null=True, blank=True)
    reversal_of = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        related_name="reverses",
        null=True,
        blank=True,
        verbose_name=_("Реверс звіту"),
    )
    notes = models.TextField(_("Нотатки"), blank=True, default="")
    created_at = models.DateTimeField(_("Створено"), auto_now_add=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ["-shift_date", "-id"]
        verbose_name = _("Виробничий звіт")
        verbose_name_plural = _("Виробничі звіти")

    def __str__(self) -> str:
        return f"{self.number} ({self.shift_date})"


class ProductionReportLine(models.Model):
    """Рядок виробничого звіту: вироблено N, витрачено M годин, спожито K сировини.

    PR — pure work-log, без stock-мутацій. Для reverse-звітів
    (status=POSTED, reversal_of=original) значення позитивні. Сумарна
    агрегація produced обчислюється з урахуванням reversal_of."""

    report = models.ForeignKey(
        ProductionReport,
        on_delete=models.CASCADE,
        related_name="lines",
        verbose_name=_("Звіт"),
    )
    task_line = models.ForeignKey(
        WorkOrderTaskLine,
        on_delete=models.PROTECT,
        related_name="production_report_lines",
        verbose_name=_("Рядок наряду"),
    )
    produced_qty = models.PositiveIntegerField(_("Випущено"))
    hours_spent = models.DecimalField(
        _("Годин"),
        max_digits=6,
        decimal_places=2,
    )
    material_consumed_qty = models.PositiveIntegerField(_("Списано матеріалу"))
    consumed_from_lot = models.ForeignKey(
        "inventory.StockItem",
        on_delete=models.PROTECT,
        related_name="production_report_consumes",
        null=True,
        blank=True,
        verbose_name=_("Лот списання"),
    )
    notes = models.CharField(_("Нотатки"), max_length=255, blank=True, default="")

    class Meta:
        ordering = ["id"]
        verbose_name = _("Рядок виробничого звіту")
        verbose_name_plural = _("Рядки виробничих звітів")

    def __str__(self) -> str:
        return f"ProductionReportLine#{self.pk}"


# ADR-0003 Ітер 1: `ProductionReportReturnLine` видалено. Повернення матеріалу
# тепер живе у `GoodsReceipt` (warehouse app) як окремий тип лінії.
