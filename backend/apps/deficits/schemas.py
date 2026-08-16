from __future__ import annotations

from decimal import Decimal

from ninja import Schema


class PartInfo(Schema):
    id: int
    code: str
    name: str
    material_code: str
    required: int
    made: int
    deficit: int


class AssemblyComponentNeed(Schema):
    """One direct BOM component of an assembly with its current stock standing."""

    kind: str  # "part" | "assembly" — what the component is
    code: str
    name: str
    needed_per_unit: int  # qty of this component per one unit of the assembly
    available: int  # how many of this component sit on stock (AVAILABLE) now


class AssemblyInfo(Schema):
    """Flat per-assembly row for the «По вузлах» lens (mirror of PartInfo).

    Operational, current-stock view (not the cumulative tree):
    - on_stock = AVAILABLE assemblies physically on the shelf now.
    - buildable = how many MORE can be assembled right now from on-stock direct
      components (one BOM level — parts OR ready sub-assemblies), matching the
      real GoodsReceipt cascade.
    - components = all direct BOM components with their on-stock standing, so the
      UI can drill down and show exactly what blocks assembly (a component is
      short when available < needed_per_unit).
    """

    id: int
    code: str
    name: str
    child_count: int  # number of direct BOM components
    required: int  # planned demand (cascaded), same basis as the tree
    on_stock: int  # AVAILABLE assemblies now
    made: int  # cumulative produced (AVAILABLE + CONSUMED)
    still_needed: int  # max(0, required - on_stock)
    buildable: int  # one-level buildable from on-stock direct components
    components: list[AssemblyComponentNeed] = []  # direct components + stock standing


class ProjectInfo(Schema):
    id: int
    code: str
    name: str


class Summary(Schema):
    distinct_parts_required: int
    parts_with_deficit: int
    total_part_required_units: int
    total_part_deficit_units: int
    total_part_deficit_weight_kg: Decimal
    total_part_made_units: int
    distinct_assemblies_required: int
    total_assemblies_required_units: int
    total_assemblies_made_units: int
    total_assemblies_on_stock_units: int  # AVAILABLE assemblies (on shelf now)
    total_assemblies_buildable_units: int  # buildable from on-stock parts (approx)
    assemblies_with_deficit: int  # count of assembly kinds with deficit > 0
    top_level_assemblies_deficit: int  # units of top-level assembly deficit


class PartLeaf(Schema):
    kind: str  # "part"
    id: int
    code: str
    name: str
    material_code: str
    quantity_per_parent: int
    required_from_path: int
    project_made: int
    project_total_required: int
    project_deficit: int


class AssemblyNode(Schema):
    kind: str  # "assembly"
    id: int
    code: str
    name: str
    quantity_per_parent: int | None = None  # None for root top-level assemblies
    required: int
    made: int
    deficit: int
    children: list[AssemblyNode | PartLeaf] = []


class DeficitsResponse(Schema):
    project: ProjectInfo
    summary: Summary
    tree: list[AssemblyNode]
    parts_index: list[PartInfo]
    assemblies_index: list[AssemblyInfo]


# Forward-ref resolution for recursive AssemblyNode.children
AssemblyNode.model_rebuild()
