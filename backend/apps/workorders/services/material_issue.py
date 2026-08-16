"""Сервіс видачі матеріалу зі складу у виробництво.

ADR-0003 Iter 2 split: документ має повний draft-edit-post lifecycle.

- `create_draft` — створює `MaterialIssueNote(status=DRAFT)` без stock-effects.
- `update_draft` — заміщає рядки + оновлює header-поля; guard `status==DRAFT`.
- `post` — DRAFT → POSTED: лок усіх source-records, наявність-чек, декремент.
- `unpost` — POSTED → DRAFT з реверсом stock-effects.
- `delete_draft` — DELETE draft (CASCADE прибирає lines).
- `create_and_post` — thin wrapper (create_draft + post) для backward compat
  існуючих flow (legacy WO-section + tests).

Stock-check — тільки в момент `post`. Резервацій немає (ADR-0001).
WO-зв'язок опціональний (ADR-0003): `work_order=None` дозволено для
standalone-видач.

Audit-trail тримається через django-simple-history на самих lot/item записах.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.permissions import require_admin
from apps.inventory.models import (
    MaterialStockItem,
    MaterialStockLot,
    StockItem,
)
from apps.workorders.models import (
    MaterialIssueNote,
    MaterialIssueNoteLine,
    ProductionReport,
    WorkOrder,
    WorkOrderStatus,
    WorkOrderType,
)
from apps.workorders.services.numbering import (
    allocate_simple_project_number,
    allocate_temp_doc_number,
)

if TYPE_CHECKING:
    from datetime import date as _date

    from apps.bom.models import Project
    from apps.core.models import User
    from apps.warehouse.models import Warehouse


@dataclass
class MaterialIssueLineInput:
    """Структуроване представлення рядка нової накладної на видачу.

    Target — рівно один з трьох (`material_stock_lot_id` для raw partii,
    `material_stock_item_id` для обрізка, `stock_item_id` для готових
    деталей/вузлів).
    """

    qty_issued: int
    material_stock_lot_id: int | None = None
    material_stock_item_id: int | None = None
    stock_item_id: int | None = None
    lot_substituted: bool = False
    substitution_reason: str = ""
    notes: str = ""


def _validate_line_targets(lines: list[MaterialIssueLineInput]) -> None:
    """Кожен рядок має мати рівно один target + qty > 0 + reason якщо substituted.

    Не перевіряє непорожність списку — це робить `post`. Створення DRAFT
    допускає 0 рядків (заповнюється покроково через `update_draft`).
    """
    for ln in lines:
        targets = sum(
            1
            for tid in (ln.material_stock_lot_id, ln.material_stock_item_id, ln.stock_item_id)
            if tid is not None
        )
        if targets != 1:
            raise ValidationError(
                {
                    "non_field_errors": [
                        _(
                            "Кожен рядок має мати рівно один target "
                            "(material_stock_lot / material_stock_item / stock_item)."
                        )
                    ]
                }
            )
        if ln.qty_issued <= 0:
            raise ValidationError({"qty_issued": [_("Має бути > 0.")]})
        if ln.lot_substituted and not ln.substitution_reason.strip():
            raise ValidationError(
                {"substitution_reason": [_("Обов'язково при lot_substituted=True.")]}
            )


def _lock_line_sources(lines: list[MaterialIssueLineInput]) -> None:
    """select_for_update на всіх target-записах рядків (стабільний порядок по pk)."""
    msl_ids = sorted({ln.material_stock_lot_id for ln in lines if ln.material_stock_lot_id})
    msi_ids = sorted({ln.material_stock_item_id for ln in lines if ln.material_stock_item_id})
    sl_ids = sorted({ln.stock_item_id for ln in lines if ln.stock_item_id})
    if msl_ids:
        list(MaterialStockLot.objects.select_for_update().filter(pk__in=msl_ids).order_by("pk"))
    if msi_ids:
        list(MaterialStockItem.objects.select_for_update().filter(pk__in=msi_ids).order_by("pk"))
    if sl_ids:
        list(StockItem.objects.select_for_update().filter(pk__in=sl_ids).order_by("pk"))


def _validate_line_warehouses(note: MaterialIssueNote, lines: list[MaterialIssueLineInput]) -> None:
    """Кожен target (lot/msi/stock_item) має лежати у `note.source_warehouse`.

    Виконується тільки якщо ``note.source_warehouse_id`` set; інакше пропускаємо
    (DRAFT може ще не мати warehouse — post-time guard зловить).
    """
    if not note.source_warehouse_id:
        return
    src_wh_id = note.source_warehouse_id
    msl_ids = [ln.material_stock_lot_id for ln in lines if ln.material_stock_lot_id]
    msi_ids = [ln.material_stock_item_id for ln in lines if ln.material_stock_item_id]
    si_ids = [ln.stock_item_id for ln in lines if ln.stock_item_id]
    if msl_ids:
        for lot in MaterialStockLot.objects.filter(pk__in=msl_ids).only("pk", "warehouse_id"):
            if lot.warehouse_id != src_wh_id:
                raise ValidationError(
                    {
                        "material_stock_lot": [
                            _("Лот #%(id)s не у складі джерелі документа.") % {"id": lot.pk}
                        ]
                    }
                )
    if msi_ids:
        for msi in MaterialStockItem.objects.filter(pk__in=msi_ids).only("pk", "warehouse_id"):
            if msi.warehouse_id != src_wh_id:
                raise ValidationError(
                    {
                        "material_stock_item": [
                            _("Обрізок MSI#%(id)s не у складі джерелі документа.") % {"id": msi.pk}
                        ]
                    }
                )
    if si_ids:
        for si in StockItem.objects.filter(pk__in=si_ids).only("pk", "warehouse_id"):
            if si.warehouse_id != src_wh_id:
                raise ValidationError(
                    {
                        "stock_item": [
                            _("Штука SI#%(id)s не у складі джерелі документа.") % {"id": si.pk}
                        ]
                    }
                )


def _validate_stock_ownership(note: MaterialIssueNote, lines: list[MaterialIssueLineInput]) -> None:
    """ADR-0006 строге споживання: `stock.project == effective project`.

    Effective project = `note.work_order.project` якщо WO задано, інакше
    `note.project`. Нічийний (`project=NULL`) і чужий матеріал відхиляються —
    спершу їх треба завести в проект через Transfer.
    """
    effective_pid = note.work_order.project_id if note.work_order else note.project_id

    msg = _("Матеріал не належить проєкту видачі — спершу перемістіть його (Transfer) у проєкт.")

    msl_ids = [ln.material_stock_lot_id for ln in lines if ln.material_stock_lot_id]
    msi_ids = [ln.material_stock_item_id for ln in lines if ln.material_stock_item_id]
    si_ids = [ln.stock_item_id for ln in lines if ln.stock_item_id]
    if msl_ids:
        for lot in MaterialStockLot.objects.filter(pk__in=msl_ids).only("pk", "project_id"):
            if lot.project_id != effective_pid:
                raise ValidationError({"material_stock_lot": [msg]})
    if msi_ids:
        for msi in MaterialStockItem.objects.filter(pk__in=msi_ids).only("pk", "project_id"):
            if msi.project_id != effective_pid:
                raise ValidationError({"material_stock_item": [msg]})
    if si_ids:
        for si in StockItem.objects.filter(pk__in=si_ids).only("pk", "project_id"):
            if si.project_id != effective_pid:
                raise ValidationError({"stock_item": [msg]})


def _line_input_from_orm(ln: MaterialIssueNoteLine) -> MaterialIssueLineInput:
    """ORM line → input dataclass (для повторного використання валідаторів у post)."""
    return MaterialIssueLineInput(
        qty_issued=ln.qty_issued,
        material_stock_lot_id=ln.material_stock_lot_id,
        material_stock_item_id=ln.material_stock_item_id,
        stock_item_id=ln.stock_item_id,
        lot_substituted=ln.lot_substituted,
        substitution_reason=ln.substitution_reason,
        notes=ln.notes,
    )


@transaction.atomic
def create_draft(
    *,
    wo: WorkOrder | None,
    issue_date: _date,
    recipient: User,
    lines: list[MaterialIssueLineInput],
    storekeeper: User,
    notes: str = "",
    project: Project | None = None,
    source_warehouse: Warehouse | None = None,
) -> MaterialIssueNote:
    """Створює `MaterialIssueNote(status=DRAFT)` без stock-effects.

    Перевірки:
    - storekeeper має бути admin
    - кожен рядок: рівно один target + qty > 0 + reason якщо substituted
    - WO-status: будь-який, бо stock-effects будуть на `post`
    - source_warehouse: nullable у draft (warehouse — чиста локація, ADR-0006;
      строге споживання stock.project==project валідується на ``post``)

    Не перевіряє непорожність ``lines`` — створення DRAFT допускає 0 рядків
    (UI заповнює покроково через ``update_draft``); ``post`` окремо валідує
    `lines >= 1`, project + recipient.
    """
    require_admin(storekeeper)
    _validate_line_targets(lines)

    effective_project = project if project is not None else (wo.project if wo else None)
    if wo is not None and effective_project is not None and effective_project.pk != wo.project_id:
        raise ValidationError({"work_order_id": [_("Наряд з іншого проєкту.")]})

    number = (
        allocate_simple_project_number(effective_project.pk, "НВ")
        if effective_project is not None
        else allocate_temp_doc_number("НВ")
    )
    note = MaterialIssueNote(
        number=number,
        project=effective_project,
        work_order=wo,
        issue_date=issue_date,
        storekeeper=storekeeper,
        recipient=recipient,
        source_warehouse=source_warehouse,
        status=MaterialIssueNote.Status.DRAFT,
        posted_at=None,
        notes=notes,
        created_by=storekeeper,
    )
    note.full_clean()  # header-level invariants (ADR-0006: no warehouse barrier)
    note.save()
    if lines:
        _validate_line_warehouses(note, lines)
    for ln in lines:
        MaterialIssueNoteLine.objects.create(
            note=note,
            material_stock_lot_id=ln.material_stock_lot_id,
            material_stock_item_id=ln.material_stock_item_id,
            stock_item_id=ln.stock_item_id,
            qty_issued=ln.qty_issued,
            lot_substituted=ln.lot_substituted,
            substitution_reason=ln.substitution_reason,
            notes=ln.notes,
        )
    return note


@transaction.atomic
def create_quick_draft_from_wo(*, wo: WorkOrder, storekeeper: User) -> MaterialIssueNote:
    """One-click MIN auto-fill from a POSTED WO.

    Algorithm:
    1. WO must be POSTED (else 409 / state error).
    2. For each `WO.issue_line` (aggregated material plan), compute
       `diff = il.quantity − Σ(already issued via posted MIN.lines per same
       (lot, msi, si) key)`. Skip if diff ≤ 0.
    3. If all diffs zero → 400 "Нема чого видавати".
    4. Delegate to `create_draft` with auto-filled meta:
       - issue_date=today, recipient=wo.created_by, project=wo.project.
    """
    if wo.status != WorkOrderStatus.POSTED:
        raise ValidationError({"non_field_errors": [_("Наряд має бути проведено перед видачею.")]})

    if wo.work_order_type == WorkOrderType.WELDER:
        new_lines = _welder_autofill_lines(wo)
    else:
        new_lines = _cutter_autofill_lines(wo)

    if not new_lines:
        raise ValidationError({"non_field_errors": [_("Нема чого видавати — план уже видано.")]})

    # T7: автодетектити source_warehouse, якщо всі джерела лежать в одному складі.
    # Інакше залишаємо None — користувач явно обере у UI.
    auto_warehouse = _auto_detect_warehouse_from_lines(new_lines)

    return create_draft(
        wo=wo,
        project=wo.project,
        issue_date=timezone.now().date(),
        recipient=wo.created_by,
        lines=new_lines,
        storekeeper=storekeeper,
        notes="",
        source_warehouse=auto_warehouse,
    )


def _cutter_autofill_lines(wo: WorkOrder) -> list[MaterialIssueLineInput]:
    """Cutter: видача 1-в-1 з issue-lines (lot/msi/stock_item) мінус вже видане.

    Key = (material_stock_lot_id, material_stock_item_id, stock_item_id);
    diff = il.quantity − Σ(qty_issued по POSTED MIN з тим самим ключем).
    """
    already: dict[tuple[int | None, int | None, int | None], int] = {}
    for ln in MaterialIssueNoteLine.objects.filter(
        note__work_order=wo,
        note__status=MaterialIssueNote.Status.POSTED,
    ).values("material_stock_lot_id", "material_stock_item_id", "stock_item_id", "qty_issued"):
        ln_key: tuple[int | None, int | None, int | None] = (
            ln["material_stock_lot_id"],
            ln["material_stock_item_id"],
            ln["stock_item_id"],
        )
        already[ln_key] = already.get(ln_key, 0) + ln["qty_issued"]

    new_lines: list[MaterialIssueLineInput] = []
    for il in wo.issue_lines.all():
        il_key: tuple[int | None, int | None, int | None] = (
            il.material_stock_lot_id,
            il.material_stock_item_id,
            il.stock_item_id,
        )
        diff = il.quantity - already.get(il_key, 0)
        if diff <= 0:
            continue
        new_lines.append(
            MaterialIssueLineInput(
                qty_issued=diff,
                material_stock_lot_id=il.material_stock_lot_id,
                material_stock_item_id=il.material_stock_item_id,
                stock_item_id=il.stock_item_id,
            )
        )
    return new_lines


def _welder_autofill_lines(wo: WorkOrder) -> list[MaterialIssueLineInput]:
    """Welder: видача — деталі (`part`+`quantity`) розв'язані у FIFO per-piece штуки.

    Issue-line plan — Деталь+кількість; видача же per-piece (`stock_item`,
    `qty_issued=1`). Для кожної issue-line беремо `need = quantity − вже видано
    по POSTED MIN` штук цієї деталі, і відбираємо `need` AVAILABLE
    `StockItem(part)` у порядку FIFO `(created_at, id)`. Конкретні штуки
    взаємозамінні; нестачу покаже deficit / `MaterialIssueNote.post`.
    """
    # Вже видано per-part через POSTED MIN на цей WO (по 1 штуці на лінію).
    already: dict[int, int] = {}
    for ln in MaterialIssueNoteLine.objects.filter(
        note__work_order=wo,
        note__status=MaterialIssueNote.Status.POSTED,
        stock_item__item_kind=StockItem.ItemKind.PART,
    ).values("stock_item__part_id"):
        pid = ln["stock_item__part_id"]
        if pid is not None:
            already[pid] = already.get(pid, 0) + 1

    new_lines: list[MaterialIssueLineInput] = []
    for il in wo.issue_lines.all():
        if il.part_id is None:
            continue
        need = il.quantity - already.get(il.part_id, 0)
        if need <= 0:
            continue
        piece_ids = (
            StockItem.objects.filter(
                item_kind=StockItem.ItemKind.PART,
                part_id=il.part_id,
                status=StockItem.Status.AVAILABLE,
                is_deleted=False,
            )
            .order_by("created_at", "id")
            .values_list("id", flat=True)[:need]
        )
        for sid in piece_ids:
            new_lines.append(MaterialIssueLineInput(qty_issued=1, stock_item_id=sid))
    return new_lines


def _auto_detect_warehouse_from_lines(
    lines: list[MaterialIssueLineInput],
) -> Warehouse | None:
    """Якщо всі рядки беруться з одного warehouse — повертаємо його.

    Інакше None (різні склади або порожньо) — користувач обере вручну.
    """
    from apps.warehouse.models import Warehouse  # local import to avoid app cycle

    warehouse_ids: set[int] = set()
    msl_ids = [ln.material_stock_lot_id for ln in lines if ln.material_stock_lot_id]
    msi_ids = [ln.material_stock_item_id for ln in lines if ln.material_stock_item_id]
    si_ids = [ln.stock_item_id for ln in lines if ln.stock_item_id]
    if msl_ids:
        warehouse_ids.update(
            MaterialStockLot.objects.filter(pk__in=msl_ids).values_list("warehouse_id", flat=True)
        )
    if msi_ids:
        warehouse_ids.update(
            MaterialStockItem.objects.filter(pk__in=msi_ids).values_list("warehouse_id", flat=True)
        )
    if si_ids:
        warehouse_ids.update(
            StockItem.objects.filter(pk__in=si_ids).values_list("warehouse_id", flat=True)
        )
    warehouse_ids.discard(None)  # type: ignore[arg-type]
    if len(warehouse_ids) == 1:
        return Warehouse.objects.get(pk=warehouse_ids.pop())
    return None


@transaction.atomic
def create_empty_draft(*, storekeeper: User) -> MaterialIssueNote:
    """Створює мінімальний draft для нового-документа flow:

    - status=DRAFT, number auto-allocated
    - project=None, work_order=None, recipient=storekeeper (placeholder)
    - issue_date=today, lines=[]

    Editor дозволяє користувачу заповнити решту полів через `update_draft`.
    Перед `post()` користувач має встановити project + recipient + хоча б один
    line.
    """
    return create_draft(
        wo=None,
        project=None,
        issue_date=timezone.now().date(),
        recipient=storekeeper,
        lines=[],
        storekeeper=storekeeper,
        notes="",
    )


_UPDATE_DRAFT_SENTINEL = object()


@transaction.atomic
def update_draft(
    *,
    note: MaterialIssueNote,
    user: User,
    issue_date: _date | None = None,
    recipient: User | None = None,
    notes: str | None = None,
    lines: list[MaterialIssueLineInput] | None = None,
    project: Project | None | object = _UPDATE_DRAFT_SENTINEL,
    work_order: WorkOrder | None | object = _UPDATE_DRAFT_SENTINEL,
    storekeeper: User | None = None,
    source_warehouse: Warehouse | None | object = _UPDATE_DRAFT_SENTINEL,
) -> MaterialIssueNote:
    """Оновити DRAFT-видачу. POSTED не редагується.

    Якщо `lines` передано — повністю заміщає поточний набір (видаляє старі,
    створює нові). Це матчить mockup-семантику (RHF form replace).

    `project`, `work_order` та `source_warehouse` приймають sentinel-замовчуваня
    щоб явно відрізнити "не передано" від "явно очищено до None" (для mockup
    "Без наряду" / "Без проєкту" / "Без складу" flows).
    """
    require_admin(user)
    if note.status != MaterialIssueNote.Status.DRAFT:
        raise ValidationError({"status": [_("Редагувати можна лише DRAFT.")]})

    prev_project_id = note.project_id
    update_fields: list[str] = []
    if issue_date is not None and issue_date != note.issue_date:
        note.issue_date = issue_date
        update_fields.append("issue_date")
    if recipient is not None and recipient.pk != note.recipient_id:
        note.recipient = recipient
        update_fields.append("recipient")
    if storekeeper is not None and storekeeper.pk != note.storekeeper_id:
        note.storekeeper = storekeeper
        update_fields.append("storekeeper")
    if notes is not None and notes != note.notes:
        note.notes = notes
        update_fields.append("notes")
    if project is not _UPDATE_DRAFT_SENTINEL:
        # sentinel-aware narrowing: not sentinel ⇒ Project | None
        project_obj: Project | None = project  # type: ignore[assignment]
        new_project_id = project_obj.pk if project_obj is not None else None
        if new_project_id != note.project_id:
            note.project = project_obj
            update_fields.append("project")
    if work_order is not _UPDATE_DRAFT_SENTINEL:
        wo_obj: WorkOrder | None = work_order  # type: ignore[assignment]
        new_wo_id = wo_obj.pk if wo_obj is not None else None
        if new_wo_id != note.work_order_id:
            note.work_order = wo_obj
            update_fields.append("work_order")
            # Auto-fill project from new WO when project not explicitly set
            if wo_obj is not None and note.project_id is None:
                note.project = wo_obj.project
                if "project" not in update_fields:
                    update_fields.append("project")
    if source_warehouse is not _UPDATE_DRAFT_SENTINEL:
        wh_obj: Warehouse | None = source_warehouse  # type: ignore[assignment]
        new_wh_id = wh_obj.pk if wh_obj is not None else None
        if new_wh_id != note.source_warehouse_id:
            note.source_warehouse = wh_obj
            update_fields.append("source_warehouse")
    # Invariant: if both work_order and project are set, project must match wo.project.
    if (
        note.work_order is not None
        and note.project_id is not None
        and note.project_id != note.work_order.project_id
    ):
        raise ValidationError({"work_order_id": [_("Наряд з іншого проєкту.")]})
    # #4: при першому встановленні project (explicit або auto-fill з WO) —
    # замінити temp-placeholder реальним project-scoped номером.
    if (
        note.project_id is not None
        and prev_project_id is None
        and note.number.startswith("НВ-NEW-")
    ):
        note.number = allocate_simple_project_number(note.project_id, "НВ")
        if "number" not in update_fields:
            update_fields.append("number")
    if update_fields:
        # header-level invariants (ADR-0006: no warehouse barrier);
        # exclude `number` — auto-generated, не валідується тут.
        note.full_clean(exclude=["number"])
        note.save(update_fields=update_fields)

    if lines is not None:
        _validate_line_targets(lines)
        _validate_line_warehouses(note, lines)
        note.lines.all().delete()
        for ln in lines:
            MaterialIssueNoteLine.objects.create(
                note=note,
                material_stock_lot_id=ln.material_stock_lot_id,
                material_stock_item_id=ln.material_stock_item_id,
                stock_item_id=ln.stock_item_id,
                qty_issued=ln.qty_issued,
                lot_substituted=ln.lot_substituted,
                substitution_reason=ln.substitution_reason,
                notes=ln.notes,
            )

    return note


@transaction.atomic
def post(*, note: MaterialIssueNote, user: User) -> MaterialIssueNote:
    """DRAFT → POSTED: лок сорсів, наявність-чек, декремент.

    Guards:
    - user — admin
    - note.status == DRAFT (інакше 409)
    - WO.status == POSTED, якщо wo != None
    - lines не пустий
    - наявність ≥ qty_issued на кожному джерелі
    """
    require_admin(user)
    if note.status != MaterialIssueNote.Status.DRAFT:
        raise ValidationError({"status": [_("Можна провести лише DRAFT.")]})

    if note.project_id is None:
        raise ValidationError({"project_id": [_("Оберіть проєкт.")]})

    # T7: warehouse джерело обов'язковий на post; nullable у DRAFT.
    if note.source_warehouse_id is None:
        raise ValidationError(
            {"source_warehouse": [_("Оберіть склад джерело перед проведенням накладної.")]}
        )

    wo = note.work_order
    if wo is not None:
        if wo.status != WorkOrderStatus.POSTED:
            raise ValidationError({"non_field_errors": [_("WO має бути у статусі POSTED.")]})
        if wo.project_id != note.project_id:
            raise ValidationError({"work_order_id": [_("Наряд з іншого проєкту.")]})

    line_orm = list(note.lines.all())
    if not line_orm:
        raise ValidationError({"lines": [_("Має бути хоча б один рядок.")]})

    line_inputs = [_line_input_from_orm(ln) for ln in line_orm]

    # Re-валідація header invariants + окремий line.warehouse check (бо .create
    # lines bypass-ає full_clean). Строге споживання — нижче у _validate_stock_ownership.
    # `exclude=["number"]` — не зачіпати auto-generated number у валідації.
    note.full_clean(exclude=["number"])
    _validate_line_warehouses(note, line_inputs)
    # ADR-0006: строге споживання — stock.project == effective project.
    _validate_stock_ownership(note, line_inputs)

    if wo is not None:
        WorkOrder.objects.select_for_update().get(pk=wo.pk)
    _lock_line_sources(line_inputs)

    for ln in line_inputs:
        _assert_available(ln)

    for ln in line_inputs:
        _decrement_source(ln)

    note.status = MaterialIssueNote.Status.POSTED
    note.posted_at = timezone.now()
    note.save(update_fields=["status", "posted_at"])
    return note


@transaction.atomic
def create_and_post(
    *,
    wo: WorkOrder | None,
    issue_date: _date,
    recipient: User,
    lines: list[MaterialIssueLineInput],
    storekeeper: User,
    notes: str = "",
    source_warehouse: Warehouse | None = None,
) -> MaterialIssueNote:
    """Атомарне create+post: thin wrapper навколо `create_draft` + `post`.

    Залишено для backward compat: legacy WO-section + існуючі тести.
    Поведінка ідентична попередній реалізації (single transaction, всі
    перевірки + декремент + status=POSTED).
    """
    note = create_draft(
        wo=wo,
        issue_date=issue_date,
        recipient=recipient,
        lines=lines,
        storekeeper=storekeeper,
        notes=notes,
        source_warehouse=source_warehouse,
    )
    # WO POSTED guard вже у `post`; якщо WO не в POSTED, post викине 400.
    return post(note=note, user=storekeeper)


def _assert_available(ln: MaterialIssueLineInput) -> None:
    if ln.material_stock_lot_id is not None:
        lot = MaterialStockLot.objects.get(pk=ln.material_stock_lot_id)
        if lot.is_deleted or lot.quantity < ln.qty_issued:
            raise ValidationError(
                {
                    "non_field_errors": [
                        _(
                            "Не вистачає на складі: %(material)s — потрібно %(req)s, "
                            "наявно %(avail)s."
                        )
                        % {
                            "material": lot.material.code,
                            "req": ln.qty_issued,
                            "avail": lot.quantity if not lot.is_deleted else 0,
                        }
                    ]
                }
            )
    elif ln.material_stock_item_id is not None:
        msi = MaterialStockItem.objects.get(pk=ln.material_stock_item_id)
        if msi.is_deleted or msi.status != MaterialStockItem.Status.AVAILABLE or ln.qty_issued != 1:
            raise ValidationError(
                {
                    "non_field_errors": [
                        _("Обрізок MSI#%(id)s недоступний для видачі.") % {"id": msi.id}
                    ]
                }
            )
    elif ln.stock_item_id is not None:
        sl = StockItem.objects.get(pk=ln.stock_item_id)
        # Per-piece: StockItem тепер per-piece (quantity=1, status enum).
        # qty_issued must == 1 + status=AVAILABLE + !is_deleted.
        if sl.is_deleted or sl.status != StockItem.Status.AVAILABLE or ln.qty_issued != 1:
            raise ValidationError(
                {
                    "non_field_errors": [
                        _("Штука StockItem#%(id)s недоступна для видачі.") % {"id": sl.id}
                    ]
                }
            )


def _decrement_source(ln: MaterialIssueLineInput) -> None:
    if ln.material_stock_lot_id is not None:
        lot = MaterialStockLot.objects.get(pk=ln.material_stock_lot_id)
        lot.quantity -= ln.qty_issued
        update_fields = ["quantity"]
        if lot.quantity == 0:
            lot.is_deleted = True
            lot.deleted_at = timezone.now()
            update_fields += ["is_deleted", "deleted_at"]
        lot.save(update_fields=update_fields)
    elif ln.material_stock_item_id is not None:
        msi = MaterialStockItem.objects.get(pk=ln.material_stock_item_id)
        msi.status = MaterialStockItem.Status.CONSUMED
        msi.save(update_fields=["status"])
    elif ln.stock_item_id is not None:
        sl = StockItem.objects.get(pk=ln.stock_item_id)
        sl.status = StockItem.Status.CONSUMED
        sl.save(update_fields=["status"])


@transaction.atomic
def unpost(*, note: MaterialIssueNote, user: User) -> MaterialIssueNote:
    """Розпровести Накладну на видачу: POSTED → DRAFT з реверсом stock-effects.

    Guards:
    - ``user`` — admin (``require_admin``)
    - ``note.status == POSTED`` (інакше 409 «вже DRAFT»)
    - Жодного POSTED ``ProductionReport`` для цього WO. **Conservative**: будь-який
      POSTED PR на ту ж саму ``work_order`` блокує unpost, бо PR міг спожити
      матеріал виданий цією накладною. WIP-precise check (per-lot) може уточнити
      це пізніше, якщо false-blocks стануть проблемою.

    Effects:
    1. Locks: WO + усі сирцеві MSL/MSI/StockItem.
    2. Re-credit джерело (mirror of `_decrement_source`):
       - ``MaterialStockLot``: ``lot.quantity += qty_issued``, un-soft-delete якщо
         було ``is_deleted=True``.
       - ``MaterialStockItem``: ``status=CONSUMED → AVAILABLE``.
       - ``StockItem``: ``status=CONSUMED → AVAILABLE`` (per-piece, qty_issued завжди 1).
    3. ``note.status=DRAFT``, ``posted_at=None``.

    Після цього адмін може ``DELETE`` накладну (CASCADE прибере lines) і
    створити нову через ``create_and_post``.
    """
    require_admin(user)

    if note.status != MaterialIssueNote.Status.POSTED:
        raise ValidationError({"status": [_("Можна розпровести лише POSTED.")]})

    wo = note.work_order
    if wo is not None:
        if ProductionReport.objects.filter(
            work_order=wo,
            status=ProductionReport.Status.POSTED,
            reversal_of__isnull=True,
        ).exists():
            raise ValidationError(
                {
                    "non_field_errors": [
                        _("Існують проведені Виробничі звіти — спочатку розпровести їх (unpost).")
                    ]
                }
            )
        WorkOrder.objects.select_for_update().get(pk=wo.pk)

    lines = list(note.lines.select_related().all())
    msl_ids = sorted({ln.material_stock_lot_id for ln in lines if ln.material_stock_lot_id})
    msi_ids = sorted({ln.material_stock_item_id for ln in lines if ln.material_stock_item_id})
    lot_ids = sorted({ln.stock_item_id for ln in lines if ln.stock_item_id})
    if msl_ids:
        list(MaterialStockLot.objects.select_for_update().filter(pk__in=msl_ids).order_by("pk"))
    if msi_ids:
        list(MaterialStockItem.objects.select_for_update().filter(pk__in=msi_ids).order_by("pk"))
    if lot_ids:
        list(StockItem.objects.select_for_update().filter(pk__in=lot_ids).order_by("pk"))

    for ln in lines:
        if ln.material_stock_lot_id is not None:
            lot = MaterialStockLot.objects.get(pk=ln.material_stock_lot_id)
            lot.quantity += ln.qty_issued
            update_fields = ["quantity"]
            if lot.is_deleted:
                lot.is_deleted = False
                lot.deleted_at = None
                update_fields += ["is_deleted", "deleted_at"]
            lot.save(update_fields=update_fields)
        elif ln.material_stock_item_id is not None:
            msi = MaterialStockItem.objects.get(pk=ln.material_stock_item_id)
            msi.status = MaterialStockItem.Status.AVAILABLE
            msi.save(update_fields=["status"])
        elif ln.stock_item_id is not None:
            sl = StockItem.objects.get(pk=ln.stock_item_id)
            sl.status = StockItem.Status.AVAILABLE
            sl.save(update_fields=["status"])

    note.status = MaterialIssueNote.Status.DRAFT
    note.posted_at = None
    note.save(update_fields=["status", "posted_at"])
    return note


def delete_draft(*, note: MaterialIssueNote, user: User) -> None:
    """Видалити DRAFT накладну на видачу. CASCADE прибирає lines.

    Дозволено лише admin і лише для status==DRAFT. Призначено для flow
    "post → unpost → delete → create_and_post новий".
    """
    require_admin(user)
    if note.status != MaterialIssueNote.Status.DRAFT:
        raise ValidationError({"status": [_("Видалити можна лише DRAFT.")]})
    note.delete()
