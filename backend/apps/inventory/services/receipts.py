from __future__ import annotations

from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.db import transaction as db_transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.inventory.models import (
    MaterialStockLot,
    StockItem,
    StockReceipt,
    StockReceiptLine,
)

if TYPE_CHECKING:
    from apps.core.models import User


@db_transaction.atomic
def post_receipt(
    receipt: StockReceipt,
    user: User,
) -> StockReceipt:
    """Transition draft → posted.

    Облікова дата документа — `document_date` (редагується в чернетці); заднім
    числом проводимо саме через неї. `posted_at` — read-only аудит фактичного
    моменту проведення (`timezone.now()`), оператор його не задає.
    """
    receipt = StockReceipt.objects.select_for_update().get(pk=receipt.pk)
    _validate_can_post(receipt)
    for line in receipt.lines.all():
        if line.material_id is not None:
            _create_material_stock_lot(line, user)
        elif line.part_id is not None:
            _create_part_stock_item(line, user)
        elif line.assembly_id is not None:
            _create_assembly_stock_item(line, user)
    receipt.status = StockReceipt.Status.POSTED
    receipt.posted_at = timezone.now()
    receipt.save(update_fields=["status", "posted_at"])
    return receipt


@db_transaction.atomic
def unpost_receipt(receipt: StockReceipt, user: User) -> StockReceipt:
    """Transition posted → draft, soft-delete the lots created by this receipt.

    Universal post/unpost pattern: receipt has only DRAFT/POSTED states. Cancel
    is not terminal — to remove a posted receipt, unpost (returning to DRAFT)
    and then `delete_draft_receipt`.

    Guard: every lot created by this receipt must still hold its full original
    quantity and be alive. If a downstream document (GR, MIN, cutter) touched
    the lot, the user must unpost that downstream document first.
    """
    receipt = StockReceipt.objects.select_for_update().get(pk=receipt.pk)
    if receipt.status != StockReceipt.Status.POSTED:
        raise ValidationError({"status": _("Розпровести можна тільки проведену накладну.")})

    _validate_items_untouched(receipt)
    _soft_delete_created_lots(receipt)

    receipt.status = StockReceipt.Status.DRAFT
    receipt.posted_at = None
    receipt.save(update_fields=["status", "posted_at"])
    return receipt


@db_transaction.atomic
def delete_draft_receipt(receipt: StockReceipt, user: User) -> None:
    receipt = StockReceipt.objects.select_for_update().get(pk=receipt.pk)
    if receipt.status != StockReceipt.Status.DRAFT:
        raise ValidationError({"status": _("Hard-delete можливий тільки для чернетки.")})
    receipt.delete()


def _validate_can_post(receipt: StockReceipt) -> None:
    receipt = StockReceipt.objects.select_for_update().get(pk=receipt.pk)
    if receipt.status != StockReceipt.Status.DRAFT:
        raise ValidationError({"status": _("Провести можна тільки чернетку.")})
    if not receipt.lines.exists():
        raise ValidationError({"lines": _("Накладна без рядків — нема чого проводити.")})
    # Stock зберігається per-project — `MaterialStockLot.project` та
    # `StockItem.project` обидва NOT NULL. Тому для post будь-якої накладної
    # потрібен проєкт.
    if receipt.project_id is None:
        raise ValidationError(
            {
                "project_id": _("Оберіть проєкт перед проведенням накладної."),
            }
        )
    # T6: warehouse призначення обов'язковий на post; nullable у DRAFT.
    if receipt.destination_warehouse_id is None:
        raise ValidationError(
            {
                "destination_warehouse": _(
                    "Оберіть склад призначення перед проведенням накладної."
                ),
            }
        )
    # ADR-0006: warehouse — чиста локація без project-barrier. StockReceipt
    # створює stock з `project = receipt.project` незалежно від складу.


def _validate_items_untouched(receipt: StockReceipt) -> None:
    """Кожен лот/штука, створений рядком цієї накладної, має бути в первозданному стані.

    Сировинні (raw aggregated MaterialStockLot, 1 рядок з qty=N): `is_deleted=False`
    і `quantity == receipt_line.quantity`. Будь-яка зміна qty означає що
    downstream-документ зачепив лот.

    Деталі/вузли (StockItem per-piece, N рядків з quantity=1 кожен):
    `count(line.created_stock_items.filter(is_deleted=False, status=AVAILABLE)) == line.quantity`.
    Будь-яка штука consumed (status=CONSUMED) або deleted — downstream touched.
    """
    for line in receipt.lines.all():
        for lot in line.created_material_lots.all():
            if lot.is_deleted or lot.quantity != line.quantity:
                raise ValidationError(
                    {
                        "non_field_errors": [
                            _(
                                "Сировинний лот #%(id)s вже зачеплений downstream-документом — "
                                "спочатку розпровести його."
                            )
                            % {"id": lot.id}
                        ]
                    }
                )
        if line.part_id is not None or line.assembly_id is not None:
            available_count = line.created_stock_items.filter(
                is_deleted=False, status=StockItem.Status.AVAILABLE
            ).count()
            if available_count != line.quantity:
                raise ValidationError(
                    {
                        "non_field_errors": [
                            _(
                                "Штуки рядка #%(id)s вже зачеплені downstream-документом "
                                "(доступно %(avail)s з %(req)s) — спочатку розпровести "
                                "залежні документи."
                            )
                            % {
                                "id": line.id,
                                "avail": available_count,
                                "req": line.quantity,
                            }
                        ]
                    }
                )


def _soft_delete_created_lots(receipt: StockReceipt) -> None:
    """Реверс post-ефекту: soft-delete створених лотів/штук.

    Для raw aggregated MSL: 1 рядок → quantity=0 + is_deleted=True.
    Для per-piece StockItem: всі N рядків → is_deleted=True (quantity лишається 1).
    """
    now = timezone.now()
    for line in receipt.lines.all():
        for lot in line.created_material_lots.all():
            lot.is_deleted = True
            lot.deleted_at = now
            lot.quantity = 0
            lot.save(update_fields=["is_deleted", "deleted_at", "quantity", "updated_at"])
        if line.part_id is not None or line.assembly_id is not None:
            # Per-row save() цикл — щоб simple_history створив snapshots для
            # кожної штуки (bypass через .update() пропустив би audit).
            for lot in line.created_stock_items.filter(is_deleted=False):
                lot.is_deleted = True
                lot.deleted_at = now
                lot.save(update_fields=["is_deleted", "deleted_at", "updated_at"])


def _create_material_stock_lot(line: StockReceiptLine, user: User) -> None:
    """Створює агрегований raw-лот на receipt-line.

    1 рядок receipt = 1 MaterialStockLot з `quantity = line.quantity`.
    Warehouse береться з `sr.destination_warehouse` (валідовано у
    `_validate_can_post`).
    """
    assert line.material_id is not None  # narrowed by caller dispatch
    assert line.receipt.project_id is not None  # validated у _validate_can_post()
    assert line.receipt.destination_warehouse_id is not None  # validated above
    MaterialStockLot.objects.create(
        project_id=line.receipt.project_id,
        material_id=line.material_id,
        warehouse_id=line.receipt.destination_warehouse_id,
        quantity=line.quantity,
        length_mm=line.length_mm,
        weight_kg=line.weight_kg,
        origin=MaterialStockLot.Origin.RECEIPT,
        receipt_line=line,
    )


def _create_part_stock_item(line: StockReceiptLine, user: User) -> None:
    """Per-piece: створює `line.quantity` StockItem рядків з quantity=1.

    Warehouse береться з `sr.destination_warehouse` (валідовано у
    `_validate_can_post`).
    """
    assert line.receipt.project_id is not None  # validated у _validate_can_post()
    assert line.receipt.destination_warehouse_id is not None  # validated above
    for _i in range(line.quantity):
        StockItem.objects.create(
            project_id=line.receipt.project_id,
            item_kind=StockItem.ItemKind.PART,
            part_id=line.part_id,
            warehouse_id=line.receipt.destination_warehouse_id,
            origin=StockItem.Origin.RECEIPT,
            receipt_line=line,
            status=StockItem.Status.AVAILABLE,
        )


def _create_assembly_stock_item(line: StockReceiptLine, user: User) -> None:
    """Per-piece: створює `line.quantity` StockItem рядків з quantity=1.

    Warehouse береться з `sr.destination_warehouse` (валідовано у
    `_validate_can_post`).
    """
    assert line.receipt.project_id is not None  # validated у _validate_can_post()
    assert line.receipt.destination_warehouse_id is not None  # validated above
    for _i in range(line.quantity):
        StockItem.objects.create(
            project_id=line.receipt.project_id,
            item_kind=StockItem.ItemKind.ASSEMBLY,
            assembly_id=line.assembly_id,
            warehouse_id=line.receipt.destination_warehouse_id,
            origin=StockItem.Origin.RECEIPT,
            receipt_line=line,
            status=StockItem.Status.AVAILABLE,
        )
