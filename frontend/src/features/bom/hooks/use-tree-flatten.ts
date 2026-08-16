import type { StructureAssemblyOut } from '@/lib/api/generated/types.ts/structureAssemblyOut'
import type { StructureMaterialOut } from '@/lib/api/generated/types.ts/structureMaterialOut'
import type { StructurePartOut } from '@/lib/api/generated/types.ts/structurePartOut'
import type { StructureTreeOut } from '@/lib/api/generated/types.ts/structureTreeOut'
import { useMemo } from 'react'

export interface TreeRow {
  key: string
  kind: 'asm' | 'part' | 'cyclic' | 'material'
  depth: number
  entityId: number
  componentId: number | null
  parentAssemblyId: number | null
  code: string
  name: string
  materialLabel: string | null
  /** Quantity at this row level — per-parent qty for components, planned-qty
   *  for root assemblies, null for materials. */
  quantity: number | null
  /** Rolled-up quantity = `quantity_per_parent × parent_total` through the
   *  whole branch. For root assemblies equals `quantity_planned`. Null for
   *  materials (one Material can feed many Parts; an aggregated number would
   *  be misleading without a unit story). */
  quantityTotal: number | null
  /** Total weight at this row = `unit_weight_kg × quantityTotal`. Null for
   *  materials (no per-row weight makes sense in MVP). */
  weightKg: number | null
  isActive: boolean
  hasChildren: boolean
  isExpanded: boolean
  isOrphan: boolean
}

const ROOT_ASM = (id: number) => `asm:${id}`
const CHILD_KEY = (parentKey: string, componentId: number, kind: 'asm' | 'part') =>
  `${parentKey}>cmp:${componentId}>${kind}`
const MAT_CHILD = (partKey: string, materialId: number) => `${partKey}>mat:${materialId}`
const ORPHAN_KEY = (partId: number) => `orphan:part:${partId}`

/** Top-of-tree virtual group that collapses parts not referenced by any
 *  assembly. The page renders this only when `orphan_part_ids` is non-empty.
 *  Selecting it does nothing (it has no entityId); clicking its toggle
 *  expands/collapses the orphan list. */
export const ORPHAN_GROUP_KEY = 'orphan-group'

interface Lookups {
  assembliesById: Map<number, StructureAssemblyOut>
  partsById: Map<number, StructurePartOut>
  materialsById: Map<number, StructureMaterialOut>
}

/** Coerce a `Decimal | string | number | null` from the schema into a finite
 *  number, or null when missing/unparseable. */
function toNumber(value: unknown): number | null {
  if (value === null || value === undefined) return null
  const n = typeof value === 'number' ? value : Number(value)
  return Number.isFinite(n) ? n : null
}

/**
 * Flattens the normalized structure-tree response into a linear, depth-tagged
 * row list suitable for rendering as a virtual tree. Pure function — call from
 * a `useMemo` (see `useTreeFlatten`) for stable references across renders.
 *
 * Tree shape: 3 tiers — Assembly → Part → Material.
 *   depth 0 = top-level Assembly
 *   depth 1+ via component_kind=ASM = sub-Assembly (recursive)
 *   depth N+1 via component_kind=DET = Part
 *   depth (Part)+1 = Material (leaf, expanded only when Part-key is in `expanded`)
 *
 * Orphan parts (in `data.orphan_part_ids`) are rendered under a virtual
 * "Деталі без вузла" group at the bottom of the tree — collapsed by default.
 *
 * Why id-lookup rather than embedded subtrees: the API response keeps
 * each assembly/part/material once in flat lists; the recursive shape is
 * resolved client-side via `Map<id, T>` lookups. Eliminates sub-assembly
 * duplication when an ASM is referenced from multiple parents.
 *
 * Cycle protection: walks each top-level assembly with an immutable ancestor
 * `Set<number>` of assembly ids. If a child assembly id is already in the
 * ancestor set, the child is emitted as a `cyclic` row and recursion stops.
 *
 * Quantity rollup: `quantityTotal` is computed top-down — the root assembly
 * carries `quantity_planned`, each child multiplies its `quantity_per_parent`
 * by the parent's rollup. Cyclic rows do NOT propagate further (their subtree
 * isn't walked anyway).
 */
export function flattenStructureTree(
  data: StructureTreeOut,
  expanded: ReadonlySet<string>,
): TreeRow[] {
  const lookups: Lookups = {
    assembliesById: new Map(data.assemblies.map((a) => [a.id, a])),
    partsById: new Map(data.parts.map((p) => [p.id, p])),
    materialsById: new Map(data.materials.map((m) => [m.id, m])),
  }

  const out: TreeRow[] = []

  for (const asmId of data.top_level_assembly_ids) {
    const asm = lookups.assembliesById.get(asmId)
    if (!asm) continue
    pushAssembly(
      asm,
      0,
      ROOT_ASM(asmId),
      null,
      null,
      asm.quantity_planned,
      new Set([asmId]),
      expanded,
      out,
      lookups,
    )
  }

  pushOrphanGroup(data, lookups, expanded, out)

  return out
}

function pushAssembly(
  asm: StructureAssemblyOut,
  depth: number,
  key: string,
  componentId: number | null,
  parentAssemblyId: number | null,
  quantityTotal: number,
  ancestors: ReadonlySet<number>,
  expanded: ReadonlySet<string>,
  out: TreeRow[],
  lookups: Lookups,
): void {
  const isExpanded = expanded.has(key)
  const unitWeight = toNumber(asm.unit_weight_kg)
  out.push({
    key,
    kind: 'asm',
    depth,
    entityId: asm.id,
    componentId,
    parentAssemblyId,
    code: asm.code,
    name: asm.name,
    materialLabel: null,
    quantity: depth === 0 ? asm.quantity_planned : null,
    quantityTotal,
    weightKg: unitWeight !== null ? unitWeight * quantityTotal : null,
    isActive: asm.is_active,
    hasChildren: asm.components.length > 0,
    isExpanded,
    isOrphan: false,
  })
  if (!isExpanded) return
  for (const cmp of asm.components) {
    if (cmp.component_kind === 'DET') {
      const childKey = CHILD_KEY(key, cmp.id, 'part')
      const part = lookups.partsById.get(cmp.component_id)
      const childTotal = cmp.quantity * quantityTotal
      if (!part) {
        // Defensive placeholder for missing reference — never expected from a
        // freshly-fetched response, but keeps the row stream consistent.
        out.push({
          key: childKey,
          kind: 'part',
          depth: depth + 1,
          entityId: cmp.component_id,
          componentId: cmp.id,
          parentAssemblyId: asm.id,
          code: `#${cmp.component_id}`,
          name: '',
          materialLabel: null,
          quantity: cmp.quantity,
          quantityTotal: childTotal,
          weightKg: null,
          isActive: false,
          hasChildren: false,
          isExpanded: false,
          isOrphan: false,
        })
        continue
      }
      const material =
        part.material_id !== null && part.material_id !== undefined
          ? lookups.materialsById.get(part.material_id)
          : undefined
      const partExpanded = expanded.has(childKey)
      const partUnitWeight = toNumber(part.unit_weight_kg)
      out.push({
        key: childKey,
        kind: 'part',
        depth: depth + 1,
        entityId: part.id,
        componentId: cmp.id,
        parentAssemblyId: asm.id,
        code: part.code,
        name: part.name,
        materialLabel: null,
        quantity: cmp.quantity,
        quantityTotal: childTotal,
        weightKg: partUnitWeight !== null ? partUnitWeight * childTotal : null,
        isActive: part.is_active,
        hasChildren: material !== undefined,
        isExpanded: partExpanded,
        isOrphan: false,
      })
      if (partExpanded && material) {
        pushMaterial(material, depth + 2, childKey, out)
      }
    } else {
      const childKey = CHILD_KEY(key, cmp.id, 'asm')
      const sub = lookups.assembliesById.get(cmp.component_id)
      const childTotal = cmp.quantity * quantityTotal
      if (ancestors.has(cmp.component_id)) {
        out.push({
          key: childKey,
          kind: 'cyclic',
          depth: depth + 1,
          entityId: cmp.component_id,
          componentId: cmp.id,
          parentAssemblyId: asm.id,
          code: sub?.code ?? `#${cmp.component_id}`,
          name: sub?.name ?? '',
          materialLabel: null,
          quantity: cmp.quantity,
          quantityTotal: childTotal,
          weightKg: null,
          isActive: sub?.is_active ?? true,
          hasChildren: false,
          isExpanded: false,
          isOrphan: false,
        })
        continue
      }
      if (!sub) continue
      const nextAncestors = new Set(ancestors)
      nextAncestors.add(sub.id)
      pushAssembly(
        sub,
        depth + 1,
        childKey,
        cmp.id,
        asm.id,
        childTotal,
        nextAncestors,
        expanded,
        out,
        lookups,
      )
    }
  }
}

function pushMaterial(
  material: StructureMaterialOut,
  depth: number,
  parentPartKey: string,
  out: TreeRow[],
): void {
  out.push({
    key: MAT_CHILD(parentPartKey, material.id),
    kind: 'material',
    depth,
    entityId: material.id,
    componentId: null,
    parentAssemblyId: null,
    code: material.code,
    name: material.name,
    materialLabel: null,
    quantity: null,
    quantityTotal: null,
    weightKg: null,
    isActive: material.is_active,
    hasChildren: false,
    isExpanded: false,
    isOrphan: false,
  })
}

/** Append a virtual "orphan parts" group at the end of the tree when there
 *  are any parts not referenced as a component anywhere. Group toggles via
 *  the synthetic `orphan-group` key in `expanded`. */
function pushOrphanGroup(
  data: StructureTreeOut,
  lookups: Lookups,
  expanded: ReadonlySet<string>,
  out: TreeRow[],
): void {
  if (data.orphan_part_ids.length === 0) return
  const isExpanded = expanded.has(ORPHAN_GROUP_KEY)
  out.push({
    key: ORPHAN_GROUP_KEY,
    kind: 'asm',
    depth: 0,
    entityId: -1,
    componentId: null,
    parentAssemblyId: null,
    code: 'Деталі без вузла',
    name: '',
    materialLabel: null,
    quantity: data.orphan_part_ids.length,
    quantityTotal: null,
    weightKg: null,
    isActive: true,
    hasChildren: true,
    isExpanded,
    isOrphan: true,
  })
  if (!isExpanded) return
  for (const partId of data.orphan_part_ids) {
    const part = lookups.partsById.get(partId)
    if (!part) continue
    out.push({
      key: `${ORPHAN_KEY(partId)}`,
      kind: 'part',
      depth: 1,
      entityId: part.id,
      componentId: null,
      parentAssemblyId: null,
      code: part.code,
      name: part.name,
      materialLabel: null,
      quantity: null,
      quantityTotal: null,
      weightKg: null,
      isActive: part.is_active,
      hasChildren: false,
      isExpanded: false,
      isOrphan: true,
    })
  }
}

/** Hook wrapper — memoizes flatten by tree+expanded identity. */
export function useTreeFlatten(
  tree: StructureTreeOut,
  expanded: ReadonlySet<string>,
): readonly TreeRow[] {
  return useMemo(() => flattenStructureTree(tree, expanded), [tree, expanded])
}

/**
 * Returns the set of every key that *could* be expanded — every root + sub
 * assembly node, every part (so Material child shows up), plus the orphan
 * group. Used by «Розгорнути все».
 *
 * Walks the response in a fully-expanded fashion (ignores any current
 * expand-state) so collapsed branches contribute too. Pass the result to
 * `setExpanded` for an instant full expansion.
 */
export function allExpandableKeys(data: StructureTreeOut): ReadonlySet<string> {
  const out = new Set<string>()
  const lookups: Lookups = {
    assembliesById: new Map(data.assemblies.map((a) => [a.id, a])),
    partsById: new Map(data.parts.map((p) => [p.id, p])),
    materialsById: new Map(data.materials.map((m) => [m.id, m])),
  }
  for (const asmId of data.top_level_assembly_ids) {
    const asm = lookups.assembliesById.get(asmId)
    if (!asm) continue
    collectKeys(asm, ROOT_ASM(asmId), new Set([asmId]), out, lookups)
  }
  if (data.orphan_part_ids.length > 0) out.add(ORPHAN_GROUP_KEY)
  return out
}

function collectKeys(
  asm: StructureAssemblyOut,
  key: string,
  ancestors: ReadonlySet<number>,
  out: Set<string>,
  lookups: Lookups,
): void {
  out.add(key)
  for (const cmp of asm.components) {
    if (cmp.component_kind === 'DET') {
      const part = lookups.partsById.get(cmp.component_id)
      if (!part) continue
      const childKey = CHILD_KEY(key, cmp.id, 'part')
      // Only mark Part as expandable if it actually has a Material to show.
      if (part.material_id !== null && part.material_id !== undefined) {
        out.add(childKey)
      }
    } else {
      const sub = lookups.assembliesById.get(cmp.component_id)
      if (!sub || ancestors.has(cmp.component_id)) continue
      const childKey = CHILD_KEY(key, cmp.id, 'asm')
      const next = new Set(ancestors)
      next.add(sub.id)
      collectKeys(sub, childKey, next, out, lookups)
    }
  }
}

export interface AssemblyComposition {
  /** Number of immediate components on this assembly (sub-asms + parts). */
  direct: number
  /** How many of `direct` are sub-assemblies. */
  directAssemblies: number
  /** How many of `direct` are parts. */
  directParts: number
  /** Total leaf parts in the whole subtree (cycles aborted). */
  totalLeafParts: number
  /** Distinct material ids used by leaf parts in the subtree. */
  uniqueMaterialIds: number
}

/**
 * Compute composition stats for an assembly: direct child counts + recursive
 * leaf-part count + distinct material count. Cycle-safe: each ancestor id
 * in the walk drops out so a cycle stops growing the counts indefinitely.
 *
 * Returns `null` when the assembly id can't be found in the tree response —
 * the inspector renders nothing in that case rather than zeros (which would
 * be misleading).
 */
export function computeAssemblyComposition(
  data: StructureTreeOut,
  assemblyId: number,
): AssemblyComposition | null {
  const lookups: Lookups = {
    assembliesById: new Map(data.assemblies.map((a) => [a.id, a])),
    partsById: new Map(data.parts.map((p) => [p.id, p])),
    materialsById: new Map(data.materials.map((m) => [m.id, m])),
  }
  const root = lookups.assembliesById.get(assemblyId)
  if (!root) return null

  const seenMaterials = new Set<number>()
  let totalLeafParts = 0
  const walk = (asmId: number, ancestors: ReadonlySet<number>): void => {
    const asm = lookups.assembliesById.get(asmId)
    if (!asm) return
    for (const cmp of asm.components) {
      if (cmp.component_kind === 'DET') {
        totalLeafParts += 1
        const part = lookups.partsById.get(cmp.component_id)
        if (part?.material_id) seenMaterials.add(part.material_id)
      } else {
        if (ancestors.has(cmp.component_id)) continue
        const next = new Set(ancestors)
        next.add(cmp.component_id)
        walk(cmp.component_id, next)
      }
    }
  }
  walk(assemblyId, new Set([assemblyId]))

  let directAssemblies = 0
  let directParts = 0
  for (const cmp of root.components) {
    if (cmp.component_kind === 'DET') directParts += 1
    else directAssemblies += 1
  }

  return {
    direct: root.components.length,
    directAssemblies,
    directParts,
    totalLeafParts,
    uniqueMaterialIds: seenMaterials.size,
  }
}

/**
 * Client-side search filter: returns the subset of rows whose code or name
 * matches the query (case-insensitive, accent-insensitive). Auto-includes
 * every ancestor of a match so the path stays visible. Empty query → all
 * rows unchanged.
 *
 * Operates on already-flattened rows (so respects current expand state). For
 * a UX that auto-expands on type, pass `allExpandableKeys(tree)` as the
 * expanded set before flattening, then run this filter.
 */
export function filterRowsBySearch(rows: readonly TreeRow[], query: string): readonly TreeRow[] {
  const trimmed = query.trim().toLocaleLowerCase('uk-UA')
  if (!trimmed) return rows

  const matches = rows.map(
    (r) =>
      r.code.toLocaleLowerCase('uk-UA').includes(trimmed) ||
      r.name.toLocaleLowerCase('uk-UA').includes(trimmed),
  )

  // Walk back to find each match's ancestors via key prefix. Tree keys are
  // structured like `asm:10>cmp:100>part`, so every prefix terminating at a
  // separator is an ancestor key already in `rows`. We mark each match's
  // ancestors visible by string-prefix membership in a Set.
  const visibleKeys = new Set<string>()
  for (let i = 0; i < rows.length; i++) {
    if (!matches[i]) continue
    const row = rows[i]
    if (!row) continue
    visibleKeys.add(row.key)
    // Add every prefix ancestor key.
    const key = row.key
    let cursor = key.lastIndexOf('>')
    while (cursor > 0) {
      visibleKeys.add(key.slice(0, cursor))
      cursor = key.lastIndexOf('>', cursor - 1)
    }
  }
  return rows.filter((r) => visibleKeys.has(r.key))
}
