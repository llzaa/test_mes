import { describe, expect, test } from 'vitest'
import { PART_FORM_FIELDS, PartSchema } from '../part-form'

describe('PartSchema', () => {
  const baseValid = {
    code: 'PT-001',
    name: 'Балка',
    material_id: 1,
    length_mm: '',
    unit_weight_kg: '',
    drawing_sheet_id: null,
    default_unit_id: null,
    parent_assembly_id: null,
    notes: '',
    is_active: true,
  }

  test('accepts the minimum required shape (only material + name)', () => {
    expect(PartSchema.safeParse(baseValid).success).toBe(true)
  })

  test('rejects empty name and material_id=0 with required message', () => {
    const r = PartSchema.safeParse({ ...baseValid, name: '', material_id: 0 })
    expect(r.success).toBe(false)
    if (!r.success) {
      const nameErr = r.error.issues.find((i) => i.path[0] === 'name')
      const matErr = r.error.issues.find((i) => i.path[0] === 'material_id')
      expect(nameErr?.message).toBe('Обовʼязкове поле')
      expect(matErr).toBeDefined()
    }
  })

  test('accepts a positive integer length_mm as string', () => {
    expect(PartSchema.safeParse({ ...baseValid, length_mm: '500' }).success).toBe(true)
  })

  test('rejects negative length_mm with non-negative message', () => {
    const r = PartSchema.safeParse({ ...baseValid, length_mm: '-5' })
    expect(r.success).toBe(false)
    if (!r.success) {
      const err = r.error.issues.find((i) => i.path[0] === 'length_mm')
      expect(err?.message).toBe('Має бути ≥ 0')
    }
  })

  test('rejects fractional length_mm (must be integer)', () => {
    const r = PartSchema.safeParse({ ...baseValid, length_mm: '1.5' })
    expect(r.success).toBe(false)
  })

  test('accepts decimal unit_weight_kg as string and preserves precision', () => {
    // Precision matters for backend Decimal — schema must not coerce to Number
    // and discard trailing zeros.
    const r = PartSchema.safeParse({ ...baseValid, unit_weight_kg: '1.50' })
    expect(r.success).toBe(true)
    if (r.success) expect(r.data.unit_weight_kg).toBe('1.50')
  })

  test('rejects non-numeric unit_weight_kg', () => {
    expect(PartSchema.safeParse({ ...baseValid, unit_weight_kg: 'abc' }).success).toBe(false)
  })

  test('treats empty unit_weight_kg / length_mm as valid (will be null on submit)', () => {
    expect(PartSchema.safeParse({ ...baseValid, unit_weight_kg: '', length_mm: '' }).success).toBe(
      true,
    )
  })

  test('accepts a positive parent_assembly_id', () => {
    const r = PartSchema.safeParse({ ...baseValid, parent_assembly_id: 5 })
    expect(r.success).toBe(true)
    if (r.success) expect(r.data.parent_assembly_id).toBe(5)
  })

  test('accepts null parent_assembly_id at schema-level (form submit handler enforces non-null)', () => {
    // Schema permits null so the field can initialize empty; the create-mode
    // submit handler is the one that fails closed when no parent is picked.
    const r = PartSchema.safeParse({ ...baseValid, parent_assembly_id: null })
    expect(r.success).toBe(true)
  })

  test('rejects parent_assembly_id = 0 (must be positive when set)', () => {
    expect(PartSchema.safeParse({ ...baseValid, parent_assembly_id: 0 }).success).toBe(false)
  })
})

describe('PART_FORM_FIELDS', () => {
  test('contains every server-error key the form maps', () => {
    for (const key of [
      'code',
      'name',
      'material_id',
      'length_mm',
      'unit_weight_kg',
      'drawing_sheet_id',
      'default_unit_id',
      'parent_assembly_id',
      'notes',
      'is_active',
    ]) {
      expect(PART_FORM_FIELDS).toContain(key)
    }
  })
})
