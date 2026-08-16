"""Brutto model: required=full BOM explosion, made=AVAILABLE+CONSUMED."""

from __future__ import annotations

import pytest

from apps.bom.models import Assembly, AssemblyComponent, Part, Project
from apps.catalog.models import Material
from apps.deficits.services.calculate import calculate_deficit
from apps.inventory.models import StockItem, StockReceipt, StockReceiptLine


@pytest.fixture
def project_with_bom(db, default_warehouse):
    """Project with 1 top-level Assembly A (qty_planned=2) containing 1× Part P.

    Returns (project, assembly_a, part_p).
    """
    p = Project.objects.create(code="GROSS", name="Gross project")
    mat = Material.objects.create(code="M-G", name="M-G")
    part_p = Part.objects.create(project=p, material=mat, code="P-G", name="Part Gross")
    assembly_a = Assembly.objects.create(
        project=p, code="A-G", name="Assembly Gross", quantity_planned=2
    )
    AssemblyComponent.objects.create(
        project=p,
        parent_assembly=assembly_a,
        component_part=part_p,
        quantity=1,
    )
    return p, assembly_a, part_p


@pytest.fixture
def make_stock_item(default_warehouse):
    """Factory: create a StockItem for a part or assembly, with given status."""

    def _make(
        project: Project,
        status: str = "AVAILABLE",
        item_kind: str = "PART",
        part: Part | None = None,
        assembly: Assembly | None = None,
    ) -> StockItem:
        from apps.core.models import User

        user, _ = User.objects.get_or_create(
            tab_no="gross-seed",
            defaults={"is_staff": True},
        )
        receipt = StockReceipt.objects.create(
            project=project,
            status="posted",
            created_by=user,
        )
        kind = StockItem.ItemKind.PART if item_kind == "PART" else StockItem.ItemKind.ASSEMBLY
        if kind == StockItem.ItemKind.PART:
            rl = StockReceiptLine.objects.create(receipt=receipt, part=part, quantity=1)
        else:
            rl = StockReceiptLine.objects.create(receipt=receipt, assembly=assembly, quantity=1)

        item = StockItem.objects.create(
            project=project,
            item_kind=kind,
            part=part if kind == StockItem.ItemKind.PART else None,
            assembly=assembly if kind == StockItem.ItemKind.ASSEMBLY else None,
            warehouse=default_warehouse,
            origin=StockItem.Origin.RECEIPT,
            receipt_line=rl,
            status=getattr(StockItem.Status, status),
        )
        return item

    return _make


@pytest.mark.django_db
def test_gross_required_is_full_bom_explosion(project_with_bom):
    """Brutto required for P = qty_planned × qty_in_BOM = 2 × 1 = 2, ignoring stock."""
    project, _assembly_a, part_p = project_with_bom
    result = calculate_deficit(project)
    part_rows = result["parts_index"]
    p_row = next((r for r in part_rows if r["code"] == part_p.code), None)
    assert p_row is not None
    assert p_row["required"] == 2
    assert p_row["made"] == 0
    assert p_row["deficit"] == 2


@pytest.mark.django_db
def test_gross_made_includes_consumed_parts(project_with_bom, make_stock_item):
    """A CONSUMED part (welded into an assembly) still counts as 'made'."""
    project, _assembly_a, part_p = project_with_bom
    make_stock_item(project=project, status="CONSUMED", item_kind="PART", part=part_p)
    result = calculate_deficit(project)
    p_row = next(r for r in result["parts_index"] if r["code"] == part_p.code)
    assert p_row["made"] == 1
    assert p_row["deficit"] == 1  # required=2, made=1


@pytest.mark.django_db
def test_gross_netting_does_not_reduce_required(project_with_bom, make_stock_item):
    """Brutto: assembly on hand does NOT reduce part required.

    In the old netto model, having an assembly on hand would stop BOM cascade.
    In brutto, required stays at full explosion regardless.
    """
    project, assembly_a, part_p = project_with_bom
    # Put one assembly on hand (reduces netto demand in old model, not in brutto)
    make_stock_item(
        project=project,
        status="AVAILABLE",
        item_kind="ASSEMBLY",
        assembly=assembly_a,
    )
    result = calculate_deficit(project)
    p_row = next((r for r in result["parts_index"] if r["code"] == part_p.code), None)
    # Brutto: part P is still required=2 even if assembly A is on hand
    assert p_row is not None, "Part P must appear even when assembly is satisfied"
    assert p_row["required"] == 2  # NOT reduced


@pytest.mark.django_db
def test_assembly_node_has_made_and_deficit(project_with_bom):
    """Assembly nodes expose 'made' and 'deficit', not 'on_hand'/'must_build'."""
    project, _assembly_a, _part_p = project_with_bom
    result = calculate_deficit(project)
    tree = result["tree"]
    assert len(tree) >= 1
    node = tree[0]
    assert "made" in node
    assert "deficit" in node
    assert "on_hand" not in node
    assert "must_build" not in node


@pytest.mark.django_db
def test_part_leaf_has_project_made_not_project_on_hand(project_with_bom):
    """Part leaf nodes use 'project_made', not 'project_on_hand'."""
    project, _assembly_a, _part_p = project_with_bom
    result = calculate_deficit(project)
    node = result["tree"][0]
    assert len(node["children"]) == 1
    leaf = node["children"][0]
    assert leaf["kind"] == "part"
    assert "project_made" in leaf
    assert "project_on_hand" not in leaf
    assert leaf["project_made"] == 0
    assert leaf["project_deficit"] == 2


@pytest.mark.django_db
def test_assembly_made_available_and_consumed_counts(project_with_bom, make_stock_item):
    """Assembly 'made' counts both AVAILABLE and CONSUMED assembly items."""
    project, assembly_a, _part_p = project_with_bom
    make_stock_item(project=project, status="AVAILABLE", item_kind="ASSEMBLY", assembly=assembly_a)
    make_stock_item(project=project, status="CONSUMED", item_kind="ASSEMBLY", assembly=assembly_a)
    result = calculate_deficit(project)
    node = result["tree"][0]
    assert node["made"] == 2
    assert node["required"] == 2
    assert node["deficit"] == 0


@pytest.mark.django_db
def test_summary_has_brutto_fields(project_with_bom):
    """Summary contains brutto-model fields; old netto fields are absent."""
    project, _assembly_a, _part_p = project_with_bom
    result = calculate_deficit(project)
    summary = result["summary"]
    # Brutto fields present
    assert "assemblies_with_deficit" in summary
    assert "top_level_assemblies_deficit" in summary
    # Old netto fields absent
    assert "assemblies_must_build_total" not in summary
    assert "top_level_assemblies_must_build" not in summary
    # Values for no-stock state
    assert summary["assemblies_with_deficit"] == 1
    assert summary["top_level_assemblies_deficit"] == 2
