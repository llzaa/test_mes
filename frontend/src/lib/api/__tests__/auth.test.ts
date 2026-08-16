import { describe, expect, test } from 'vitest'
import { safeRedirect } from '../auth'

describe('safeRedirect', () => {
  test('accepts same-origin path', () => {
    expect(safeRedirect('/projects')).toBe('/projects')
    expect(safeRedirect('/projects/42/work-orders?status=issued')).toBe(
      '/projects/42/work-orders?status=issued',
    )
  })

  test('rejects absolute URL (open-redirect XSS)', () => {
    expect(safeRedirect('https://evil.com/phish')).toBe('/projects')
    expect(safeRedirect('http://evil.com')).toBe('/projects')
  })

  test('rejects protocol-relative URL', () => {
    expect(safeRedirect('//evil.com/phish')).toBe('/projects')
  })

  test('rejects null / empty / non-string', () => {
    expect(safeRedirect(null)).toBe('/projects')
    expect(safeRedirect(undefined)).toBe('/projects')
    expect(safeRedirect('')).toBe('/projects')
  })

  test('rejects javascript: pseudo-protocol', () => {
    expect(safeRedirect('javascript:alert(1)')).toBe('/projects')
  })
})
