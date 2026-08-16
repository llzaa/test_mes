import { describe, expect, test } from 'vitest'
import { formatDate, formatDateOnly, formatTimeOnly } from '../date'

describe('formatDate', () => {
  test('formats datetime as ДД.ММ.РРРР ГГ:хх (uk locale)', () => {
    const date = new Date('2026-04-26T14:35:00Z')
    expect(formatDate(date, 'UTC')).toBe('26.04.2026 14:35')
  })

  test('formatDateOnly omits time', () => {
    const date = new Date('2026-04-26T14:35:00Z')
    expect(formatDateOnly(date, 'UTC')).toBe('26.04.2026')
  })

  test('formatTimeOnly returns HH:mm', () => {
    const date = new Date('2026-04-26T14:35:00Z')
    expect(formatTimeOnly(date, 'UTC')).toBe('14:35')
  })
})
