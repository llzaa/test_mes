from __future__ import annotations

from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.db import transaction as db_transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.inventory.models import MaterialStockItem

if TYPE_CHECKING:
    from apps.core.models import User


@db_transaction.atomic
def soft_delete_material_stock_item(msi: MaterialStockItem, user: User, reason: str) -> None:
    msi = MaterialStockItem.objects.select_for_update().get(pk=msi.pk)
    if msi.is_deleted:
        raise ValidationError({"is_deleted": _("Item вже видалений.")})
    if msi.status == MaterialStockItem.Status.CONSUMED:
        raise ValidationError({"status": _("Не можна видалити спожитий item.")})
    if not reason:
        raise ValidationError({"reason": _("Потрібно вказати причину видалення.")})
    msi.is_deleted = True
    msi.deleted_at = timezone.now()
    msi.save(update_fields=["is_deleted", "deleted_at", "updated_at"])
