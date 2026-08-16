"""MovementEvent dataclass for stock movement reconstruction."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from datetime import date, datetime

    from apps.bom.models import Assembly, Part
    from apps.catalog.models import Material

DocumentType = Literal["StockReceipt", "GoodsReceipt", "Transfer", "MaterialIssueNote"]
ItemKind = Literal["material_raw", "material_remnant", "part", "assembly"]


@dataclass(frozen=True, slots=True)
class MovementEvent:
    """Single stock movement reconstructed from a posted document line.

    `qty_delta` is signed: positive = receipt into `warehouse_id`,
    negative = issue from `warehouse_id`.
    """

    warehouse_id: int
    project_id: int | None
    item_kind: ItemKind
    item_id: int
    group_id: int | None
    unit_code: str | None
    posted_at: datetime | None
    qty_delta: int
    document_type: DocumentType
    document_id: int
    document_number: str
    document_date: date
    # Синтетична подія idle-stock (qty_delta=0): носій залишку для позиції без
    # руху у вікні. Формує ОСВ-рядок (опочаток=закінець), але НЕ document-рядок.
    is_synthetic: bool = False


def extract_stockreceipt_movements(
    *,
    period_from: date | None,
    period_to: date,
    project_ids: list[int] | None = None,
    warehouse_ids: list[int] | None = None,
    item_kinds: list[ItemKind] | None = None,
    group_ids: list[int] | None = None,
) -> list[MovementEvent]:
    """Movements from POSTED StockReceipt — always positive (external receipt).

    SR creates MaterialStockLot (material) or StockItem (part/assembly).
    Never creates MaterialStockItem (remnants), so item_kinds filter excludes
    material_remnant from SR entirely.

    StockReceiptLine has no line_type field; the target is determined by which
    of material_id / part_id / assembly_id is non-null.
    """
    from apps.inventory.models import StockReceiptLine

    qs = StockReceiptLine.objects.filter(
        receipt__status="posted",
        receipt__document_date__lte=period_to,
    ).select_related(
        "receipt",
        "receipt__destination_warehouse",
        "receipt__project",
        "material",
        "material__group",
        "material__default_unit",
        "part",
        "part__default_unit",
        "assembly",
        "assembly__default_unit",
    )

    if period_from is not None:
        qs = qs.filter(receipt__document_date__gte=period_from)
    if project_ids is not None:
        qs = qs.filter(receipt__project_id__in=project_ids)
    if warehouse_ids is not None:
        qs = qs.filter(receipt__destination_warehouse_id__in=warehouse_ids)
    if item_kinds is not None:
        # SR never produces material_remnant; filter out unsupported kinds
        allowed_sr_kinds = {"material_raw", "part", "assembly"}
        requested = set(item_kinds) & allowed_sr_kinds
        if not requested:
            return []
        # Map item_kind back to which FK must be non-null
        conditions = []
        from django.db.models import Q

        if "material_raw" in requested:
            conditions.append(Q(material__isnull=False))
        if "part" in requested:
            conditions.append(Q(part__isnull=False))
        if "assembly" in requested:
            conditions.append(Q(assembly__isnull=False))
        combined = conditions[0]
        for c in conditions[1:]:
            combined |= c
        qs = qs.filter(combined)

    if group_ids is not None:
        from django.db.models import Q

        qs = qs.filter(
            Q(material__group_id__in=group_ids)
            | Q(part__group_id__in=group_ids)
            | Q(assembly__group_id__in=group_ids)
        )

    events: list[MovementEvent] = []
    for line in qs:
        item_kind: ItemKind
        raw_target: Material | Part | Assembly | None
        if line.material_id is not None:
            raw_target = line.material
            item_kind = "material_raw"
        elif line.part_id is not None:
            raw_target = line.part
            item_kind = "part"
        elif line.assembly_id is not None:
            raw_target = line.assembly
            item_kind = "assembly"
        else:
            continue
        if raw_target is None:
            continue

        # destination_warehouse is required for posting (validated in service),
        # but the FK is nullable at DB level — skip if somehow unset.
        wh_id = line.receipt.destination_warehouse_id
        if wh_id is None:
            continue

        group_id: int | None = getattr(raw_target, "group_id", None)
        default_unit = getattr(raw_target, "default_unit", None)
        unit_code: str | None = default_unit.short_name if default_unit is not None else None

        # Облікова дата = бізнес-дата документа (1С-на «Дата»): операторська,
        # backdatable, керує періодом звіту. posted_at лишається в події лише
        # як read-only аудит (коли реально провели).
        posted_at = line.receipt.posted_at
        doc_date: date = line.receipt.document_date

        events.append(
            MovementEvent(
                warehouse_id=wh_id,
                project_id=line.receipt.project_id,
                item_kind=item_kind,
                item_id=raw_target.id,
                group_id=group_id,
                unit_code=unit_code,
                posted_at=posted_at,
                qty_delta=line.quantity,
                document_type="StockReceipt",
                document_id=line.receipt_id,
                document_number=line.receipt.number,
                document_date=doc_date,
            )
        )

    return events


def extract_transfer_movements(
    *,
    period_from: date | None,
    period_to: date,
    project_ids: list[int] | None = None,
    warehouse_ids: list[int] | None = None,
    item_kinds: list[ItemKind] | None = None,
    group_ids: list[int] | None = None,
) -> list[MovementEvent]:
    """Movements from POSTED Transfer — two events per line (-qty source, +qty dest).

    MSL line  → item_kind="material_raw".
    MSI line  → item_kind="material_remnant".
    """
    from django.db.models import Q

    from apps.warehouse.models import TransferLine

    qs = TransferLine.objects.filter(
        transfer__status="posted",
        transfer__transfer_date__lte=period_to,
    ).select_related(
        "transfer",
        "transfer__source_warehouse",
        "transfer__destination_warehouse",
        "material_stock_lot",
        "material_stock_lot__material",
        "material_stock_lot__material__group",
        "material_stock_lot__material__default_unit",
        "material_stock_item",
        "material_stock_item__material",
        "material_stock_item__material__group",
        "material_stock_item__material__default_unit",
    )

    if period_from is not None:
        qs = qs.filter(transfer__transfer_date__gte=period_from)
    if warehouse_ids is not None:
        qs = qs.filter(
            Q(transfer__source_warehouse_id__in=warehouse_ids)
            | Q(transfer__destination_warehouse_id__in=warehouse_ids)
        )

    if group_ids is not None:
        qs = qs.filter(
            Q(material_stock_lot__material__group_id__in=group_ids)
            | Q(material_stock_item__material__group_id__in=group_ids)
        )

    events: list[MovementEvent] = []
    for line in qs:
        kind: ItemKind
        msl = line.material_stock_lot
        msi = line.material_stock_item
        if msl is not None:
            kind = "material_raw"
            target_material = msl.material
            target_project_id: int | None = msl.project_id
        elif msi is not None:
            kind = "material_remnant"
            target_material = msi.material
            target_project_id = msi.project_id
        else:
            continue

        if item_kinds is not None and kind not in item_kinds:
            continue
        if project_ids is not None and target_project_id not in project_ids:
            continue

        group_id: int | None = getattr(target_material, "group_id", None)
        default_unit = getattr(target_material, "default_unit", None)
        unit_code: str | None = default_unit.short_name if default_unit is not None else None

        posted_at = line.transfer.posted_at
        doc_date: date = line.transfer.transfer_date
        src_wh_id = line.transfer.source_warehouse_id
        dst_wh_id = line.transfer.destination_warehouse_id
        # POSTED-документ завжди має обидва склади (post_transfer це гарантує).
        assert src_wh_id is not None and dst_wh_id is not None

        events.append(
            MovementEvent(
                warehouse_id=src_wh_id,
                qty_delta=-line.quantity,
                project_id=target_project_id,
                item_kind=kind,
                item_id=target_material.id,
                group_id=group_id,
                unit_code=unit_code,
                posted_at=posted_at,
                document_type="Transfer",
                document_id=line.transfer_id,
                document_number=line.transfer.number,
                document_date=doc_date,
            )
        )
        events.append(
            MovementEvent(
                warehouse_id=dst_wh_id,
                qty_delta=line.quantity,
                project_id=target_project_id,
                item_kind=kind,
                item_id=target_material.id,
                group_id=group_id,
                unit_code=unit_code,
                posted_at=posted_at,
                document_type="Transfer",
                document_id=line.transfer_id,
                document_number=line.transfer.number,
                document_date=doc_date,
            )
        )

    return events


def extract_min_movements(
    *,
    period_from: date | None,
    period_to: date,
    project_ids: list[int] | None = None,
    warehouse_ids: list[int] | None = None,
    item_kinds: list[ItemKind] | None = None,
    group_ids: list[int] | None = None,
) -> list[MovementEvent]:
    """Movements from POSTED MaterialIssueNote — always negative (issue from source).

    MSL line  → item_kind="material_raw".
    MSI line  → item_kind="material_remnant".
    StockItem → item_kind="part" or "assembly" based on item_kind discriminator.
    """
    from apps.workorders.models import MaterialIssueNoteLine

    qs = MaterialIssueNoteLine.objects.filter(
        note__status="posted",
        note__issue_date__lte=period_to,
    ).select_related(
        "note",
        "note__source_warehouse",
        "note__project",
        "material_stock_lot__material",
        "material_stock_lot__material__group",
        "material_stock_lot__material__default_unit",
        "material_stock_item__material",
        "material_stock_item__material__group",
        "material_stock_item__material__default_unit",
        "stock_item__part",
        "stock_item__part__group",
        "stock_item__part__default_unit",
        "stock_item__assembly",
        "stock_item__assembly__group",
        "stock_item__assembly__default_unit",
    )

    if period_from is not None:
        qs = qs.filter(note__issue_date__gte=period_from)
    if warehouse_ids is not None:
        qs = qs.filter(note__source_warehouse_id__in=warehouse_ids)
    if project_ids is not None:
        qs = qs.filter(note__project_id__in=project_ids)
    if group_ids is not None:
        from django.db.models import Q

        qs = qs.filter(
            Q(material_stock_lot__material__group_id__in=group_ids)
            | Q(material_stock_item__material__group_id__in=group_ids)
            | Q(stock_item__part__group_id__in=group_ids)
            | Q(stock_item__assembly__group_id__in=group_ids)
        )

    events: list[MovementEvent] = []
    for line in qs:
        kind: ItemKind
        target: Material | Part | Assembly | None
        if line.material_stock_lot_id is not None:
            msl = line.material_stock_lot
            if msl is None:
                continue
            kind = "material_raw"
            target = msl.material
        elif line.material_stock_item_id is not None:
            msi = line.material_stock_item
            if msi is None:
                continue
            kind = "material_remnant"
            target = msi.material
        elif line.stock_item_id is not None:
            si = line.stock_item
            if si is None:
                continue
            if si.item_kind == "part":
                kind = "part"
                target = si.part
            else:
                kind = "assembly"
                target = si.assembly
        else:
            continue

        if target is None:
            continue
        if item_kinds is not None and kind not in item_kinds:
            continue
        if not line.note.source_warehouse_id:
            continue

        group_id: int | None = getattr(target, "group_id", None)
        default_unit = getattr(target, "default_unit", None)
        unit_code: str | None = default_unit.short_name if default_unit is not None else None

        posted_at = line.note.posted_at
        doc_date: date = line.note.issue_date

        events.append(
            MovementEvent(
                warehouse_id=line.note.source_warehouse_id,
                project_id=line.note.project_id,
                item_kind=kind,
                item_id=target.id,
                group_id=group_id,
                unit_code=unit_code,
                posted_at=posted_at,
                qty_delta=-line.qty_issued,
                document_type="MaterialIssueNote",
                document_id=line.note_id,
                document_number=line.note.number,
                document_date=doc_date,
            )
        )

    return events


def extract_goodsreceipt_movements(
    *,
    period_from: date | None,
    period_to: date,
    project_ids: list[int] | None = None,
    warehouse_ids: list[int] | None = None,
    item_kinds: list[ItemKind] | None = None,
    group_ids: list[int] | None = None,
) -> list[MovementEvent]:
    """Movements from POSTED GoodsReceipt — always positive (return from shop floor).

    Material line with is_remnant=True  → material_remnant.
    Material line with is_remnant=False → material_raw.
    Part line                           → part.
    Assembly line                       → assembly.

    GoodsReceiptLine.receipt is the FK back to GoodsReceipt (not goods_receipt).
    """
    from apps.warehouse.models import GoodsReceiptLine

    qs = GoodsReceiptLine.objects.filter(
        receipt__status="posted",
        receipt__receipt_date__lte=period_to,
    ).select_related(
        "receipt",
        "receipt__destination_warehouse",
        "receipt__project",
        "material",
        "material__group",
        "material__default_unit",
        "part",
        "part__default_unit",
        "assembly",
        "assembly__default_unit",
    )

    if period_from is not None:
        qs = qs.filter(receipt__receipt_date__gte=period_from)
    if project_ids is not None:
        qs = qs.filter(receipt__project_id__in=project_ids)
    if warehouse_ids is not None:
        qs = qs.filter(receipt__destination_warehouse_id__in=warehouse_ids)
    if group_ids is not None:
        from django.db.models import Q

        qs = qs.filter(
            Q(material__group_id__in=group_ids)
            | Q(part__group_id__in=group_ids)
            | Q(assembly__group_id__in=group_ids)
        )

    events: list[MovementEvent] = []
    for line in qs:
        kind: ItemKind
        raw_target: Material | Part | Assembly | None
        if line.material_id is not None:
            kind = "material_remnant" if line.is_remnant else "material_raw"
            raw_target = line.material
        elif line.part_id is not None:
            kind = "part"
            raw_target = line.part
        elif line.assembly_id is not None:
            kind = "assembly"
            raw_target = line.assembly
        else:
            continue

        if raw_target is None:
            continue

        if item_kinds is not None and kind not in item_kinds:
            continue

        wh_id = line.receipt.destination_warehouse_id
        if wh_id is None:
            continue  # defensive: validated on post, but FK is nullable at DB level

        group_id: int | None = getattr(raw_target, "group_id", None)
        default_unit = getattr(raw_target, "default_unit", None)
        unit_code: str | None = default_unit.short_name if default_unit is not None else None

        posted_at = line.receipt.posted_at
        doc_date: date = line.receipt.receipt_date

        events.append(
            MovementEvent(
                warehouse_id=wh_id,
                project_id=line.receipt.project_id,
                item_kind=kind,
                item_id=raw_target.id,
                group_id=group_id,
                unit_code=unit_code,
                posted_at=posted_at,
                qty_delta=line.qty,
                document_type="GoodsReceipt",
                document_id=line.receipt_id,
                document_number=line.receipt.number,
                document_date=doc_date,
            )
        )

    # Вибуття деталей у вузол більше не йде через прихідний (ADR-0007: прихідний
    # receive-only, каскад прибрано). Деталі вибувають через `MaterialIssueNote`
    # (видача в цех під зварку) — це покриває екстрактор MIN вище.
    return events
