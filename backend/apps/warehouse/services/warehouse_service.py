"""Warehouse catalog service — functions, не classes (AGENTS rule).

CRUD + delete-protection. ADR-0006: ``warehouse`` тепер NOT NULL на всьому
stock-у (включно зі spent/historical рядками), без SET_NULL. Тому hard-delete
дозволено ЛИШЕ коли на склад НЕМАЄ жодного посилання (ні stock, ні документи).
Якщо склад колись щось містив — лише ``is_active=False`` (архівування).
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.warehouse.models import Warehouse

_ALLOWED_UPDATE_FIELDS = frozenset(
    {"code", "name", "responsible_id", "notes", "is_active"},
)


@transaction.atomic
def create_warehouse(
    *,
    code: str,
    name: str,
    responsible_id: int,
    notes: str = "",
    is_active: bool = True,
) -> Warehouse:
    """Create a Warehouse with ``full_clean()`` validation."""
    w = Warehouse(
        code=code,
        name=name,
        responsible_id=responsible_id,
        notes=notes,
        is_active=is_active,
    )
    w.full_clean()
    w.save()
    return w


@transaction.atomic
def update_warehouse(warehouse_id: int, **fields: Any) -> Warehouse:
    """Update allowed fields on a Warehouse. Locks the row for the txn."""
    w = Warehouse.objects.select_for_update().get(id=warehouse_id)
    for key, value in fields.items():
        if key in _ALLOWED_UPDATE_FIELDS:
            setattr(w, key, value)
    w.full_clean()
    w.save()
    return w


@transaction.atomic
def _assert_no_references(warehouse_id: int) -> None:
    """Validate the warehouse has NO reference at all (ADR-0006).

    Оскільки ``warehouse`` тепер NOT NULL на всьому stock-у (без SET_NULL),
    склад можна hard-delete лише якщо на нього не вказує ЖОДЕН рядок —
    включно зі spent/historical (CONSUMED / soft-deleted) stock-ом і будь-яким
    документом. Якщо склад колись щось містив — лишається тільки архівування
    (``is_active=False``).

    Перевіряємо stock-таблиці (під ``select_for_update()``) ANY-status:
    - ``MaterialStockLot`` (будь-яка кількість / deleted)
    - ``MaterialStockItem`` (будь-який статус / deleted)
    - ``StockItem`` (будь-який статус / deleted)

    Плюс DOCUMENT FK guards (``Transfer``, ``GoodsReceipt``,
    ``MaterialIssueNote``, ``StockReceipt``).
    """
    # Local imports — уникнути app-cycle (inventory імпортує warehouse через FK).
    from apps.inventory.models import (
        MaterialStockItem,
        MaterialStockLot,
        StockItem,
        StockReceipt,
    )
    from apps.warehouse.models import GoodsReceipt, Transfer
    from apps.workorders.models import MaterialIssueNote

    if (
        MaterialStockLot.objects.select_for_update()
        .filter(warehouse_id=warehouse_id)
        .exists()
    ):
        raise ValidationError(
            {"warehouse": [_("У складі є записи MaterialStockLot (партії сировини).")]},
        )
    if (
        MaterialStockItem.objects.select_for_update()
        .filter(warehouse_id=warehouse_id)
        .exists()
    ):
        raise ValidationError(
            {"warehouse": [_("У складі є записи MaterialStockItem (обрізки).")]},
        )
    if (
        StockItem.objects.select_for_update()
        .filter(warehouse_id=warehouse_id)
        .exists()
    ):
        raise ValidationError(
            {"warehouse": [_("У складі є записи StockItem (деталі/вузли).")]},
        )

    # Document references (PROTECT FKs) — мають бути 0 для hard delete.
    if Transfer.objects.filter(
        Q(source_warehouse_id=warehouse_id) | Q(destination_warehouse_id=warehouse_id),
    ).exists():
        raise ValidationError(
            {"warehouse": [_("У складі є документи Transfer (переміщення).")]},
        )
    if GoodsReceipt.objects.filter(destination_warehouse_id=warehouse_id).exists():
        raise ValidationError(
            {"warehouse": [_("У складі є GoodsReceipt (прийоми з цеху).")]},
        )
    if MaterialIssueNote.objects.filter(source_warehouse_id=warehouse_id).exists():
        raise ValidationError(
            {"warehouse": [_("У складі є MaterialIssueNote (видачі матеріалу).")]},
        )
    if StockReceipt.objects.filter(destination_warehouse_id=warehouse_id).exists():
        raise ValidationError(
            {"warehouse": [_("У складі є StockReceipt (зовнішні приходи).")]},
        )


@transaction.atomic
def delete_warehouse(warehouse_id: int) -> None:
    """Hard-delete a Warehouse — лише якщо на нього немає жодного посилання.

    ADR-0006: ``warehouse`` NOT NULL на всьому stock-у, без SET_NULL. Склад,
    через який щось колись проходило, hard-delete-нути не можна (лише
    ``is_active=False``). ``_assert_no_references`` блокує видалення з людським
    повідомленням ще до самого ``delete()``.
    """
    w = Warehouse.objects.select_for_update().get(id=warehouse_id)
    _assert_no_references(warehouse_id)
    w.delete()
