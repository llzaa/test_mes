from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from simple_history.models import HistoricalRecords

if TYPE_CHECKING:
    from django.utils.functional import _StrPromise


class StockReceiptNumberSequence(models.Model):
    project = models.ForeignKey(
        "bom.Project",
        on_delete=models.CASCADE,
        related_name="sr_number_sequences",
        verbose_name=_("Проєкт"),
    )
    next_number = models.PositiveIntegerField(_("Наступний номер"), default=1)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["project"], name="uniq_sr_seq_project"),
        ]
        ordering = ["project_id"]
        verbose_name = _("Лічильник номера прибуткової накладної")
        verbose_name_plural = _("Лічильники номерів прибуткових накладних")

    def __str__(self) -> str:
        return f"{self.project.code}-SR: next={self.next_number}"


class StockReceipt(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", _("Чернетка")
        POSTED = "posted", _("Проведено")

    project = models.ForeignKey(
        "bom.Project",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="stock_receipts",
    )
    destination_warehouse = models.ForeignKey(
        "warehouse.Warehouse",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="incoming_stock_receipts",
        verbose_name=_("Склад призначення"),
    )
    title = models.CharField(_("Назва"), max_length=255, blank=True, default="")
    number = models.CharField(_("Номер"), max_length=32, blank=True, default="", db_index=True)
    document_number = models.CharField(
        _("№ зовн. документа постачальника"),
        max_length=64,
        blank=True,
        default="",
    )
    document_date = models.DateField(_("Дата документа"), default=timezone.now)
    notes = models.TextField(_("Примітка"), blank=True, default="")
    status = models.CharField(
        _("Статус"),
        max_length=16,
        choices=Status.choices,
        default=Status.DRAFT,
    )
    posted_at = models.DateTimeField(_("Проведено"), null=True, blank=True)
    created_by = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="created_receipts",
        verbose_name=_("Створив"),
    )
    created_at = models.DateTimeField(_("Створено"), auto_now_add=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = _("Прибуткова накладна")
        verbose_name_plural = _("Прибуткові накладні")

    def __str__(self) -> str:
        return f"{self.title} ({self.get_status_display()})"

    def save(self, *args, **kwargs):
        update_fields = kwargs.get("update_fields")
        if (
            not self.number
            and self.project_id
            and self.project is not None
            and (update_fields is None or "number" in update_fields)
        ):
            from apps.inventory.services.numbering import allocate_receipt_number

            self.number = allocate_receipt_number(self.project)
        return super().save(*args, **kwargs)


class StockReceiptLine(models.Model):
    receipt = models.ForeignKey(StockReceipt, on_delete=models.CASCADE, related_name="lines")
    material = models.ForeignKey(
        "catalog.Material",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="receipt_lines",
    )
    part = models.ForeignKey(
        "bom.Part",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="receipt_lines",
    )
    assembly = models.ForeignKey(
        "bom.Assembly",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="receipt_lines",
    )
    quantity = models.PositiveIntegerField(_("Кількість"))
    length_mm = models.PositiveIntegerField(_("Довжина одиниці, мм"), null=True, blank=True)
    weight_kg = models.DecimalField(
        _("Маса одиниці, кг"),
        max_digits=10,
        decimal_places=3,
        null=True,
        blank=True,
    )
    unit_price = models.DecimalField(
        _("Ціна одиниці"),
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    currency = models.CharField(_("Валюта"), max_length=3, default="UAH")
    vat_rate = models.DecimalField(
        _("Ставка ПДВ, %"),
        max_digits=5,
        decimal_places=2,
        default=Decimal("20.00"),
    )
    notes = models.TextField(_("Примітка"), blank=True, default="")
    created_at = models.DateTimeField(_("Створено"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Оновлено"), auto_now=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ["id"]
        verbose_name = _("Рядок накладної")
        verbose_name_plural = _("Рядки накладної")
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(material__isnull=False, part__isnull=True, assembly__isnull=True)
                    | Q(material__isnull=True, part__isnull=False, assembly__isnull=True)
                    | Q(material__isnull=True, part__isnull=True, assembly__isnull=False)
                ),
                name="receiptline_exactly_one_target",
            ),
            models.CheckConstraint(
                condition=Q(quantity__gt=0),
                name="receiptline_quantity_positive",
            ),
            models.CheckConstraint(
                condition=Q(unit_price__isnull=True) | Q(unit_price__gte=0),
                name="receiptline_unit_price_nonneg",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.__class__.__name__}#{self.pk}"

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def clean(self) -> None:
        errors: dict[str, list[str | _StrPromise]] = {}
        target_count = sum(
            1 for f in (self.material_id, self.part_id, self.assembly_id) if f is not None
        )
        if target_count != 1:
            msg = _("Вкажіть рівно один цільовий FK: material, part або assembly.")
            errors.setdefault("material", []).append(msg)
        if self.receipt_id and self.part_id:
            assert self.part is not None  # FK loaded with part_id
            assert self.receipt is not None  # FK loaded with receipt_id
            if self.part.project_id != self.receipt.project_id:
                errors.setdefault("part", []).append(
                    _("Деталь має належати тому самому проєкту що й накладна."),
                )
        if self.receipt_id and self.assembly_id:
            assert self.assembly is not None  # FK loaded with assembly_id
            assert self.receipt is not None  # FK loaded with receipt_id
            if self.assembly.project_id != self.receipt.project_id:
                errors.setdefault("assembly", []).append(
                    _("Вузол має належати тому самому проєкту що й накладна."),
                )
        if errors:
            raise ValidationError(errors)


class MaterialStockLotQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_deleted=False)

    def deleted(self):
        return self.filter(is_deleted=True)

    def available(self):
        return self.active().filter(quantity__gt=0)


class MaterialStockLot(models.Model):
    """Aggregated raw-material stock: 1 row = N identical pieces of (material, length_mm)."""

    class Origin(models.TextChoices):
        RECEIPT = "receipt", _("Накладна")
        ADJUSTMENT = "adjustment", _("Коригування")

    project = models.ForeignKey(
        "bom.Project",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="material_stock_lots",
    )
    material = models.ForeignKey(
        "catalog.Material",
        on_delete=models.PROTECT,
        related_name="stock_lots",
    )
    warehouse = models.ForeignKey(
        "warehouse.Warehouse",
        on_delete=models.PROTECT,
        related_name="material_stock_lots",
        verbose_name=_("Склад"),
    )
    quantity = models.PositiveIntegerField(_("Кількість"))

    length_mm = models.PositiveIntegerField(_("Довжина, мм"), null=True, blank=True)
    width_mm = models.PositiveIntegerField(_("Ширина, мм"), null=True, blank=True)
    height_mm = models.PositiveIntegerField(_("Висота, мм"), null=True, blank=True)
    weight_kg = models.DecimalField(
        _("Маса, кг"),
        max_digits=10,
        decimal_places=3,
        null=True,
        blank=True,
    )

    origin = models.CharField(_("Джерело"), max_length=16, choices=Origin.choices)
    receipt_line = models.ForeignKey(
        StockReceiptLine,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="created_material_lots",
    )
    purchase_price = models.DecimalField(
        _("Ціна одиниці закупки"),
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )

    notes = models.TextField(_("Примітка"), blank=True, default="")

    is_deleted = models.BooleanField(_("Видалено"), default=False, db_index=True)
    deleted_at = models.DateTimeField(_("Дата видалення"), null=True, blank=True)
    created_at = models.DateTimeField(_("Створено"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Оновлено"), auto_now=True)

    history = HistoricalRecords()
    objects = MaterialStockLotQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = _("Партія сировини")
        verbose_name_plural = _("Партії сировини")
        constraints = [
            models.CheckConstraint(
                condition=(
                    (Q(origin="receipt") & Q(receipt_line__isnull=False))
                    | (Q(origin="adjustment") & Q(receipt_line__isnull=True))
                ),
                name="msl_origin_source_coherent",
            ),
        ]
        indexes = [
            models.Index(
                fields=["project", "material", "is_deleted"],
                name="msl_proj_mat_del_idx",
            ),
            models.Index(
                fields=["project", "material", "length_mm", "is_deleted"],
                name="msl_proj_mat_len_idx",
            ),
            models.Index(
                fields=["warehouse", "material", "is_deleted"],
                name="msl_wh_mat_del_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.__class__.__name__}#{self.pk}"

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def clean(self) -> None:
        errors: dict[str, list[str | _StrPromise]] = {}
        if self.origin == "receipt":
            if self.receipt_line is None:
                errors.setdefault("receipt_line", []).append(_("Обов'язково при origin=receipt."))
        elif self.origin == "adjustment":
            if self.receipt_line is not None:
                errors.setdefault("receipt_line", []).append(_("Заборонено при origin=adjustment."))
            if not self.notes:
                errors.setdefault("notes", []).append(_("Обов'язково при origin=adjustment."))
        if self.receipt_line_id and self.project_id:
            assert self.receipt_line is not None  # FK loaded with receipt_line_id
            if self.receipt_line.receipt.project_id != self.project_id:
                errors.setdefault("receipt_line", []).append(
                    _("Receipt-line має належати тому самому проєкту.")
                )
        if errors:
            raise ValidationError(errors)


class MaterialStockItemQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_deleted=False)

    def deleted(self):
        return self.filter(is_deleted=True)

    def available(self):
        return self.active().filter(status="available")


class MaterialStockItem(models.Model):
    """Per-piece remnant model — only remnants (post-Phase 11.5).

    Raw material stock moved to `MaterialStockLot` (aggregated). This model
    stores only post-cut remnants with unique `length_mm` per row.
    """

    class Status(models.TextChoices):
        AVAILABLE = "available", _("Доступний")
        CONSUMED = "consumed", _("Спожитий")

    class Origin(models.TextChoices):
        WORK_ORDER = "work_order", _("Наряд")
        ADJUSTMENT = "adjustment", _("Коригування")

    project = models.ForeignKey(
        "bom.Project",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="material_stock_items",
    )
    material = models.ForeignKey(
        "catalog.Material",
        on_delete=models.PROTECT,
        related_name="stock_items",
    )
    warehouse = models.ForeignKey(
        "warehouse.Warehouse",
        on_delete=models.PROTECT,
        related_name="material_stock_items",
        verbose_name=_("Склад"),
    )
    origin = models.CharField(_("Джерело"), max_length=16, choices=Origin.choices)

    source_work_order = models.ForeignKey(
        "workorders.WorkOrder",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="produced_material_stock_items",
        verbose_name=_("Наряд-джерело"),
    )
    source_goods_receipt_line = models.ForeignKey(
        "warehouse.GoodsReceiptLine",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_msi",
        verbose_name=_("Рядок прийому з цеху"),
    )

    length_mm = models.PositiveIntegerField(_("Довжина, мм"))
    width_mm = models.PositiveIntegerField(_("Ширина, мм"), null=True, blank=True)
    height_mm = models.PositiveIntegerField(_("Висота, мм"), null=True, blank=True)
    weight_kg = models.DecimalField(
        _("Маса, кг"),
        max_digits=10,
        decimal_places=3,
        null=True,
        blank=True,
    )
    purchase_price = models.DecimalField(
        _("Ціна одиниці закупки"),
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    notes = models.TextField(_("Примітка"), blank=True, default="")

    status = models.CharField(
        _("Статус"),
        max_length=16,
        choices=Status.choices,
        default=Status.AVAILABLE,
    )
    is_deleted = models.BooleanField(_("Видалено"), default=False, db_index=True)
    deleted_at = models.DateTimeField(_("Дата видалення"), null=True, blank=True)

    created_at = models.DateTimeField(_("Створено"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Оновлено"), auto_now=True)

    history = HistoricalRecords()
    objects = MaterialStockItemQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = _("Обрізок матеріалу")
        verbose_name_plural = _("Обрізки матеріалу")
        constraints = [
            models.CheckConstraint(
                condition=(
                    (Q(origin="work_order") & Q(source_work_order__isnull=False))
                    | (Q(origin="adjustment") & Q(source_work_order__isnull=True))
                ),
                name="msi_origin_source_coherent",
            ),
        ]
        indexes = [
            models.Index(
                fields=["project", "material", "status"],
                name="msi_project_mat_status_idx",
            ),
            models.Index(fields=["project", "is_deleted"], name="msi_project_is_deleted_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.__class__.__name__}#{self.pk}"

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def clean(self) -> None:
        errors: dict[str, list[str | _StrPromise]] = {}
        if self.origin == "work_order":
            if self.source_work_order is None:
                errors.setdefault("source_work_order", []).append(
                    _("Обов'язково при origin=work_order.")
                )
        elif self.origin == "adjustment":
            if self.source_work_order is not None:
                errors.setdefault("source_work_order", []).append(
                    _("Заборонено при origin=adjustment.")
                )
            if not self.notes:
                errors.setdefault("notes", []).append(_("Обов'язково при origin=adjustment."))
        if errors:
            raise ValidationError(errors)


class StockItemQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_deleted=False)

    def deleted(self):
        return self.filter(is_deleted=True)

    def available(self):
        return self.active().filter(status=StockItem.Status.AVAILABLE)

    def consumed(self):
        return self.active().filter(status=StockItem.Status.CONSUMED)


class StockItem(models.Model):
    class ItemKind(models.TextChoices):
        PART = "part", _("Деталь")
        ASSEMBLY = "assembly", _("Вузол")

    class Origin(models.TextChoices):
        RECEIPT = "receipt", _("Накладна")
        WORK_ORDER = "work_order", _("Наряд")
        ADJUSTMENT = "adjustment", _("Коригування")

    class Status(models.TextChoices):
        AVAILABLE = "available", _("Доступний")
        CONSUMED = "consumed", _("Спожитий")

    project = models.ForeignKey(
        "bom.Project",
        on_delete=models.PROTECT,
        related_name="stock_items",
    )
    item_kind = models.CharField(_("Тип"), max_length=16, choices=ItemKind.choices)
    part = models.ForeignKey(
        "bom.Part",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="stock_items",
    )
    assembly = models.ForeignKey(
        "bom.Assembly",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="stock_items",
    )
    origin = models.CharField(_("Джерело"), max_length=16, choices=Origin.choices)

    receipt_line = models.ForeignKey(
        StockReceiptLine,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="created_stock_items",
    )
    source_work_order = models.ForeignKey(
        "workorders.WorkOrder",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="produced_stock_items",
        verbose_name=_("Наряд-джерело"),
    )
    # Провенанс GR (ортогональний до `origin` — як на MaterialStockItem):
    # `source_goods_receipt_line` — рядок GR, який СТВОРИВ цю штуку (для точного
    # реверсу при unpost). Поле `consumed_by_goods_receipt_line` прибрано
    # (ADR-0007): прихідний receive-only, складових не споживає — споживання
    # деталей живе на `MaterialIssueNote` (status-flip + simple-history).
    # SET_NULL (а не PROTECT) щоб draft-delete GR не блокувався soft-deleted
    # історичними штуками, що FK-вказують на його рядки.
    source_goods_receipt_line = models.ForeignKey(
        "warehouse.GoodsReceiptLine",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_stock_items",
        verbose_name=_("Рядок прийому з цеху (створення)"),
    )
    warehouse = models.ForeignKey(
        "warehouse.Warehouse",
        on_delete=models.PROTECT,
        related_name="stock_items",
        verbose_name=_("Склад"),
    )

    status = models.CharField(
        _("Статус"),
        max_length=16,
        choices=Status.choices,
        default=Status.AVAILABLE,
    )
    purchase_price = models.DecimalField(
        _("Ціна одиниці закупки"),
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    notes = models.TextField(_("Примітка"), blank=True, default="")

    is_deleted = models.BooleanField(_("Видалено"), default=False, db_index=True)
    deleted_at = models.DateTimeField(_("Дата видалення"), null=True, blank=True)

    created_at = models.DateTimeField(_("Створено"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Оновлено"), auto_now=True)

    history = HistoricalRecords()
    objects = StockItemQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = _("Штука деталі/вузла")
        verbose_name_plural = _("Штуки деталей/вузлів")
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(item_kind="part", part__isnull=False, assembly__isnull=True)
                    | Q(item_kind="assembly", part__isnull=True, assembly__isnull=False)
                ),
                name="stockitem_kind_matches_fk",
            ),
            models.CheckConstraint(
                condition=(
                    (
                        Q(origin="receipt")
                        & Q(receipt_line__isnull=False)
                        & Q(source_work_order__isnull=True)
                    )
                    | (
                        Q(origin="adjustment")
                        & Q(receipt_line__isnull=True)
                        & Q(source_work_order__isnull=True)
                    )
                    | (
                        Q(origin="work_order")
                        & Q(receipt_line__isnull=True)
                        & Q(source_work_order__isnull=False)
                    )
                ),
                name="stockitem_origin_source_coherent",
            ),
        ]
        indexes = [
            models.Index(fields=["project", "item_kind"], name="stockitem_project_kind_idx"),
            models.Index(fields=["project", "is_deleted"], name="stockitem_proj_del_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.__class__.__name__}#{self.pk}"

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def clean(self) -> None:
        errors: dict[str, list[str | _StrPromise]] = {}
        if self.origin == "receipt":
            if self.receipt_line is None:
                errors.setdefault("receipt_line", []).append(_("Обов'язково при origin=receipt."))
            if self.source_work_order is not None:
                errors.setdefault("source_work_order", []).append(
                    _("Заборонено при origin=receipt.")
                )
        elif self.origin == "adjustment":
            if self.receipt_line is not None:
                errors.setdefault("receipt_line", []).append(_("Заборонено при origin=adjustment."))
            if self.source_work_order is not None:
                errors.setdefault("source_work_order", []).append(
                    _("Заборонено при origin=adjustment.")
                )
        elif self.origin == "work_order":
            if self.source_work_order is None:
                errors.setdefault("source_work_order", []).append(
                    _("Обов'язково при origin=work_order.")
                )
            if self.receipt_line is not None:
                errors.setdefault("receipt_line", []).append(_("Заборонено при origin=work_order."))
        t = self.target
        if t is not None and self.project_id and t.project_id != self.project_id:
            key = "part" if self.item_kind == self.ItemKind.PART else "assembly"
            errors.setdefault(key, []).append(_("Target має належати тому самому проєкту."))
        if self.receipt_line_id and self.project_id:
            assert self.receipt_line is not None  # FK loaded with receipt_line_id
            if self.receipt_line.receipt.project_id != self.project_id:
                errors.setdefault("receipt_line", []).append(
                    _("Receipt-line має належати тому самому проєкту.")
                )
        # ADR-0006: warehouse — чиста локація (NOT NULL), без project-barrier.
        # Деталь/вузол може лежати у будь-якому складі; власність тримає
        # StockItem.project (catalog-locked вище).
        if errors:
            raise ValidationError(errors)

    @property
    def target(self):
        return self.part if self.item_kind == self.ItemKind.PART else self.assembly
