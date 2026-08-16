import { invalidateWorkOrderDetail } from '@/features/work-orders/utils/invalidate-wo-detail'
import { QueryClient } from '@tanstack/react-query'
import { describe, expect, test, vi } from 'vitest'

describe('invalidateWorkOrderDetail', () => {
  test('invalidates the exact WO detail key', () => {
    const qc = new QueryClient()
    const spy = vi.spyOn(qc, 'invalidateQueries')

    invalidateWorkOrderDetail(qc, 7)

    expect(spy).toHaveBeenCalledTimes(1)
    const opts = spy.mock.calls[0]?.[0] as
      | { predicate: (q: { queryKey: unknown }) => boolean }
      | undefined
    if (!opts) throw new Error('invalidateQueries was not called')
    const predicate = opts.predicate
    expect(predicate({ queryKey: ['/api/work-orders/7'] })).toBe(true)
  })

  test('invalidates sub-resources under the WO detail prefix', () => {
    const qc = new QueryClient()
    const spy = vi.spyOn(qc, 'invalidateQueries')

    invalidateWorkOrderDetail(qc, 7)

    const opts = spy.mock.calls[0]?.[0] as
      | { predicate: (q: { queryKey: unknown }) => boolean }
      | undefined
    if (!opts) throw new Error('invalidateQueries was not called')
    const predicate = opts.predicate
    expect(predicate({ queryKey: ['/api/work-orders/7/output-lines'] })).toBe(true)
    expect(predicate({ queryKey: ['/api/work-orders/7/issue-lines/1/actual'] })).toBe(true)
    expect(predicate({ queryKey: ['/api/work-orders/7/material-issues'] })).toBe(true)
  })

  test('does NOT match sibling WO ids that share a prefix', () => {
    const qc = new QueryClient()
    const spy = vi.spyOn(qc, 'invalidateQueries')

    invalidateWorkOrderDetail(qc, 1)

    const opts = spy.mock.calls[0]?.[0] as
      | { predicate: (q: { queryKey: unknown }) => boolean }
      | undefined
    if (!opts) throw new Error('invalidateQueries was not called')
    const predicate = opts.predicate
    // Naïve startsWith would catch all of these — they must be ignored.
    expect(predicate({ queryKey: ['/api/work-orders/10'] })).toBe(false)
    expect(predicate({ queryKey: ['/api/work-orders/11/output-lines'] })).toBe(false)
    expect(predicate({ queryKey: ['/api/work-orders/123'] })).toBe(false)
  })

  test('ignores non-string and unrelated keys', () => {
    const qc = new QueryClient()
    const spy = vi.spyOn(qc, 'invalidateQueries')

    invalidateWorkOrderDetail(qc, 7)

    const opts = spy.mock.calls[0]?.[0] as
      | { predicate: (q: { queryKey: unknown }) => boolean }
      | undefined
    if (!opts) throw new Error('invalidateQueries was not called')
    const predicate = opts.predicate
    expect(predicate({ queryKey: [] })).toBe(false)
    expect(predicate({ queryKey: [42] })).toBe(false)
    expect(predicate({ queryKey: ['/api/projects/7'] })).toBe(false)
    expect(predicate({ queryKey: ['/api/work-orders'] })).toBe(false)
  })
})
