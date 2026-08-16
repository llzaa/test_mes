"""Pydantic schema for canonical project-BOM import JSON (schema_version 1.0).

Used by both `seed_kozivka` and `import_project_bom` management commands.
Full spec: docs/09_IMPORT_FORMAT.md.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)

SUPPORTED_SCHEMA_VERSION = "1.0"


def _parse_weight(v: Any) -> Decimal:
    if not isinstance(v, str):
        raise ValueError(
            f'Weight must be a JSON string (e.g. "9.490"), got {type(v).__name__}: {v!r}'
        )
    try:
        d = Decimal(v)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid Decimal weight: {v!r}") from exc
    if d < 0:
        raise ValueError(f"Weight must be non-negative, got {v!r}")
    _, _, exp = d.as_tuple()
    if isinstance(exp, int) and exp < -3:
        raise ValueError(f"Weight precision exceeds 3 decimal places (DecimalField(10,3)): {v!r}")
    return d


def _validate_group_path(v: list[str] | None) -> list[str] | None:
    if v is None:
        return None
    if len(v) == 0:
        raise ValueError("nomenclature_group_path must be non-empty (use null instead)")
    for segment in v:
        if not isinstance(segment, str) or not segment.strip():
            raise ValueError(f"nomenclature_group_path segments must be non-empty strings: {v!r}")
    return v


class DrawingRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pdf_path: str | None = None
    sheet_no: str | None = Field(default=None, max_length=64)


class SourceRef(BaseModel):
    """Where in the package a row was read from.

    Provenance, not domain data: it lets a reviewer open the sheet a number
    came from when a cross-check fails. Carried through validation and left
    unpersisted for now.
    """

    model_config = ConfigDict(extra="forbid")

    file: str | None = None
    page: int | None = Field(default=None, gt=0)


class MaterialImport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=255)
    profile: str = Field(default="", max_length=64)
    steel_grade: str = Field(default="", max_length=32)
    default_unit_short_name: str | None = Field(default=None, max_length=8)
    nomenclature_group_path: list[str] | None = None
    notes: str = ""
    source: SourceRef | None = None

    @field_validator("nomenclature_group_path")
    @classmethod
    def _check_path(cls, v):
        return _validate_group_path(v)


class PartImport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    no: int = Field(gt=0, description="Part position (інженерна 'поз. N'), unique per project")
    code: str | None = Field(default=None, max_length=64)
    name: str = Field(min_length=1, max_length=255)
    material_code: str = Field(min_length=1, max_length=64)
    length_mm: int | None = Field(default=None, gt=0)
    qty_total: int = Field(default=0, ge=0, description="Denormalized total occurrences")
    unit_weight_kg: Decimal | None = None
    drawing: DrawingRef = Field(default_factory=DrawingRef)
    dxf_path: str | None = None
    nomenclature_group_path: list[str] | None = None
    notes: str = ""
    source: SourceRef | None = None

    @field_validator("unit_weight_kg", mode="before")
    @classmethod
    def _weight(cls, v):
        return None if v is None else _parse_weight(v)

    @field_validator("nomenclature_group_path")
    @classmethod
    def _check_path(cls, v):
        return _validate_group_path(v)


class ComponentImport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    part_no: int | None = Field(default=None, gt=0)
    assembly_code: str | None = Field(default=None, max_length=64)
    qty: int = Field(gt=0)

    @model_validator(mode="after")
    def _exactly_one_target(self):
        has_part = self.part_no is not None
        has_asm = self.assembly_code is not None
        if has_part and has_asm:
            raise ValueError(
                "Component cannot set both part_no and assembly_code (mutually exclusive)"
            )
        if not has_part and not has_asm:
            raise ValueError("Component must set exactly one of part_no or assembly_code")
        return self


class AssemblyImport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64, description="Mark code (Б1-1 etc.)")
    name: str = Field(min_length=1, max_length=255)
    quantity_planned: int = Field(default=1, gt=0)
    unit_weight_kg: Decimal | None = None
    drawing: DrawingRef = Field(default_factory=DrawingRef)
    nomenclature_group_path: list[str] | None = None
    components: list[ComponentImport] = Field(default_factory=list)
    notes: str = ""
    source: SourceRef | None = None

    @field_validator("unit_weight_kg", mode="before")
    @classmethod
    def _weight(cls, v):
        return None if v is None else _parse_weight(v)

    @field_validator("nomenclature_group_path")
    @classmethod
    def _check_path(cls, v):
        return _validate_group_path(v)


class ProjectMeta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=8)
    name: str = Field(min_length=1, max_length=255)
    customer_name: str = ""
    notes: str = ""


class ProjectImportSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str
    project: ProjectMeta
    materials: list[MaterialImport] = Field(default_factory=list)
    parts: list[PartImport] = Field(default_factory=list)
    assemblies: list[AssemblyImport] = Field(default_factory=list)
    # Whatever the extractor wants to say about its own run: pages read, rows
    # it could not resolve, checks it ran. Free-form on purpose — this is the
    # extractor's testimony, not something the importer reasons about.
    extraction_report: dict[str, Any] | None = None

    @field_validator("schema_version")
    @classmethod
    def _check_version(cls, v):
        if v != SUPPORTED_SCHEMA_VERSION:
            raise ValueError(
                f"Unsupported schema_version {v!r}; expected {SUPPORTED_SCHEMA_VERSION!r}"
            )
        return v

    @model_validator(mode="after")
    def _check_uniqueness_and_refs(self, info: ValidationInfo):
        """Uniqueness within the payload; references against payload plus context.

        A package too large for one upload arrives in chunks, and a chunk of
        assembly sheets legitimately references parts that an earlier chunk
        already wrote. Callers pass what the project already knows via the
        validation context (``existing_part_nos`` / ``existing_assembly_codes``
        / ``existing_material_codes``); with no context the payload must stand
        on its own, which is what a single-shot import expects.
        """
        context = info.context or {}
        known_parts: set[int] = set(context.get("existing_part_nos") or ())
        known_assemblies: set[str] = set(context.get("existing_assembly_codes") or ())
        known_materials: set[str] = set(context.get("existing_material_codes") or ())

        mat_codes = [m.code for m in self.materials]
        if len(mat_codes) != len(set(mat_codes)):
            dups = sorted({c for c in mat_codes if mat_codes.count(c) > 1})
            raise ValueError(f"Duplicate material codes: {dups}")

        part_nos = [p.no for p in self.parts]
        if len(part_nos) != len(set(part_nos)):
            dup_nos = sorted({n for n in part_nos if part_nos.count(n) > 1})
            raise ValueError(f"Duplicate part 'no' values: {dup_nos}")

        explicit_codes = [p.code for p in self.parts if p.code]
        if len(explicit_codes) != len(set(explicit_codes)):
            dups = sorted({c for c in explicit_codes if explicit_codes.count(c) > 1})
            raise ValueError(f"Duplicate part codes: {dups}")

        asm_codes = [a.code for a in self.assemblies]
        if len(asm_codes) != len(set(asm_codes)):
            dups = sorted({c for c in asm_codes if asm_codes.count(c) > 1})
            raise ValueError(f"Duplicate assembly codes: {dups}")

        mat_set = set(mat_codes) | known_materials
        for p in self.parts:
            if p.material_code not in mat_set:
                raise ValueError(
                    f"Part no={p.no} references unknown material_code {p.material_code!r}"
                )

        part_no_set = set(part_nos) | known_parts
        asm_code_set = set(asm_codes) | known_assemblies
        for asm in self.assemblies:
            for idx, comp in enumerate(asm.components):
                if comp.part_no is not None and comp.part_no not in part_no_set:
                    raise ValueError(
                        f"Assembly {asm.code!r} component[{idx}] references unknown part_no={comp.part_no}"
                    )
                if comp.assembly_code is not None:
                    if comp.assembly_code not in asm_code_set:
                        raise ValueError(
                            f"Assembly {asm.code!r} component[{idx}] references unknown "
                            f"assembly_code={comp.assembly_code!r}"
                        )
                    if comp.assembly_code == asm.code:
                        raise ValueError(
                            f"Assembly {asm.code!r}: component cannot reference itself"
                        )
        return self
