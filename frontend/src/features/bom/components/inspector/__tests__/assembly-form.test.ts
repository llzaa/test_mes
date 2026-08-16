import { describe, expect, test } from 'vitest'
import { ASSEMBLY_FORM_FIELDS, AssemblySchema } from '../assembly-form'

describe('AssemblySchema', () => {
  const baseValid = {
    code: 'ASM-001',
    name: 'Опора',
    quantity_planned: '1',
    unit_weight_kg: '',
    drawing_sheet_id: null,
    default_unit_id: null,
    parent_assembly_id: null,
    notes: '',
    is_active: true,
  }

  test('accepts minimum row (name + qty=1)', () => {
    expect(AssemblySchema.safeParse(baseValid).success).toBe(true)
  })

  test('rejects empty name with localized message', () => {
    const r = AssemblySchema.safeParse({ ...baseValid, name: '' })
    expect(r.success).toBe(false)
    if (!r.success) {
      const err = r.error.issues.find((i) => i.path[0] === 'name')
      expect(err?.message).toBe('Обовʼязкове поле')
    }
  })

  test('rejects quantity_planned = 0 (must be > 0)', () => {
    const r = AssemblySchema.safeParse({ ...baseValid, quantity_planned: '0' })
    expect(r.success).toBe(false)
    if (!r.success) {
      const err = r.error.issues.find((i) => i.path[0] === 'quantity_planned')
      expect(err?.message).toBe('Має бути > 0')
    }
  })

  test('rejects empty quantity_planned (required-positive)', () => {
    const r = AssemblySchema.safeParse({ ...baseValid, quantity_planned: '' })
    expect(r.success).toBe(false)
  })

  test('rejects fractional quantity_planned', () => {
    const r = AssemblySchema.safeParse({ ...baseValid, quantity_planned: '1.5' })
    expect(r.success).toBe(false)
  })

  test('accepts decimal unit_weight_kg (round-trip preserves trailing zeros)', () => {
    const r = AssemblySchema.safeParse({ ...baseValid, unit_weight_kg: '12.500' })
    expect(r.success).toBe(true)
    if (r.success) expect(r.data.unit_weight_kg).toBe('12.500')
  })

  test('rejects negative unit_weight_kg', () => {
    expect(AssemblySchema.safeParse({ ...baseValid, unit_weight_kg: '-1.0' }).success).toBe(false)
  })

  test('accepts a positive parent_assembly_id (sub-Asm)', () => {
    const r = AssemblySchema.safeParse({ ...baseValid, parent_assembly_id: 7 })
    expect(r.success).toBe(true)
    if (r.success) expect(r.data.parent_assembly_id).toBe(7)
  })

  test('accepts null parent_assembly_id (top-level Asm)', () => {
    // For Assembly, null is a fully valid wire-level value: top-level Asm.
    const r = AssemblySchema.safeParse({ ...baseValid, parent_assembly_id: null })
    expect(r.success).toBe(true)
  })

  test('rejects parent_assembly_id = 0 (must be positive when set)', () => {
    expect(AssemblySchema.safeParse({ ...baseValid, parent_assembly_id: 0 }).success).toBe(false)
  })
})

describe('ASSEMBLY_FORM_FIELDS', () => {
  test('contains every server-error key the form maps', () => {
    for (const key of [
      'code',
      'name',
      'quantity_planned',
      'unit_weight_kg',
      'drawing_sheet_id',
      'default_unit_id',
      'parent_assembly_id',
      'notes',
      'is_active',
    ]) {
      expect(ASSEMBLY_FORM_FIELDS).toContain(key)
    }
  })
})
