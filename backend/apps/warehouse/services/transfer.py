"""Сервіс переміщення між warehouse-ами (`Transfer`).

Lifecycle: ``draft ↔ posted`` (universal post/unpost, ADR-0005).

`create_draft` — створює DRAFT з алокацією ``T-{warehouse_code}-{year}-NNNN``
номера через ``allocate_transfer_number`` (numbering.py). Lines заповнюються
покроково через ``update_draft`` (RHF replace-семантика).

`update_draft` — оновлює header-поля + lines в DRAFT. Source warehouse зміна
**не** реалокує номер: початковий номер фіксується при створенні (інакше
довелось би повертати «попередньо алокований» номер в sequence, що нелегко
зробити thread-safe). Документ зберігає історично призначений номер.

`delete_draft` — видаляє DRAFT (CASCADE прибирає lines). Тільки status=DRAFT.

`post_transfer` для кожного рядка:
- MSL: split source (decrement quantity) + find-or-merge у destination (з
  можливим створенням нового MSL зі snapshot полів source). Merge-key
  дзеркалить GR ``_apply_material_whole``: ``(project, material, warehouse,
  length_mm, width_mm, height_mm, weight_kg, is_deleted=False)``.
- MSI: rebind ``warehouse`` на destination (без створення нової штуки).

`unpost_transfer` повертає операцію:
- MSL: target.quantity -= line.quantity (validate ≥); source.quantity += line.quantity.
- MSI: msi.warehouse = transfer.source_warehouse — але лише якщо MSI досі
  знаходиться на ``transfer.destination_warehouse``. Якщо MSI було переміщено
  далі іншим документом, unpost блокується (multi-hop guard).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.inventory.models import MaterialStockItem, MaterialStockLot, StockItem
from apps.warehouse.models import Transfer, TransferLine, Warehouse
from apps.warehouse.services.numbering import allocate_transfer_number

if TYPE_CHECKING:
    from datetime import date as _date

    from apps.core.models import User


_UNSET: Any = object()  # sentinel for update_draft optional-not-changing args


@dataclass
class TransferLineInput:
    """Structured representation of a transfer line input.

    Polymorphic target — рівно один з {material_stock_lot_id,
    material_stock_item_id, stock_item_id}. Сервіс перевіряє exactly-one
    (model-level CheckConstraint дублює).
    """

    quantity: int
    material_stock_lot_id: int | None = None
    material_stock_item_id: int | None = None
    stock_item_id: int | None = None
    notes: str = ""


def _validate_lines(lines: list[TransferLineInput]) -> None:
    """Кожен рядок має мати рівно один target + qty > 0 (qty=1 для per-piece)."""
    for ln in lines:
        targets = sum(
            1
            for tid in (
                ln.material_stock_lot_id,
                ln.material_stock_item_id,
                ln.stock_item_id,
            )
            if tid is not None
        )
        if targets != 1:
            raise ValidationError(
                {
                    "lines": [
                        _(
                            "Кожен рядок має мати рівно один target "
                            "(material_stock_lot / material_stock_item / stock_item).",
                        ),
                    ],
                },
            )
        if ln.quantity is None or ln.quantity <= 0:
            raise ValidationError({"quantity": [_("Має бути > 0.")]})
        if (
            ln.material_stock_item_id is not None or ln.stock_item_id is not None
        ) and ln.quantity != 1:
            raise ValidationError(
                {"quantity": [_("Для per-piece (обрізок / деталь / вузол) кількість має бути 1.")]},
            )


def _validate_stock_item_lines(transfer: Transfer, lines: list[TransferLineInput]) -> None:
    """StockItem (деталь/вузол) — catalog-locked: дозволено лише якщо
    `transfer.target_project` дорівнює project тієї штуки (її project не
    перештампується). Інакше ValidationError (ADR-0006)."""
    si_ids = [ln.stock_item_id for ln in lines if ln.stock_item_id]
    if not si_ids:
        return
    target_pid = transfer.target_project_id
    for si in StockItem.objects.filter(pk__in=si_ids).only("pk", "project_id"):
        if si.project_id != target_pid:
            raise ValidationError(
                {
                    "lines": [
                        _("Зміна проєкту несумісна з деталями/вузлами в документі."),
                    ],
                },
            )


def _apply_lines(transfer: Transfer, lines: list[TransferLineInput]) -> None:
    """Replace transfer.lines з нового набору (RHF replace-семантика)."""
    transfer.lines.all().delete()
    for ln in lines:
        TransferLine.objects.create(
            transfer=transfer,
            material_stock_lot_id=ln.material_stock_lot_id,
            material_stock_item_id=ln.material_stock_item_id,
            stock_item_id=ln.stock_item_id,
            quantity=ln.quantity,
            notes=ln.notes,
        )


@transaction.atomic
def create_draft(
    *,
    source_warehouse: Warehouse,
    destination_warehouse: Warehouse,
    transfer_date: _date,
    created_by: User,
    target_project: Any = None,
    lines: list[TransferLineInput] | None = None,
    notes: str = "",
) -> Transfer:
    """Створення DRAFT переміщення.

    Номер алокується через ``allocate_transfer_number(warehouse_code, warehouse_id, year)``
    — per-(source_warehouse, year) sequence. Lines опційно: створення DRAFT
    допускає 0 рядків (UI заповнює покроково через ``update_draft``); ``post``
    окремо валідує що набір не порожній.

    No-op (same src==dest без зміни проєкту) robust-валідується через
    ``Transfer.clean()`` після того як рядки прив'язані.
    """
    lines = lines or []
    _validate_lines(lines)
    number = allocate_transfer_number(
        warehouse_code=source_warehouse.code,
        warehouse_id=source_warehouse.id,
        year=transfer_date.year,
    )
    t = Transfer(
        number=number,
        source_warehouse=source_warehouse,
        destination_warehouse=destination_warehouse,
        target_project=target_project if target_project is not None else None,
        transfer_date=transfer_date,
        notes=notes,
        created_by=created_by,
        status=Transfer.Status.DRAFT,
    )
    t.save()  # model save() викликає full_clean — no-op guard
    if lines:
        _validate_stock_item_lines(t, lines)
        _apply_lines(t, lines)
    return t


def _allocate_temp_transfer_number() -> str:
    """Тимчасовий номер для empty-draft без складу-джерела.

    Реальний `T-{warehouse_code}-{year}-{NNNN}` алокується у `update_draft`
    щойно встановлено `source_warehouse` (бо sequence — per source warehouse).
    """
    from time import time

    return f"T-NEW-{int(time() * 1000) % 1_000_000:06d}"


@transaction.atomic
def create_empty_draft(*, created_by: User) -> Transfer:
    """Створює мінімальний DRAFT для одноекранного flow (як MIN/GR).

    `source_warehouse` / `destination_warehouse` = None (заповнюються у
    детальному редакторі), `transfer_date` = сьогодні, temp-номер. Реальний
    номер виділяється у `update_draft` коли встановлено source warehouse.
    """
    from django.utils import timezone

    t = Transfer(
        number=_allocate_temp_transfer_number(),
        source_warehouse=None,
        destination_warehouse=None,
        target_project=None,
        transfer_date=timezone.now().date(),
        created_by=created_by,
        status=Transfer.Status.DRAFT,
    )
    t.save()
    return t


@transaction.atomic
def update_draft(
    *,
    transfer: Transfer,
    source_warehouse: Warehouse | Any = _UNSET,
    destination_warehouse: Warehouse | Any = _UNSET,
    target_project: Any = _UNSET,
    transfer_date: _date | None = None,
    notes: str | None = None,
    lines: list[TransferLineInput] | None = None,
) -> Transfer:
    """Оновлює DRAFT переміщення (header + replace lines).

    Source warehouse зміна **не** реалокує номер — фіксується при створенні.
    Sentinel ``_UNSET`` для FK (source/dest warehouse, target_project) щоб
    розрізнити «не передано» від «передано null». Інші опційні поля просто
    «None означає не змінювати» (вони не nullable у моделі).
    """
    t = Transfer.objects.select_for_update().get(id=transfer.id)
    if t.status != Transfer.Status.DRAFT:
        raise ValidationError({"status": [_("Документ не у статусі DRAFT.")]})

    if source_warehouse is not _UNSET:
        t.source_warehouse = source_warehouse
    if destination_warehouse is not _UNSET:
        t.destination_warehouse = destination_warehouse
    if target_project is not _UNSET:
        t.target_project = target_project
    if transfer_date is not None:
        t.transfer_date = transfer_date
    if notes is not None:
        t.notes = notes
    # Temp-номер empty-draft → реальний, щойно з'явився source warehouse.
    if t.number.startswith("T-NEW-") and t.source_warehouse_id is not None:
        assert t.source_warehouse is not None  # _id-guard вище ⇒ об'єкт є
        t.number = allocate_transfer_number(
            warehouse_code=t.source_warehouse.code,
            warehouse_id=t.source_warehouse_id,
            year=t.transfer_date.year,
        )
    t.save()  # full_clean via Model.save → no-op guard (на існуючих рядках)
    if lines is not None:
        _validate_lines(lines)
        _validate_stock_item_lines(t, lines)
        _apply_lines(t, lines)
        # Re-run no-op guard з новими рядками (save() бачив старі).
        t.full_clean()
    return t


@transaction.atomic
def delete_draft(*, transfer: Transfer) -> None:
    """Видаляє DRAFT (CASCADE прибирає lines)."""
    t = Transfer.objects.select_for_update().get(id=transfer.id)
    if t.status != Transfer.Status.DRAFT:
        raise ValidationError({"status": [_("Можна видаляти лише DRAFT.")]})
    t.delete()


@transaction.atomic
def post_transfer(transfer_id: int, posted_by_id: int) -> Transfer:
    """Провести переміщення: stock OUT з ``source_warehouse`` → stock IN у
    ``destination_warehouse``.

    Параметр ``posted_by_id`` зберігається для аудиту через `history_user`
    (на цьому етапі не зберігається на моделі — лише через simple_history
    snapshot, якщо потрібно).
    """
    t = (
        Transfer.objects.select_for_update(of=("self",))
        .select_related("source_warehouse", "destination_warehouse")
        .get(id=transfer_id)
    )
    if t.status != Transfer.Status.DRAFT:
        raise ValidationError({"status": [_("Документ не у статусі DRAFT.")]})
    if t.source_warehouse_id is None:
        raise ValidationError({"source_warehouse": [_("Оберіть склад-джерело.")]})
    if t.destination_warehouse_id is None:
        raise ValidationError({"destination_warehouse": [_("Оберіть склад призначення.")]})
    # _id-guards вище гарантують, що обидва related-об'єкти не None (django-stubs
    # не звужує FK-аксесор з перевірки *_id).
    assert t.source_warehouse is not None and t.destination_warehouse is not None
    lines = list(t.lines.select_for_update(of=("self",)))
    if not lines:
        raise ValidationError({"lines": [_("Документ порожній.")]})

    # No-op guard (ADR-0006): same src==dest дозволено лише якщо хоч один
    # рядок змінює власність (target_project != поточний project stock-у).
    if t.source_warehouse_id == t.destination_warehouse_id:
        target_pid = t.target_project_id
        changes_project = any(
            Transfer._line_current_project_id(line) != target_pid for line in lines
        )
        if not changes_project:
            raise ValidationError(
                {
                    "destination_warehouse": [
                        _("No-op переміщення: той самий склад і жоден рядок не змінює проєкт.")
                    ]
                }
            )

    for line in lines:
        if line.material_stock_lot_id:
            _transfer_msl(line, t.source_warehouse, t.destination_warehouse, t.target_project_id)
        elif line.material_stock_item_id:
            _transfer_msi(line, t.source_warehouse, t.destination_warehouse, t.target_project_id)
        elif line.stock_item_id:
            _transfer_stock_item(line, t.source_warehouse, t.destination_warehouse)

    t.status = Transfer.Status.POSTED
    t.posted_at = timezone.now()
    t.save(update_fields=["status", "posted_at"])
    return t


def _transfer_msl(
    line: TransferLine, source: Warehouse, dest: Warehouse, target_project_id: int | None
) -> None:
    """Перенести `line.quantity` штук з source MSL у destination warehouse.

    Перевіряє що MSL дійсно знаходиться на ``transfer.source_warehouse`` —
    інакше адмін через PATCH на TransferLine міг би прив'язати лот зі стороннього
    warehouse і той втратив би stock без документального зв'язку.

    Власність перештампується: ``line.original_project = src.project`` (для
    unpost), новий/merge-лот отримує ``project = target_project``.

    Split source: ``src.quantity -= line.quantity`` (validate sufficient).
    Find-or-merge target — key: ``(project=target_project, material,
    warehouse=dest, length_mm, width_mm, height_mm, weight_kg, origin,
    is_deleted=False)``. Якщо знайдено — інкрементуємо; інакше створюємо новий
    MSL зі snapshot полів source.
    """
    assert line.material_stock_lot_id is not None
    src = MaterialStockLot.objects.select_for_update().get(id=line.material_stock_lot_id)
    if src.warehouse_id != source.id:
        raise ValidationError(
            {
                "lines": [
                    _("MSL #%(id)d не знаходиться на складі-джерелі.") % {"id": src.id},
                ]
            }
        )
    if src.quantity < line.quantity:
        raise ValidationError(
            {
                "quantity": [
                    _("Недостатньо MSL #%(id)d: треба %(want)d, є %(have)d.")
                    % {"id": src.id, "want": line.quantity, "have": src.quantity}
                ]
            }
        )
    line.original_project_id = src.project_id
    line.save(update_fields=["original_project"])

    src.quantity -= line.quantity
    src.save(update_fields=["quantity", "updated_at"])

    # Re-stamp: коли власність змінюється, provenance стає сам Transfer
    # (origin=ADJUSTMENT, receipt_line=None) — інакше MSL.clean() заблокує
    # receipt-line/project coherence. Чисте переміщення (project незмінний)
    # копіює origin/receipt_line.
    project_changed = target_project_id != src.project_id
    eff_origin = MaterialStockLot.Origin.ADJUSTMENT if project_changed else src.origin
    eff_receipt_line = None if project_changed else src.receipt_line

    target = (
        MaterialStockLot.objects.select_for_update()
        .filter(
            project_id=target_project_id,
            material=src.material,
            warehouse=dest,
            length_mm=src.length_mm,
            width_mm=src.width_mm,
            height_mm=src.height_mm,
            weight_kg=src.weight_kg,
            origin=eff_origin,
            is_deleted=False,
        )
        .first()
    )
    if target:
        target.quantity += line.quantity
        target.save(update_fields=["quantity", "updated_at"])
    else:
        MaterialStockLot.objects.create(
            warehouse=dest,
            project_id=target_project_id,
            material=src.material,
            quantity=line.quantity,
            length_mm=src.length_mm,
            width_mm=src.width_mm,
            height_mm=src.height_mm,
            weight_kg=src.weight_kg,
            origin=eff_origin,
            receipt_line=eff_receipt_line,
            purchase_price=src.purchase_price,
            notes=f"Transfer from MSL#{src.id}",
        )


def _transfer_msi(
    line: TransferLine, source: Warehouse, dest: Warehouse, target_project_id: int | None
) -> None:
    """Перенести MSI (per-piece remnant) — rebind ``warehouse=dest`` +
    перештамп ``project=target_project``.

    Перевіряє що MSI дійсно знаходиться на ``transfer.source_warehouse``
    (інакше адмін через PATCH міг би прив'язати MSI зі стороннього warehouse).
    ``line.original_project`` фіксує вихідний project для unpost.
    """
    assert line.material_stock_item_id is not None
    msi = MaterialStockItem.objects.select_for_update().get(id=line.material_stock_item_id)
    if msi.warehouse_id != source.id:
        raise ValidationError(
            {
                "lines": [
                    _("MSI #%(id)d не знаходиться на складі-джерелі.") % {"id": msi.id},
                ]
            }
        )
    if msi.status != MaterialStockItem.Status.AVAILABLE:
        raise ValidationError({"material_stock_item": [_("Обрізок не у статусі AVAILABLE.")]})
    line.original_project_id = msi.project_id
    line.save(update_fields=["original_project"])
    msi.warehouse = dest
    msi.project_id = target_project_id
    msi.save(update_fields=["warehouse", "project", "updated_at"])


def _transfer_stock_item(line: TransferLine, source: Warehouse, dest: Warehouse) -> None:
    """Перенести StockItem (деталь/вузол) — rebind ``warehouse=dest``.

    Project НЕ змінюється (catalog-locked; валідовано що
    ``target_project == si.project`` у ``_validate_stock_item_lines``).
    ``line.original_project = si.project`` зберігається для симетрії unpost.
    """
    assert line.stock_item_id is not None
    si = StockItem.objects.select_for_update().get(id=line.stock_item_id)
    if si.warehouse_id != source.id:
        raise ValidationError(
            {
                "lines": [
                    _("SI #%(id)d не знаходиться на складі-джерелі.") % {"id": si.id},
                ]
            }
        )
    if si.status != StockItem.Status.AVAILABLE:
        raise ValidationError({"stock_item": [_("Штука не у статусі AVAILABLE.")]})
    line.original_project_id = si.project_id
    line.save(update_fields=["original_project"])
    si.warehouse = dest
    si.save(update_fields=["warehouse", "updated_at"])


@transaction.atomic
def unpost_transfer(transfer_id: int) -> Transfer:
    """Зворотний хід переміщення (MVP, restrictive).

    Для кожного MSL-рядка:
    - find target lot у destination (same key як у post: warehouse=dest,
      material, length_mm, is_deleted=False, origin=src.origin);
    - якщо `target.quantity < line.quantity` — ValidationError;
    - decrement target.quantity by line.quantity (рядок з quantity=0
      залишається у БД);
    - increment source.quantity += line.quantity.

    Для MSI/StockItem-рядка: ``warehouse = transfer.source_warehouse`` (single-hop
    assumption — якщо штуку вже перенесено далі, цей контракт ламається).
    Власність (project) відновлюється з ``line.original_project`` для MSL/MSI;
    StockItem.project не змінюється (catalog-locked).
    """
    t = (
        Transfer.objects.select_for_update(of=("self",))
        .select_related("source_warehouse", "destination_warehouse")
        .get(id=transfer_id)
    )
    if t.status != Transfer.Status.POSTED:
        raise ValidationError({"status": [_("Документ не у статусі POSTED.")]})
    # POSTED-документ завжди має обидва склади (post_transfer це гарантує).
    assert t.source_warehouse is not None and t.destination_warehouse is not None

    lines = list(t.lines.select_for_update(of=("self",)))

    for line in lines:
        if line.material_stock_lot_id:
            _untransfer_msl(line, t.destination_warehouse, t.target_project_id)
        elif line.material_stock_item_id:
            _untransfer_msi(line, t.source_warehouse, t.destination_warehouse)
        elif line.stock_item_id:
            _untransfer_stock_item(line, t.source_warehouse, t.destination_warehouse)

    t.status = Transfer.Status.DRAFT
    t.posted_at = None
    t.save(update_fields=["status", "posted_at"])
    return t


def _untransfer_msl(line: TransferLine, dest: Warehouse, target_project_id: int | None) -> None:
    """Відкат MSL-рядка: decrement target у destination, increment source.

    Find target — той самий key, що використовував `_transfer_msl` для
    find-or-merge, з тим самим effective origin (ADJUSTMENT при re-stamp,
    інакше src.origin). Source-лот зберігає свій вихідний project.
    """
    assert line.material_stock_lot_id is not None
    src = MaterialStockLot.objects.select_for_update().get(id=line.material_stock_lot_id)

    project_changed = target_project_id != src.project_id
    eff_origin = MaterialStockLot.Origin.ADJUSTMENT if project_changed else src.origin

    target = (
        MaterialStockLot.objects.select_for_update()
        .filter(
            project_id=target_project_id,
            material=src.material,
            warehouse=dest,
            length_mm=src.length_mm,
            width_mm=src.width_mm,
            height_mm=src.height_mm,
            weight_kg=src.weight_kg,
            origin=eff_origin,
            is_deleted=False,
        )
        .first()
    )
    if target is None or target.quantity < line.quantity:
        raise ValidationError(
            {"quantity": [_("Неможливо розпровести: лот у призначенні має недостатньо кількості.")]}
        )
    target.quantity -= line.quantity
    target.save(update_fields=["quantity", "updated_at"])

    src.quantity += line.quantity
    src.save(update_fields=["quantity", "updated_at"])


def _untransfer_msi(line: TransferLine, source: Warehouse, dest: Warehouse) -> None:
    """Відкат MSI-рядка: повернути warehouse до transfer.source_warehouse +
    відновити project з ``line.original_project``.

    Multi-hop guard: якщо MSI вже не на ``dest`` (наприклад, його перенесено
    далі іншим Transfer-документом) — блокуємо unpost. Спочатку треба
    розпровести наступний документ у ланцюжку.
    """
    assert line.material_stock_item_id is not None
    msi = MaterialStockItem.objects.select_for_update().get(id=line.material_stock_item_id)
    if msi.warehouse_id != dest.id:
        raise ValidationError(
            {
                "material_stock_item": [
                    _("MSI вже переміщено далі — спочатку розпровести наступний Transfer.")
                ]
            }
        )
    msi.warehouse = source
    msi.project_id = line.original_project_id
    msi.save(update_fields=["warehouse", "project", "updated_at"])


def _untransfer_stock_item(line: TransferLine, source: Warehouse, dest: Warehouse) -> None:
    """Відкат StockItem-рядка: повернути warehouse до source. Project не
    змінюється (catalog-locked).

    Multi-hop guard: якщо штука вже не на ``dest`` — блокуємо unpost.
    """
    assert line.stock_item_id is not None
    si = StockItem.objects.select_for_update().get(id=line.stock_item_id)
    if si.warehouse_id != dest.id:
        raise ValidationError(
            {
                "stock_item": [
                    _("Штуку вже переміщено далі — спочатку розпровести наступний Transfer.")
                ]
            }
        )
    si.warehouse = source
    si.save(update_fields=["warehouse", "updated_at"])
