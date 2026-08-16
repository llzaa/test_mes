import type { MaterialOut } from '@/lib/api/generated/types.ts/materialOut'

/**
 * Human-readable material label — `Material.name`. Seeded as
 * `"{material_kind} {profile}"` (e.g. "Профіль 100x60x3", "Лист 6x75").
 * Used wherever a part needs to show its material in plain text — BOM tree,
 * Deficits tree, receipt-line picker, dashboards.
 */
export function formatMaterial(m: MaterialOut): string {
  return m.name
}
