import { describe, expect, it } from 'vitest'
import type { ComponentCandidate } from '../../queries/pickers-queries'
import { applyComponentFilter } from '../component-picker'

/**
 * Pure-logic tests for `applyComponentFilter`. Popover/cmdk interactions
 * are covered by Playwright (Task 12) and existing PickerShell suites; here
 * we only verify the data shape: exclusion semantics and search filtering.
 */

const sample: ComponentCandidate[] = [
  { kind: 'DET', id: 1, code: 'D-01', name: 'Part 01' },
  { kind: 'DET', id: 2, code: 'D-02', name: 'Part 02' },
  { kind: 'ASM', id: 10, code: 'ASM-A', name: 'Asm A' },
  { kind: 'ASM', id: 11, code: 'ASM-B', name: 'Asm B' },
]

describe('applyComponentFilter', () => {
  it('returns full list when no exclude and no search', () => {
    expect(applyComponentFilter(sample, undefined, '')).toEqual(sample)
  })

  it('excludes a specific ASM by id', () => {
    const result = applyComponentFilter(sample, 10, '')
    expect(result.find((c) => c.kind === 'ASM' && c.id === 10)).toBeUndefined()
    expect(result).toHaveLength(3)
  })

  it('does not exclude DET when excludeAsmId matches a DET id', () => {
    // Part with id=10 must NOT be filtered when excludeAsmId=10 — only ASM kind.
    const withMatchingDet: ComponentCandidate[] = [
      { kind: 'DET', id: 10, code: 'D-10', name: 'Part 10' },
      { kind: 'ASM', id: 10, code: 'ASM-X', name: 'Asm X' },
    ]
    const result = applyComponentFilter(withMatchingDet, 10, '')
    expect(result).toEqual([{ kind: 'DET', id: 10, code: 'D-10', name: 'Part 10' }])
  })

  it('filters by case-insensitive substring on code OR name', () => {
    expect(applyComponentFilter(sample, undefined, 'D-01')).toHaveLength(1)
    expect(applyComponentFilter(sample, undefined, 'asm')).toHaveLength(2)
    expect(applyComponentFilter(sample, undefined, 'part 02')).toHaveLength(1)
  })

  it('whitespace-only search behaves like no search', () => {
    expect(applyComponentFilter(sample, undefined, '   ')).toEqual(sample)
  })
})
