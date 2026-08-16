import type { AssemblyNode } from '@/lib/api/generated/types.ts/assemblyNode'
import type { PartLeaf } from '@/lib/api/generated/types.ts/partLeaf'
import { describe, expect, test } from 'vitest'
import { type DeficitsFilter, collectPartOptions, filterDeficitsTree } from '../filter-tree'

function makePart(
  id: number,
  code: string,
  pathRequired: number,
  projectMade: number,
  projectTotal: number,
  materialCode = 'M',
  name?: string,
): PartLeaf {
  return {
    kind: 'part',
    id,
    code,
    name: name ?? `Part ${code}`,
    material_code: materialCode,
    quantity_per_parent: 1,
    required_from_path: pathRequired,
    project_made: projectMade,
    project_total_required: projectTotal,
    project_deficit: Math.max(0, projectTotal - projectMade),
  }
}

function makeAssembly(
  id: number,
  code: string,
  required: number,
  made: number,
  children: (AssemblyNode | PartLeaf)[] = [],
  name?: string,
): AssemblyNode {
  return {
    kind: 'assembly',
    id,
    code,
    name: name ?? `A ${code}`,
    required,
    made,
    deficit: Math.max(0, required - made),
    children,
  }
}

const baseFilter = (over: Partial<DeficitsFilter> = {}): DeficitsFilter => ({
  mode: 'all',
  materials: new Set<string>(),
  parts: new Set<number>(),
  query: '',
  ...over,
})

describe('filterDeficitsTree', () => {
  test('mode=all keeps everything', () => {
    const tree = [makeAssembly(1, 'B1', 5, 0, [makePart(10, 'P1', 5, 0, 5)])]
    expect(filterDeficitsTree(tree, baseFilter())).toHaveLength(1)
  })

  test('mode=with-deficit hides fully-covered branch', () => {
    const tree = [makeAssembly(1, 'B1', 5, 5, [makePart(10, 'P1', 5, 5, 5)])]
    expect(filterDeficitsTree(tree, baseFilter({ mode: 'with-deficit' }))).toHaveLength(0)
  })

  test('mode=with-deficit keeps assembly with shortfall even when no part-deficit children', () => {
    const tree = [makeAssembly(1, 'B1', 5, 0, [makePart(10, 'P1', 5, 5, 5)])]
    const result = filterDeficitsTree(tree, baseFilter({ mode: 'with-deficit' }))
    expect(result).toHaveLength(1)
  })

  test('material filter keeps only branches with matching materials', () => {
    const tree = [
      makeAssembly(1, 'B1', 5, 0, [makePart(10, 'P-A', 5, 0, 5, 'MAT-A')]),
      makeAssembly(2, 'B2', 5, 0, [makePart(11, 'P-B', 5, 0, 5, 'MAT-B')]),
    ]
    const result = filterDeficitsTree(tree, baseFilter({ materials: new Set(['MAT-A']) }))
    expect(result).toHaveLength(1)
    expect(result[0]?.code).toBe('B1')
  })

  test('project_deficit drives filter, not path-deficit', () => {
    const tree = [makeAssembly(1, 'B1', 5, 0, [makePart(10, 'P1', 1, 5, 10)])]
    const result = filterDeficitsTree(tree, baseFilter({ mode: 'with-deficit' }))
    expect(result).toHaveLength(1)
    expect(result[0]?.children).toHaveLength(1)
  })

  test('parts filter keeps only chosen part ids', () => {
    const tree = [
      makeAssembly(1, 'B1', 5, 0, [
        makePart(10, 'P-A', 5, 0, 5),
        makePart(11, 'P-B', 5, 0, 5),
        makePart(12, 'P-C', 5, 0, 5),
      ]),
    ]
    const result = filterDeficitsTree(tree, baseFilter({ parts: new Set([10, 12]) }))
    expect(result).toHaveLength(1)
    expect(result[0]?.children).toHaveLength(2)
    const codes = (result[0]?.children ?? []).map((c) => c.code).sort()
    expect(codes).toEqual(['P-A', 'P-C'])
  })

  test('parts filter drops branch with no matching parts', () => {
    const tree = [
      makeAssembly(1, 'B1', 5, 0, [makePart(10, 'P-A', 5, 0, 5)]),
      makeAssembly(2, 'B2', 5, 0, [makePart(11, 'P-B', 5, 0, 5)]),
    ]
    const result = filterDeficitsTree(tree, baseFilter({ parts: new Set([10]) }))
    expect(result).toHaveLength(1)
    expect(result[0]?.code).toBe('B1')
  })

  test('search matches part code', () => {
    const tree = [
      makeAssembly(1, 'B1', 5, 0, [
        makePart(10, 'KOZV-DET-080', 5, 0, 5),
        makePart(11, 'KOZV-DET-099', 5, 0, 5),
      ]),
    ]
    const result = filterDeficitsTree(tree, baseFilter({ query: '080' }))
    expect(result).toHaveLength(1)
    expect(result[0]?.children).toHaveLength(1)
    expect(result[0]?.children?.[0]?.code).toBe('KOZV-DET-080')
  })

  test('search matches part name case-insensitive', () => {
    const tree = [
      makeAssembly(1, 'B1', 5, 0, [
        makePart(10, 'P-A', 5, 0, 5, 'M', 'Кронштейн лівий'),
        makePart(11, 'P-B', 5, 0, 5, 'M', 'Стяжка'),
      ]),
    ]
    const result = filterDeficitsTree(tree, baseFilter({ query: 'кронш' }))
    expect(result[0]?.children).toHaveLength(1)
    expect(result[0]?.children?.[0]?.code).toBe('P-A')
  })

  test('search matches assembly code itself — keeps it standalone', () => {
    const tree = [
      makeAssembly(1, 'B-FRAME', 5, 0, [makePart(10, 'P1', 5, 5, 5)]),
      makeAssembly(2, 'B-PLATE', 5, 5, [makePart(11, 'P2', 5, 5, 5)]),
    ]
    const result = filterDeficitsTree(tree, baseFilter({ query: 'frame' }))
    expect(result).toHaveLength(1)
    expect(result[0]?.code).toBe('B-FRAME')
  })

  test('AND across filters: parts ∩ materials ∩ query', () => {
    const tree = [
      makeAssembly(1, 'B1', 5, 0, [
        makePart(10, 'P-A', 5, 0, 5, 'MAT-A', 'Кронштейн'),
        makePart(11, 'P-B', 5, 0, 5, 'MAT-B', 'Кронштейн'),
        makePart(12, 'P-C', 5, 0, 5, 'MAT-A', 'Інше'),
      ]),
    ]
    const result = filterDeficitsTree(
      tree,
      baseFilter({
        materials: new Set(['MAT-A']),
        parts: new Set([10, 11, 12]),
        query: 'кронш',
      }),
    )
    expect(result[0]?.children).toHaveLength(1)
    expect(result[0]?.children?.[0]?.code).toBe('P-A')
  })
})

describe('collectPartOptions', () => {
  test('flattens nested tree into unique parts sorted by code', () => {
    const tree = [
      makeAssembly(1, 'B1', 5, 0, [
        makePart(11, 'P-B', 5, 0, 5),
        makePart(10, 'P-A', 5, 0, 5),
        makeAssembly(2, 'B2', 5, 0, [
          makePart(12, 'P-C', 5, 0, 5),
          makePart(10, 'P-A', 5, 0, 5), // duplicate by id
        ]),
      ]),
    ]
    const result = collectPartOptions(tree)
    expect(result.map((p) => p.code)).toEqual(['P-A', 'P-B', 'P-C'])
  })
})
