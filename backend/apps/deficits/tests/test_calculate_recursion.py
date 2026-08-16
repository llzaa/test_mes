import pytest

from apps.bom.models import Assembly, AssemblyComponent, Part
from apps.catalog.models import Material
from apps.deficits.services.calculate import calculate_deficit


@pytest.mark.django_db
def test_bom_depth_2(basic_project, admin_user):
    """Add a sub-Assembly B containing P. Basic already has A->P direct. Now A contains B(1) + B->P(3).
    A(1) -> A demand 1 -> expands to B demand 1 x 1 = 1 -> B demand 1 x P 3 = 3."""
    # Re-wire: remove existing A->P, add B with P, then A->B.
    from apps.bom.models import Assembly, AssemblyComponent, Part

    AssemblyComponent.objects.filter(project=basic_project).delete()
    a = Assembly.objects.get(project=basic_project, code="A-1")
    b = Assembly.objects.create(project=basic_project, code="B-SUB", name="Sub", quantity_planned=1)
    p = Part.objects.get(project=basic_project, code="P-1")
    AssemblyComponent.objects.create(
        project=basic_project, parent_assembly=b, component_part=p, quantity=3
    )
    AssemblyComponent.objects.create(
        project=basic_project, parent_assembly=a, component_assembly=b, quantity=1
    )
    result = calculate_deficit(basic_project)
    assert result["parts_index"][0]["required"] == 3


@pytest.mark.django_db
def test_bom_depth_3(deep_project):
    """3-level: A(qty_planned=2)->B(2)->C(3)->P(4). Expected P required = 2x2x3x4 = 48."""
    result = calculate_deficit(deep_project)
    parts = result["parts_index"]
    assert len(parts) == 1
    assert parts[0]["code"] == "P-L"
    assert parts[0]["required"] == 48
    assert parts[0]["deficit"] == 48


@pytest.mark.django_db
def test_shared_part_across_assemblies(shared_part_project):
    """Part P used by A (5) and B (7), requested=1, qty_planned=1 -> total required = 12."""
    result = calculate_deficit(shared_part_project)
    parts = result["parts_index"]
    assert len(parts) == 1
    assert parts[0]["required"] == 12
    # Tree has 2 top-level assemblies, each with 1 part leaf
    assert len(result["tree"]) == 2
    leaves_a = result["tree"][0]["children"]
    leaves_b = result["tree"][1]["children"]
    assert len(leaves_a) == 1 and leaves_a[0]["required_from_path"] == 5
    assert len(leaves_b) == 1 and leaves_b[0]["required_from_path"] == 7
    # Both leaves see the same project-wide totals
    assert leaves_a[0]["project_total_required"] == 12
    assert leaves_b[0]["project_total_required"] == 12
    assert leaves_a[0]["project_deficit"] == 12
    assert leaves_b[0]["project_deficit"] == 12
    # Brutto field: project_made (not project_on_hand)
    assert leaves_a[0]["project_made"] == 0
    assert leaves_b[0]["project_made"] == 0


@pytest.mark.django_db
def test_sub_assembly_stock_does_not_stop_brutto_explosion(
    deep_project, admin_user, stock_assembly
):
    """Brutto model: stocking Assembly B does NOT stop BOM explosion.

    A(2) -> B(2) -> C(3) -> P(4): full brutto = 2x2x3x4 = 48 P required.
    Even if all 4 B assemblies are on hand, the part explosion is unchanged.
    """
    b = Assembly.objects.get(project=deep_project, code="B-MID")
    # A.quantity_planned=2, B needed per A = 2 -> total B demand = 4. Stock 4 of B.
    stock_assembly(deep_project, b, 4, admin_user)
    result = calculate_deficit(deep_project)
    # Brutto: P required = 48 regardless of B stock
    assert len(result["parts_index"]) == 1
    assert result["parts_index"][0]["required"] == 48
    assert result["parts_index"][0]["deficit"] == 48  # no parts made
    # B assembly node: made=4, deficit=0
    b_nodes = [n for n in result["tree"][0]["children"] if n.get("kind") == "assembly"]
    assert len(b_nodes) >= 1
    b_node = b_nodes[0]
    assert b_node["made"] == 4
    assert b_node["deficit"] == 0


@pytest.mark.django_db
def test_sub_assembly_partial_stock_does_not_reduce_brutto_required(
    deep_project, admin_user, stock_assembly
):
    """Brutto model: partial B stock does NOT reduce part required.

    A(2) -> B(2) -> C(3) -> P(4): full brutto = 48 P.
    Stocking 2 of 4 B reduces only the B assembly deficit, not P required.
    """
    b = Assembly.objects.get(project=deep_project, code="B-MID")
    stock_assembly(deep_project, b, 2, admin_user)
    result = calculate_deficit(deep_project)
    # Brutto: P required is still full 48
    assert result["parts_index"][0]["required"] == 48


@pytest.mark.django_db
def test_cross_assembly_shared_sub_assembly(db, admin_user, stock_assembly):
    """Brutto model: Two top-level assemblies A1, A2 both contain sub-assembly X.
    A1(1) demands 3 X, A2(1) demands 2 X -> project-wide X demand = 5.
    X has 4 P -> brutto: 5 x 4 = 20 P required (stock of X does NOT reduce cascade).
    """
    from apps.bom.models import Project

    project = Project.objects.create(code="CROSS", name="Cross")
    mat = Material.objects.create(code="M", name="M")
    p = Part.objects.create(project=project, material=mat, code="P", name="Part")
    a1 = Assembly.objects.create(project=project, code="A1", name="A1", quantity_planned=1)
    a2 = Assembly.objects.create(project=project, code="A2", name="A2", quantity_planned=1)
    x = Assembly.objects.create(project=project, code="X", name="Shared", quantity_planned=1)
    AssemblyComponent.objects.create(
        project=project, parent_assembly=a1, component_assembly=x, quantity=3
    )
    AssemblyComponent.objects.create(
        project=project, parent_assembly=a2, component_assembly=x, quantity=2
    )
    AssemblyComponent.objects.create(
        project=project, parent_assembly=x, component_part=p, quantity=4
    )
    stock_assembly(project, x, 2, admin_user)  # X made=2, X deficit=3; P still 20 required
    result = calculate_deficit(project)
    # Brutto: X demand = 1x3 + 1x2 = 5; P required = 5 x 4 = 20
    assert result["parts_index"][0]["required"] == 20


@pytest.mark.django_db
def test_deterministic_tree_order(shared_part_project):
    """Tree top-level assemblies are sorted by code ASC."""
    result = calculate_deficit(shared_part_project)
    codes = [n["code"] for n in result["tree"]]
    assert codes == sorted(codes)


@pytest.mark.django_db
def test_deterministic_parts_index_order(shared_part_project):
    """parts_index sorted by Part.code ASC."""
    result = calculate_deficit(shared_part_project)
    codes = [r["code"] for r in result["parts_index"]]
    assert codes == sorted(codes)


@pytest.mark.django_db
def test_deterministic_children_order(basic_project):
    """Children within an assembly are ordered by AssemblyComponent.id ASC (creation order)."""
    a = Assembly.objects.get(project=basic_project, code="A-1")
    p_existing = Part.objects.get(project=basic_project, code="P-1")
    mat = p_existing.material
    # Add another part component
    p2 = Part.objects.create(project=basic_project, material=mat, code="P-2", name="Second")
    AssemblyComponent.objects.create(
        project=basic_project,
        parent_assembly=a,
        component_part=p2,
        quantity=1,
    )
    result = calculate_deficit(basic_project)
    # Order in children should follow AssemblyComponent.id ASC; first component created was P-1.
    child_codes = [c["code"] for c in result["tree"][0]["children"]]
    assert child_codes[0] == "P-1"
    assert child_codes[1] == "P-2"


@pytest.mark.django_db
def test_brutto_accumulates_demand_once_across_parents(db, admin_user, stock_assembly):
    """Brutto model: two top-level assemblies both contain X(1 each).
    X demand accumulates correctly to 2 (not doubled per parent).
    X has 10 P -> P required = 2 x 10 = 20.
    Stock of X does NOT reduce the P explosion.
    """
    from apps.bom.models import Project

    project = Project.objects.create(code="NODOUBLE", name="NoDouble")
    mat = Material.objects.create(code="M", name="M")
    p = Part.objects.create(project=project, material=mat, code="P", name="Part")
    a1 = Assembly.objects.create(project=project, code="A1", name="A1", quantity_planned=1)
    a2 = Assembly.objects.create(project=project, code="A2", name="A2", quantity_planned=1)
    x = Assembly.objects.create(project=project, code="X", name="X", quantity_planned=1)
    AssemblyComponent.objects.create(
        project=project, parent_assembly=a1, component_assembly=x, quantity=1
    )
    AssemblyComponent.objects.create(
        project=project, parent_assembly=a2, component_assembly=x, quantity=1
    )
    AssemblyComponent.objects.create(
        project=project, parent_assembly=x, component_part=p, quantity=10
    )
    stock_assembly(project, x, 1, admin_user)  # X made=1, X demand=2, P still brutto=20
    result = calculate_deficit(project)
    # Brutto: X demand = 1+1 = 2; P required = 2 x 10 = 20
    assert result["parts_index"][0]["required"] == 20
