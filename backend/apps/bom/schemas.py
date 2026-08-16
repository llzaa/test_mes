from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from ninja import Schema

# ============ Part ============


class PartOut(Schema):
    id: int
    project_id: int
    code: str
    name: str
    material_id: int
    length_mm: int | None
    unit_weight_kg: Decimal | None
    drawing_sheet_id: int | None
    default_unit_id: int | None
    group_id: int | None
    group_path: list[str]
    notes: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class PartCreate(Schema):
    code: str = ""
    name: str
    material_id: int
    length_mm: int | None = None
    unit_weight_kg: Decimal | None = None
    drawing_sheet_id: int | None = None
    default_unit_id: int | None = None
    group_id: int | None = None
    parent_assembly_id: int | None = None
    notes: str = ""


class PartUpdate(Schema):
    code: str | None = None
    name: str | None = None
    material_id: int | None = None
    length_mm: int | None = None
    unit_weight_kg: Decimal | None = None
    drawing_sheet_id: int | None = None
    default_unit_id: int | None = None
    group_id: int | None = None
    notes: str | None = None
    is_active: bool | None = None


# ============ Assembly ============


class AssemblyOut(Schema):
    id: int
    project_id: int
    code: str
    name: str
    quantity_planned: int
    unit_weight_kg: Decimal | None
    drawing_sheet_id: int | None
    default_unit_id: int | None
    group_id: int | None
    group_path: list[str]
    notes: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class AssemblyCreate(Schema):
    code: str = ""
    name: str
    quantity_planned: int = 1
    unit_weight_kg: Decimal | None = None
    drawing_sheet_id: int | None = None
    default_unit_id: int | None = None
    group_id: int | None = None
    parent_assembly_id: int | None = None
    notes: str = ""


class AssemblyUpdate(Schema):
    code: str | None = None
    name: str | None = None
    quantity_planned: int | None = None
    unit_weight_kg: Decimal | None = None
    drawing_sheet_id: int | None = None
    default_unit_id: int | None = None
    group_id: int | None = None
    notes: str | None = None
    is_active: bool | None = None


# ============ AssemblyComponent ============


class AssemblyComponentOut(Schema):
    id: int
    project_id: int
    parent_assembly_id: int
    component_kind: Literal["DET", "ASM"]
    component_id: int
    component_code: str
    component_name: str
    quantity: int
    created_at: datetime
    updated_at: datetime


class AssemblyComponentCreate(Schema):
    component_kind: Literal["DET", "ASM"]
    component_id: int
    quantity: int = 1


class AssemblyComponentUpdate(Schema):
    quantity: int | None = None
    parent_assembly_id: int | None = None


# ============ NomenclatureGroup ============


class NomenclatureGroupOut(Schema):
    id: int
    project_id: int | None
    parent_id: int | None
    code: str
    name: str
    is_active: bool


class NomenclatureGroupCreate(Schema):
    project_id: int | None = None
    parent_id: int | None = None
    code: str
    name: str


class NomenclatureGroupUpdate(Schema):
    code: str | None = None
    name: str | None = None
    parent_id: int | None = None
    project_id: int | None = None
    is_active: bool | None = None


# ============ Auxiliary read-only ============


class UnitOfMeasureOut(Schema):
    id: int
    code: str
    name: str
    short_name: str
    is_active: bool


class UnitOfMeasureCreate(Schema):
    name: str
    short_name: str = ""


class UnitOfMeasureUpdate(Schema):
    code: str | None = None
    name: str | None = None
    short_name: str | None = None
    is_active: bool | None = None


class DrawingFileOut(Schema):
    id: int
    project_id: int
    name: str
    sheet_count: int


class DrawingSheetOut(Schema):
    id: int
    file_id: int
    sheet_no: str
    pdf_page_number: int
    preview_url: str
    pdf_url: str
    file_name: str
    page_count: int | None


# ============ Structure tree (normalized) ============


class StructureMaterialOut(Schema):
    id: int
    code: str
    name: str
    is_active: bool


class StructurePartOut(Schema):
    id: int
    code: str
    name: str
    material_id: int
    unit_weight_kg: Decimal | None
    is_active: bool
    group_id: int | None


class StructureComponentOut(Schema):
    id: int
    quantity: int
    component_kind: Literal["DET", "ASM"]
    component_id: int


class StructureAssemblyOut(Schema):
    id: int
    code: str
    name: str
    quantity_planned: int
    unit_weight_kg: Decimal | None
    is_active: bool
    group_id: int | None
    components: list[StructureComponentOut]


class StructureTreeOut(Schema):
    project_id: int
    top_level_assembly_ids: list[int]
    orphan_part_ids: list[int]
    assemblies: list[StructureAssemblyOut]
    parts: list[StructurePartOut]
    materials: list[StructureMaterialOut]


# ============ Global nomenclature overview ============


class GlobalGroupNodeOut(Schema):
    """Flat group entry — frontend builds the tree via parent_id."""

    id: int
    parent_id: int | None
    code: str
    name: str
    is_active: bool


class GlobalProjectSectionOut(Schema):
    id: int
    code: str
    name: str
    is_active: bool
    groups: list[GlobalGroupNodeOut]
    structure_tree: StructureTreeOut


class GlobalMaterialOut(Schema):
    id: int
    code: str
    name: str
    group_id: int | None
    is_active: bool


class GlobalMaterialsSectionOut(Schema):
    groups: list[GlobalGroupNodeOut]
    materials: list[GlobalMaterialOut]


class GlobalNomenclatureTreeOut(Schema):
    projects: list[GlobalProjectSectionOut]
    global_materials: GlobalMaterialsSectionOut


# ============ "Used in" read-only relations ============


class UsedInAssemblyOut(Schema):
    """One parent-Assembly that consumes the queried Part or sub-Assembly."""

    assembly_id: int
    code: str
    name: str
    quantity: int


class UsedInPartOut(Schema):
    """One Part that consumes the queried Material (project-scoped)."""

    part_id: int
    code: str
    name: str
