from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import TYPE_CHECKING

from django.db.models import Count

from apps.bom.models import AssemblyComponent
from apps.inventory.models import StockItem

if TYPE_CHECKING:
    from apps.bom.models import Project


def calculate_deficit(project: Project) -> dict:
    """Pure computation of project-wide deficit + per-assembly BOM tree.

    Brutto model (ADR Tasks 3.2/3.3):
    - `required` = full BOM explosion, independent of stock on hand.
    - `made` = AVAILABLE + CONSUMED (cumulative production counter).
    - `deficit = max(0, required − made)`.
    - No netting: assembly stock does NOT reduce demand cascaded to children.

    Returns a dict matching the DeficitsResponse schema.
    """
    # ---- Preload BOM ----
    assemblies = list(
        project.assemblies.prefetch_related(
            "components__component_part__material",
            "components__component_assembly",
        ).order_by("code")
    )
    assembly_by_id = {a.id: a for a in assemblies}

    # ---- Pass 1: Brutto BOM explosion ----

    # 1a. Stock aggregates (bulk queries — no N+1).
    part_made = _aggregate_made_part(project)
    assembly_made = _aggregate_made_assembly(project)
    # AVAILABLE-only (on-stock) counts — an assembly «is assembled» if it sits
    # on the shelf; buildability is computed from on-stock parts.
    part_available = _aggregate_available_part(project)
    assembly_available = _aggregate_available_assembly(project)

    # 1b. Identify child assemblies (not top-level).
    child_ids = set(
        AssemblyComponent.objects.filter(
            project=project, component_assembly_id__isnull=False
        ).values_list("component_assembly_id", flat=True)
    )

    # 1c. Seed top-level required from quantity_planned.
    assembly_required: dict[int, int] = defaultdict(int)
    for a in assemblies:
        if a.id not in child_ids:
            assembly_required[a.id] += a.quantity_planned

    # 1d. Toposort Assembly dependency graph (parents before children).
    topo_order = _toposort_assemblies(project)

    # 1e. Propagate brutto demand down the tree.
    part_required: dict[int, int] = defaultdict(int)

    for assembly_id in topo_order:
        required = assembly_required.get(assembly_id, 0)
        if required == 0:
            continue
        assembly = assembly_by_id[assembly_id]
        for component in assembly.components.all():
            contribution = required * component.quantity
            if component.component_part_id is not None:
                part_required[component.component_part_id] += contribution
            elif component.component_assembly_id is not None:
                assembly_required[component.component_assembly_id] += contribution

    # ---- Part-level deficit ----
    parts_index_rows: list[dict] = []
    part_info_by_id: dict[int, dict] = {}
    all_part_ids = set(part_required.keys())
    from apps.bom.models import Part

    parts_map = {
        p.id: p for p in Part.objects.filter(id__in=all_part_ids).select_related("material")
    }
    for pid in sorted(all_part_ids, key=lambda pid: parts_map[pid].code):
        p = parts_map[pid]
        required = part_required[pid]
        made = part_made.get(pid, 0)
        deficit = max(0, required - made)
        row = {
            "id": pid,
            "code": p.code,
            "name": p.name,
            "material_code": p.material.code if p.material_id else "",
            "required": required,
            "made": made,
            "deficit": deficit,
            "unit_weight_kg": p.unit_weight_kg or Decimal("0"),
        }
        parts_index_rows.append(row)
        part_info_by_id[pid] = row

    # ---- Pass 2: Render tree (recursive walk) ----
    tree = _render_tree(
        assemblies,
        assembly_by_id,
        assembly_required,
        assembly_made,
        part_info_by_id,
    )

    # ---- Summary ----
    distinct_assemblies_required = sum(1 for req in assembly_required.values() if req > 0)
    total_assemblies_required_units = sum(assembly_required.values())
    assemblies_with_deficit = sum(
        1 for aid, req in assembly_required.items() if max(0, req - assembly_made.get(aid, 0)) > 0
    )
    top_level_assemblies_deficit = sum(
        max(0, a.quantity_planned - assembly_made.get(a.id, 0))
        for a in assemblies
        if a.id not in child_ids
    )

    # On-stock vs buildable assemblies — ONE BOM level, matching the real
    # GoodsReceipt assembly cascade (Variant C): an assembly is assembled from
    # its DIRECT components (parts OR ready sub-assemblies) on stock, never
    # re-exploded down to leaf parts. `buildable` = how many MORE units each
    # assembly's on-stock direct components could yield.
    #   on_stock = assemblies physically present (status AVAILABLE).
    # Per-assembly buildable feeds the flat «По вузлах» lens (assemblies_index).
    # The project-wide sum is over top-level assemblies only; a component shared
    # by several assemblies is counted for each, so the SUM may overcount when
    # stock is contended (documented; not summed into any deficit).
    total_assemblies_on_stock_units = sum(assembly_available.values())

    assemblies_index_rows: list[dict] = []
    total_assemblies_buildable_units = 0
    for a in sorted(assemblies, key=lambda x: x.code):
        a_required = assembly_required.get(a.id, 0)
        on_stock = assembly_available.get(a.id, 0)
        made = assembly_made.get(a.id, 0)
        buildable, components = _assembly_buildable(a, part_available, assembly_available)
        assemblies_index_rows.append(
            {
                "id": a.id,
                "code": a.code,
                "name": a.name,
                "child_count": len(components),
                "required": a_required,
                "on_stock": on_stock,
                "made": made,
                "still_needed": max(0, a_required - on_stock),
                "buildable": buildable,
                "components": components,
            }
        )
        if a.id not in child_ids:
            total_assemblies_buildable_units += buildable

    summary = {
        "distinct_parts_required": len(parts_index_rows),
        "parts_with_deficit": sum(1 for r in parts_index_rows if r["deficit"] > 0),
        "total_part_required_units": sum(r["required"] for r in parts_index_rows),
        "total_part_deficit_units": sum(r["deficit"] for r in parts_index_rows),
        "total_part_deficit_weight_kg": sum(
            (r["deficit"] * r["unit_weight_kg"] for r in parts_index_rows),
            Decimal("0"),
        ),
        "total_part_made_units": sum(part_made.values()),
        "distinct_assemblies_required": distinct_assemblies_required,
        "total_assemblies_required_units": total_assemblies_required_units,
        "total_assemblies_made_units": sum(assembly_made.values()),
        "total_assemblies_on_stock_units": total_assemblies_on_stock_units,
        "total_assemblies_buildable_units": total_assemblies_buildable_units,
        "assemblies_with_deficit": assemblies_with_deficit,
        "top_level_assemblies_deficit": top_level_assemblies_deficit,
    }

    return {
        "project": {
            "id": project.id,
            "code": project.code,
            "name": project.name,
        },
        "summary": summary,
        "tree": tree,
        "parts_index": parts_index_rows,
        "assemblies_index": assemblies_index_rows,
    }


# ---- Aggregation helpers ----


def _aggregate_made_part(project) -> dict[int, int]:
    """Per-piece: COUNT(*) for both AVAILABLE and CONSUMED — cumulative «made» counter.

    «Made» = parts that were ever produced for this project. Consumed-into-assembly
    pieces still count: the cutting workshop did make them; they just no longer
    sit on the shelf.
    """
    rows = (
        StockItem.objects.filter(
            project=project,
            item_kind=StockItem.ItemKind.PART,
            is_deleted=False,
            status__in=[StockItem.Status.AVAILABLE, StockItem.Status.CONSUMED],
        )
        .values("part_id")
        .annotate(total=Count("id"))
    )
    return {r["part_id"]: r["total"] or 0 for r in rows}


def _aggregate_made_assembly(project) -> dict[int, int]:
    """Per-piece: COUNT(*) for both AVAILABLE and CONSUMED assemblies.

    «Made» = assemblies that were ever assembled for this project.
    """
    rows = (
        StockItem.objects.filter(
            project=project,
            item_kind=StockItem.ItemKind.ASSEMBLY,
            is_deleted=False,
            status__in=[StockItem.Status.AVAILABLE, StockItem.Status.CONSUMED],
        )
        .values("assembly_id")
        .annotate(total=Count("id"))
    )
    return {r["assembly_id"]: r["total"] or 0 for r in rows}


def _aggregate_available_part(project) -> dict[int, int]:
    """Per-piece COUNT(*) of AVAILABLE-only parts — on-stock, not yet consumed.

    Used for assembly buildability: only parts still on the shelf can be
    assembled into something new.
    """
    rows = (
        StockItem.objects.filter(
            project=project,
            item_kind=StockItem.ItemKind.PART,
            is_deleted=False,
            status=StockItem.Status.AVAILABLE,
        )
        .values("part_id")
        .annotate(total=Count("id"))
    )
    return {r["part_id"]: r["total"] or 0 for r in rows}


def _aggregate_available_assembly(project) -> dict[int, int]:
    """Per-piece COUNT(*) of AVAILABLE-only assemblies — physically on stock.

    «On stock» = an assembly is considered assembled iff a piece of it sits in
    inventory (consumed pieces no longer count, unlike the cumulative «made»).
    """
    rows = (
        StockItem.objects.filter(
            project=project,
            item_kind=StockItem.ItemKind.ASSEMBLY,
            is_deleted=False,
            status=StockItem.Status.AVAILABLE,
        )
        .values("assembly_id")
        .annotate(total=Count("id"))
    )
    return {r["assembly_id"]: r["total"] or 0 for r in rows}


def _assembly_buildable(
    assembly,
    part_available: dict[int, int],
    assembly_available: dict[int, int],
) -> tuple[int, list[dict]]:
    """How many MORE units of `assembly` can be built right now — ONE BOM level.

    Mirrors the real GoodsReceipt cascade (Variant C): an assembly is assembled
    from its DIRECT components (parts OR ready sub-assemblies) on stock; it is
    NOT re-exploded down to leaf parts, so existing sub-assembly stock counts.

    `buildable = min over direct components of floor(available / qty_per_unit)`.
    Returns `(buildable, components)` where `components` is the full list of
    direct components with their on-stock standing (for the UI drill-down — a
    component is short when `available < needed_per_unit`); `(0, [])` when the
    assembly has no BOM. `components` are prefetched by the caller, so no N+1.
    """
    rows = list(assembly.components.all())
    if not rows:
        return 0, []
    buildable: int | None = None
    components: list[dict] = []
    for comp in rows:
        qty = comp.quantity
        if comp.component_part_id is not None:
            avail = part_available.get(comp.component_part_id, 0)
            child = comp.component_part
            kind = "part"
        elif comp.component_assembly_id is not None:
            avail = assembly_available.get(comp.component_assembly_id, 0)
            child = comp.component_assembly
            kind = "assembly"
        else:
            continue
        components.append(
            {
                "kind": kind,
                "code": child.code,
                "name": child.name,
                "needed_per_unit": qty,
                "available": avail,
            }
        )
        ratio = avail // qty if qty else 0
        if buildable is None or ratio < buildable:
            buildable = ratio
    return (buildable or 0), components


def _toposort_assemblies(project) -> list[int]:
    """Return list of Assembly ids in topological order: parents before children."""
    nodes = set(project.assemblies.values_list("id", flat=True))
    edges: dict[int, set[int]] = defaultdict(set)
    in_degree: dict[int, int] = defaultdict(int)
    for aid in nodes:
        in_degree[aid] = 0
    for ac in AssemblyComponent.objects.filter(
        project=project, component_assembly_id__isnull=False
    ).values("parent_assembly_id", "component_assembly_id"):
        parent = ac["parent_assembly_id"]
        child = ac["component_assembly_id"]
        if child not in edges[parent]:
            edges[parent].add(child)
            in_degree[child] += 1

    # Kahn's algorithm
    ready = [n for n in nodes if in_degree[n] == 0]
    ready.sort()
    order: list[int] = []
    while ready:
        n = ready.pop(0)
        order.append(n)
        for child in sorted(edges[n]):
            in_degree[child] -= 1
            if in_degree[child] == 0:
                ready.append(child)
        ready.sort()
    return order


# ---- Tree render ----


def _render_tree(
    assemblies: list,
    assembly_by_id: dict,
    assembly_required: dict[int, int],
    assembly_made: dict[int, int],
    part_info_by_id: dict[int, dict],
) -> list[dict]:
    """Render BOM tree for UI. Top-level nodes are project assemblies sorted by code."""
    top_nodes = []
    for a in sorted(assemblies, key=lambda x: x.code):
        root_required = a.quantity_planned
        node = _build_assembly_node(
            a,
            a.id,
            root_required,
            None,
            assembly_by_id,
            assembly_required,
            assembly_made,
            part_info_by_id,
        )
        top_nodes.append(node)
    return top_nodes


def _build_assembly_node(
    assembly,
    assembly_id: int,
    required: int,
    quantity_per_parent: int | None,
    assembly_by_id: dict,
    assembly_required: dict[int, int],
    assembly_made: dict[int, int],
    part_info_by_id: dict[int, dict],
) -> dict:
    made = assembly_made.get(assembly_id, 0)
    deficit = max(0, required - made)
    node: dict = {
        "kind": "assembly",
        "id": assembly_id,
        "code": assembly.code,
        "name": assembly.name,
        "required": required,
        "made": made,
        "deficit": deficit,
        "children": [],
    }
    if quantity_per_parent is not None:
        node["quantity_per_parent"] = quantity_per_parent
    # Brutto model: always render children (full tree, no early exit on deficit==0)
    components = assembly.components.all()
    sorted_components = sorted(components, key=lambda c: c.id)
    for comp in sorted_components:
        if comp.component_part_id is not None:
            part_info = part_info_by_id.get(comp.component_part_id)
            if part_info is None:
                continue
            leaf = {
                "kind": "part",
                "id": part_info["id"],
                "code": part_info["code"],
                "name": part_info["name"],
                "material_code": part_info["material_code"],
                "quantity_per_parent": comp.quantity,
                "required_from_path": required * comp.quantity,
                "project_made": part_info["made"],
                "project_total_required": part_info["required"],
                "project_deficit": part_info["deficit"],
            }
            node["children"].append(leaf)
        elif comp.component_assembly_id is not None:
            child_assembly = assembly_by_id.get(comp.component_assembly_id)
            if child_assembly is None:
                continue
            child_required = required * comp.quantity
            child_node = _build_assembly_node(
                child_assembly,
                comp.component_assembly_id,
                child_required,
                comp.quantity,
                assembly_by_id,
                assembly_required,
                assembly_made,
                part_info_by_id,
            )
            node["children"].append(child_node)
    return node
