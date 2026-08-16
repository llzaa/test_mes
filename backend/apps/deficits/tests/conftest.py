import pytest

from apps.bom.models import Assembly, AssemblyComponent, Part, Project
from apps.catalog.models import Material
from apps.core.models import User
from apps.inventory.models import (
    StockItem,
    StockReceipt,
    StockReceiptLine,
)


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser(
        tab_no="admin",
        email="admin@deficits.local",
        password="pw",
    )


@pytest.fixture
def non_admin_user(db):
    u = User.objects.create_user(tab_no="fm", email="fm@deficits.local", password="pw")
    return u


@pytest.fixture
def empty_project(db):
    return Project.objects.create(code="EMPTY", name="Empty project")


@pytest.fixture
def basic_project(db):
    """Project with 1 assembly A having 1 part P. Demand=1 set x 1 A x 3 P."""
    p = Project.objects.create(code="BASIC", name="Basic")
    mat = Material.objects.create(code="M-1", name="M-1")
    part = Part.objects.create(project=p, material=mat, code="P-1", name="Деталь")
    asm = Assembly.objects.create(project=p, code="A-1", name="Вузол", quantity_planned=1)
    AssemblyComponent.objects.create(
        project=p,
        parent_assembly=asm,
        component_part=part,
        quantity=3,
    )
    return p


@pytest.fixture
def deep_project(db):
    """Project with BOM depth 3: A -> B -> C -> P.
    A.qty_planned=2 → demand 2 A.
    A contains 2 B, B contains 3 C, C contains 4 P.
    Without stock: 2 x 2 x 3 x 4 = 48 P required.
    """
    p = Project.objects.create(code="DEEP", name="Deep")
    mat = Material.objects.create(code="M-D", name="M-D")
    part = Part.objects.create(project=p, material=mat, code="P-L", name="Leaf", length_mm=500)
    asm_a = Assembly.objects.create(project=p, code="A-TOP", name="Top", quantity_planned=2)
    asm_b = Assembly.objects.create(project=p, code="B-MID", name="Mid", quantity_planned=1)
    asm_c = Assembly.objects.create(project=p, code="C-INNER", name="Inner", quantity_planned=1)
    AssemblyComponent.objects.create(
        project=p,
        parent_assembly=asm_a,
        component_assembly=asm_b,
        quantity=2,
    )
    AssemblyComponent.objects.create(
        project=p,
        parent_assembly=asm_b,
        component_assembly=asm_c,
        quantity=3,
    )
    AssemblyComponent.objects.create(
        project=p,
        parent_assembly=asm_c,
        component_part=part,
        quantity=4,
    )
    return p


@pytest.fixture
def shared_part_project(db):
    """Project where Part P appears in 2 top-level assemblies A and B.
    A.qty_planned=1, B.qty_planned=1.
    A needs 5 P; B needs 7 P.
    Project-wide P required = 12.
    """
    p = Project.objects.create(code="SHARED", name="Shared")
    mat = Material.objects.create(code="M-S", name="M-S")
    part = Part.objects.create(project=p, material=mat, code="P-S", name="Shared")
    asm_a = Assembly.objects.create(project=p, code="A-S", name="A", quantity_planned=1)
    asm_b = Assembly.objects.create(project=p, code="B-S", name="B", quantity_planned=1)
    AssemblyComponent.objects.create(
        project=p,
        parent_assembly=asm_a,
        component_part=part,
        quantity=5,
    )
    AssemblyComponent.objects.create(
        project=p,
        parent_assembly=asm_b,
        component_part=part,
        quantity=7,
    )
    return p


@pytest.fixture
def posted_receipt_for(db):
    """Factory to create a posted receipt for a project with a user."""

    def _factory(project: Project, user: User) -> StockReceipt:
        return StockReceipt.objects.create(
            project=project,
            title="Stock seed",
            status="posted",
            created_by=user,
        )

    return _factory


@pytest.fixture
def stock_part(default_warehouse):
    """Helper: seed a PART StockItem with given quantity."""

    def _seed(project, part, quantity, admin_user, receipt=None):
        if receipt is None:
            receipt = StockReceipt.objects.create(
                project=project,
                status="posted",
                created_by=admin_user,
            )
        rline = StockReceiptLine.objects.create(
            receipt=receipt,
            part=part,
            quantity=quantity,
        )
        # Per-piece: створює `quantity` рядків з quantity=1 кожен.
        last = None
        for _ in range(quantity):
            last = StockItem.objects.create(
                project=project,
                item_kind=StockItem.ItemKind.PART,
                part=part,
                warehouse=default_warehouse,
                origin=StockItem.Origin.RECEIPT,
                receipt_line=rline,
            )
        return last

    return _seed


@pytest.fixture
def stock_assembly(default_warehouse):
    """Helper: seed an ASSEMBLY StockItem with given quantity (per-piece)."""

    def _seed(project, assembly, quantity, admin_user, receipt=None):
        if receipt is None:
            receipt = StockReceipt.objects.create(
                project=project,
                status="posted",
                created_by=admin_user,
            )
        rline = StockReceiptLine.objects.create(
            receipt=receipt,
            assembly=assembly,
            quantity=quantity,
        )
        last = None
        for _ in range(quantity):
            last = StockItem.objects.create(
                project=project,
                item_kind=StockItem.ItemKind.ASSEMBLY,
                assembly=assembly,
                warehouse=default_warehouse,
                origin=StockItem.Origin.RECEIPT,
                receipt_line=rline,
            )
        return last

    return _seed
