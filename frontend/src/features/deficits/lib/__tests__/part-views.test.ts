import { describe, expect, it } from 'vitest'

import type { AssemblyNode } from '@/lib/api/generated/types.ts/assemblyNode'
import type { PartInfo } from '@/lib/api/generated/types.ts/partInfo'
import type { PartLeaf } from '@/lib/api/generated/types.ts/partLeaf'

import {
  aggregateParts,
  collectPartBreakdown,
  partsForMaterials,
  selectedPartRows,
} from '../part-views'

const leaf = (rfp: number): PartLeaf => ({
  kind: 'part',
  id: 1,
  code: 'P1',
  name: 'Part 1',
  material_code: 'M1',
  quantity_per_parent: 1,
  required_from_path: rfp,
  project_made: 0,
  project_total_required: 10,
  project_deficit: 10,
})

const asm = (id: number, code: string, children: (AssemblyNode | PartLeaf)[]): AssemblyNode => ({
  kind: 'assembly',
  id,
  code,
  name: `Assembly ${code}`,
  required: 1,
  made: 0,
  deficit: 1,
  children,
})

const pinfo = (
  id: number,
  code: string,
  material_code: string,
  required: number,
  made: number,
): PartInfo => ({
  id,
  code,
  name: `Part ${code}`,
  material_code,
  required,
  made,
  deficit: Math.max(0, required - made),
})

describe('collectPartBreakdown', () => {
  it('aggregates occurrences per immediate assembly (no visited-dedup)', () => {
    // A holds the part twice (two paths) → 2+3=5; C (nested under B) holds it once → 5.
    const tree = [asm(10, 'A', [leaf(2), leaf(3)]), asm(11, 'B', [asm(12, 'C', [leaf(5)])])]
    const breakdown = collectPartBreakdown(tree, 1)
    expect(breakdown.map((o) => [o.assemblyCode, o.required])).toEqual([
      ['A', 5],
      ['C', 5],
    ])
  })

  it('invariant: Σ per-assembly required == part project required', () => {
    const tree = [asm(10, 'A', [leaf(2), leaf(3)]), asm(11, 'B', [asm(12, 'C', [leaf(5)])])]
    const total = collectPartBreakdown(tree, 1).reduce((s, o) => s + o.required, 0)
    expect(total).toBe(10) // leaf.project_total_required
  })

  it('returns empty for a part not in the tree', () => {
    const tree = [asm(10, 'A', [leaf(2)])]
    expect(collectPartBreakdown(tree, 999)).toEqual([])
  })
})

describe('partsForMaterials', () => {
  const idx = [
    pinfo(1, 'P1', 'M1', 10, 0),
    pinfo(2, 'P2', 'M1', 4, 4), // no deficit
    pinfo(3, 'P3', 'M2', 6, 0),
  ]

  it('filters by material code', () => {
    const rows = partsForMaterials(idx, new Set(['M1']), { query: '', onlyDeficit: false })
    expect(rows.map((p) => p.code)).toEqual(['P1', 'P2'])
  })

  it('onlyDeficit drops covered parts', () => {
    const rows = partsForMaterials(idx, new Set(['M1']), { query: '', onlyDeficit: true })
    expect(rows.map((p) => p.code)).toEqual(['P1'])
  })

  it('query narrows by code/name', () => {
    const rows = partsForMaterials(idx, new Set(['M1', 'M2']), { query: 'p3', onlyDeficit: false })
    expect(rows.map((p) => p.code)).toEqual(['P3'])
  })
})

describe('selectedPartRows', () => {
  const idx = [pinfo(1, 'P1', 'M1', 10, 0), pinfo(2, 'P2', 'M1', 4, 4)]
  it('returns only the selected ids', () => {
    const rows = selectedPartRows(idx, new Set([2]), { query: '', onlyDeficit: false })
    expect(rows.map((p) => p.id)).toEqual([2])
  })
})

describe('aggregateParts', () => {
  it('sums required/made/deficit and deficit weight', () => {
    const idx = [pinfo(1, 'P1', 'M1', 10, 2), pinfo(2, 'P2', 'M1', 4, 0)]
    const weight = new Map([
      [1, 5],
      [2, 10],
    ])
    const t = aggregateParts(idx, weight)
    expect(t.required).toBe(14)
    expect(t.made).toBe(2)
    expect(t.deficit).toBe(12) // 8 + 4
    expect(t.deficitWeightKg).toBe(8 * 5 + 4 * 10) // 80
  })
})
