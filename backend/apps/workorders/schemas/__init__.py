from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import cast

from ninja import Schema
from pydantic import Field


# ====== Catalogs ======
class OperationOut(Schema):
    id: int
    code: str
    name: str
    work_order_types: list[str]
    is_active: bool


class OperationCreate(Schema):
    code: str
    name: str
    work_order_types: list[str] = []


class OperationUpdate(Schema):
    code: str | None = None
    name: str | None = None
    work_order_types: list[str] | None = None
    is_active: bool | None = None


# ====== WorkOrder ======
class WorkOrderCreate(Schema):
    project_id: int
    work_order_type: str
    work_date: date
    kerf_mm: Decimal | None = None
    remnant_threshold_mm: int | None = None
    allow_join_from_two: bool | None = None
    notes: str = ""


class WorkOrderUpdate(Schema):
    work_date: date | None = None
    kerf_mm: Decimal | None = None
    remnant_threshold_mm: int | None = None
    allow_join_from_two: bool | None = None
    notes: str | None = None


class WorkOrderOut(Schema):
    id: int
    project_id: int
    number: str
    work_order_type: str
    status: str
    posted_at: datetime | None
    work_date: date
    kerf_mm: Decimal | None
    remnant_threshold_mm: int | None
    allow_join_from_two: bool | None
    notes: str
    created_by_id: int
    created_at: datetime


class PaginatedWorkOrders(Schema):
    items: list[WorkOrderOut]
    total: int
    limit: int
    offset: int


# ====== Task line ======
class TaskLineCreate(Schema):
    part_id: int | None = None
    assembly_id: int | None = None
    quantity: int
    operation_id: int
    norm_hours_per_unit: Decimal | None = None
    store_transfer_quantity: int | None = None
    notes: str = ""


class TaskLineUpdate(Schema):
    part_id: int | None = None
    assembly_id: int | None = None
    quantity: int | None = None
    operation_id: int | None = None
    norm_hours_per_unit: Decimal | None = None
    store_transfer_quantity: int | None = None
    notes: str | None = None


class TaskLineOut(Schema):
    id: int
    work_order_id: int
    part_id: int | None
    part_name: str | None
    part_code: str | None
    part_length_mm: int | None
    part_drawing_sheet_id: int | None
    part_drawing_sheet_no: str | None
    part_drawing_pdf_page: int | None
    part_drawing_pdf_url: str | None
    assembly_id: int | None
    assembly_code: str | None
    assembly_name: str | None
    quantity: int
    operation_id: int
    norm_hours_per_unit: Decimal | None
    line_status: str
    store_transfer_quantity: int | None
    notes: str

    @staticmethod
    def resolve_assembly_code(obj) -> str | None:
        return obj.assembly.code if obj.assembly_id is not None else None

    @staticmethod
    def resolve_assembly_name(obj) -> str | None:
        return obj.assembly.name if obj.assembly_id is not None else None

    @staticmethod
    def resolve_part_name(obj) -> str | None:
        return obj.part.name if obj.part_id is not None else None

    @staticmethod
    def resolve_part_code(obj) -> str | None:
        return obj.part.code if obj.part_id is not None else None

    @staticmethod
    def resolve_part_length_mm(obj) -> int | None:
        if obj.part_id is None:
            return None
        return cast("int | None", obj.part.length_mm)

    @staticmethod
    def resolve_part_drawing_sheet_id(obj) -> int | None:
        if obj.part_id is None:
            return None
        return cast("int | None", obj.part.drawing_sheet_id)

    @staticmethod
    def resolve_part_drawing_sheet_no(obj) -> str | None:
        if obj.part_id is None or obj.part.drawing_sheet_id is None:
            return None
        return cast("str", obj.part.drawing_sheet.sheet_no)

    @staticmethod
    def resolve_part_drawing_pdf_page(obj) -> int | None:
        if obj.part_id is None or obj.part.drawing_sheet_id is None:
            return None
        return cast("int", obj.part.drawing_sheet.pdf_page_number)

    @staticmethod
    def resolve_part_drawing_pdf_url(obj) -> str | None:
        if obj.part_id is None or obj.part.drawing_sheet_id is None:
            return None
        return cast("str", obj.part.drawing_sheet.file.pdf.url)


# ====== Task line — bulk auto-fill from material ======
class TaskLinePartQty(Schema):
    part_id: int
    quantity: int = Field(gt=0)


class TaskLineBulkFromMaterialIn(Schema):
    material_id: int
    part_quantities: list[TaskLinePartQty] = Field(min_length=1)


class TaskLineBulkFromMaterialOut(Schema):
    created: list[TaskLineOut]
    skipped_part_ids: list[int]


# ====== Welder — fill task+issue lines from assemblies ======
class AssemblyQty(Schema):
    assembly_id: int
    quantity: int = Field(gt=0)


class FillFromAssembliesIn(Schema):
    """Повний набір вузлів для наряду зварювальника (full-replace).

    Frontend тримає поточний список і шле його цілком. Backend атомарно
    перебудовує task lines (по 1 на вузол) + issue lines (деталі з BOM,
    згруповані по спільних деталях кількох вузлів)."""

    assemblies: list[AssemblyQty] = Field(min_length=1)


class FillFromAssembliesOut(Schema):
    task_lines: list[TaskLineOut]
    issue_lines: list[IssueLineOut]


# ====== Issue line ======
class IssueLineUpdate(Schema):
    """PATCH /issue-lines/{id}.

    DRAFT: `quantity`, `notes` editable. `actual_quantity`/`reason` rejected.
    POSTED: only `actual_quantity` + non-empty `reason` allowed (reason goes
    to django-simple-history change_reason).
    """

    quantity: int | None = None
    notes: str | None = None
    actual_quantity: int | None = None
    reason: str | None = None


class IssueLineOut(Schema):
    id: int
    work_order_id: int
    material_stock_lot_id: int | None
    material_stock_item_id: int | None
    stock_item_id: int | None
    part_id: int | None
    quantity: int
    actual_quantity: int | None
    required_quantity_snapshot: int | None
    available_quantity_snapshot: int | None
    deficit_quantity_snapshot: int | None
    notes: str
    material_name: str | None
    material_code: str | None
    material_length_mm: int | None
    material_unit_short_name: str | None
    part_name: str | None
    part_code: str | None
    assembly_name: str | None
    assembly_code: str | None

    @staticmethod
    def resolve_material_name(obj) -> str | None:
        if obj.material_stock_lot_id is not None:
            return cast("str", obj.material_stock_lot.material.name)
        if obj.material_stock_item_id is not None:
            return cast("str", obj.material_stock_item.material.name)
        return None

    @staticmethod
    def resolve_material_code(obj) -> str | None:
        if obj.material_stock_lot_id is not None:
            return cast("str", obj.material_stock_lot.material.code)
        if obj.material_stock_item_id is not None:
            return cast("str", obj.material_stock_item.material.code)
        return None

    @staticmethod
    def resolve_material_length_mm(obj) -> int | None:
        if obj.material_stock_lot_id is not None:
            return cast("int | None", obj.material_stock_lot.length_mm)
        if obj.material_stock_item_id is not None:
            return cast("int", obj.material_stock_item.length_mm)
        return None

    @staticmethod
    def resolve_material_unit_short_name(obj) -> str | None:
        material = None
        if obj.material_stock_lot_id is not None:
            material = obj.material_stock_lot.material
        elif obj.material_stock_item_id is not None:
            material = obj.material_stock_item.material
        if material is None or material.default_unit_id is None:
            return None
        return cast("str", material.default_unit.short_name)

    @staticmethod
    def resolve_part_name(obj) -> str | None:
        if obj.part_id is not None:  # welder: direct part target
            return cast("str", obj.part.name)
        if obj.stock_item_id is None or obj.stock_item.item_kind != "part":
            return None
        return obj.stock_item.part.name if obj.stock_item.part_id else None

    @staticmethod
    def resolve_part_code(obj) -> str | None:
        if obj.part_id is not None:  # welder: direct part target
            return cast("str", obj.part.code)
        if obj.stock_item_id is None or obj.stock_item.item_kind != "part":
            return None
        return obj.stock_item.part.code if obj.stock_item.part_id else None

    @staticmethod
    def resolve_assembly_name(obj) -> str | None:
        if obj.stock_item_id is None or obj.stock_item.item_kind != "assembly":
            return None
        return obj.stock_item.assembly.name if obj.stock_item.assembly_id else None

    @staticmethod
    def resolve_assembly_code(obj) -> str | None:
        if obj.stock_item_id is None or obj.stock_item.item_kind != "assembly":
            return None
        return obj.stock_item.assembly.code if obj.stock_item.assembly_id else None


# ====== Output line ======
class OutputLineCreate(Schema):
    part_id: int | None = None
    assembly_id: int | None = None
    quantity: int
    storekeeper_id: int | None = None
    notes: str = ""


class OutputLineUpdate(Schema):
    """PATCH /output-lines/{id}.

    DRAFT: plan fields editable. `actual_quantity`/`reason` rejected.
    POSTED: only `actual_quantity` + non-empty `reason` allowed (reason goes
    to django-simple-history change_reason).
    """

    part_id: int | None = None
    assembly_id: int | None = None
    quantity: int | None = None
    storekeeper_id: int | None = None
    notes: str | None = None
    actual_quantity: int | None = None
    reason: str | None = None


class OutputLineOut(Schema):
    id: int
    work_order_id: int
    part_id: int | None
    assembly_id: int | None
    quantity: int
    actual_quantity: int | None
    storekeeper_id: int | None
    notes: str
    part_name: str | None
    part_code: str | None
    part_length_mm: int | None
    part_drawing_sheet_no: str | None
    part_drawing_pdf_page: int | None
    part_drawing_pdf_url: str | None
    assembly_name: str | None
    assembly_code: str | None

    @staticmethod
    def resolve_part_name(obj) -> str | None:
        if obj.part_id is None:
            return None
        return cast("str", obj.part.name)

    @staticmethod
    def resolve_part_code(obj) -> str | None:
        if obj.part_id is None:
            return None
        return cast("str", obj.part.code)

    @staticmethod
    def resolve_part_length_mm(obj) -> int | None:
        if obj.part_id is None:
            return None
        return cast("int | None", obj.part.length_mm)

    @staticmethod
    def resolve_part_drawing_sheet_no(obj) -> str | None:
        if obj.part_id is None or obj.part.drawing_sheet_id is None:
            return None
        return cast("str", obj.part.drawing_sheet.sheet_no)

    @staticmethod
    def resolve_part_drawing_pdf_page(obj) -> int | None:
        if obj.part_id is None or obj.part.drawing_sheet_id is None:
            return None
        return cast("int", obj.part.drawing_sheet.pdf_page_number)

    @staticmethod
    def resolve_part_drawing_pdf_url(obj) -> str | None:
        if obj.part_id is None or obj.part.drawing_sheet_id is None:
            return None
        return cast("str", obj.part.drawing_sheet.file.pdf.url)

    @staticmethod
    def resolve_assembly_name(obj) -> str | None:
        if obj.assembly_id is None:
            return None
        return cast("str", obj.assembly.name)

    @staticmethod
    def resolve_assembly_code(obj) -> str | None:
        if obj.assembly_id is None:
            return None
        return cast("str", obj.assembly.code)


# ====== Cut plan (read-only) ======
class CutPlanLineOut(Schema):
    id: int
    work_order_id: int
    task_line_id: int | None
    output_line_id: int | None
    source_material_stock_lot_id: int | None
    source_material_stock_item_id: int | None
    source_length_mm: int
    segment_length_mm: int
    kerf_mm: Decimal
    remnant_length_mm: int | None
    scrap_length_mm: int | None
    sort_order: int


class CutPlanPlacementOut(Schema):
    id: int
    cut_plan_line_id: int
    task_line_id: int
    output_line_id: int
    part_id: int
    part_code_snapshot: str
    part_length_mm: int
    is_join_segment: bool
    sort_order: int


# ====== State transitions ======
class PostIn(Schema):
    """Body for post transition.

    Облікова дата документа — `work_date` (редагується в чернетці); заднім
    числом проводимо саме через неї. `posted_at` — read-only аудит (час
    фактичного проведення), оператор його не задає.

    Phase 12: `allow_deviation` + `deviation_reason` дозволяють закрити WO з
    недосдачею (net produced < planned), якщо причина задокументована.
    Ігноруються на legacy path (WO без posted production reports).
    """

    allow_deviation: bool = False
    deviation_reason: str = ""


class UnpostIn(Schema):
    """Optional reason for the unpost transition (audited via simple_history)."""

    reason: str | None = Field(default=None, min_length=3)


# ====== Cutter Optimize ======
class OptimizeCreated(Schema):
    issue_lines: int
    output_lines: int
    cut_plan_lines: int
    placements: int
    return_lines: int


class OptimizeMaterialStats(Schema):
    material_id: int
    material_code: str
    msi_used: int
    parts_cut: int
    scrap_total_mm: int
    remnant_total_mm: int
    joins_used: int


class OptimizeStats(Schema):
    materials_planned: list[OptimizeMaterialStats]
    total_scrap_mm: int
    total_remnant_mm: int
    total_joins_used: int


class OptimizeDeficitPart(Schema):
    part_id: int
    part_code: str
    quantity: int


class OptimizeDeficitItem(Schema):
    material_id: int
    material_code: str
    missing_length_mm: int
    parts: list[OptimizeDeficitPart]


# ====== Delete preflight ======
class DeleteBlocker(Schema):
    type: str
    label: str
    count: int


class DeletePreflightOut(Schema):
    can_delete: bool
    blockers: list[DeleteBlocker]


# ====== Cutter Replace (manual edit) ======
class CutPlanReplacePlacementIn(Schema):
    """One placement у replace payload — без output_line (recomputed на бекенді)."""

    task_line_id: int | None = None  # null → auto-create new TaskLine for `part_id`
    part_id: int
    length_mm: int = Field(..., gt=0)
    is_join_segment: bool = False
    sort_order: int = Field(..., ge=0)


class CutPlanReplaceLineIn(Schema):
    """One CPL у replace payload. Exactly one of source_material_stock_lot_id /
    source_material_stock_item_id має бути не-NULL (XOR constraint у БД)."""

    source_material_stock_lot_id: int | None = None
    source_material_stock_item_id: int | None = None
    source_length_mm: int = Field(..., gt=0)
    placements: list[CutPlanReplacePlacementIn]
    remnant_length_mm: int | None = Field(default=None, ge=0)
    scrap_length_mm: int | None = Field(default=None, ge=0)
    sort_order: int = Field(..., ge=0)


class CutPlanReplaceIn(Schema):
    """Atomic replace payload. Wipes existing CPL+Placements+IssueLine+OutputLine
    і створює новий план з payload. Auto-sync recompute-ить TaskLine.quantity.

    `kerf_mm` опціональний — якщо None, береться з `wo.kerf_mm`. Якщо заданий,
    також оновлюється `wo.kerf_mm` (так само як optimize читає WO field)."""

    kerf_mm: Decimal | None = None
    lines: list[CutPlanReplaceLineIn]


class CutPlanReplaceResult(Schema):
    """Response shape для replace: `work_order_id` + `created` + `stats`,
    плюс `deficits` (опціонально, warning-level — same shape as optimize)."""

    work_order_id: int
    created: OptimizeCreated
    stats: OptimizeStats
    deficits: list[OptimizeDeficitItem] | None = None
