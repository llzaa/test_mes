import { describe, expect, test } from 'vitest'
import { MATERIAL_FORM_FIELDS, MaterialSchema } from '../material-form'

describe('MaterialSchema', () => {
  const baseValid = {
    code: 'ST-235',
    name: 'Сталь S235',
    default_unit_id: 1,
    notes: '',
    is_active: true,
  }

  test('accepts a fully-populated row', () => {
    expect(MaterialSchema.safeParse(baseValid).success).toBe(true)
  })

  test('rejects empty name with the localized message', () => {
    const r = MaterialSchema.safeParse({ ...baseValid, name: '   ' })
    expect(r.success).toBe(false)
    if (!r.success) {
      const nameErr = r.error.issues.find((i) => i.path[0] === 'name')
      expect(nameErr?.message).toBe('Обовʼязкове поле')
    }
  })

  test('accepts null FK ids (default_unit_id)', () => {
    const r = MaterialSchema.safeParse({
      ...baseValid,
      default_unit_id: null,
    })
    expect(r.success).toBe(true)
  })

  test('rejects non-positive FK ids (zero / negative)', () => {
    const zero = MaterialSchema.safeParse({ ...baseValid, default_unit_id: 0 })
    const neg = MaterialSchema.safeParse({ ...baseValid, default_unit_id: -1 })
    expect(zero.success).toBe(false)
    expect(neg.success).toBe(false)
  })

  test('caps notes at 500 chars', () => {
    const ok = MaterialSchema.safeParse({ ...baseValid, notes: 'a'.repeat(500) })
    const tooLong = MaterialSchema.safeParse({ ...baseValid, notes: 'a'.repeat(501) })
    expect(ok.success).toBe(true)
    expect(tooLong.success).toBe(false)
  })
})

describe('MATERIAL_FORM_FIELDS', () => {
  test('contains every key the form reads from server-side errors', () => {
    expect(MATERIAL_FORM_FIELDS).toContain('code')
    expect(MATERIAL_FORM_FIELDS).toContain('name')
    expect(MATERIAL_FORM_FIELDS).toContain('default_unit_id')
    expect(MATERIAL_FORM_FIELDS).toContain('notes')
    expect(MATERIAL_FORM_FIELDS).toContain('is_active')
  })
})
