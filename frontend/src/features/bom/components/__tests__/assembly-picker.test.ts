import { describe, expect, it } from 'vitest'

import type { AssemblyOut } from '@/lib/api/generated/types.ts/assemblyOut'
import { filterAssemblies } from '../pickers/assembly-picker'

const sample: AssemblyOut[] = [
  {
    id: 1,
    project_id: 1,
    code: 'K1-1',
    name: 'Каркас',
    quantity_planned: 1,
    unit_weight_kg: null,
    drawing_sheet_id: null,
    default_unit_id: null,
    group_id: null,
    group_path: [],
    notes: '',
    is_active: true,
    created_at: '2026-05-01T00:00:00Z',
    updated_at: '2026-05-01T00:00:00Z',
  },
  {
    id: 2,
    project_id: 1,
    code: 'K1-2',
    name: 'Обвʼязка',
    quantity_planned: 1,
    unit_weight_kg: null,
    drawing_sheet_id: null,
    default_unit_id: null,
    group_id: null,
    group_path: [],
    notes: '',
    is_active: true,
    created_at: '2026-05-01T00:00:00Z',
    updated_at: '2026-05-01T00:00:00Z',
  },
  {
    id: 3,
    project_id: 1,
    code: 'OLD',
    name: 'Архівний',
    quantity_planned: 1,
    unit_weight_kg: null,
    drawing_sheet_id: null,
    default_unit_id: null,
    group_id: null,
    group_path: [],
    notes: '',
    is_active: false,
    created_at: '2026-05-01T00:00:00Z',
    updated_at: '2026-05-01T00:00:00Z',
  },
]

describe('filterAssemblies', () => {
  it('returns only active assemblies', () => {
    const result = filterAssemblies(sample, undefined, '')
    expect(result.map((a) => a.code)).toEqual(['K1-1', 'K1-2'])
  })

  it('excludes the given asm id', () => {
    const result = filterAssemblies(sample, 1, '')
    expect(result.map((a) => a.code)).toEqual(['K1-2'])
  })

  it('filters by case-insensitive substring on code', () => {
    expect(filterAssemblies(sample, undefined, 'k1-1').map((a) => a.code)).toEqual(['K1-1'])
    expect(filterAssemblies(sample, undefined, 'K1').map((a) => a.code)).toEqual(['K1-1', 'K1-2'])
  })

  it('filters by case-insensitive substring on name (cyrillic)', () => {
    expect(filterAssemblies(sample, undefined, 'каркас').map((a) => a.code)).toEqual(['K1-1'])
    expect(filterAssemblies(sample, undefined, 'обв').map((a) => a.code)).toEqual(['K1-2'])
  })

  it('whitespace-only search returns full active list', () => {
    expect(filterAssemblies(sample, undefined, '   ').map((a) => a.code)).toEqual(['K1-1', 'K1-2'])
  })

  it('combined exclude + search', () => {
    expect(filterAssemblies(sample, 2, 'k1').map((a) => a.code)).toEqual(['K1-1'])
  })
})
