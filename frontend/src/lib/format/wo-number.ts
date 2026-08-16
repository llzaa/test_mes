/**
 * Format a Work Order identifier for display.
 *
 * MES Design System (`Primitives.jsx:fmtWoNumber`) shows WO numbers as
 * `C-{YEAR}-{NNNN}` — e.g. `C-2026-0241`. The padding stabilises monospaced
 * column widths in tables.
 *
 * Inputs:
 * - already-formatted strings (`C-2026-0241`) pass through unchanged
 * - bare numbers / numeric strings (`241`, `"241"`) get prefixed + padded
 * - mixed prefixes (`WO-241`) take the trailing digits as the number
 */

const ALREADY_FORMATTED = /^C-\d{4}-\d{4}$/

export function formatWoNumber(rawId: string | number, year = 2026): string {
  const id = String(rawId)
  if (ALREADY_FORMATTED.test(id)) return id
  const trailing = id.match(/(\d+)$/)?.[1] ?? '0000'
  const padded = trailing.padStart(4, '0')
  return `C-${year}-${padded}`
}
