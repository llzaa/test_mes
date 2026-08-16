import { invalidateNomenclatureTree } from '@/features/bom/queries/invalidate-nomenclature-tree'
import { getAppsBomApiGetStructureTreeQueryKey } from '@/lib/api/generated/endpoints'
import { QueryClient } from '@tanstack/react-query'
import { describe, expect, test, vi } from 'vitest'

type PredicateOpts = { predicate: (q: { queryKey: unknown }) => boolean }

function getPredicate(spy: ReturnType<typeof vi.spyOn>): (q: { queryKey: unknown }) => boolean {
  const opts = spy.mock.calls[0]?.[0] as PredicateOpts | undefined
  if (!opts) throw new Error('invalidateQueries was not called')
  return opts.predicate
}

describe('invalidateNomenclatureTree', () => {
  test('matches the default (active-only) structure-tree key', () => {
    const qc = new QueryClient()
    const spy = vi.spyOn(qc, 'invalidateQueries')

    invalidateNomenclatureTree(qc, 7)

    expect(spy).toHaveBeenCalledTimes(1)
    const predicate = getPredicate(spy)
    const defaultKey = getAppsBomApiGetStructureTreeQueryKey(7)
    expect(predicate({ queryKey: defaultKey })).toBe(true)
  })

  test('matches the include_inactive variant of the structure-tree key', () => {
    const qc = new QueryClient()
    const spy = vi.spyOn(qc, 'invalidateQueries')

    invalidateNomenclatureTree(qc, 7)

    const predicate = getPredicate(spy)
    const archiveKey = getAppsBomApiGetStructureTreeQueryKey(7, { include_inactive: true })
    expect(predicate({ queryKey: archiveKey })).toBe(true)
  })

  test('does NOT match a different project id', () => {
    const qc = new QueryClient()
    const spy = vi.spyOn(qc, 'invalidateQueries')

    invalidateNomenclatureTree(qc, 1)

    const predicate = getPredicate(spy)
    const otherProjectKey = getAppsBomApiGetStructureTreeQueryKey(10)
    expect(predicate({ queryKey: otherProjectKey })).toBe(false)
    // Also a sibling id whose decimal repr starts with the target — trailing
    // slash precludes prefix-bleed but assert it explicitly.
    expect(predicate({ queryKey: getAppsBomApiGetStructureTreeQueryKey(11) })).toBe(false)
  })

  test('ignores unrelated cache entries', () => {
    const qc = new QueryClient()
    const spy = vi.spyOn(qc, 'invalidateQueries')

    invalidateNomenclatureTree(qc, 7)

    const predicate = getPredicate(spy)
    expect(predicate({ queryKey: [] })).toBe(false)
    expect(predicate({ queryKey: [42] })).toBe(false)
    expect(predicate({ queryKey: ['/api/projects/7'] })).toBe(false)
    expect(predicate({ queryKey: ['/api/projects/7/parts'] })).toBe(false)
    expect(predicate({ queryKey: ['/api/projects/7/structure-tree'] })).toBe(false) // missing trailing slash
  })
})
