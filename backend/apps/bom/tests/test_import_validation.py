"""Arithmetic cross-checks over a parsed project-import payload.

The checks exist because KMD drawings print the same facts twice: a detail
sheet carries the project-wide piece count, and every assembly spec carries
the per-instance count plus the assembly's declared mass. Either number can be
mis-read (by a parser, an LLM, or the draughtsman), and the two only reconcile
when the reading is right — see apps.bom.services.import_validation.
"""

from __future__ import annotations

from decimal import Decimal

from apps.bom.import_schema import ProjectImportSchema
from apps.bom.services.import_validation import cross_check


def _payload(*, parts: list[dict], assemblies: list[dict]) -> ProjectImportSchema:
    return ProjectImportSchema(
        **{
            "schema_version": "1.0",
            "project": {"code": "CHK", "name": "Check"},
            "materials": [{"code": "M1", "name": "Material 1"}],
            "parts": parts,
            "assemblies": assemblies,
        }
    )


def _part(no: int, *, qty_total: int, weight: str | None = "1.000") -> dict:
    return {
        "no": no,
        "name": f"Part {no}",
        "material_code": "M1",
        "length_mm": 100,
        "qty_total": qty_total,
        "unit_weight_kg": weight,
    }


def _asm(code: str, *, tirage: int, weight: str | None, comps: list[tuple[int, int]]) -> dict:
    return {
        "code": code,
        "name": f"Assembly {code}",
        "quantity_planned": tirage,
        "unit_weight_kg": weight,
        "components": [{"part_no": no, "qty": q} for no, q in comps],
    }


def _kinds(report, severity: str | None = None) -> set[str]:
    return {i.kind for i in report.issues if severity is None or i.severity == severity}


class TestQuantityCheck:
    def test_consistent_quantities_produce_no_error(self):
        # part 1 used 2x per assembly, assembly built 3 times -> 6 pieces total
        schema = _payload(
            parts=[_part(1, qty_total=6)],
            assemblies=[_asm("A", tirage=3, weight="2.000", comps=[(1, 2)])],
        )
        report = cross_check(schema)
        assert _kinds(report, "error") == set()
        assert report.parts_checked == 1
        assert report.assemblies_checked == 1

    def test_mismatch_between_sheet_and_specs_is_an_error(self):
        # the Скалат failure mode: sheet says 6, assembly specs imply 24
        schema = _payload(
            parts=[_part(1, qty_total=6)],
            assemblies=[_asm("A", tirage=6, weight="4.000", comps=[(1, 4)])],
        )
        report = cross_check(schema)
        issue = next(i for i in report.issues if i.kind == "qty_mismatch")
        assert issue.severity == "error"
        assert issue.ref == "Деталь 1"
        assert issue.expected == "6"
        assert issue.actual == "24"
        assert report.has_errors is True

    def test_quantities_sum_across_several_assemblies(self):
        # 1x in A (built 4) + 5x in B (built 1) = 9
        schema = _payload(
            parts=[_part(1, qty_total=9)],
            assemblies=[
                _asm("A", tirage=4, weight="1.000", comps=[(1, 1)]),
                _asm("B", tirage=1, weight="5.000", comps=[(1, 5)]),
            ],
        )
        assert _kinds(cross_check(schema), "error") == set()

    def test_zero_qty_total_is_warning_not_error(self):
        # detail sheet absent from the package -> nothing to reconcile against
        schema = _payload(
            parts=[_part(1, qty_total=0)],
            assemblies=[_asm("A", tirage=2, weight="1.000", comps=[(1, 1)])],
        )
        report = cross_check(schema)
        assert "qty_total_missing" in _kinds(report, "warning")
        assert _kinds(report, "error") == set()

    def test_part_used_by_no_assembly_is_warning(self):
        schema = _payload(parts=[_part(1, qty_total=3)], assemblies=[])
        report = cross_check(schema)
        assert "part_unused" in _kinds(report, "warning")
        assert _kinds(report, "error") == set()


class TestWeightCheck:
    def test_declared_weight_within_two_percent_passes(self):
        # weld allowance: components sum to 10.0, mark declared as 10.15 (+1.5%)
        schema = _payload(
            parts=[_part(1, qty_total=2, weight="5.000")],
            assemblies=[_asm("A", tirage=1, weight="10.150", comps=[(1, 2)])],
        )
        assert _kinds(cross_check(schema), "error") == set()

    def test_declared_weight_far_off_is_an_error(self):
        schema = _payload(
            parts=[_part(1, qty_total=2, weight="5.000")],
            assemblies=[_asm("A", tirage=1, weight="20.000", comps=[(1, 2)])],
        )
        report = cross_check(schema)
        issue = next(i for i in report.issues if i.kind == "weight_mismatch")
        assert issue.severity == "error"
        assert issue.ref == "Марка A"
        assert report.has_errors is True

    def test_missing_declared_weight_is_warning(self):
        schema = _payload(
            parts=[_part(1, qty_total=1, weight="5.000")],
            assemblies=[_asm("A", tirage=1, weight=None, comps=[(1, 1)])],
        )
        report = cross_check(schema)
        assert "weight_undeclared" in _kinds(report, "warning")
        assert _kinds(report, "error") == set()

    def test_unknown_component_weight_makes_check_indeterminate(self):
        # package 3 rounds tiny plates to 0.0 kg -> the sum cannot be trusted
        schema = _payload(
            parts=[_part(1, qty_total=1, weight=None)],
            assemblies=[_asm("A", tirage=1, weight="5.000", comps=[(1, 1)])],
        )
        report = cross_check(schema)
        assert "weight_indeterminate" in _kinds(report, "warning")
        assert _kinds(report, "error") == set()


class TestNestedAssemblies:
    def test_nested_assembly_multiplies_through_parent(self):
        # SUB is not built standalone: it exists 2x inside TOP, TOP built 3x
        # -> part 1 (1x per SUB) totals 6
        schema = ProjectImportSchema(
            **{
                "schema_version": "1.0",
                "project": {"code": "NEST", "name": "Nested"},
                "materials": [{"code": "M1", "name": "Material 1"}],
                "parts": [_part(1, qty_total=6)],
                "assemblies": [
                    {
                        "code": "SUB",
                        "name": "Sub",
                        "quantity_planned": 1,
                        "unit_weight_kg": "1.000",
                        "components": [{"part_no": 1, "qty": 1}],
                    },
                    {
                        "code": "TOP",
                        "name": "Top",
                        "quantity_planned": 3,
                        "unit_weight_kg": "2.000",
                        "components": [{"assembly_code": "SUB", "qty": 2}],
                    },
                ],
            }
        )
        report = cross_check(schema)
        assert _kinds(report, "error") == set()

    def test_cycle_between_assemblies_is_reported_not_raised(self):
        schema = ProjectImportSchema(
            **{
                "schema_version": "1.0",
                "project": {"code": "CYC", "name": "Cycle"},
                "materials": [{"code": "M1", "name": "Material 1"}],
                "parts": [],
                "assemblies": [
                    {
                        "code": "A",
                        "name": "A",
                        "components": [{"assembly_code": "B", "qty": 1}],
                    },
                    {
                        "code": "B",
                        "name": "B",
                        "components": [{"assembly_code": "A", "qty": 1}],
                    },
                ],
            }
        )
        report = cross_check(schema)
        assert "assembly_cycle" in _kinds(report, "error")


class TestReportShape:
    def test_totals_are_reported_for_the_ui(self):
        schema = _payload(
            parts=[_part(1, qty_total=2), _part(2, qty_total=1)],
            assemblies=[_asm("A", tirage=1, weight="3.000", comps=[(1, 2), (2, 1)])],
        )
        report = cross_check(schema)
        assert report.parts_checked == 2
        assert report.assemblies_checked == 1
        assert report.total_pieces == 3
        assert report.total_weight_kg == Decimal("3.000")
