import { describe, expect, test } from 'vitest'
import { formatInteger, formatNumber } from '../number'

describe('formatNumber', () => {
  test('formats decimal with comma + NBSP thousand separator (uk-UA)', () => {
    expect(formatNumber(1234.56)).toBe('1 234,56')
  })

  test('formats integer without decimals when fractionDigits is 0', () => {
    expect(formatNumber(42, 0)).toBe('42')
  })

  test('default fraction digits is 2', () => {
    expect(formatNumber(7)).toBe('7,00')
  })

  test('handles negative numbers', () => {
    expect(formatNumber(-1234.56)).toBe('-1 234,56')
  })
})

describe('formatInteger', () => {
  test('formats integer with NBSP thousand separator', () => {
    expect(formatInteger(1234567)).toBe('1 234 567')
  })
})
