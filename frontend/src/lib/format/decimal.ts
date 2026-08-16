/**
 * Parse user-entered decimal string (uk locale) to number.
 * Accepts both '1234,56' and '1 234,56' (with NBSP) and '1234.56' (period fallback).
 */
export function parseDecimal(input: string): number | null {
  const cleaned = input.replace(/\s| /g, '').replace(',', '.')
  const value = Number.parseFloat(cleaned)
  return Number.isFinite(value) ? value : null
}
