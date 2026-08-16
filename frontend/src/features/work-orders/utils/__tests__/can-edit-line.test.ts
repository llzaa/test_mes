import type { WoStatus } from '@/features/work-orders/types'
import {
  canEditActualQty,
  canEditNotes,
  canEditPlannedQty,
} from '@/features/work-orders/utils/can-edit-line'
import { describe, expect, test } from 'vitest'

/**
 * ADR-0004: WoStatus collapsed to `draft | posted`. Legacy `issued` /
 * `cancelled` states gone — predicates simplify accordingly: planned/notes
 * follow draft, actual is always false (live in subordinate MIN/PR/GR).
 */
const ALL_STATUSES: readonly WoStatus[] = ['draft', 'posted']

describe('canEditPlannedQty', () => {
  test('returns true only for draft', () => {
    expect(canEditPlannedQty('draft')).toBe(true)
  })

  test.each(ALL_STATUSES.filter((s) => s !== 'draft'))('returns false for %s', (status) => {
    expect(canEditPlannedQty(status)).toBe(false)
  })
})

describe('canEditActualQty', () => {
  // ADR-0004: actual qty системно (re-)derived з MIN/PR/GR — predicate
  // hard-wires `false` для всіх станів, щоб inline-write випадково не
  // повернувся через рефакторинг.
  test.each(ALL_STATUSES)('returns false for %s', (status) => {
    expect(canEditActualQty(status)).toBe(false)
  })
})

describe('canEditNotes', () => {
  test('returns true for draft', () => {
    expect(canEditNotes('draft')).toBe(true)
  })

  test('returns false for posted', () => {
    expect(canEditNotes('posted')).toBe(false)
  })
})
