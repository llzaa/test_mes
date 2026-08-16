import type { StructureTreeOut } from '@/lib/api/generated/types.ts/structureTreeOut'
import { describe, expect, it } from 'vitest'
import { applyOptimisticAction } from '../use-optimistic-tree'

const baseTree: StructureTreeOut = {
  project_id: 1,
  top_level_assembly_ids: [10, 20],
  orphan_part_ids: [],
  assemblies: [
    {
      id: 10,
      code: 'A1',
      name: 'A1',
      quantity_planned: 1,
      unit_weight_kg: null,
      is_active: true,
      group_id: null,
      components: [{ id: 100, component_kind: 'DET', component_id: 50, quantity: 1 }],
    },
    {
      id: 20,
      code: 'A2',
      name: 'A2',
      quantity_planned: 1,
      unit_weight_kg: null,
      is_active: true,
      group_id: null,
      components: [],
    },
  ],
  parts: [
    {
      id: 50,
      code: 'D1',
      name: 'D1',
      material_id: 5,
      unit_weight_kg: null,
      is_active: true,
      group_id: null,
    },
  ],
  materials: [],
}

describe('applyOptimisticAction', () => {
  it('moves an AssemblyComponent edge to a new parent', () => {
    const next = applyOptimisticAction(baseTree, {
      type: 'move-component',
      componentId: 100,
      newParentAssemblyId: 20,
    })
    const fromA1 = next.assemblies.find((a) => a.id === 10)
    const toA2 = next.assemblies.find((a) => a.id === 20)
    expect(fromA1?.components).toEqual([])
    expect(toA2?.components).toEqual([
      { id: 100, component_kind: 'DET', component_id: 50, quantity: 1 },
    ])
  })

  it('is a no-op when componentId not found', () => {
    const next = applyOptimisticAction(baseTree, {
      type: 'move-component',
      componentId: 999,
      newParentAssemblyId: 20,
    })
    expect(next).toBe(baseTree)
  })

  it('does not mutate the input tree', () => {
    const snapshot = JSON.stringify(baseTree)
    applyOptimisticAction(baseTree, {
      type: 'move-component',
      componentId: 100,
      newParentAssemblyId: 20,
    })
    expect(JSON.stringify(baseTree)).toBe(snapshot)
  })

  it('preserves top-level fields (project_id, top_level_assembly_ids, orphan_part_ids, parts, materials)', () => {
    const next = applyOptimisticAction(baseTree, {
      type: 'move-component',
      componentId: 100,
      newParentAssemblyId: 20,
    })
    expect(next.project_id).toBe(1)
    expect(next.top_level_assembly_ids).toEqual([10, 20])
    expect(next.orphan_part_ids).toEqual([])
    expect(next.parts).toEqual(baseTree.parts)
    expect(next.materials).toEqual(baseTree.materials)
  })
})
