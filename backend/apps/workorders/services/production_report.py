"""Сервіс виробничого звіту.

Lifecycle: ``create_draft`` → ``update_draft`` → ``post`` → ``unpost``.

``ProductionReport`` — pure work-log. Жодних stock-мутацій не виконується.
Документ фіксує лише ``produced_qty``, ``hours_spent`` і ``scrap_qty``
(informational). Stock-effects живуть у ``GoodsReceipt`` (повернення матеріалу
+ прийом готових деталей/збірок).

``WorkOrderTaskLine.line_status`` оновлюється на ``post`` / ``unpost`` за
сумою ``produced_qty`` по всіх POSTED звітах для цієї task_line.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from ninja.errors import HttpError

from apps.core.permissions import require_admin
from apps.workorders.models import (
    ProductionReport,
    ProductionReportLine,
    WorkOrder,
    WorkOrderLineStatus,
    WorkOrderStatus,
    WorkOrderTaskLine,
)
from apps.workorders.services.numbering import (
    allocate_simple_project_number,
    allocate_temp_doc_number,
)

if TYPE_CHECKING:
    from datetime import date as _date

    from apps.bom.models import Project
    from apps.core.models import User


@dataclass
class ProductionReportLineInput:
    """Структуроване представлення рядка нового виробничого звіту."""

    task_line_id: int
    produced_qty: int
    hours_spent: Decimal
    material_consumed_qty: int = 0
    consumed_from_lot_id: int | None = None
    notes: str = ""


def _compute_line_status(task_line: WorkOrderTaskLine, total: int) -> str:
    """Маппінг сумарного produced -> WorkOrderLineStatus."""
    if total >= task_line.quantity:
        return WorkOrderLineStatus.DONE
    if total > 0:
        return WorkOrderLineStatus.IN_PROGRESS
    return WorkOrderLineStatus.PLANNED


def _posted_produced_sum(task_line: WorkOrderTaskLine) -> int:
    """SUM(produced_qty) по всіх POSTED звітах для task_line."""
    return (
        ProductionReportLine.objects.filter(
            task_line=task_line,
            report__status=ProductionReport.Status.POSTED,
        ).aggregate(s=Sum("produced_qty"))["s"]
        or 0
    )


@transaction.atomic
def create_draft(
    *,
    wo: WorkOrder | None,
    shift_date: _date,
    created_by: User,
    lines: list[ProductionReportLineInput],
    notes: str = "",
    project: Project | None = None,
) -> ProductionReport:
    """Створення DRAFT виробничого звіту.

    Guards:
    - ``wo.status == POSTED`` (якщо wo != None)

    Не перевіряє непорожність ``lines`` — створення DRAFT допускає
    0 рядків (UI заповнює покроково через ``update_draft``); ``post``
    окремо валідує що звіт має хоча б один рядок перед проведенням.
    """
    if wo is not None and wo.status != WorkOrderStatus.POSTED:
        raise ValidationError({"non_field_errors": [_("WO має бути у статусі POSTED.")]})

    if wo is not None:
        WorkOrder.objects.select_for_update().get(pk=wo.pk)

    effective_project = project if project is not None else (wo.project if wo else None)
    if wo is not None and effective_project is not None and effective_project.pk != wo.project_id:
        raise ValidationError({"work_order_id": [_("Наряд з іншого проєкту.")]})

    number = (
        allocate_simple_project_number(effective_project.pk, "ЗВ")
        if effective_project is not None
        else allocate_temp_doc_number("ЗВ")
    )
    report = ProductionReport.objects.create(
        number=number,
        project=effective_project,
        work_order=wo,
        shift_date=shift_date,
        created_by=created_by,
        status=ProductionReport.Status.DRAFT,
        notes=notes,
    )
    for ln in lines:
        ProductionReportLine.objects.create(
            report=report,
            task_line_id=ln.task_line_id,
            produced_qty=ln.produced_qty,
            hours_spent=ln.hours_spent,
            material_consumed_qty=ln.material_consumed_qty,
            consumed_from_lot_id=ln.consumed_from_lot_id,
            notes=ln.notes,
        )
    return report


@transaction.atomic
def create_quick_draft_from_wo(*, wo: WorkOrder, created_by: User) -> ProductionReport:
    """One-click PR auto-fill from a POSTED WO.

    Створює draft з рядком per `wo.task_lines`, всі qty/hours = 0.
    Користувач відкриває редактор і заповнює реальні цифри.
    """
    if wo.status != WorkOrderStatus.POSTED:
        raise ValidationError({"non_field_errors": [_("Наряд має бути проведено перед звітом.")]})

    task_lines = list(wo.task_lines.all())
    if not task_lines:
        raise ValidationError(
            {"non_field_errors": [_("Наряд не має завдань — нема про що звітувати.")]}
        )

    new_lines = [
        ProductionReportLineInput(
            task_line_id=tl.id,
            produced_qty=0,
            hours_spent=Decimal("0.00"),
            material_consumed_qty=0,
            consumed_from_lot_id=None,
        )
        for tl in task_lines
    ]

    return create_draft(
        wo=wo,
        project=wo.project,
        shift_date=timezone.now().date(),
        created_by=created_by,
        lines=new_lines,
        notes="",
    )


@transaction.atomic
def create_empty_draft(*, created_by: User) -> ProductionReport:
    """Створює мінімальний draft для нового-документа flow:

    - status=DRAFT, number auto-allocated
    - project=None, work_order=None
    - shift_date=today, lines=[]

    Editor дозволяє користувачу заповнити решту через `update_draft`.
    """
    return create_draft(
        wo=None,
        project=None,
        shift_date=timezone.now().date(),
        created_by=created_by,
        lines=[],
        notes="",
    )


_UPDATE_DRAFT_SENTINEL = object()


@transaction.atomic
def update_draft(
    *,
    report: ProductionReport,
    shift_date: _date | None = None,
    lines: list[ProductionReportLineInput] | None = None,
    notes: str | None = None,
    project: Project | None | object = _UPDATE_DRAFT_SENTINEL,
    work_order: WorkOrder | None | object = _UPDATE_DRAFT_SENTINEL,
) -> ProductionReport:
    """Редагування DRAFT звіту. Замінює рядки повністю якщо передано.

    `project` та `work_order` — sentinel: явно `None` очищує FK,
    sentinel (за замовчуванням) — не чіпає.
    """
    if report.status != ProductionReport.Status.DRAFT:
        raise ValidationError({"status": [_("Можна редагувати лише DRAFT.")]})
    prev_project_id = report.project_id
    if shift_date is not None:
        report.shift_date = shift_date
    if notes is not None:
        report.notes = notes
    project_changed = project is not _UPDATE_DRAFT_SENTINEL
    wo_changed = work_order is not _UPDATE_DRAFT_SENTINEL
    if project_changed:
        report.project = project  # type: ignore[assignment]
    if wo_changed:
        report.work_order = work_order  # type: ignore[assignment]
        # Auto-fill project from new WO when project not explicitly being set
        if work_order is not None and not project_changed and report.project_id is None:
            report.project = work_order.project  # type: ignore[attr-defined]
    # Invariant: if both work_order and project are set, project must match wo.project.
    if (
        report.work_order is not None
        and report.project_id is not None
        and report.project_id != report.work_order.project_id
    ):
        raise ValidationError({"work_order_id": [_("Наряд з іншого проєкту.")]})
    # #4: при першому встановленні project — замінити temp-placeholder реальним
    # project-scoped номером.
    if (
        report.project_id is not None
        and prev_project_id is None
        and report.number.startswith("ЗВ-NEW-")
    ):
        report.number = allocate_simple_project_number(report.project_id, "ЗВ")
    report.save()
    if lines is not None:
        # Validate task_line_id refs before insert — uncaught DoesNotExist
        # / FK violation otherwise surfaces as 500. Empty draft (no lines)
        # is fine.
        if lines:
            for idx, ln in enumerate(lines):
                if ln.task_line_id <= 0:
                    raise ValidationError(
                        {"lines": [_(f"Рядок #{idx + 1}: оберіть завдання з наряду.")]}
                    )
            ref_ids = {ln.task_line_id for ln in lines}
            # #3: task_line має належати наряду ЦЬОГО звіту — інакше звіт по
            # WO-A міг би писати виробіток у task_lines WO-B (корупція
            # output-агрегації обох нарядів). Якщо WO звіту не задано — рядки
            # неможливо привʼязати, бо task_line завжди належить якомусь наряду.
            if report.work_order_id is None:
                raise ValidationError(
                    {"work_order_id": [_("Спершу оберіть наряд для звіту з рядками.")]}
                )
            valid_ids = set(
                WorkOrderTaskLine.objects.filter(
                    pk__in=ref_ids, work_order_id=report.work_order_id
                ).values_list("pk", flat=True)
            )
            missing = ref_ids - valid_ids
            if missing:
                raise ValidationError(
                    {"lines": [_(f"Завдання не належать наряду звіту: {sorted(missing)}.")]}
                )
        report.lines.all().delete()
        for ln in lines:
            ProductionReportLine.objects.create(
                report=report,
                task_line_id=ln.task_line_id,
                produced_qty=ln.produced_qty,
                hours_spent=ln.hours_spent,
                material_consumed_qty=ln.material_consumed_qty,
                consumed_from_lot_id=ln.consumed_from_lot_id,
                notes=ln.notes,
            )
    return report


@transaction.atomic
def post(*, report: ProductionReport, user: User) -> ProductionReport:
    """Проведення звіту: лише статус-flip + перерахунок line_status.

    Guards:
    - ``report.status == DRAFT``
    - ``user`` — автор звіту або admin
    - per line: ``SUM(produced)+new <= task_line.quantity`` (перевиконання — 409)
    """
    if report.status != ProductionReport.Status.DRAFT:
        raise ValidationError({"status": [_("Можна провести лише DRAFT.")]})
    if report.created_by_id != user.id and not user.is_staff:
        raise HttpError(403, "Тільки автор або адмін може провести звіт.")
    if report.project_id is None:
        raise ValidationError({"project_id": [_("Оберіть проєкт.")]})
    if not report.lines.exists():
        raise ValidationError({"lines": [_("Має бути хоча б один рядок.")]})

    wo = report.work_order
    if wo is not None:
        if wo.project_id != report.project_id:
            raise ValidationError({"work_order_id": [_("Наряд з іншого проєкту.")]})
        WorkOrder.objects.select_for_update().get(pk=wo.pk)
    task_ids = list(report.lines.values_list("task_line_id", flat=True))
    if task_ids:
        list(WorkOrderTaskLine.objects.select_for_update().filter(pk__in=task_ids))

    # Validation pass — перевиконання плану
    for ln in report.lines.select_related("task_line").all():
        already = (
            ProductionReportLine.objects.filter(
                task_line=ln.task_line,
                report__status=ProductionReport.Status.POSTED,
            ).aggregate(s=Sum("produced_qty"))["s"]
            or 0
        )
        new_total = already + ln.produced_qty
        if new_total > ln.task_line.quantity:
            raise ValidationError(
                {
                    "non_field_errors": [
                        _("Перевиконання плану для task_line %(tid)s: %(total)s > %(plan)s.")
                        % {
                            "tid": ln.task_line_id,
                            "total": new_total,
                            "plan": ln.task_line.quantity,
                        }
                    ]
                }
            )

    # Status flip + line_status recompute
    now = timezone.now()
    for ln in report.lines.select_related("task_line").all():
        total = _posted_produced_sum(ln.task_line) + ln.produced_qty
        new_status = _compute_line_status(ln.task_line, total)
        WorkOrderTaskLine.objects.filter(pk=ln.task_line_id).update(line_status=new_status)

    report.status = ProductionReport.Status.POSTED
    report.posted_at = now
    report.save()
    return report


@transaction.atomic
def unpost(*, report: ProductionReport, user: User) -> ProductionReport:
    """Розпровести звіт: POSTED → DRAFT.

    Guards:
    - ``status == POSTED``
    - 0 stock-мутацій для реверсу (PR — pure work-log)

    WO-status незалежно — PR це окремий work-log, його можна unpost навіть
    коли WO `posted` (post WO = «видати в роботу», не closure).
    """
    require_admin(user)
    if report.status != ProductionReport.Status.POSTED:
        raise ValidationError({"status": [_("Можна розпровести лише POSTED.")]})

    wo = report.work_order
    if wo is not None:
        WorkOrder.objects.select_for_update().get(pk=wo.pk)

    task_ids = list(report.lines.values_list("task_line_id", flat=True))
    if task_ids:
        list(WorkOrderTaskLine.objects.select_for_update().filter(pk__in=task_ids).order_by("pk"))

    # Status flip BEFORE recompute so _posted_produced_sum excludes this report
    report.status = ProductionReport.Status.DRAFT
    report.posted_at = None
    report.save(update_fields=["status", "posted_at"])

    for tl_id in task_ids:
        tl = WorkOrderTaskLine.objects.get(pk=tl_id)
        total = _posted_produced_sum(tl)
        WorkOrderTaskLine.objects.filter(pk=tl_id).update(
            line_status=_compute_line_status(tl, total)
        )

    return report


@transaction.atomic
def delete_draft(*, report: ProductionReport, user: User) -> None:
    """Видалити DRAFT звіт. CASCADE прибирає lines."""
    require_admin(user)
    if report.status != ProductionReport.Status.DRAFT:
        raise ValidationError({"status": [_("Видалити можна лише DRAFT.")]})
    report.delete()
