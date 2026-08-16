from __future__ import annotations

from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _
from simple_history.models import HistoricalRecords

if TYPE_CHECKING:
    from django.utils.functional import _StrPromise


class Warehouse(models.Model):
    """Іменований контейнер для фізичного stock-у — чиста фізична локація (ADR-0006).

    Склад описує лише «де лежить» stock, не «чиє воно». Власність несе сам
    stock (`MaterialStockLot.project` / `MaterialStockItem.project` — nullable;
    `StockItem.project` — catalog-locked). Усі склади рівнозначні; терміни
    «глобальний склад» / «проектний склад» більше не вживаються.
    """

    code = models.CharField(_("Код"), max_length=32, unique=True)
    name = models.CharField(_("Назва"), max_length=255)
    responsible = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        related_name="responsible_warehouses",
        verbose_name=_("Відповідальний"),
    )
    notes = models.TextField(_("Примітка"), blank=True, default="")
    is_active = models.BooleanField(_("Активний"), default=True)
    created_at = models.DateTimeField(_("Створено"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Оновлено"), auto_now=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ["code"]
        verbose_name = _("Склад")
        verbose_name_plural = _("Склади")

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"


class GoodsReceiptNumberSequence(models.Model):
    """Sequence per (project, year) для номерів `GoodsReceipt`."""

    project = models.ForeignKey(
        "bom.Project",
        on_delete=models.CASCADE,
        related_name="gr_number_sequences",
    )
    year = models.PositiveSmallIntegerField()
    next_number = models.PositiveIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["project", "year"], name="uniq_gr_seq_project_year"),
        ]
        ordering = ["project_id", "year"]
        verbose_name = _("Лічильник номера прийому з цеху")
        verbose_name_plural = _("Лічильники номерів прийому з цеху")

    def __str__(self) -> str:
        return f"{self.project_id}-GR-{self.year}: next={self.next_number}"


class GoodsReceipt(models.Model):
    """Прийом матеріалів / деталей / вузлів на склад з цеху.

    Документ ADR-0003 #3. Фіксує `WAREHOUSE IN` для готових продуктів виробництва
    та для повернутого матеріалу (whole pieces → MaterialStockLot find-or-merge;
    remnants → нові MaterialStockItem). В Ітер 1 — standalone (work_order
    optional). В Ітер 2 буде прив'язка до WO + WIP_CONSUME коли on-WO.
    """

    class Status(models.TextChoices):
        DRAFT = "draft", _("Чернетка")
        POSTED = "posted", _("Проведено")

    number = models.CharField(_("Номер"), max_length=20, unique=True)
    receipt_date = models.DateField(_("Дата прийому"))
    project = models.ForeignKey(
        "bom.Project",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="goods_receipts",
        verbose_name=_("Проєкт"),
    )
    work_order = models.ForeignKey(
        "workorders.WorkOrder",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="goods_receipts",
        verbose_name=_("Наряд"),
    )
    storekeeper = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        related_name="received_goods_receipts",
        verbose_name=_("Комірник"),
    )
    destination_warehouse = models.ForeignKey(
        "warehouse.Warehouse",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="incoming_goods_receipts",
        verbose_name=_("Склад призначення"),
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
        related_name="created_goods_receipts",
        verbose_name=_("Створив"),
    )
    production_report = models.OneToOneField(
        "workorders.ProductionReport",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="goods_receipt",
        verbose_name=_("Звіт виробництва"),
    )

    history = HistoricalRecords()

    class Meta:
        ordering = ["-receipt_date", "-id"]
        verbose_name = _("Прийом з цеху")
        verbose_name_plural = _("Прийоми з цеху")

    def __str__(self) -> str:
        return f"{self.number} ({self.receipt_date})"


class GoodsReceiptLine(models.Model):
    """Рядок документа прийому з цеху.

    Polymorphic target — рівно один з {material, part, assembly}.
    `is_remnant=True` дозволено лише для material lines (для деталей/вузлів
    концепція обрізка нечинна).
    """

    receipt = models.ForeignKey(
        GoodsReceipt,
        on_delete=models.CASCADE,
        related_name="lines",
        verbose_name=_("Документ"),
    )
    material = models.ForeignKey(
        "catalog.Material",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="goods_receipt_lines",
    )
    part = models.ForeignKey(
        "bom.Part",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="goods_receipt_lines",
    )
    assembly = models.ForeignKey(
        "bom.Assembly",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="goods_receipt_lines",
    )
    qty = models.PositiveIntegerField(_("Кількість"))
    length_mm = models.PositiveIntegerField(_("Довжина, мм"), null=True, blank=True)
    width_mm = models.PositiveIntegerField(_("Ширина, мм"), null=True, blank=True)
    height_mm = models.PositiveIntegerField(_("Висота, мм"), null=True, blank=True)
    weight_kg = models.DecimalField(
        _("Маса однієї одиниці, кг"),
        max_digits=10,
        decimal_places=3,
        null=True,
        blank=True,
    )
    is_remnant = models.BooleanField(
        _("Обрізок"),
        default=False,
        help_text=_("Лише для матеріалу: True = обрізок (новий MSI); False = цілий шматок."),
    )
    notes = models.CharField(_("Нотатки"), max_length=255, blank=True, default="")

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(
                        material__isnull=False,
                        part__isnull=True,
                        assembly__isnull=True,
                    )
                    | Q(
                        material__isnull=True,
                        part__isnull=False,
                        assembly__isnull=True,
                    )
                    | Q(
                        material__isnull=True,
                        part__isnull=True,
                        assembly__isnull=False,
                    )
                ),
                name="goods_receipt_line_exactly_one_target",
            ),
            models.CheckConstraint(
                condition=Q(qty__gt=0),
                name="goods_receipt_line_qty_positive",
            ),
            models.CheckConstraint(
                condition=Q(is_remnant=False) | Q(material__isnull=False),
                name="goods_receipt_line_remnant_requires_material",
            ),
        ]
        ordering = ["id"]
        verbose_name = _("Рядок прийому з цеху")
        verbose_name_plural = _("Рядки прийому з цеху")

    def __str__(self) -> str:
        return f"GoodsReceiptLine#{self.pk}"

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def clean(self) -> None:
        errors: dict[str, list[str | _StrPromise]] = {}
        target_count = sum(
            1 for f in (self.material_id, self.part_id, self.assembly_id) if f is not None
        )
        if target_count != 1:
            errors.setdefault("material", []).append(
                _("Вкажіть рівно один цільовий FK: material, part або assembly.")
            )
        if self.is_remnant and self.material_id is None:
            errors.setdefault("is_remnant", []).append(_("Обрізок дозволено лише для матеріалу."))
        if self.material_id is not None and self.length_mm is None:
            errors.setdefault("length_mm", []).append(_("Довжина обов'язкова для матеріалу."))
        if errors:
            raise ValidationError(errors)


class TransferNumberSequence(models.Model):
    """Sequence per (warehouse, year) для номерів `Transfer` (вихідний склад)."""

    warehouse = models.ForeignKey(
        "Warehouse",
        on_delete=models.CASCADE,
        related_name="transfer_seqs",
    )
    year = models.PositiveSmallIntegerField()
    next_number = models.PositiveIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["warehouse", "year"],
                name="uniq_transfer_seq_warehouse_year",
            ),
        ]
        ordering = ["warehouse_id", "year"]
        verbose_name = _("Лічильник номера переміщення")
        verbose_name_plural = _("Лічильники номерів переміщення")

    def __str__(self) -> str:
        return f"{self.warehouse_id}-T-{self.year}: next={self.next_number}"


class Transfer(models.Model):
    """Переміщення (Transfer) — складський документ перенесення stock-у між
    двома `Warehouse`. Підтримує `MaterialStockLot` (split + find-or-merge у
    destination) та `MaterialStockItem` (rebind warehouse).

    Lifecycle: ``draft ↔ posted`` (universal post/unpost, ADR-0005).
    """

    class Status(models.TextChoices):
        DRAFT = "draft", _("Чернетка")
        POSTED = "posted", _("Проведено")

    number = models.CharField(_("Номер"), max_length=32, unique=True)
    source_warehouse = models.ForeignKey(
        Warehouse,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="outgoing_transfers",
        verbose_name=_("Склад-джерело"),
    )
    destination_warehouse = models.ForeignKey(
        Warehouse,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="incoming_transfers",
        verbose_name=_("Склад призначення"),
    )
    target_project = models.ForeignKey(
        "bom.Project",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="target_transfers",
        verbose_name=_("Проєкт призначення"),
        help_text=_(
            "Перепризначення власності матеріалу/обрізку (NULL = нічийний). "
            "Деталь/вузол — має дорівнювати їх проєкту (catalog-locked)."
        ),
    )
    transfer_date = models.DateField(_("Дата переміщення"))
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
        related_name="created_transfers",
        verbose_name=_("Створив"),
    )

    history = HistoricalRecords()

    class Meta:
        ordering = ["-transfer_date", "-id"]
        verbose_name = _("Переміщення")
        verbose_name_plural = _("Переміщення")

    def __str__(self) -> str:
        return f"{self.number} ({self.transfer_date})"

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def clean(self) -> None:
        """No-op guard (ADR-0006): same source==dest дозволено, якщо документ
        змінює власність (`target_project`) хоча б одного рядка. Заборонено лише
        повний no-op — той самий склад І жоден рядок не змінює проект.

        Якщо рядків ще немає (DRAFT-stage), нічого не raise-имо — post-time
        валідація (`post_transfer`) зловить порожній/no-op документ.
        """
        super().clean()
        if not self.source_warehouse_id or self.source_warehouse_id != self.destination_warehouse_id:
            return
        if not self.pk:
            return  # ще немає рядків (новий документ) — post-time guard
        lines = list(self.lines.all())
        if not lines:
            return
        target_pid = self.target_project_id
        changes_project = any(self._line_current_project_id(ln) != target_pid for ln in lines)
        if not changes_project:
            raise ValidationError(
                {
                    "destination_warehouse": [
                        _(
                            "No-op переміщення: той самий склад і жоден рядок не "
                            "змінює проєкт."
                        )
                    ]
                }
            )

    @staticmethod
    def _line_current_project_id(line: TransferLine) -> int | None:
        """Поточний проєкт-власник stock-у рядка (до post)."""
        if line.material_stock_lot is not None:
            return line.material_stock_lot.project_id
        if line.material_stock_item is not None:
            return line.material_stock_item.project_id
        if line.stock_item is not None:
            return line.stock_item.project_id
        return None


class TransferLine(models.Model):
    """Рядок документа переміщення.

    Polymorphic target — рівно один з {material_stock_lot, material_stock_item,
    stock_item}. `original_project` фіксує власність партії на момент post для
    відновлення на unpost (ADR-0006).
    """

    transfer = models.ForeignKey(
        Transfer,
        on_delete=models.CASCADE,
        related_name="lines",
        verbose_name=_("Документ"),
    )
    material_stock_lot = models.ForeignKey(
        "inventory.MaterialStockLot",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="transfer_lines",
        verbose_name=_("Лот сировини"),
    )
    material_stock_item = models.ForeignKey(
        "inventory.MaterialStockItem",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="transfer_lines",
        verbose_name=_("Обрізок"),
    )
    stock_item = models.ForeignKey(
        "inventory.StockItem",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="transfer_lines",
        verbose_name=_("Деталь/вузол"),
    )
    original_project = models.ForeignKey(
        "bom.Project",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("Вихідний проєкт"),
        help_text=_("project партії на момент post — для відновлення на unpost."),
    )
    quantity = models.PositiveIntegerField(_("Кількість"))
    notes = models.CharField(_("Нотатки"), max_length=255, blank=True, default="")

    class Meta:
        constraints = [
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
                name="transferline_exactly_one_target",
            ),
            models.CheckConstraint(
                condition=Q(quantity__gt=0),
                name="transferline_qty_positive",
            ),
            models.CheckConstraint(
                condition=(
                    Q(material_stock_item__isnull=True, stock_item__isnull=True)
                    | Q(quantity=1)
                ),
                name="transferline_perpiece_quantity_must_be_1",
            ),
        ]
        ordering = ["id"]
        verbose_name = _("Рядок переміщення")
        verbose_name_plural = _("Рядки переміщення")

    def __str__(self) -> str:
        return f"TransferLine#{self.pk}"

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def clean(self) -> None:
        errors: dict[str, list[str | _StrPromise]] = {}
        target_count = sum(
            1
            for f in (
                self.material_stock_lot_id,
                self.material_stock_item_id,
                self.stock_item_id,
            )
            if f is not None
        )
        if target_count != 1:
            errors.setdefault("material_stock_lot", []).append(
                _(
                    "Вкажіть рівно один цільовий FK: material_stock_lot, "
                    "material_stock_item або stock_item."
                )
            )
        if self.quantity is None or self.quantity <= 0:
            errors.setdefault("quantity", []).append(_("Кількість має бути більшою за 0."))
        # Per-piece (обрізок MSI або деталь/вузол StockItem) — завжди 1 штука.
        if (
            self.material_stock_item_id is not None or self.stock_item_id is not None
        ) and self.quantity != 1:
            errors.setdefault("quantity", []).append(
                _("Для per-piece (обрізок / деталь / вузол) кількість має бути рівно 1.")
            )
        if errors:
            raise ValidationError(errors)
