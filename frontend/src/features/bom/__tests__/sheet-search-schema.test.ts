import { describe, expect, test } from 'vitest'
import { sheetSearchSchema } from '../types'

describe('sheetSearchSchema', () => {
  test('parses an empty object (all fields optional)', () => {
    const r = sheetSearchSchema.safeParse({})
    expect(r.success).toBe(true)
  })

  test('rejects unknown kind', () => {
    const r = sheetSearchSchema.safeParse({ kind: 'group' })
    expect(r.success).toBe(false)
  })

  test('round-trips node + kind', () => {
    const r = sheetSearchSchema.safeParse({ node: 'mat:5', kind: 'material' })
    expect(r.success).toBe(true)
    if (r.success) {
      expect(r.data.node).toBe('mat:5')
      expect(r.data.kind).toBe('material')
    }
  })

  test('ignores legacy edit fields (stripped silently)', () => {
    const r = sheetSearchSchema.safeParse({
      node: 'mat:5',
      mode: 'edit',
      parent: 'grp:7',
      tab: 'materials',
    })
    expect(r.success).toBe(true)
    if (r.success) {
      expect(r.data.node).toBe('mat:5')
      expect('mode' in r.data).toBe(false)
      expect('parent' in r.data).toBe(false)
      expect('tab' in r.data).toBe(false)
    }
  })
})
