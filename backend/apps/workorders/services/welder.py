"""Сервіс наряду зварювальника (ADR-0007).

`fill_from_assemblies` — «Заповнити з вузлів»: повний перебудов (wipe-and-replace)
task lines + issue lines з набору вузлів. Дзеркало cutter-івського
`optimize` / `cut-plan/replace`, але без оптимізації:

- task line — по одному на вузол (`assembly` + сумарна кількість);
- issue line — деталі з BOM вузлів (один рівень), **згруповані** по спільних
  деталях кількох вузлів (`part` + сумарна кількість).

Видача — план рівня «Деталь+кількість»; конкретні per-piece `StockItem`
обираються FIFO лише у `MaterialIssueNote` (без резервацій, ADR-0001).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.db import transaction as db_transaction
from django.db.models.deletion import ProtectedError
from django.utils.translation import gettext_lazy as _

from apps.bom.models import Assembly, AssemblyComponent
from apps.workorders.models import (
    Operation,
    WorkOrderIssueLine,
    WorkOrderTaskLine,
    WorkOrderType,
)

if TYPE_CHECKING:
    from apps.workorders.models import WorkOrder


@db_transaction.atomic
def fill_from_assemblies(
    *,
    wo: WorkOrder,
    assemblies: list[tuple[int, int]],
) -> tuple[list[WorkOrderTaskLine], list[WorkOrderIssueLine]]:
    """Перебудувати завдання+видачу наряду зварювальника з вузлів.

    `assemblies` — список `(assembly_id, quantity)`. Дублікати вузлів
    підсумовуються. Передбачає, що `wo` — welder + DRAFT і авторизацію
    (`require_admin`) перевірено у endpoint. Raises `ValidationError` (→ 400)
    на payload-проблеми.
    """
    if wo.work_order_type != WorkOrderType.WELDER:
        raise ValidationError(
            {"non_field_errors": [_("Заповнення з вузлів — лише для нарядів зварювальника.")]}
        )

    # Підсумувати дублікати вузлів.
    qty_by_asm: dict[int, int] = {}
    for asm_id, qty in assemblies:
        if qty <= 0:
            raise ValidationError({"quantity": [_("Кількість має бути > 0.")]})
        qty_by_asm[asm_id] = qty_by_asm.get(asm_id, 0) + qty

    # Вузли мусять належати проєкту наряду.
    found = {
        a.id: a for a in Assembly.objects.filter(id__in=list(qty_by_asm), project_id=wo.project_id)
    }
    invalid = [aid for aid in qty_by_asm if aid not in found]
    if invalid:
        raise ValidationError(
            {"assemblies": [_("Вузли %(ids)s не належать проєкту наряду.") % {"ids": invalid}]}
        )

    op = (
        Operation.objects.filter(
            is_active=True,
            work_order_types__contains=[WorkOrderType.WELDER],
        )
        .order_by("id")
        .first()
    )
    if op is None:
        raise ValidationError(
            {"non_field_errors": [_("Немає активної операції для нарядів зварювальника.")]}
        )

    # Розклад BOM (один рівень): акумулюємо деталі по всіх вузлах (групування).
    part_qty: dict[int, int] = {}
    for asm_id, qty in qty_by_asm.items():
        for comp in AssemblyComponent.objects.filter(parent_assembly_id=asm_id):
            if comp.component_assembly_id is not None:
                raise ValidationError(
                    {
                        "assemblies": [
                            _(
                                "Вузол «%(code)s» містить під-вузол — наряд зварювальника "
                                "складає лише з деталей (під-вузол збирається окремим нарядом)."
                            )
                            % {"code": found[asm_id].code}
                        ]
                    }
                )
            assert comp.component_part_id is not None  # exactly-one constraint
            part_qty[comp.component_part_id] = (
                part_qty.get(comp.component_part_id, 0) + comp.quantity * qty
            )

    # Wipe-and-replace. Issue lines — без вхідних FK. Task lines — PROTECT з
    # ProductionReportLine: якщо є залежні звіти, блокуємо (409 через ProtectedError
    # → endpoint мапить). У чистому DRAFT-білді звітів ще немає.
    wo.issue_lines.all().delete()
    try:
        wo.task_lines.all().delete()
    except ProtectedError as exc:
        raise ValidationError(
            {
                "non_field_errors": [
                    _(
                        "Не можна перебудувати завдання: є залежні виробничі звіти. "
                        "Спочатку видаліть/розпровести їх."
                    )
                ]
            }
        ) from exc

    task_lines: list[WorkOrderTaskLine] = []
    for asm_id, qty in qty_by_asm.items():
        tl = WorkOrderTaskLine(
            work_order=wo,
            part=None,
            assembly_id=asm_id,
            quantity=qty,
            operation=op,
        )
        tl.full_clean()
        tl.save()
        task_lines.append(tl)

    issue_lines: list[WorkOrderIssueLine] = []
    for part_id, qty in part_qty.items():
        il = WorkOrderIssueLine(work_order=wo, part_id=part_id, quantity=qty)
        il.full_clean()
        il.save()
        issue_lines.append(il)

    return task_lines, issue_lines
