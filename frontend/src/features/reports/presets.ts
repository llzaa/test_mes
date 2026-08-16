import type { Preset } from './schemas'

export const PRESET_ORDER: readonly Preset[] = [
  'by_warehouse',
  'by_material',
  'by_project',
] as const
