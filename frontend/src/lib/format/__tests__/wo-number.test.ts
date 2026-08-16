import { describe, expect, test } from 'vitest'
import { formatWoNumber } from '../wo-number'

describe('formatWoNumber', () => {
  test('numeric id → C-YYYY-NNNN', () => {
    expect(formatWoNumber(241, 2026)).toBe('C-2026-0241')
  })

  test('numeric string → C-YYYY-NNNN', () => {
    expect(formatWoNumber('42', 2026)).toBe('C-2026-0042')
  })

  test('passes through already-formatted ids unchanged', () => {
    expect(formatWoNumber('C-2026-0241', 2026)).toBe('C-2026-0241')
  })

  test('extracts trailing digits from mixed prefixes', () => {
    expect(formatWoNumber('WO-241', 2026)).toBe('C-2026-0241')
    expect(formatWoNumber('TEST-C-001', 2026)).toBe('C-2026-0001')
  })

  test('defaults year to 2026 when omitted', () => {
    expect(formatWoNumber(1)).toBe('C-2026-0001')
  })

  test('falls back to 0000 when no digits found', () => {
    expect(formatWoNumber('abc', 2026)).toBe('C-2026-0000')
  })
})
