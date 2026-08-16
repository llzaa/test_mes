import { describe, expect, it } from 'vitest'

import { StockMovementsFilterSchema } from '../schemas'

describe('StockMovementsFilterSchema', () => {
  it('accepts valid filter with warehouse_ids', () => {
    const result = StockMovementsFilterSchema.safeParse({
      period_from: '2026-05-01',
      period_to: '2026-05-31',
      preset: 'by_warehouse',
      warehouse_ids: [1, 2],
    })
    expect(result.success).toBe(true)
  })

  it('defaults preset to by_warehouse when not provided', () => {
    const result = StockMovementsFilterSchema.safeParse({
      period_from: '2026-05-01',
      period_to: '2026-05-31',
    })
    expect(result.success).toBe(true)
    expect(result.data?.preset).toBe('by_warehouse')
  })

  it('accepts project_ids and group_ids', () => {
    const result = StockMovementsFilterSchema.safeParse({
      period_from: '2026-05-01',
      period_to: '2026-05-31',
      preset: 'by_project',
      project_ids: [10, 20],
      group_ids: [5],
    })
    expect(result.success).toBe(true)
    expect(result.data?.project_ids).toEqual([10, 20])
    expect(result.data?.group_ids).toEqual([5])
  })

  it('rejects when period_to < period_from', () => {
    const result = StockMovementsFilterSchema.safeParse({
      period_from: '2026-05-31',
      period_to: '2026-05-01',
    })
    expect(result.success).toBe(false)
  })

  it('accepts null for optional id arrays', () => {
    const result = StockMovementsFilterSchema.safeParse({
      period_from: '2026-05-01',
      period_to: '2026-05-31',
      warehouse_ids: null,
      project_ids: null,
      group_ids: null,
    })
    expect(result.success).toBe(true)
  })
})
