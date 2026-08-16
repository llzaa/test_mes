import { messages } from '@/lib/i18n/messages'
import { describe, expect, test } from 'vitest'
import { ApiError, formatApiError, parseApiError } from '../error'

describe('ApiError', () => {
  test('extracts first non-field error as message', () => {
    const err = new ApiError(400, {}, ['Загальна помилка'])
    expect(err.message).toBe('Загальна помилка')
  })

  test('falls back to first field error if no non-field errors', () => {
    const err = new ApiError(400, { qty: ['Має бути додатнім'] }, [])
    expect(err.message).toBe('Має бути додатнім')
  })

  test('falls back to status-specific copy if no errors', () => {
    const err = new ApiError(500, {}, [])
    expect(err.message).toBe(messages.errors.byStatus[500])
  })
})

describe('parseApiError', () => {
  test('parses Ninja-style error response', () => {
    const response = { status: 422 } as Response
    const body = {
      errors: {
        qty: ['Має бути додатнім'],
        non_field_errors: ['Загальний конфлікт'],
      },
    }
    const err = parseApiError(response, body)
    expect(err.status).toBe(422)
    expect(err.errors).toEqual({ qty: ['Має бути додатнім'] })
    expect(err.nonFieldErrors).toEqual(['Загальний конфлікт'])
  })

  test('synthesizes status-specific message when body is empty', () => {
    const response = { status: 500 } as Response
    const err = parseApiError(response, null)
    expect(err.status).toBe(500)
    expect(err.message).toBe(messages.errors.byStatus[500])
  })

  test("parses Ninja's HttpError {detail: '...'} envelope verbatim", () => {
    const response = { status: 409 } as Response
    const body = { detail: "Неможливо редагувати наряд у стані 'Видано'." }
    const err = parseApiError(response, body)
    expect(err.status).toBe(409)
    expect(err.nonFieldErrors).toEqual(["Неможливо редагувати наряд у стані 'Видано'."])
    expect(err.message).toBe("Неможливо редагувати наряд у стані 'Видано'.")
  })

  test('parses DRF-style {message: "..."} envelope verbatim', () => {
    const response = { status: 400 } as Response
    const body = { message: 'Неприпустиме значення' }
    const err = parseApiError(response, body)
    expect(err.message).toBe('Неприпустиме значення')
  })

  test('synthesizes generic message for unknown status', () => {
    const response = { status: 418 } as Response
    const err = parseApiError(response, null)
    expect(err.message).toBe(messages.errors.unknown)
  })
})

describe('formatApiError', () => {
  test('joins non_field_errors and field-specific errors with bullet', () => {
    const err = new ApiError(
      422,
      { qty: ['Має бути додатнім'], material_id: ['Обовʼязкове поле'] },
      ['Конфлікт стану'],
    )
    expect(formatApiError(err)).toBe(
      'Конфлікт стану • qty: Має бути додатнім • material_id: Обовʼязкове поле',
    )
  })

  test('returns status-specific copy when ApiError has no concrete messages', () => {
    const err = new ApiError(404, {}, [])
    // ApiError ctor pre-fills nonFieldErrors via fallback if empty? No — leaves them empty.
    // formatApiError must fall back to byStatus.
    expect(formatApiError(err)).toBe(messages.errors.byStatus[404])
  })

  test('returns Error.message for non-ApiError throwables', () => {
    expect(formatApiError(new Error('boom'))).toBe('boom')
  })

  test('returns unknown copy for non-Error values', () => {
    expect(formatApiError(undefined)).toBe(messages.errors.unknown)
    expect(formatApiError(42)).toBe(messages.errors.unknown)
  })
})
