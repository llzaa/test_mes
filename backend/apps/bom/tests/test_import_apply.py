"""Additive write of a validated import payload into a project.

Re-importing the same package must be a no-op, and importing a later revision
must add only what is genuinely new: a project already in production has work
orders and stock rows pointing at its parts through protected FKs, so silently
rewriting an existing part is never the right move — see
apps.bom.services.import_apply.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from apps.bom.import_schema import ProjectImportSchema
from apps.bom.models import Assembly, AssemblyComponent, Part, Project
from apps.bom.services.import_apply import apply_import, plan_import
from apps.catalog.models import Material
from apps.core.models import User

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser(
        tab_no="A900", email="importer@mail.com", password="pw", last_name="Імпортер"
    )


@pytest.fixture
def project(db):
    return Project.objects.create(code="APL", name="Apply target")


def _schema(*, parts: list[dict], assemblies: list[dict], materials: list[dict] | None = None):
    return ProjectImportSchema(
        **{
            "schema_version": "1.0",
            "project": {"code": "APL", "name": "Apply"},
            "materials": materials or [{"code": "M-A", "name": "Material A"}],
            "parts": parts,
            "assemblies": assemblies,
        }
    )


def _part(no: int, **over) -> dict:
    base = {
        "no": no,
        "name": f"Part {no}",
        "material_code": "M-A",
        "length_mm": 100,
        "qty_total": 1,
        "unit_weight_kg": "1.000",
    }
    base.update(over)
    return base


def _asm(code: str, comps: list[tuple[int, int]], **over) -> dict:
    base = {
        "code": code,
        "name": f"Assembly {code}",
        "quantity_planned": 1,
        "unit_weight_kg": "1.000",
        "components": [{"part_no": n, "qty": q} for n, q in comps],
    }
    base.update(over)
    return base


class TestFreshImport:
    def test_creates_materials_parts_assemblies_and_bom(self, project, admin_user):
        schema = _schema(parts=[_part(1), _part(2)], assemblies=[_asm("A", [(1, 2), (2, 1)])])

        result = apply_import(project=project, schema=schema, user=admin_user)

        assert result.created_parts == 2
        assert result.created_assemblies == 1
        assert result.created_components == 2
        assert Part.objects.filter(project=project).count() == 2
        assert Assembly.objects.filter(project=project).count() == 1
        assert AssemblyComponent.objects.filter(parent_assembly__project=project).count() == 2

    def test_part_keeps_its_drawing_position_number(self, project, admin_user):
        apply_import(
            project=project, schema=_schema(parts=[_part(7)], assemblies=[]), user=admin_user
        )
        assert Part.objects.get(project=project, no=7).name == "Part 7"

    def test_material_is_reused_across_projects(self, project, admin_user):
        Material.objects.create(code="M-A", name="Pre-existing")
        result = apply_import(
            project=project, schema=_schema(parts=[_part(1)], assemblies=[]), user=admin_user
        )
        assert result.created_materials == 0
        assert Material.objects.filter(code="M-A").count() == 1


class TestReimportIsAdditive:
    def test_reimporting_the_same_payload_creates_nothing(self, project, admin_user):
        schema = _schema(parts=[_part(1)], assemblies=[_asm("A", [(1, 1)])])
        apply_import(project=project, schema=schema, user=admin_user)

        again = apply_import(project=project, schema=schema, user=admin_user)

        assert (again.created_parts, again.created_assemblies, again.created_components) == (
            0,
            0,
            0,
        )
        assert again.skipped_parts == 1
        assert Part.objects.filter(project=project).count() == 1
        assert AssemblyComponent.objects.filter(parent_assembly__project=project).count() == 1

    def test_second_revision_adds_only_the_new_entities(self, project, admin_user):
        apply_import(
            project=project,
            schema=_schema(parts=[_part(1)], assemblies=[_asm("A", [(1, 1)])]),
            user=admin_user,
        )

        result = apply_import(
            project=project,
            schema=_schema(
                parts=[_part(1), _part(2)],
                assemblies=[_asm("A", [(1, 1)]), _asm("B", [(2, 3)])],
            ),
            user=admin_user,
        )

        assert result.created_parts == 1
        assert result.created_assemblies == 1
        assert result.created_components == 1
        assert Part.objects.filter(project=project).count() == 2

    def test_new_component_edge_is_added_to_an_existing_assembly(self, project, admin_user):
        apply_import(
            project=project,
            schema=_schema(parts=[_part(1)], assemblies=[_asm("A", [(1, 1)])]),
            user=admin_user,
        )
        result = apply_import(
            project=project,
            schema=_schema(parts=[_part(1), _part(2)], assemblies=[_asm("A", [(1, 1), (2, 5)])]),
            user=admin_user,
        )
        assert result.created_components == 1
        edge = AssemblyComponent.objects.get(component_part__no=2)
        assert edge.quantity == 5


class TestConflictsAreReportedNotApplied:
    def test_changed_attribute_on_existing_part_is_left_alone(self, project, admin_user):
        apply_import(
            project=project,
            schema=_schema(parts=[_part(1, length_mm=100)], assemblies=[]),
            user=admin_user,
        )

        result = apply_import(
            project=project,
            schema=_schema(parts=[_part(1, length_mm=250)], assemblies=[]),
            user=admin_user,
        )

        assert Part.objects.get(project=project, no=1).length_mm == 100
        assert any(c.ref == "Деталь 1" and c.field == "length_mm" for c in result.conflicts)

    def test_changed_component_quantity_is_a_conflict(self, project, admin_user):
        apply_import(
            project=project,
            schema=_schema(parts=[_part(1)], assemblies=[_asm("A", [(1, 2)])]),
            user=admin_user,
        )
        result = apply_import(
            project=project,
            schema=_schema(parts=[_part(1)], assemblies=[_asm("A", [(1, 9)])]),
            user=admin_user,
        )
        assert AssemblyComponent.objects.get(component_part__no=1).quantity == 2
        assert any(c.field == "quantity" for c in result.conflicts)


class TestAtomicity:
    def test_a_failure_midway_leaves_no_partial_project(self, project, admin_user, monkeypatch):
        schema = _schema(parts=[_part(1), _part(2)], assemblies=[_asm("A", [(1, 1)])])

        from apps.bom.services import import_apply

        def boom(*args, **kwargs):
            raise RuntimeError("write failed")

        monkeypatch.setattr(import_apply, "create_assembly", boom)

        with pytest.raises(RuntimeError):
            apply_import(project=project, schema=schema, user=admin_user)

        assert Part.objects.filter(project=project).count() == 0
        assert Assembly.objects.filter(project=project).count() == 0


class TestPlanIsADryRun:
    def test_plan_reports_counts_without_writing(self, project, admin_user):
        schema = _schema(parts=[_part(1), _part(2)], assemblies=[_asm("A", [(1, 1)])])

        plan = plan_import(project=project, schema=schema)

        assert plan.new_parts == 2
        assert plan.new_assemblies == 1
        assert plan.new_components == 1
        assert plan.existing_parts == 0
        assert Part.objects.filter(project=project).count() == 0

    def test_plan_separates_new_from_existing(self, project, admin_user):
        apply_import(
            project=project, schema=_schema(parts=[_part(1)], assemblies=[]), user=admin_user
        )
        plan = plan_import(
            project=project, schema=_schema(parts=[_part(1), _part(2)], assemblies=[])
        )
        assert (plan.new_parts, plan.existing_parts) == (1, 1)


class TestResultRecordsWhatWasWritten:
    def test_result_lists_created_entities_for_the_report(self, project, admin_user):
        schema = _schema(parts=[_part(3)], assemblies=[_asm("Б/1", [(3, 2)])])
        result = apply_import(project=project, schema=schema, user=admin_user)

        assert [p.no for p in result.parts] == [3]
        assert [a.code for a in result.assemblies] == ["Б/1"]
        assert result.total_weight_kg == Decimal("1.000")


class TestChunkedImport:
    """A package too large for one upload arrives as several partial payloads."""

    def test_assembly_chunk_may_reference_parts_from_an_earlier_chunk(self, project, admin_user):
        # chunk 1: the detail sheets only
        first = _schema(parts=[_part(1, qty_total=2), _part(2, qty_total=1)], assemblies=[])
        apply_import(project=project, schema=first, user=admin_user)

        # chunk 2: the assembly sheets, whose components live in chunk 1
        raw_second = {
            "schema_version": "1.0",
            "project": {"code": "APL", "name": "Apply"},
            "materials": [],
            "parts": [],
            "assemblies": [_asm("A", [(1, 2), (2, 1)])],
        }
        second = ProjectImportSchema.model_validate(
            raw_second,
            context={
                "existing_part_nos": {1, 2},
                "existing_assembly_codes": set(),
                "existing_material_codes": {"M-A"},
            },
        )
        result = apply_import(project=project, schema=second, user=admin_user)

        assert result.created_assemblies == 1
        assert result.created_components == 2

    def test_a_chunk_without_context_still_has_to_stand_alone(self):
        raw = {
            "schema_version": "1.0",
            "project": {"code": "APL", "name": "Apply"},
            "materials": [],
            "parts": [],
            "assemblies": [_asm("A", [(1, 1)])],
        }
        with pytest.raises(Exception, match="unknown part_no"):
            ProjectImportSchema.model_validate(raw)

    def test_project_level_check_passes_once_every_chunk_is_in(self, project, admin_user):
        from apps.bom.services.import_validation import cross_check_project

        apply_import(
            project=project,
            schema=_schema(parts=[_part(1, qty_total=2)], assemblies=[]),
            user=admin_user,
        )
        # Halfway through, the part looks orphaned — nothing consumes it yet.
        halfway = cross_check_project(project)
        assert any(i.kind == "part_unused" for i in halfway.warnings)

        second = ProjectImportSchema.model_validate(
            {
                "schema_version": "1.0",
                "project": {"code": "APL", "name": "Apply"},
                "materials": [],
                "parts": [],
                "assemblies": [_asm("A", [(1, 2)], unit_weight_kg="2.000")],
            },
            context={"existing_part_nos": {1}, "existing_material_codes": {"M-A"}},
        )
        apply_import(project=project, schema=second, user=admin_user)

        final = cross_check_project(project)
        assert final.errors == []
        assert final.parts_checked == 1
        assert final.assemblies_checked == 1

    def test_project_level_check_still_catches_a_real_contradiction(self, project, admin_user):
        from apps.bom.services.import_validation import cross_check_project

        apply_import(
            project=project,
            schema=_schema(
                parts=[_part(1, qty_total=6)],
                assemblies=[_asm("A", [(1, 4)], quantity_planned=6, unit_weight_kg="4.000")],
            ),
            user=admin_user,
        )
        report = cross_check_project(project)
        issue = next(i for i in report.errors if i.kind == "qty_mismatch")
        assert (issue.expected, issue.actual) == ("6", "24")
