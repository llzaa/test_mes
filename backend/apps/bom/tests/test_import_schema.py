"""Pydantic schema validation tests for canonical project-import JSON.

Schema version 1.0 — see apps.bom.import_schema and docs/09_IMPORT_FORMAT.md.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from pydantic import ValidationError

from apps.bom.import_schema import ProjectImportSchema


def _minimal_payload() -> dict:
    return {
        "schema_version": "1.0",
        "project": {
            "code": "MIN",
            "name": "Minimal",
            "customer_name": "",
            "notes": "",
        },
        "materials": [
            {
                "code": "M1",
                "name": "Material 1",
                "profile": "T6",
                "steel_grade": "С245",
                "default_unit_short_name": None,
                "nomenclature_group_path": None,
                "notes": "",
            }
        ],
        "parts": [
            {
                "no": 1,
                "code": None,
                "name": "Part 1",
                "material_code": "M1",
                "length_mm": 100,
                "qty_total": 1,
                "unit_weight_kg": "0.500",
                "drawing": {"pdf_path": None, "sheet_no": None},
                "dxf_path": None,
                "nomenclature_group_path": None,
                "notes": "",
            }
        ],
        "assemblies": [
            {
                "code": "A1",
                "name": "Assembly 1",
                "quantity_planned": 1,
                "unit_weight_kg": "1.000",
                "drawing": {"pdf_path": None, "sheet_no": None},
                "nomenclature_group_path": None,
                "components": [{"part_no": 1, "qty": 1}],
                "notes": "",
            }
        ],
    }


def test_minimal_payload_parses():
    data = ProjectImportSchema(**_minimal_payload())
    assert data.schema_version == "1.0"
    assert data.project.code == "MIN"
    assert len(data.parts) == 1
    assert data.parts[0].unit_weight_kg == Decimal("0.500")
    assert isinstance(data.parts[0].unit_weight_kg, Decimal)


def test_unsupported_schema_version_rejected():
    payload = _minimal_payload()
    payload["schema_version"] = "0.9"
    with pytest.raises(ValidationError, match="Unsupported schema_version"):
        ProjectImportSchema(**payload)


def test_float_weight_rejected():
    payload = _minimal_payload()
    payload["parts"][0]["unit_weight_kg"] = 9.49
    with pytest.raises(ValidationError, match="must be a JSON string"):
        ProjectImportSchema(**payload)


def test_int_weight_rejected():
    payload = _minimal_payload()
    payload["parts"][0]["unit_weight_kg"] = 5
    with pytest.raises(ValidationError, match="must be a JSON string"):
        ProjectImportSchema(**payload)


def test_weight_precision_too_high_rejected():
    payload = _minimal_payload()
    payload["parts"][0]["unit_weight_kg"] = "0.12345"
    with pytest.raises(ValidationError, match="precision exceeds 3 decimal places"):
        ProjectImportSchema(**payload)


def test_negative_weight_rejected():
    payload = _minimal_payload()
    payload["parts"][0]["unit_weight_kg"] = "-1.000"
    with pytest.raises(ValidationError, match="non-negative"):
        ProjectImportSchema(**payload)


def test_duplicate_part_no_rejected():
    payload = _minimal_payload()
    payload["parts"].append({**payload["parts"][0], "name": "Other"})
    with pytest.raises(ValidationError, match="Duplicate part 'no' values"):
        ProjectImportSchema(**payload)


def test_duplicate_material_code_rejected():
    payload = _minimal_payload()
    payload["materials"].append({**payload["materials"][0], "name": "Other"})
    with pytest.raises(ValidationError, match="Duplicate material codes"):
        ProjectImportSchema(**payload)


def test_duplicate_assembly_code_rejected():
    payload = _minimal_payload()
    payload["assemblies"].append({**payload["assemblies"][0], "name": "Dup"})
    with pytest.raises(ValidationError, match="Duplicate assembly codes"):
        ProjectImportSchema(**payload)


def test_unknown_material_code_in_part_rejected():
    payload = _minimal_payload()
    payload["parts"][0]["material_code"] = "MISSING"
    with pytest.raises(ValidationError, match="unknown material_code"):
        ProjectImportSchema(**payload)


def test_unknown_part_no_in_component_rejected():
    payload = _minimal_payload()
    payload["assemblies"][0]["components"][0]["part_no"] = 999
    with pytest.raises(ValidationError, match="unknown part_no"):
        ProjectImportSchema(**payload)


def test_component_with_both_part_no_and_assembly_code_rejected():
    payload = _minimal_payload()
    payload["assemblies"][0]["components"][0] = {
        "part_no": 1,
        "assembly_code": "A1",
        "qty": 1,
    }
    with pytest.raises(ValidationError, match="cannot set both"):
        ProjectImportSchema(**payload)


def test_component_with_neither_part_no_nor_assembly_code_rejected():
    payload = _minimal_payload()
    payload["assemblies"][0]["components"][0] = {"qty": 1}
    with pytest.raises(ValidationError, match="exactly one of part_no or assembly_code"):
        ProjectImportSchema(**payload)


def test_component_self_reference_rejected():
    payload = _minimal_payload()
    payload["assemblies"][0]["components"][0] = {"assembly_code": "A1", "qty": 1}
    with pytest.raises(ValidationError, match="cannot reference itself"):
        ProjectImportSchema(**payload)


def test_nested_assembly_component_accepted():
    """assembly_code reference to another assembly is valid (rule 4: nesting)."""
    payload = _minimal_payload()
    payload["assemblies"].append(
        {
            "code": "A2",
            "name": "Parent assembly",
            "quantity_planned": 1,
            "unit_weight_kg": "2.000",
            "drawing": {"pdf_path": None, "sheet_no": None},
            "nomenclature_group_path": None,
            "components": [{"assembly_code": "A1", "qty": 2}],
            "notes": "",
        }
    )
    data = ProjectImportSchema(**payload)
    a2 = next(a for a in data.assemblies if a.code == "A2")
    assert a2.components[0].assembly_code == "A1"
    assert a2.components[0].part_no is None


def test_zero_qty_component_rejected():
    payload = _minimal_payload()
    payload["assemblies"][0]["components"][0]["qty"] = 0
    with pytest.raises(ValidationError, match="greater than 0"):
        ProjectImportSchema(**payload)


def test_zero_part_no_rejected():
    payload = _minimal_payload()
    payload["parts"][0]["no"] = 0
    with pytest.raises(ValidationError, match="greater than 0"):
        ProjectImportSchema(**payload)


def test_extra_fields_rejected():
    payload = _minimal_payload()
    payload["parts"][0]["unknown_field"] = "x"
    with pytest.raises(ValidationError, match="extra"):
        ProjectImportSchema(**payload)


def test_empty_nomenclature_group_path_rejected():
    payload = _minimal_payload()
    payload["assemblies"][0]["nomenclature_group_path"] = []
    with pytest.raises(ValidationError, match="non-empty"):
        ProjectImportSchema(**payload)


def test_nomenclature_group_path_with_blank_segment_rejected():
    payload = _minimal_payload()
    payload["assemblies"][0]["nomenclature_group_path"] = ["Вузли", "  "]
    with pytest.raises(ValidationError, match="non-empty strings"):
        ProjectImportSchema(**payload)


def test_default_unit_short_name_optional():
    payload = _minimal_payload()
    payload["materials"][0]["default_unit_short_name"] = "кг"
    data = ProjectImportSchema(**payload)
    assert data.materials[0].default_unit_short_name == "кг"


def test_part_code_can_be_explicit():
    payload = _minimal_payload()
    payload["parts"][0]["code"] = "MIN-PART-0001"
    data = ProjectImportSchema(**payload)
    assert data.parts[0].code == "MIN-PART-0001"


def test_duplicate_explicit_part_codes_rejected():
    payload = _minimal_payload()
    payload["parts"][0]["code"] = "DUP-001"
    payload["parts"].append(
        {
            **payload["parts"][0],
            "no": 2,
            "code": "DUP-001",
            "name": "Other",
        }
    )
    with pytest.raises(ValidationError, match="Duplicate part codes"):
        ProjectImportSchema(**payload)


def test_drawing_sheet_no_must_be_string():
    payload = _minimal_payload()
    payload["parts"][0]["drawing"]["sheet_no"] = 248  # int rejected
    with pytest.raises(ValidationError, match="Input should be a valid string"):
        ProjectImportSchema(**payload)
