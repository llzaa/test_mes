import type { AssemblyInfo } from '@/lib/api/generated/types.ts/assemblyInfo'
import type { AssemblyNode } from '@/lib/api/generated/types.ts/assemblyNode'
import type { PartInfo } from '@/lib/api/generated/types.ts/partInfo'
import type { PartLeaf } from '@/lib/api/generated/types.ts/partLeaf'

/**
 * Pure helpers for the filter-driven Deficits views.
 *
 * When the user filters by part or material, the report stops being an
 * assembly tree and becomes a part-centric / material-centric flat view. The
 * project totals come from `parts_index` (PartInfo[]) — a flat per-part list
 * the backend already returns. The per-assembly breakdown comes from `tree`.
 *
 * Kept framework-free so they unit-test under node vitest (no browser).
 */

/** One assembly that consumes the part, with units required via that assembly. */
export interface AssemblyOccurrence {
  assemblyId: number
  assemblyCode: string
  assemblyName: string
  /** Units of the part required for this assembly (summed across its paths). */
  required: number
}

/**
 * Every assembly that directly contains `partId`, aggregated by assembly id.
 *
 * NO visited-dedup: an assembly reused under several parents contributes each
 * occurrence's `required_from_path`, so the sum of all returned `required`
 * equals the part's project `required` in `parts_index` (modulo BOM-cycle
 * truncation). `made`/`deficit` are intentionally absent — inventory is a
 * single project-wide pool and cannot be attributed to one assembly path.
 */
export function collectPartBreakdown(
  tree: readonly AssemblyNode[],
  partId: number,
): AssemblyOccurrence[] {
  const byAssembly = new Map<number, AssemblyOccurrence>()
  const visit = (node: AssemblyNode) => {
    for (const child of node.children ?? []) {
      if (child.kind === 'part') {
        const leaf = child as PartLeaf
        if (leaf.id !== partId) continue
        const existing = byAssembly.get(node.id)
        if (existing) {
          existing.required += leaf.required_from_path
        } else {
          byAssembly.set(node.id, {
            assemblyId: node.id,
            assemblyCode: node.code,
            assemblyName: node.name,
            required: leaf.required_from_path,
          })
        }
      } else {
        visit(child as AssemblyNode)
      }
    }
  }
  for (const root of tree) visit(root)
  return [...byAssembly.values()].sort((a, b) => a.assemblyCode.localeCompare(b.assemblyCode))
}

/**
 * Single-pass variant of {@link collectPartBreakdown} for *every* part at once.
 *
 * The part view can render hundreds of cards ("show all"); calling
 * `collectPartBreakdown` per card re-walks the whole tree N times on every
 * render (e.g. each search keystroke). This walks once and returns a
 * `partId → occurrences` map for O(1) lookup. Same aggregation semantics.
 */
export function collectAllPartBreakdowns(
  tree: readonly AssemblyNode[],
): Map<number, AssemblyOccurrence[]> {
  const byPart = new Map<number, Map<number, AssemblyOccurrence>>()
  const visit = (node: AssemblyNode) => {
    for (const child of node.children ?? []) {
      if (child.kind === 'part') {
        const leaf = child as PartLeaf
        let byAssembly = byPart.get(leaf.id)
        if (!byAssembly) {
          byAssembly = new Map()
          byPart.set(leaf.id, byAssembly)
        }
        const existing = byAssembly.get(node.id)
        if (existing) {
          existing.required += leaf.required_from_path
        } else {
          byAssembly.set(node.id, {
            assemblyId: node.id,
            assemblyCode: node.code,
            assemblyName: node.name,
            required: leaf.required_from_path,
          })
        }
      } else {
        visit(child as AssemblyNode)
      }
    }
  }
  for (const root of tree) visit(root)

  const out = new Map<number, AssemblyOccurrence[]>()
  for (const [partId, byAssembly] of byPart) {
    out.set(
      partId,
      [...byAssembly.values()].sort((a, b) => a.assemblyCode.localeCompare(b.assemblyCode)),
    )
  }
  return out
}

function textMatches(p: PartInfo, query: string): boolean {
  if (!query) return true
  const q = query.toLowerCase()
  return p.code.toLowerCase().includes(q) || p.name.toLowerCase().includes(q)
}

/** Parts made from any of `materialCodes`, with optional query / deficit-only narrowing. */
export function partsForMaterials(
  partsIndex: readonly PartInfo[],
  materialCodes: ReadonlySet<string>,
  opts: { query: string; onlyDeficit: boolean },
): PartInfo[] {
  return partsIndex
    .filter(
      (p) =>
        materialCodes.has(p.material_code) &&
        textMatches(p, opts.query) &&
        (!opts.onlyDeficit || p.deficit > 0),
    )
    .sort((a, b) => a.code.localeCompare(b.code))
}

/**
 * Assemblies for the «По вузлах» lens — narrowed by query and an optional
 * "still-needed only" toggle (the assembly analogue of deficit-only: more units
 * planned than physically on stock). Sorted by code.
 */
export function filterAssemblies(
  assembliesIndex: readonly AssemblyInfo[],
  opts: { query: string; onlyDeficit: boolean },
): AssemblyInfo[] {
  const q = opts.query.toLowerCase()
  return assembliesIndex
    .filter(
      (a) =>
        (!q || a.code.toLowerCase().includes(q) || a.name.toLowerCase().includes(q)) &&
        (!opts.onlyDeficit || a.still_needed > 0),
    )
    .sort((x, y) => x.code.localeCompare(y.code))
}

/** The selected parts (by id), with optional query / deficit-only narrowing. */
export function selectedPartRows(
  partsIndex: readonly PartInfo[],
  partIds: ReadonlySet<number>,
  opts: { query: string; onlyDeficit: boolean },
): PartInfo[] {
  return partsIndex
    .filter(
      (p) =>
        partIds.has(p.id) && textMatches(p, opts.query) && (!opts.onlyDeficit || p.deficit > 0),
    )
    .sort((a, b) => a.code.localeCompare(b.code))
}

export interface ScopedTotals {
  required: number
  made: number
  deficit: number
  /** Σ deficit × unit_weight_kg over the subset (kg). */
  deficitWeightKg: number
}

/** Roll up a part subset into project-scoped totals for the contextual KPI cards. */
export function aggregateParts(
  parts: readonly PartInfo[],
  weightByPartId: ReadonlyMap<number, number>,
): ScopedTotals {
  let required = 0
  let made = 0
  let deficit = 0
  let deficitWeightKg = 0
  for (const p of parts) {
    required += p.required
    made += p.made
    deficit += p.deficit
    deficitWeightKg += p.deficit * (weightByPartId.get(p.id) ?? 0)
  }
  return { required, made, deficit, deficitWeightKg }
}
