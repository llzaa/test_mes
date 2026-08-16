import { describe, expect, it } from 'vitest'
import { z } from 'zod'

// Pure logic: search param parsing (no browser required)
const SearchSchema = z.object({
  project_id: z.coerce.number().optional(),
})

describe('reports/deficit search schema', () => {
  it('coerces string project_id to number', () => {
    expect(SearchSchema.parse({ project_id: '42' })).toEqual({ project_id: 42 })
  })

  it('returns undefined project_id when absent', () => {
    expect(SearchSchema.parse({})).toEqual({})
  })

  it('passes through numeric project_id as-is', () => {
    expect(SearchSchema.parse({ project_id: 7 })).toEqual({ project_id: 7 })
  })
})
