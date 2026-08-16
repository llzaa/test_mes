import type { StructureTreeOut } from '@/lib/api/generated/types.ts/structureTreeOut'
import { describe, expect, it } from 'vitest'
import {
  ORPHAN_GROUP_KEY,
  allExpandableKeys,
  filterRowsBySearch,
  flattenStructureTree,
} from '../use-tree-flatten'

const fixture: StructureTreeOut = {
  project_id: 1,
  top_level_assembly_ids: [10],
  orphan_part_ids: [99],
  assemblies: [
    {
      id: 10,
      code: 'ASM-001',
      name: 'Каркас',
      quantity_planned: 2,
      unit_weight_kg: '5',
      is_active: true,
      group_id: null,
      components: [{ id: 100, quantity: 4, component_kind: 'DET', component_id: 50 }],
    },
  ],
  parts: [
    {
      id: 50,
      code: 'PRT-001',
      name: 'Планка',
      material_id: 5,
      unit_weight_kg: '0.5',
      is_active: true,
      group_id: null,
    },
    {
      id: 99,
      code: 'PRT-ORPH',
      name: 'Сирота',
      material_id: 0,
      unit_weight_kg: null,
      is_active: true,
      group_id: null,
    },
  ],
  materials: [{ id: 5, code: 'GMAT-PROF-S355-IPE200', name: 'IPE200', is_active: true }],
} as unknown as StructureTreeOut

describe('flattenStructureTree', () => {
  it('emits part as collapsed leaf when assembly is expanded but part is not', () => {
    const rows = flattenStructureTree(fixture, new Set(['asm:10']))
    // Orphan group always appears at the end when orphan_part_ids is non-empty.
    expect(rows.map((r) => r.kind)).toEqual(['asm', 'part', 'asm'])
    expect(rows[0]?.depth).toBe(0)
    expect(rows[1]?.depth).toBe(1)
    expect(rows[1]?.parentAssemblyId).toBe(10)
    expect(rows[1]?.componentId).toBe(100)
    expect(rows[1]?.materialLabel).toBeNull()
    expect(rows[1]?.hasChildren).toBe(true)
    expect(rows[1]?.isExpanded).toBe(false)
  })

  it('emits material as depth-2 child when part-key is also in expanded set', () => {
    const rows = flattenStructureTree(fixture, new Set(['asm:10', 'asm:10>cmp:100>part']))
    expect(rows.map((r) => r.kind)).toEqual(['asm', 'part', 'material', 'asm'])
    expect(rows[2]?.depth).toBe(2)
    expect(rows[2]?.entityId).toBe(5)
    expect(rows[2]?.code).toBe('GMAT-PROF-S355-IPE200')
    expect(rows[2]?.hasChildren).toBe(false)
    expect(rows[2]?.isOrphan).toBe(false)
  })

  it('does not expand assembly when key not in expanded set', () => {
    const rows = flattenStructureTree(fixture, new Set())
    // Tree-content only (no orphan loop): top-level asm + orphan-group header.
    expect(rows.map((r) => r.kind)).toEqual(['asm', 'asm'])
    expect(rows[0]?.hasChildren).toBe(true)
    expect(rows[0]?.isExpanded).toBe(false)
    expect(rows[1]?.key).toBe(ORPHAN_GROUP_KEY)
    expect(rows[1]?.isOrphan).toBe(true)
    expect(rows[1]?.isExpanded).toBe(false)
  })

  it('expands orphan group and lists orphan parts under it', () => {
    const rows = flattenStructureTree(fixture, new Set([ORPHAN_GROUP_KEY]))
    const orphanRows = rows.filter((r) => r.isOrphan)
    expect(orphanRows).toHaveLength(2) // group header + 1 part
    const group = orphanRows[0]
    const part = orphanRows[1]
    expect(group?.key).toBe(ORPHAN_GROUP_KEY)
    expect(group?.entityId).toBe(-1)
    expect(part?.entityId).toBe(99)
    expect(part?.kind).toBe('part')
  })

  it('omits orphan group entirely when orphan_part_ids is empty', () => {
    const noOrphans: StructureTreeOut = {
      ...fixture,
      orphan_part_ids: [],
    } as unknown as StructureTreeOut
    const rows = flattenStructureTree(noOrphans, new Set())
    expect(rows.find((r) => r.isOrphan)).toBeUndefined()
  })

  it('rolls quantity_total through Asm → Part chain', () => {
    const rows = flattenStructureTree(fixture, new Set(['asm:10']))
    const [asm, part] = rows
    // Root asm carries quantity_planned as its rollup.
    expect(asm?.quantityTotal).toBe(2)
    // Child: quantity_per_parent (4) × parent_total (2) = 8.
    expect(part?.quantityTotal).toBe(8)
  })

  it('computes weightKg from unit_weight_kg × quantityTotal', () => {
    const rows = flattenStructureTree(fixture, new Set(['asm:10']))
    const [asm, part] = rows
    expect(asm?.weightKg).toBeCloseTo(5 * 2, 6)
    expect(part?.weightKg).toBeCloseTo(0.5 * 8, 6)
  })

  it('weightKg is null when unit_weight_kg is null', () => {
    const noWeight: StructureTreeOut = {
      ...fixture,
      assemblies: [{ ...fixture.assemblies[0], unit_weight_kg: null }],
    } as unknown as StructureTreeOut
    const rows = flattenStructureTree(noWeight, new Set())
    expect(rows[0]?.weightKg).toBeNull()
  })

  it('detects cyclic ASM reference and marks row as cyclic', () => {
    const cyclic: StructureTreeOut = {
      project_id: 1,
      top_level_assembly_ids: [1],
      orphan_part_ids: [],
      assemblies: [
        {
          id: 1,
          code: 'A',
          name: 'A',
          quantity_planned: 1,
          unit_weight_kg: null,
          is_active: true,
          group_id: null,
          components: [{ id: 1, quantity: 1, component_kind: 'ASM', component_id: 1 }],
        },
      ],
      parts: [],
      materials: [],
    } as unknown as StructureTreeOut
    const rows = flattenStructureTree(cyclic, new Set(['asm:1']))
    expect(rows.some((r) => r.kind === 'cyclic')).toBe(true)
  })

  it('part with null material_id has hasChildren=false', () => {
    const noMaterial: StructureTreeOut = {
      project_id: 1,
      top_level_assembly_ids: [10],
      orphan_part_ids: [],
      assemblies: [
        {
          id: 10,
          code: 'A',
          name: 'A',
          quantity_planned: 1,
          unit_weight_kg: null,
          is_active: true,
          group_id: null,
          components: [{ id: 1, quantity: 1, component_kind: 'DET', component_id: 50 }],
        },
      ],
      parts: [
        {
          id: 50,
          code: 'P',
          name: 'P',
          material_id: null,
          unit_weight_kg: null,
          is_active: true,
          group_id: null,
        },
      ],
      materials: [],
    } as unknown as StructureTreeOut
    const rows = flattenStructureTree(noMaterial, new Set(['asm:10']))
    expect(rows.map((r) => r.kind)).toEqual(['asm', 'part'])
    expect(rows[1]?.hasChildren).toBe(false)
  })
})

describe('allExpandableKeys', () => {
  it('collects every assembly + part key plus the orphan group key', () => {
    const keys = allExpandableKeys(fixture)
    expect(keys.has('asm:10')).toBe(true)
    expect(keys.has('asm:10>cmp:100>part')).toBe(true) // part has material → expandable
    expect(keys.has(ORPHAN_GROUP_KEY)).toBe(true)
  })

  it('skips part with null material', () => {
    const noMaterial: StructureTreeOut = {
      project_id: 1,
      top_level_assembly_ids: [10],
      orphan_part_ids: [],
      assemblies: [
        {
          id: 10,
          code: 'A',
          name: 'A',
          quantity_planned: 1,
          unit_weight_kg: null,
          is_active: true,
          group_id: null,
          components: [{ id: 1, quantity: 1, component_kind: 'DET', component_id: 50 }],
        },
      ],
      parts: [
        {
          id: 50,
          code: 'P',
          name: 'P',
          material_id: null,
          unit_weight_kg: null,
          is_active: true,
          group_id: null,
        },
      ],
      materials: [],
    } as unknown as StructureTreeOut
    const keys = allExpandableKeys(noMaterial)
    expect(keys.has('asm:10')).toBe(true)
    expect(keys.has('asm:10>cmp:1>part')).toBe(false)
  })
})

describe('filterRowsBySearch', () => {
  it('returns rows unchanged for empty query', () => {
    const rows = flattenStructureTree(fixture, allExpandableKeys(fixture))
    expect(filterRowsBySearch(rows, '')).toEqual(rows)
    expect(filterRowsBySearch(rows, '  ')).toEqual(rows)
  })

  it('case-insensitive match by code', () => {
    const rows = flattenStructureTree(fixture, allExpandableKeys(fixture))
    const filtered = filterRowsBySearch(rows, 'prt-001')
    const codes = filtered.map((r) => r.code)
    expect(codes).toContain('PRT-001')
    // Ancestor must remain visible
    expect(codes).toContain('ASM-001')
  })

  it('case-insensitive match by name', () => {
    const rows = flattenStructureTree(fixture, allExpandableKeys(fixture))
    const filtered = filterRowsBySearch(rows, 'каркас')
    expect(filtered.some((r) => r.name === 'Каркас')).toBe(true)
  })

  it('returns empty when no match', () => {
    const rows = flattenStructureTree(fixture, allExpandableKeys(fixture))
    expect(filterRowsBySearch(rows, 'нічого-такого')).toHaveLength(0)
  })
})
