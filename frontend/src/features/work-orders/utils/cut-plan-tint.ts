/**
 * Deterministic 6-tone palette for part identity dots.
 *
 * Maps partKey → one of six design-system semantic tokens so the dot stays
 * brand-aligned across light/dark themes. Uses Tailwind v4 tokens (--primary,
 * --color-*) rather than the prototype's --accent because shadcn convention
 * binds component fills (bg-primary) to --primary; consistency with that
 * keeps tint dots in sync with placement fills automatically.
 */
const PART_TINT_PALETTE = [
  'var(--primary)',
  'var(--color-info, oklch(0.6 0.18 240))',
  'var(--color-warning, oklch(0.75 0.18 70))',
  'var(--color-orange, oklch(0.7 0.18 40))',
  'var(--color-error, oklch(0.6 0.22 25))',
  'var(--color-success, oklch(0.65 0.16 145))',
] as const

export function partTint(partKey: string | null | undefined): string {
  if (!partKey) return 'var(--muted-foreground)'
  let h = 0
  for (let i = 0; i < partKey.length; i++) h = ((h << 5) - h + partKey.charCodeAt(i)) | 0
  // Modulo always yields a valid index — non-null assertion safe under noUncheckedIndexedAccess.
  return PART_TINT_PALETTE[Math.abs(h) % PART_TINT_PALETTE.length] as string
}
