"""Сервіс прийому з цеху (`GoodsReceipt`).

Lifecycle: ``create_draft`` → ``update_draft`` → ``post`` → ``unpost``.

`post` фіксує stock IN для кожного рядка:
- Material whole piece → find-or-merge ``MaterialStockLot`` (project, material,
  length_mm, width_mm, height_mm, weight_kg) + ``lot.quantity += qty``.
- Material remnant (``is_remnant=True``) → створити ``qty`` нових
  ``MaterialStockItem(status=available)`` зі ``source_goods_receipt_line=line``.
- Part / Assembly → find-or-merge ``StockItem`` (project, item_kind, part/assembly).

`unpost` обходить ``receipt.lines`` напряму:
- для merged-MSL/StockItem → ``quantity -= line.qty`` (soft-delete якщо 0);
- для remnant-MSI → знайти через FK ``source_goods_receipt_line=line`` і soft-delete.

Guard: цільові лоти/айтеми повинні мати достатньо для відкоту (інакше частина
вже спожита downstream — спочатку треба unpost того документа).

Іт 1 (ADR-0003): `work_order` опціональний — підтримуємо standalone прийом.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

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
from apps.warehouse.models import GoodsReceipt, GoodsReceiptLine
from apps.warehouse.services.numbering import allocate_goods_receipt_number

if TYPE_CHECKING:
    from datetime import date as _date
    from decimal import Decimal

    from apps.bom.models import Project
    from apps.core.models import User
    from apps.warehouse.models import Warehouse
    from apps.workorders.models import ProductionReport, WorkOrder


_UNSET: Any = object()  # sentinel for update_draft optional-not-changing args


@dataclass
class GoodsReceiptLineInput:
    """Структуроване представлення рядка нового GR.

    Polymorphic target — рівно один з {material_id, part_id, assembly_id}.
    `is_remnant=True` дозволено лише для material lines.
    """

    qty: int
    material_id: int | None = None
    part_id: int | None = None
    assembly_id: int | None = None
    length_mm: int | None = None
    width_mm: int | None = None
    height_mm: int | None = None
    weight_kg: Decimal | None = None
    is_remnant: bool = False
    notes: str = ""


@transaction.atomic
def create_draft(
    *,
    project: Project | None,
    receipt_date: _date,
    storekeeper: User,
    created_by: User,
    lines: list[GoodsReceiptLineInput],
    work_order: WorkOrder | None = None,
    destination_warehouse: Warehouse | None = None,
    notes: str = "",
) -> GoodsReceipt:
    """Створення DRAFT прийому з цеху.

    `project` тепер може бути None — draft без проєкту допустимий, але
    `post()` валідує що проєкт встановлено.
    `destination_warehouse` опційний у DRAFT; `post()` валідує не-None.
    Не валідує непорожність `lines` — створення DRAFT допускає 0 рядків
    (UI заповнює покроково через `update_draft`); `post` окремо валідує.
    """
    # #9: якщо задано і project, і work_order — вони мають співпадати (AGENTS.md §8).
    if project is not None and work_order is not None and project.pk != work_order.project_id:
        raise ValidationError({"work_order_id": [_("Наряд з іншого проєкту.")]})
    number = (
        allocate_goods_receipt_number(project_id=project.id, year=receipt_date.year)
        if project is not None
        else _allocate_temp_gr_number(receipt_date.year)
    )
    receipt = GoodsReceipt.objects.create(
        number=number,
        receipt_date=receipt_date,
        project=project,
        work_order=work_order,
        storekeeper=storekeeper,
        destination_warehouse=destination_warehouse,
        status=GoodsReceipt.Status.DRAFT,
        notes=notes,
        created_by=created_by,
    )
    for ln in lines:
        GoodsReceiptLine.objects.create(
            receipt=receipt,
            material_id=ln.material_id,
            part_id=ln.part_id,
            assembly_id=ln.assembly_id,
            qty=ln.qty,
            length_mm=ln.length_mm,
            width_mm=ln.width_mm,
            height_mm=ln.height_mm,
            weight_kg=ln.weight_kg,
            is_remnant=ln.is_remnant,
            notes=ln.notes,
        )
    return receipt


def _allocate_temp_gr_number(year: int) -> str:
    """Тимчасовий номер для draft без проєкту.

    Формат `GR-NEW-{pk:06d}` обчислюється post-create (тут placeholder).
    Реальний project-scoped номер виділяється коли проєкт встановлюється
    через `update_draft(project=...)`.
    """
    # Унікальний placeholder — GR-NEW-{timestamp}; реальний номер замінює його
    # коли project виставлено (update_draft) або на post().
    from time import time

    return f"GR-NEW-{int(time() * 1000) % 1_000_000:06d}"


@transaction.atomic
def create_quick_draft_from_pr(*, pr: ProductionReport, storekeeper: User) -> GoodsReceipt:
    """One-click GR auto-fill from a POSTED ProductionReport.

    Алгоритм:
    1. PR must be POSTED.
    2. PR not have an existing linked GR (1-to-1 FK).
    3. Aggregate `PR.lines.produced_qty` за `(part_id, assembly_id)` ключем
       через task_line resolve.
    4. Skip lines з `produced_qty == 0`.
    5. Якщо немає рядків → ValidationError 400.
    6. Delegate to `create_draft` з meta autofill з PR, потім set FK
       `goods_receipt.production_report = pr` + resave.

    Remnants — не auto-fill у цій ітерації (керівник додає вручну в draft).
    """
    from apps.workorders.models import ProductionReport

    if pr.status != ProductionReport.Status.POSTED:
        raise ValidationError({"non_field_errors": [_("Звіт має бути проведено перед прийомом.")]})

    # 1-to-1: якщо PR уже має GR — заборонити повторне створення.
    existing = GoodsReceipt.objects.filter(production_report=pr).first()
    if existing is not None:
        raise ValidationError(
            {
                "non_field_errors": [
                    _("Для звіту %(num)s вже існує прийом #%(gr)s.")
                    % {"num": pr.number, "gr": existing.number}
                ]
            }
        )

    # Aggregate produced quantities per (part_id, assembly_id).
    by_target: dict[tuple[int | None, int | None], int] = {}
    for ln in pr.lines.select_related("task_line").all():
        if ln.produced_qty <= 0:
            continue
        tl = ln.task_line
        key = (tl.part_id, tl.assembly_id)
        by_target[key] = by_target.get(key, 0) + ln.produced_qty

    if not by_target:
        raise ValidationError(
            {"non_field_errors": [_("У звіті немає виготовлених деталей — нема чого приймати.")]}
        )

    new_lines: list[GoodsReceiptLineInput] = []
    for (part_id, assembly_id), qty in by_target.items():
        new_lines.append(
            GoodsReceiptLineInput(
                qty=qty,
                part_id=part_id,
                assembly_id=assembly_id,
            )
        )

    receipt = create_draft(
        project=pr.project,
        receipt_date=timezone.now().date(),
        storekeeper=storekeeper,
        created_by=storekeeper,
        lines=new_lines,
        work_order=pr.work_order,
        notes="",
    )
    receipt.production_report = pr
    receipt.save(update_fields=["production_report"])
    return receipt


@transaction.atomic
def create_empty_draft(*, storekeeper: User) -> GoodsReceipt:
    """Створює мінімальний draft для нового-документа flow:

    - status=DRAFT, number = temp placeholder (replaced коли project виставлено)
    - project=None, work_order=None
    - receipt_date=today, lines=[]
    """
    return create_draft(
        project=None,
        receipt_date=timezone.now().date(),
        storekeeper=storekeeper,
        created_by=storekeeper,
        lines=[],
        work_order=None,
        notes="",
    )


@transaction.atomic
def update_draft(
    *,
    receipt: GoodsReceipt,
    receipt_date: _date | None = None,
    work_order: WorkOrder | None | Any = _UNSET,
    project: Project | None | Any = _UNSET,
    destination_warehouse: Warehouse | None | Any = _UNSET,
    storekeeper: User | None = None,
    lines: list[GoodsReceiptLineInput] | None = None,
    notes: str | None = None,
) -> GoodsReceipt:
    """Редагування DRAFT прийому. Замінює рядки повністю якщо передано.

    `work_order=_UNSET`, `project=_UNSET`, `destination_warehouse=_UNSET`
    (sentinel) — не чіпати. `…=None` — явно зняти.
    """
    if receipt.status != GoodsReceipt.Status.DRAFT:
        raise ValidationError({"status": [_("Можна редагувати лише DRAFT.")]})
    update_fields = []
    if receipt_date is not None:
        receipt.receipt_date = receipt_date
        update_fields.append("receipt_date")
    prev_project_id = receipt.project_id
    project_changed = project is not _UNSET
    wo_changed = work_order is not _UNSET
    if wo_changed:
        receipt.work_order = work_order
        update_fields.append("work_order")
    if project_changed:
        receipt.project = project
        update_fields.append("project")
    # #9: auto-fill project з WO, коли project не задається явно і ще порожній
    # (дзеркало MIN/ProductionReport).
    if wo_changed and work_order is not None and not project_changed and receipt.project_id is None:
        receipt.project = work_order.project
        update_fields.append("project")
    # #9: інваріант — якщо задані обидва, project має співпадати з work_order.project.
    if (
        receipt.work_order is not None
        and receipt.project_id is not None
        and receipt.project_id != receipt.work_order.project_id
    ):
        raise ValidationError({"work_order_id": [_("Наряд з іншого проєкту.")]})
    # При першому встановленні project (explicit або auto-fill) — згенерувати
    # реальний project-scoped номер замість temp-placeholder.
    if (
        receipt.project_id is not None
        and prev_project_id is None
        and receipt.number.startswith("GR-NEW-")
    ):
        receipt.number = allocate_goods_receipt_number(
            project_id=receipt.project_id, year=receipt.receipt_date.year
        )
        update_fields.append("number")
    if destination_warehouse is not _UNSET:
        receipt.destination_warehouse = destination_warehouse
        update_fields.append("destination_warehouse")
    if storekeeper is not None:
        receipt.storekeeper = storekeeper
        update_fields.append("storekeeper")
    if notes is not None:
        receipt.notes = notes
        update_fields.append("notes")
    if update_fields:
        receipt.save(update_fields=update_fields)
    if lines is not None:
        receipt.lines.all().delete()
        for ln in lines:
            GoodsReceiptLine.objects.create(
                receipt=receipt,
                material_id=ln.material_id,
                part_id=ln.part_id,
                assembly_id=ln.assembly_id,
                qty=ln.qty,
                length_mm=ln.length_mm,
                width_mm=ln.width_mm,
                height_mm=ln.height_mm,
                weight_kg=ln.weight_kg,
                is_remnant=ln.is_remnant,
                notes=ln.notes,
            )
    return receipt


@transaction.atomic
def post(*, receipt: GoodsReceipt, user: User) -> GoodsReceipt:
    """Провести прийом: DRAFT → POSTED, додати stock IN.

    Side-effect: якщо прийом прив'язано до наряду (прямо через ``work_order``
    або через ``production_report.work_order``) — pegging part/assembly qty
    у відповідні ``WorkOrderOutputLine.actual_quantity`` для UI «Здано».

    Guards:
    - admin
    - status==DRAFT
    - lines непустий
    """
    require_admin(user)
    if receipt.status != GoodsReceipt.Status.DRAFT:
        raise ValidationError({"status": [_("Можна провести лише DRAFT.")]})
    if receipt.project_id is None:
        raise ValidationError({"project_id": [_("Оберіть проєкт.")]})
    if receipt.work_order_id is not None:
        wo = receipt.work_order  # narrowed by id check above
        assert wo is not None  # narrow for mypy
        if wo.project_id != receipt.project_id:
            raise ValidationError({"work_order_id": [_("Наряд з іншого проєкту.")]})
    # T8: warehouse призначення обов'язковий на post; nullable у DRAFT.
    if receipt.destination_warehouse_id is None:
        raise ValidationError(
            {
                "destination_warehouse": [
                    _("Оберіть склад призначення перед проведенням прийому.")
                ],
            }
        )

    receipt = GoodsReceipt.objects.select_for_update().get(pk=receipt.pk)
    lines = list(receipt.lines.select_related("material", "part", "assembly").all())
    if not lines:
        raise ValidationError({"lines": [_("Накладна без рядків — нема чого проводити.")]})

    # ADR-0006: warehouse — чиста локація без project-barrier. GoodsReceipt
    # створює stock з `project = receipt.project` незалежно від складу.

    # `_apply_*` функції припускають що project_id виставлено (validated above);
    # повторне твердження допомагає mypy відстежити narrow.
    assert receipt.project_id is not None
    now = timezone.now()
    for ln in lines:
        if ln.material_id is not None:
            if ln.is_remnant:
                _apply_material_remnant(ln, receipt)
            else:
                _apply_material_whole(ln, receipt)
        elif ln.part_id is not None:
            _apply_part(ln, receipt)
        elif ln.assembly_id is not None:
            _apply_assembly(ln, receipt)

    _sync_output_actuals(receipt, lines, delta_sign=+1)

    receipt.status = GoodsReceipt.Status.POSTED
    receipt.posted_at = now
    receipt.save(update_fields=["status", "posted_at"])
    return receipt


def _resolve_work_order(receipt: GoodsReceipt) -> WorkOrder | None:
    """Знайти WO для прийому: прямий FK ``work_order`` має пріоритет, інакше
    через ``production_report.work_order``."""
    if receipt.work_order_id is not None:
        return receipt.work_order
    if receipt.production_report_id is not None:
        pr = receipt.production_report
        if pr is not None and pr.work_order_id is not None:
            return pr.work_order
    return None


def _sync_output_actuals(
    receipt: GoodsReceipt,
    lines: list[GoodsReceiptLine],
    *,
    delta_sign: int,
) -> None:
    """Накотити (delta_sign=+1) або відкотити (-1) GR-part/assembly qty
    у відповідних ``WorkOrderOutputLine.actual_quantity`` цільового наряду.

    Нема WO → no-op (standalone receipt). Нема output_line для part/assembly
    у WO → skip silently. None у ``actual_quantity`` трактується як 0 і
    повертається у None коли delta назад знулює його.
    """
    from apps.workorders.models import WorkOrderOutputLine

    wo = _resolve_work_order(receipt)
    if wo is None:
        return

    for ln in lines:
        if ln.part_id is None and ln.assembly_id is None:
            continue
        if ln.is_remnant:
            # обрізки не випуск
            continue
        ol_qs = WorkOrderOutputLine.objects.select_for_update().filter(work_order_id=wo.pk)
        if ln.part_id is not None:
            ol_qs = ol_qs.filter(part_id=ln.part_id)
        else:
            assert ln.assembly_id is not None  # narrowed above
            ol_qs = ol_qs.filter(assembly_id=ln.assembly_id)
        for ol in ol_qs:
            current = ol.actual_quantity or 0
            new = current + delta_sign * ln.qty
            if new < 0:
                new = 0
            ol.actual_quantity = new if new > 0 else None
            ol.save(update_fields=["actual_quantity"])


def _apply_material_whole(line: GoodsReceiptLine, receipt: GoodsReceipt) -> None:
    """Material whole — find-or-merge у живий MaterialStockLot.

    Warehouse береться з `receipt.destination_warehouse` (валідовано у `post`).
    """
    assert line.material_id is not None  # narrowed by caller dispatch
    assert receipt.project_id is not None  # validated у post()
    assert receipt.destination_warehouse_id is not None  # validated у post()
    lot = (
        MaterialStockLot.objects.select_for_update()
        .filter(
            project_id=receipt.project_id,
            material_id=line.material_id,
            warehouse_id=receipt.destination_warehouse_id,
            length_mm=line.length_mm,
            width_mm=line.width_mm,
            height_mm=line.height_mm,
            weight_kg=line.weight_kg,
            is_deleted=False,
        )
        .first()
    )
    if lot is None:
        MaterialStockLot.objects.create(
            project_id=receipt.project_id,
            material_id=line.material_id,
            warehouse_id=receipt.destination_warehouse_id,
            quantity=line.qty,
            length_mm=line.length_mm,
            width_mm=line.width_mm,
            height_mm=line.height_mm,
            weight_kg=line.weight_kg,
            origin=MaterialStockLot.Origin.ADJUSTMENT,
            notes=f"Прийом з цеху {receipt.number}",
        )
    else:
        lot.quantity += line.qty
        lot.save(update_fields=["quantity"])


def _apply_material_remnant(line: GoodsReceiptLine, receipt: GoodsReceipt) -> None:
    """Material remnant — `line.qty` нових MSI з `source_goods_receipt_line=line`.

    Warehouse береться з `receipt.destination_warehouse` (валідовано у `post`).
    """
    assert line.material_id is not None  # narrowed by caller dispatch
    assert line.length_mm is not None, "length_mm required for remnant (checked at line clean)"
    assert receipt.project_id is not None  # validated у post()
    assert receipt.destination_warehouse_id is not None  # validated у post()
    for _i in range(line.qty):
        MaterialStockItem.objects.create(
            project_id=receipt.project_id,
            material_id=line.material_id,
            warehouse_id=receipt.destination_warehouse_id,
            origin=(
                MaterialStockItem.Origin.WORK_ORDER
                if receipt.work_order_id
                else MaterialStockItem.Origin.ADJUSTMENT
            ),
            source_work_order=receipt.work_order,
            source_goods_receipt_line=line,
            length_mm=line.length_mm,
            width_mm=line.width_mm,
            height_mm=line.height_mm,
            weight_kg=line.weight_kg,
            status=MaterialStockItem.Status.AVAILABLE,
            notes=(
                f"Прийом з цеху {receipt.number}"
                if receipt.work_order_id
                else f"Прийом без наряду {receipt.number}"
            ),
        )


def _apply_part(line: GoodsReceiptLine, receipt: GoodsReceipt) -> None:
    """Part — per-piece: створює `line.qty` StockItem рядків з quantity=1.

    Warehouse береться з `receipt.destination_warehouse` (валідовано у `post`).
    """
    assert receipt.project_id is not None  # validated у post()
    assert receipt.destination_warehouse_id is not None  # validated у post()
    origin = StockItem.Origin.WORK_ORDER if receipt.work_order_id else StockItem.Origin.ADJUSTMENT
    notes = f"Прийом з цеху {receipt.number}"
    for _i in range(line.qty):
        StockItem.objects.create(
            project_id=receipt.project_id,
            item_kind=StockItem.ItemKind.PART,
            part_id=line.part_id,
            warehouse_id=receipt.destination_warehouse_id,
            origin=origin,
            source_work_order=receipt.work_order,
            source_goods_receipt_line=line,
            status=StockItem.Status.AVAILABLE,
            notes=notes,
        )


def _apply_assembly(line: GoodsReceiptLine, receipt: GoodsReceipt) -> None:
    """Assembly — per-piece: створює `line.qty` StockItem(assembly) рядків.

    Receive-only (ADR-0007): прихідний **нічого не споживає**. Списання деталей
    під вузол робить окремий `MaterialIssueNote` у ланцюгу наряду зварювальника
    (наряд → розхідний списав деталі → звіт → прихідний додав вузли). Прихідний
    без наряду додає вузол без списання — ручний escape-hatch (корекції / ввід
    залишків). Каскад Variant C прибрано.

    Warehouse призначення — з `receipt.destination_warehouse` (валідовано у post).
    """
    assert receipt.project_id is not None  # validated у post()
    assert receipt.destination_warehouse_id is not None  # validated у post()
    assert line.assembly_id is not None  # narrowed by caller dispatch
    origin = StockItem.Origin.WORK_ORDER if receipt.work_order_id else StockItem.Origin.ADJUSTMENT
    notes = f"Прийом з цеху {receipt.number}"
    for _i in range(line.qty):
        StockItem.objects.create(
            project_id=receipt.project_id,
            item_kind=StockItem.ItemKind.ASSEMBLY,
            assembly_id=line.assembly_id,
            warehouse_id=receipt.destination_warehouse_id,
            origin=origin,
            source_work_order=receipt.work_order,
            source_goods_receipt_line=line,
            status=StockItem.Status.AVAILABLE,
            notes=notes,
        )


@transaction.atomic
def unpost(*, receipt: GoodsReceipt, user: User) -> GoodsReceipt:
    """Розпровести прийом: POSTED → DRAFT з реверсом stock-effects.

    Обхід ``receipt.lines.all()`` напряму:
    - material+!is_remnant → знайти merged MSL і ``qty -= line.qty``;
    - material+is_remnant → знайти MSI через FK ``source_goods_receipt_line``
      і soft-delete;
    - part / assembly → знайти СВОЇ штуки через FK ``source_goods_receipt_line``
      (точний провенанс, не key-based) і soft-delete.

    Прихідний receive-only (ADR-0007): жодних складових при post не споживалося,
    тож і reverse-cascade немає — assembly-рядок просто видаляє створені штуки.

    Guards:
    - MSL мають ``quantity >= line.qty`` (інакше частина вже спожита);
    - MSI/StockItem-штуки рядка всі мають ``status==AVAILABLE`` (інакше уже
      spent — товар залишив склад, відкат заборонено).
    """
    require_admin(user)
    if receipt.status != GoodsReceipt.Status.POSTED:
        raise ValidationError({"status": [_("Можна розпровести лише POSTED.")]})

    receipt = GoodsReceipt.objects.select_for_update().get(pk=receipt.pk)
    lines = list(receipt.lines.select_related("material", "part", "assembly").all())

    # ---- Discovery ----
    msl_decrements: list[tuple[MaterialStockLot, int]] = []
    # Per-piece: для part/assembly ми збираємо list of pieces, не decrement-pair.
    sl_piece_groups: list[list[StockItem]] = []
    msi_groups: list[list[MaterialStockItem]] = []

    # T8: warehouse-aware discovery. Симетрія з _apply_* обов'язкова — без
    # warehouse у filter unpost GR-A може стягнути лот GR-B у іншому складі
    # коли два GR підуть у різні склади за тим самим (project, material, dims).
    # На POSTED GR `destination_warehouse_id` гарантовано не-None (validated у post).
    assert receipt.destination_warehouse_id is not None
    target_warehouse_id = receipt.destination_warehouse_id

    for ln in lines:
        if ln.material_id is not None and not ln.is_remnant:
            lot = (
                MaterialStockLot.objects.select_for_update()
                .filter(
                    project_id=receipt.project_id,
                    material_id=ln.material_id,
                    warehouse_id=target_warehouse_id,
                    length_mm=ln.length_mm,
                    width_mm=ln.width_mm,
                    height_mm=ln.height_mm,
                    weight_kg=ln.weight_kg,
                    is_deleted=False,
                )
                .first()
            )
            if lot is None or lot.quantity < ln.qty:
                raise ValidationError(
                    {
                        "non_field_errors": [
                            _(
                                "Лот сировини для рядка #%(id)s недостатній для відкоту — "
                                "спочатку розпровести залежні документи."
                            )
                            % {"id": ln.id}
                        ]
                    }
                )
            msl_decrements.append((lot, ln.qty))
        elif ln.material_id is not None and ln.is_remnant:
            msis = list(
                MaterialStockItem.objects.select_for_update().filter(
                    source_goods_receipt_line=ln,
                    is_deleted=False,
                )
            )
            if len(msis) != ln.qty or any(
                m.status != MaterialStockItem.Status.AVAILABLE for m in msis
            ):
                raise ValidationError(
                    {
                        "non_field_errors": [
                            _(
                                "Обрізки рядка #%(id)s уже спожиті — "
                                "спочатку розпровести залежні документи."
                            )
                            % {"id": ln.id}
                        ]
                    }
                )
            msi_groups.append(msis)
        elif ln.part_id is not None or ln.assembly_id is not None:
            # Per-piece reverse через провенанс-FK `source_goods_receipt_line`:
            # беремо РІВНО ті штуки, які створив цей рядок GR — не будь-які
            # взаємозамінні за ключем. Інакше (key-based) unpost міг би видалити
            # чужий запас тієї ж деталі/вузла з іншого джерела (SR / інший GR),
            # коли власні штуки GR уже спожиті MIN'ом.
            created = list(
                StockItem.objects.select_for_update().filter(
                    source_goods_receipt_line=ln,
                    is_deleted=False,
                )
            )
            if len(created) != ln.qty:
                raise ValidationError(
                    {
                        "non_field_errors": [
                            _(
                                "Штук рядка #%(id)s не знайдено для відкоту "
                                "(очікувалось %(req)s, є %(avail)s) — можливо, прийом "
                                "проведено до оновлення провенансу StockItem."
                            )
                            % {"id": ln.id, "req": ln.qty, "avail": len(created)}
                        ]
                    }
                )
            if any(p.status != StockItem.Status.AVAILABLE for p in created):
                raise ValidationError(
                    {
                        "non_field_errors": [
                            _(
                                "Штуки рядка #%(id)s уже спожиті — "
                                "спочатку розпровести залежні документи."
                            )
                            % {"id": ln.id}
                        ]
                    }
                )
            sl_piece_groups.append(created)

    # ---- Apply ----
    now = timezone.now()
    for lot, qty in msl_decrements:
        lot.quantity -= qty
        update_fields = ["quantity"]
        if lot.quantity == 0:
            lot.is_deleted = True
            lot.deleted_at = now
            update_fields += ["is_deleted", "deleted_at"]
        lot.save(update_fields=update_fields)
    for pieces in sl_piece_groups:
        # Per-row save() щоб simple_history створив snapshot для кожної штуки.
        for piece in pieces:
            piece.is_deleted = True
            piece.deleted_at = now
            piece.save(update_fields=["is_deleted", "deleted_at", "updated_at"])
    for group in msi_groups:
        ids = [m.id for m in group]
        MaterialStockItem.objects.filter(pk__in=ids).update(is_deleted=True, deleted_at=now)

    _sync_output_actuals(receipt, lines, delta_sign=-1)

    receipt.status = GoodsReceipt.Status.DRAFT
    receipt.posted_at = None
    receipt.save(update_fields=["status", "posted_at"])
    return receipt


@transaction.atomic
def delete_draft(*, receipt: GoodsReceipt, user: User) -> None:
    """Видалити DRAFT прийом. CASCADE прибирає lines."""
    require_admin(user)
    if receipt.status != GoodsReceipt.Status.DRAFT:
        raise ValidationError({"status": [_("Видалити можна лише DRAFT.")]})
    receipt.delete()
