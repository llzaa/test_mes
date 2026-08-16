import { ApiError } from '@/lib/api/error'
import { describe, expect, test, vi } from 'vitest'
import { applyApiErrors } from '../apply-api-errors'

const FIELDS: ReadonlySet<string> = new Set(['code', 'name', 'notes'])
const FALLBACK = 'Помилка збереження'

describe('applyApiErrors', () => {
  test('maps recognised field errors via setError and returns them', () => {
    const setError = vi.fn()
    const err = new ApiError(400, { name: ['Обовʼязкове поле'] }, [])

    const result = applyApiErrors(err, FIELDS, setError, FALLBACK)

    expect(setError).toHaveBeenCalledWith('name', {
      type: 'server',
      message: 'Обовʼязкове поле',
    })
    expect(result.fieldErrors).toEqual({ name: 'Обовʼязкове поле' })
    expect(result.banner).toBeNull()
    expect(result.recognised).toBe(true)
  })

  test('returns first non_field_errors entry as the banner', () => {
    const setError = vi.fn()
    const err = new ApiError(409, {}, ['Запис з таким кодом вже існує'])

    const result = applyApiErrors(err, FIELDS, setError, FALLBACK)

    expect(setError).not.toHaveBeenCalled()
    expect(result.banner).toBe('Запис з таким кодом вже існує')
    expect(result.fieldErrors).toEqual({})
  })

  test('drops field-level errors that do not belong to the form (no setError) and falls back to banner', () => {
    const setError = vi.fn()
    // `material_id` is NOT in FIELDS — must not be applied; nothing else mapped
    // and no banner ⇒ returns the localized fallback.
    const err = new ApiError(400, { material_id: ['Не знайдено'] }, [])

    const result = applyApiErrors(err, FIELDS, setError, FALLBACK)

    expect(setError).not.toHaveBeenCalled()
    expect(result.fieldErrors).toEqual({})
    expect(result.banner).toBe(FALLBACK)
  })

  test('always picks the FIRST message when a field has multiple', () => {
    const setError = vi.fn()
    const err = new ApiError(400, { code: ['too long', 'reserved'] }, [])

    const result = applyApiErrors(err, FIELDS, setError, FALLBACK)

    expect(setError).toHaveBeenCalledWith('code', {
      type: 'server',
      message: 'too long',
    })
    expect(result.fieldErrors.code).toBe('too long')
  })

  test('mixes field + banner: banner is preserved verbatim, field still mapped', () => {
    const setError = vi.fn()
    const err = new ApiError(409, { code: ['exists'] }, ['Зміни заблоковано'])

    const result = applyApiErrors(err, FIELDS, setError, FALLBACK)

    expect(setError).toHaveBeenCalledWith('code', { type: 'server', message: 'exists' })
    expect(result.banner).toBe('Зміни заблоковано')
  })

  test('non-ApiError throwables collapse to the fallback banner with recognised=false', () => {
    const setError = vi.fn()

    const r1 = applyApiErrors(new Error('network'), FIELDS, setError, FALLBACK)
    const r2 = applyApiErrors('plain string', FIELDS, setError, FALLBACK)

    expect(setError).not.toHaveBeenCalled()
    expect(r1).toEqual({ fieldErrors: {}, banner: FALLBACK, recognised: false })
    expect(r2).toEqual({ fieldErrors: {}, banner: FALLBACK, recognised: false })
  })

  test('skips entries with empty message arrays', () => {
    const setError = vi.fn()
    // `name: []` shouldn't crash and shouldn't pretend the field was mapped.
    const err = new ApiError(400, { name: [], code: ['exists'] }, [])

    const result = applyApiErrors(err, FIELDS, setError, FALLBACK)

    expect(setError).toHaveBeenCalledTimes(1)
    expect(setError).toHaveBeenCalledWith('code', { type: 'server', message: 'exists' })
    expect(result.fieldErrors).toEqual({ code: 'exists' })
  })
})
