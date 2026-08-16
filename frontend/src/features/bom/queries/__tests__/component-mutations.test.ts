import { ApiError, parseApiError } from '@/lib/api/error'
import { describe, expect, it } from 'vitest'
import { extractCyclePath } from '../nomenclature-mutations'

describe('extractCyclePath', () => {
  it('returns the cycle_path array when present on a 409 ApiError body', () => {
    const err = new ApiError(409, {}, ['Створює цикл'], {
      errors: { non_field_errors: ['Створює цикл'] },
      cycle_path: ['ASM-042', 'ASM-007', 'ASM-042'],
    })
    expect(extractCyclePath(err)).toEqual(['ASM-042', 'ASM-007', 'ASM-042'])
  })

  it('preserves cycle_path when error is built via parseApiError (wire path)', () => {
    // Production-equivalent: customFetch → parseApiError(response, body).
    // This is the constraint that actually discriminates correctness — if
    // parseApiError drops cycle_path silently, callers will never see it.
    const response = { status: 409 } as Response
    const body = {
      errors: { non_field_errors: ['Створює цикл: ASM-042 → ASM-007 → ASM-042'] },
      cycle_path: ['ASM-042', 'ASM-007', 'ASM-042'],
    }
    const err = parseApiError(response, body)
    expect(extractCyclePath(err)).toEqual(['ASM-042', 'ASM-007', 'ASM-042'])
  })

  it('returns null when status is not 409', () => {
    const err = new ApiError(400, { quantity: ['must be positive'] }, [], {
      errors: { quantity: ['must be positive'] },
    })
    expect(extractCyclePath(err)).toBeNull()
  })

  it('returns null when cycle_path is missing on a 409', () => {
    const err = new ApiError(409, {}, ['Active references'], {
      errors: { non_field_errors: ['Active references'] },
    })
    expect(extractCyclePath(err)).toBeNull()
  })

  it('returns null when cycle_path is not an array of strings', () => {
    const err = new ApiError(409, {}, [], { cycle_path: [1, 2, 3] })
    expect(extractCyclePath(err)).toBeNull()
  })

  it('returns null when given a non-ApiError', () => {
    expect(extractCyclePath(new Error('boom'))).toBeNull()
    expect(extractCyclePath(undefined)).toBeNull()
    expect(extractCyclePath(null)).toBeNull()
  })
})
