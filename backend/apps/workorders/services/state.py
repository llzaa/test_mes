from __future__ import annotations

from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.db import transaction as db_transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.inventory.models import MaterialStockItem, StockItem
from apps.workorders.models import WorkOrder, WorkOrderStatus
from apps.workorders.services import validators

if TYPE_CHECKING:
    from django.utils.functional import Promise

    from apps.core.models import User


def _assert_status(wo: WorkOrder, allowed: set[str], action_label: str | Promise) -> None:
    if wo.status not in allowed:
        raise ValidationError(
            {
                "status": [
                    _("Дія «%(action)s» недоступна для статусу «%(status)s».")
                    % {"action": action_label, "status": wo.get_status_display()}
                ]
            }
        )


def _assert_work_date_set(wo: WorkOrder) -> None:
    if wo.work_date is None:
        raise ValidationError({"work_date": [_("Вкажіть дату роботи перед проведенням.")]})


def _seed_output_actuals(wo: WorkOrder) -> None:
    for ol in wo.output_lines.all():
        if ol.actual_quantity is None:
            ol.actual_quantity = ol.quantity
            ol.save(update_fields=["actual_quantity"])


@db_transaction.atomic
def post_work_order(
    wo: WorkOrder,
    user: User,
    *,
    allow_deviation: bool = False,
    deviation_reason: str = "",
) -> WorkOrder:
    """Transition DRAFT → POSTED (ADR-0004 єдиний lock-перехід).

    Об'єднує валідації колишніх `issue` (дефіцити + snapshot + lock stock)
    і `post` (валідація плану з POSTED PR + upsert OutputLine snapshot).
    WO.post НЕ робить stock-мутацій — вони живуть у MIN/GR/SR.
    """
    from django.db.models import Sum

    from apps.workorders.models import (
        ProductionReport,
        ProductionReportLine,
        WorkOrderOutputLine,
    )

    wo = WorkOrder.objects.select_for_update().get(pk=wo.pk)
    _assert_status(wo, {WorkOrderStatus.DRAFT}, _("Провести"))
    _assert_work_date_set(wo)

    # ---- 1. Lock relevant stock rows (deterministic order) ----
    issue_lines = list(
        wo.issue_lines.select_related(
            "material_stock_lot", "material_stock_item", "stock_item"
        ).order_by("id")
    )
    msl_ids = sorted(il.material_stock_lot_id for il in issue_lines if il.material_stock_lot_id)
    msi_ids = sorted(il.material_stock_item_id for il in issue_lines if il.material_stock_item_id)
    lot_ids = sorted(il.stock_item_id for il in issue_lines if il.stock_item_id)

    if msl_ids:
        from apps.inventory.models import MaterialStockLot

        list(MaterialStockLot.objects.select_for_update().filter(id__in=msl_ids).order_by("id"))
    if msi_ids:
        list(MaterialStockItem.objects.select_for_update().filter(id__in=msi_ids).order_by("id"))
    if lot_ids:
        list(StockItem.objects.select_for_update().filter(id__in=lot_ids).order_by("id"))

    # ---- 2. Deficit validation ----
    validators.validate_can_issue(wo)

    # ---- 3. Snapshot per IssueLine ----
    for il in issue_lines:
        snap = validators.compute_issue_snapshot(il)
        il.required_quantity_snapshot = snap["required"]
        il.available_quantity_snapshot = snap["available"]
        il.deficit_quantity_snapshot = snap["deficit"]
        update_fields = [
            "required_quantity_snapshot",
            "available_quantity_snapshot",
            "deficit_quantity_snapshot",
        ]
        if il.actual_quantity is None:
            il.actual_quantity = il.quantity
            update_fields.append("actual_quantity")
        il.save(update_fields=update_fields)

    _seed_output_actuals(wo)

    # ---- 4. Plan-coverage validation from POSTED PRs ----
    task_lines = list(wo.task_lines.select_related("part", "assembly").all())
    if not task_lines:
        raise ValidationError({"non_field_errors": [_("Наряд не має завдань для проведення.")]})

    per_task_net: dict[int, int] = {}
    total_planned = 0
    total_actual = 0
    for tl in task_lines:
        total_planned += tl.quantity
        net = (
            ProductionReportLine.objects.filter(
                task_line=tl,
                report__status=ProductionReport.Status.POSTED,
            ).aggregate(s=Sum("produced_qty"))["s"]
            or 0
        )
        per_task_net[tl.id] = net
        total_actual += net

    if total_actual > total_planned:
        raise ValidationError(
            {
                "non_field_errors": [
                    _("Перевиконання плану: вироблено %(actual)s > запланованих %(planned)s.")
                    % {"actual": total_actual, "planned": total_planned}
                ]
            }
        )
    # Партіальна недосдача (`0 < actual < planned`) — підозра на bug виробництва;
    # вимагаємо явний `allow_deviation` з причиною. Нульовий випуск (`actual == 0`)
    # — норма у новому ADR-0003 пайплайні: post == «видати в роботу», виробництво
    # ще не починалося, PR створюються пізніше.
    if 0 < total_actual < total_planned:
        if not allow_deviation:
            raise ValidationError(
                {
                    "non_field_errors": [
                        _(
                            "Недосдача: вироблено %(actual)s < запланованих %(planned)s. "
                            "Для відхилення задайте allow_deviation з причиною."
                        )
                        % {"actual": total_actual, "planned": total_planned}
                    ]
                }
            )
        if not deviation_reason.strip():
            raise ValidationError(
                {"deviation_reason": [_("Обов'язкове поле при allow_deviation.")]}
            )

    # ---- 5. Upsert OutputLine snapshot ----
    existing = {(ol.part_id, ol.assembly_id): ol for ol in wo.output_lines.all()}
    seen_keys: set[tuple[int | None, int | None]] = set()
    for tl in task_lines:
        net = per_task_net.get(tl.id, 0)
        if net <= 0:
            continue
        key = (tl.part_id, tl.assembly_id)
        seen_keys.add(key)
        ol = existing.get(key)
        if ol is not None:
            ol.quantity = tl.quantity
            ol.actual_quantity = net
            ol.storekeeper = user
            ol.save(update_fields=["quantity", "actual_quantity", "storekeeper"])
        else:
            WorkOrderOutputLine.objects.create(
                work_order=wo,
                part=tl.part,
                assembly=tl.assembly,
                quantity=tl.quantity,
                actual_quantity=net,
                storekeeper=user,
            )
    from django.db.models.deletion import ProtectedError

    stale = [ol for key, ol in existing.items() if key not in seen_keys]
    for ol in stale:
        try:
            ol.delete()
        except ProtectedError:
            ol.actual_quantity = 0
            ol.save(update_fields=["actual_quantity"])

    # ---- 6. Deviation audit note ----
    if total_actual < total_planned and deviation_reason.strip():
        ts = timezone.now().isoformat(timespec="seconds")
        actor = user.tab_no or user.email or f"user#{user.pk}"
        entry = (
            f"[{ts}] {actor}: post deviation "
            f"({total_actual}/{total_planned}) — {deviation_reason.strip()}"
        )
        wo.notes = (wo.notes + "\n" if wo.notes else "") + entry

    # ---- 7. Transition ----
    wo.status = WorkOrderStatus.POSTED
    wo.posted_at = timezone.now()
    wo.save(update_fields=["status", "posted_at", "notes"])
    return wo


@db_transaction.atomic
def unpost_work_order(wo: WorkOrder, user: User, reason: str | None = None) -> WorkOrder:
    """Transition POSTED → DRAFT (ADR-0004; колишній `recall_work_order`)."""
    from apps.workorders.models import MaterialIssueNote, ProductionReport

    wo = WorkOrder.objects.select_for_update().get(pk=wo.pk)
    _assert_status(wo, {WorkOrderStatus.POSTED}, _("Розпровести"))

    posted_mins = list(
        MaterialIssueNote.objects.filter(
            work_order=wo, status=MaterialIssueNote.Status.POSTED
        ).values_list("number", flat=True)
    )
    if posted_mins:
        raise ValidationError(
            {
                "non_field_errors": [
                    _("Накладні на видачу %(nums)s проведено — спочатку розпровести їх (unpost).")
                    % {"nums": ", ".join(posted_mins)}
                ]
            }
        )

    posted_prs = list(
        ProductionReport.objects.filter(
            work_order=wo,
            status=ProductionReport.Status.POSTED,
            reversal_of__isnull=True,
        ).values_list("number", flat=True)
    )
    if posted_prs:
        raise ValidationError(
            {
                "non_field_errors": [
                    _("Виробничі звіти %(nums)s проведено — спочатку розпровести їх (unpost).")
                    % {"nums": ", ".join(posted_prs)}
                ]
            }
        )

    draft_mins = list(
        MaterialIssueNote.objects.filter(
            work_order=wo, status=MaterialIssueNote.Status.DRAFT
        ).values_list("number", flat=True)
    )
    if draft_mins:
        raise ValidationError(
            {
                "non_field_errors": [
                    _("Спочатку видаліть чернетки накладних на видачу: %(nums)s.")
                    % {"nums": ", ".join(draft_mins)}
                ]
            }
        )

    draft_prs = list(
        ProductionReport.objects.filter(
            work_order=wo,
            status=ProductionReport.Status.DRAFT,
        ).values_list("number", flat=True)
    )
    if draft_prs:
        raise ValidationError(
            {
                "non_field_errors": [
                    _("Спочатку видаліть чернетки виробничих звітів: %(nums)s.")
                    % {"nums": ", ".join(draft_prs)}
                ]
            }
        )

    wo.issue_lines.update(actual_quantity=None)
    wo.output_lines.update(actual_quantity=None)

    wo.status = WorkOrderStatus.DRAFT
    wo.posted_at = None
    if reason:
        wo._change_reason = reason  # type: ignore[attr-defined]
    wo.save(update_fields=["status", "posted_at"])
    return wo


def find_delete_blockers(wo: WorkOrder) -> list[dict]:
    """Return blocker list for delete of a DRAFT WO. Empty = safe to delete.

    Будь-який subordinate (MIN/PR/GR) на цей WO у будь-якому статусі блокує.
    StockReceipt не має FK на WO у поточній моделі — тому не запитується.
    """
    from apps.workorders.models import MaterialIssueNote, ProductionReport

    blockers: list[dict] = []
    for note in MaterialIssueNote.objects.filter(work_order=wo).values("number", "status"):
        blockers.append(
            {
                "type": "material_issue_note",
                "label": f"MIN {note['number']} ({note['status']})",
                "count": 1,
            }
        )
    for rep in ProductionReport.objects.filter(work_order=wo).values("number", "status"):
        blockers.append(
            {
                "type": "production_report",
                "label": f"PR {rep['number']} ({rep['status']})",
                "count": 1,
            }
        )
    # GoodsReceipt — optional, only if model has work_order FK
    try:
        from apps.warehouse.models import GoodsReceipt

        if hasattr(GoodsReceipt, "work_order"):
            for gr in GoodsReceipt.objects.filter(work_order=wo).values("number", "status"):
                blockers.append(
                    {
                        "type": "goods_receipt",
                        "label": f"GR {gr['number']} ({gr['status']})",
                        "count": 1,
                    }
                )
    except ImportError:
        pass

    return blockers
