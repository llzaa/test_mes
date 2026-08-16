from __future__ import annotations

from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.db import transaction as db_transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.inventory.models import StockItem

if TYPE_CHECKING:
    from apps.core.models import User


@db_transaction.atomic
def soft_delete_stock_item(lot: StockItem, user: User, reason: str) -> None:
    lot = StockItem.objects.select_for_update().get(pk=lot.pk)
    if lot.is_deleted:
        raise ValidationError({"is_deleted": _("Lot вже видалений.")})
    if lot.status == StockItem.Status.CONSUMED:
        raise ValidationError({"status": _("Не можна видалити спожиту штуку.")})
    if not reason:
        raise ValidationError({"reason": _("Потрібно вказати причину видалення.")})
    lot.is_deleted = True
    lot.deleted_at = timezone.now()
    lot.save(update_fields=["is_deleted", "deleted_at", "updated_at"])
